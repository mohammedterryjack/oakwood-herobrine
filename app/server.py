#!/usr/bin/env python3
"""Oakwood: Herobrine? (Tiny Town) - Holiday Pi Bake Off server.

Serves a pixel-accurate browser mirror of the 320x240 framebuffer and a JSON
API for touch / key input. Optionally drives a Nextion 2.4" touchscreen over
USB-serial or Jetson UART (/dev/ttyTHS1). Dialogue comes from a local llama.cpp
server (Qwen2.5 Instruct).
"""
import io
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

import game as G  # noqa: E402
import llm  # noqa: E402
import nextion  # noqa: E402
import renderer  # noqa: E402

PORT = int(os.environ.get("PORT", "8091"))
STATIC = APP / "static"
MAX_BODY_BYTES = 65536
START_TIME = time.time()

GAME = G.Game()
NX = None
_STOP = threading.Event()
_LLM_CACHE = {"alive": False, "model": "", "checked_at": 0.0}
_LLM_LOCK = threading.Lock()


def _refresh_llm_status():
    alive = llm.llm_alive()
    model = llm.model_name() if alive else ""
    with _LLM_LOCK:
        _LLM_CACHE["alive"] = alive
        if model:
            _LLM_CACHE["model"] = model
        elif not alive:
            _LLM_CACHE["model"] = ""
        _LLM_CACHE["checked_at"] = time.time()


def get_llm_status():
    with _LLM_LOCK:
        return dict(_LLM_CACHE)


def llm_monitor():
    while not _STOP.is_set():
        try:
            _refresh_llm_status()
        except Exception:
            pass
        _STOP.wait(3.0)


def ticker():
    while not _STOP.is_set():
        try:
            GAME.tick()
            GAME.update_pending()
        except Exception as e:
            sys.stderr.write("ticker error: %r\n" % e)
        _STOP.wait(1 / 30)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _require_int(data, name):
    if name not in data:
        raise ValueError("%s must be an integer" % name)
    value = data[name]
    if isinstance(value, bool):
        raise ValueError("%s must be an integer" % name)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("-"):
            digits = text[1:]
        else:
            digits = text
        if digits.isdigit():
            return int(text)
    raise ValueError("%s must be an integer" % name)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="application/json", cache=False):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def body_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            # The unread body would desync the next request on this connection.
            self.close_connection = True
            raise ValueError("invalid Content-Length") from None
        if n < 0 or n > MAX_BODY_BYTES:
            self.close_connection = True
            raise ValueError("request body too large")
        raw = self.rfile.read(n) if n else b"{}"
        try:
            data = json.loads(raw or b"{}")
        except Exception:
            raise ValueError("invalid JSON body") from None
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def _enriched_state(self):
        st = GAME.state()
        lc = get_llm_status()
        st["llm"] = lc["alive"]
        st["model"] = lc["model"]
        st["nextion"] = bool(NX and NX.running)
        if NX and NX.running:
            st["nextion_stats"] = dict(NX.stats)
        return st

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self.send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/frame.png":
            img = renderer.render(GAME)
            q = self.path.split("?", 1)[1] if "?" in self.path else ""
            scale = 1
            for part in q.split("&"):
                if part.startswith("scale="):
                    try:
                        scale = max(1, min(4, int(part[6:])))
                    except ValueError:
                        pass
            if scale > 1:
                from PIL import Image
                img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
            buf = io.BytesIO()
            img.save(buf, "PNG", compress_level=1)
            return self.send(200, buf.getvalue(), "image/png")
        if path == "/api/state":
            return self.send(200, json.dumps(self._enriched_state()))
        if path == "/health":
            lc = get_llm_status()
            return self.send(200, json.dumps({
                "ok": True,
                "llm": lc["alive"],
                "model": lc["model"],
                "nextion": bool(NX and NX.running),
                "uptime_s": round(time.time() - START_TIME, 1),
            }))
        return self.send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            d = self.body_json()
        except ValueError as e:
            return self.send(400, json.dumps({"error": str(e)}))
        if path == "/api/touch":
            try:
                x = _require_int(d, "x")
                y = _require_int(d, "y")
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            try:
                GAME.handle_touch(x, y)
            except Exception:
                return self.send(400, json.dumps({"error": "invalid touch"}))
            return self.send(200, json.dumps(self._enriched_state()))
        if path == "/api/key":
            key = d.get("key")
            if not isinstance(key, str) or key == "":
                return self.send(400, json.dumps({"error": "key must be a non-empty string"}))
            try:
                GAME.handle_key(key)
            except Exception:
                return self.send(400, json.dumps({"error": "invalid key"}))
            return self.send(200, json.dumps(self._enriched_state()))
        if path == "/api/reset":
            seed = d.get("seed")
            if seed is not None:
                try:
                    seed = _require_int(d, "seed")
                except ValueError:
                    return self.send(400, json.dumps({"error": "seed must be an integer"}))
            with GAME.lock:
                GAME.reset(seed)
            return self.send(200, json.dumps(self._enriched_state()))
        return self.send(404, json.dumps({"error": "not found"}))


def main():
    global NX
    _STOP.clear()
    threading.Thread(target=ticker, daemon=True).start()
    threading.Thread(target=llm_monitor, daemon=True).start()
    NX = nextion.start_if_present(GAME, renderer.render)
    srv = ReusableThreadingHTTPServer(("0.0.0.0", PORT), Handler)

    def _shutdown(signum, _frame):
        _STOP.set()
        if NX:
            NX.stop()
        threading.Thread(target=srv.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    print("Tiny Town listening on http://0.0.0.0:%d" % PORT, flush=True)
    try:
        srv.serve_forever()
    finally:
        _STOP.set()
        if NX:
            NX.stop()
        srv.server_close()


if __name__ == "__main__":
    main()
