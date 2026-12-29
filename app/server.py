#!/usr/bin/env python3
"""Oakwood: Keep the Beacon Lit - Public Goods / Free-Rider HTTP server (v11).

Serves the minimalist 7-level Beacon Council web UI, dark-fantasy voxel art,
soundtrack/SFX, and a clean JSON API backed by a 100% deterministic Python
engine + airtight local llama.cpp (Qwen2.5-3B CUDA / 1.5B CPU) voice layer.
"""
import hashlib
import io
import json
import os
import re
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

import game as G  # noqa: E402
import llm  # noqa: E402
import sprites  # noqa: E402
import analysis  # noqa: E402

PORT = int(os.environ.get("PORT", "8091"))
STATIC = APP / "static"
MAX_BODY_BYTES = 65536
START_TIME = time.time()

GAME = G.BeaconGame(level=1, avatar="steve")
_STOP = threading.Event()
_LLM_CACHE = {"alive": False, "model": "", "checked_at": 0.0}
_LLM_LOCK = threading.Lock()
_SPRITE_CACHE = {}
_SPRITE_LOCK = threading.Lock()
_GEN_COUNTER = 0
_GEN_LOCK = threading.Lock()

# v29: Next-button spam guard. While a Dusk generation is in flight, requests that would
# start another Dusk (or submit the pledge early) get 409, so LLM requests never queue.
_DUSK_GATE = threading.Lock()
_DUSK_RUNNING = False
_DUSK_PENDING = None  # (game, sync) of the newest Dusk asked for while one was running
DUSK_REJECTS = {"count": 0}


def dusk_in_flight():
    with _DUSK_GATE:
        return _DUSK_RUNNING


def _dusk_reject(self):
    DUSK_REJECTS["count"] += 1
    return self.send(409, json.dumps({"error": "Villagers are still speaking", "dusk_busy": True,
                                      "state": self._enriched_state()}))


def _next_gen():
    global _GEN_COUNTER
    with _GEN_LOCK:
        _GEN_COUNTER += 1
        return _GEN_COUNTER


def _current_gen():
    with _GEN_LOCK:
        return _GEN_COUNTER


def _refresh_llm_status():
    alive = llm.llm_alive()
    model = llm.model_name() if alive else ""
    with _LLM_LOCK:
        _LLM_CACHE["alive"] = alive
        _LLM_CACHE["model"] = model if alive else ""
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


def _populate_pledges(game_obj, sync_llm=False):
    """Dusk: instant fallback pledges + deterministic bids, then one batched LLM call
    that proposes each villager's secret bid AND spoken pledge. Python stays referee."""
    fb, _ = llm.generate_pledges(game_obj, use_llm=False)
    gen = _next_gen()
    with game_obj.lock:
        chicken = bool(getattr(game_obj, "chicken", False))
        if chicken:
            # Lv 7: instant rule-based fallback until The Warden's LLM decision arrives.
            fb = {vid: game_obj.chicken_dusk_line() for vid in game_obj.villagers}
    with game_obj.lock:
        night = game_obj.night
        game_obj.begin_dusk_bids()
        game_obj.pledges = fb
        game_obj.pledge_source = "fallback"
        alive = get_llm_status()["alive"]
        game_obj.llm_busy = bool(alive)

    if not alive:
        return

    global _DUSK_RUNNING, _DUSK_PENDING
    with _DUSK_GATE:
        if _DUSK_RUNNING:
            # A previous Dusk call is still on the LLM (e.g. a restart). Run this one after it,
            # keeping only the newest request so nothing piles up.
            _DUSK_PENDING = (game_obj, sync_llm)
            return
        _DUSK_RUNNING = True

    def _worker():
        try:
            if chicken:
                decision = llm.generate_warden_dusk(game_obj)
                with game_obj.lock:
                    if _current_gen() == gen and game_obj.phase == "dusk" and game_obj.night == night:
                        game_obj.apply_warden_decision(decision, night)
                        game_obj.pledges = {"warden": game_obj.chicken_dusk_line()}
                        game_obj.pledge_source = game_obj.chicken_source
                return
            pledges, src, bids = llm.generate_dusk(game_obj, use_llm=True)
            with game_obj.lock:
                if _current_gen() == gen and game_obj.phase == "dusk" and game_obj.night == night:
                    game_obj.pledges = pledges
                    game_obj.pledge_source = src
                    game_obj.apply_llm_bids(bids, night)
        except Exception:
            pass
        finally:
            with game_obj.lock:
                if _current_gen() == gen:
                    game_obj.llm_busy = False
                    game_obj.updated_at = time.time()
            _dusk_finished()

    if sync_llm:
        _worker()
    else:
        threading.Thread(target=_worker, daemon=True).start()


def _dusk_finished():
    global _DUSK_RUNNING, _DUSK_PENDING
    with _DUSK_GATE:
        pending = _DUSK_PENDING
        _DUSK_PENDING = None
        _DUSK_RUNNING = False
    if pending is not None:
        g, sync = pending
        with g.lock:
            still_dusk = g.phase == "dusk"
        if still_dusk:
            _populate_pledges(g, sync_llm=sync)


# ---- v29: "How you could have won" analysis, computed in the background at Game Over ----
_ANALYSIS_LOCK = threading.Lock()
_ANALYSIS = {"key": None, "result": None, "running": False, "failed": False, "ms": None, "rollouts": None}


def _analysis_key(game_obj):
    return (game_obj.seed, game_obj.level, game_obj.avatar, len(game_obj.history))


def _start_analysis(game_obj):
    with game_obj.lock:
        if game_obj.phase != "gameover" or game_obj.chicken or not game_obj.history:
            return
        key = _analysis_key(game_obj)
    with _ANALYSIS_LOCK:
        if _ANALYSIS["key"] == key:
            return
        _ANALYSIS.update({"key": key, "result": None, "running": True, "failed": False})

    def _worker():
        try:
            res = analysis.analyse(game_obj)
        except Exception as e:
            print("analysis_error %s" % e, flush=True)
            res = None
        with _ANALYSIS_LOCK:
            if _ANALYSIS["key"] == key:
                _ANALYSIS["result"] = res
                _ANALYSIS["running"] = False
                _ANALYSIS["failed"] = res is None
                if res:
                    _ANALYSIS["ms"] = res["ms"]
                    _ANALYSIS["rollouts"] = res["rollouts"]
                    print("analysis_ms=%s rollouts=%s" % (res["ms"], res["rollouts"]), flush=True)

    threading.Thread(target=_worker, daemon=True).start()


def analysis_debug():
    with _ANALYSIS_LOCK:
        return {"ms": _ANALYSIS["ms"], "rollouts": _ANALYSIS["rollouts"], "running": _ANALYSIS["running"]}


def _populate_reveal_and_maybe_debrief(game_obj, record):
    """v25: the night-end Reveal is instant and never asks the LLM for a reaction.

    Only when the game actually ends on this submission (both Wards lost) is the
    Game Over debrief generated, asynchronously, by the local LLM."""
    with game_obj.lock:
        # Backwards-compatible empty field: nobody speaks at the Reveal any more.
        game_obj.reveal_reaction = {"speaker": "", "text": "", "source": "fallback"}
        is_over = game_obj.phase == "gameover"
        if not is_over:
            game_obj.llm_busy = False
    if is_over:
        _populate_debrief(game_obj)
        _start_analysis(game_obj)


def _populate_debrief(game_obj):
    """Set instant fallback debrief, then upgrade asynchronously via local LLM if alive."""
    fb_debrief = llm.fallback_debrief(game_obj)
    gen = _next_gen()
    with game_obj.lock:
        game_obj.debrief = fb_debrief
        alive = get_llm_status()["alive"]
        game_obj.llm_busy = bool(alive)

    if not alive:
        return

    def _worker():
        try:
            deb = llm.generate_debrief(game_obj, use_llm=True)
            with game_obj.lock:
                if _current_gen() == gen and game_obj.phase == "gameover":
                    game_obj.debrief = deb
                    game_obj.updated_at = time.time()
        finally:
            with game_obj.lock:
                if _current_gen() == gen:
                    game_obj.llm_busy = False

    threading.Thread(target=_worker, daemon=True).start()


def _render_sprite_png(name, emotion="NEUTRAL", scale=3, glow=False):
    key = (name, emotion, scale, glow)
    with _SPRITE_LOCK:
        cached = _SPRITE_CACHE.get(key)
    if cached is not None:
        return cached
    from PIL import Image
    if name == "herobrine":
        img = sprites.herobrine_silhouette(scale=scale)
    elif name in ("barnaby", "steve", "alex", "grim", "otto"):
        try:
            img = sprites.portrait(name, emotion, glow=glow)
        except Exception:
            return None
        if scale > 1:
            img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    elif name == "mabel":
        try:
            img = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "img", "mabel.webp")).convert("RGBA")
        except Exception:
            return None
    else:
        return None
    buf = io.BytesIO()
    img.save(buf, "PNG", compress_level=1)
    data = buf.getvalue()
    with _SPRITE_LOCK:
        _SPRITE_CACHE[key] = data
    return data


def _require_int(data, name):
    """Accept only a JSON integer. Strings, booleans, and floats are rejected."""
    if name not in data:
        raise ValueError(f"{name} must be an integer")
    value = data[name]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return value


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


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
        self.send_header("Cache-Control", "public, max-age=3600" if cache else "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def body_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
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
        st["dusk_busy"] = dusk_in_flight()
        if st.get("phase") == "gameover" and not st.get("chicken"):
            with _ANALYSIS_LOCK:
                key = _ANALYSIS["key"]
                res = _ANALYSIS["result"]
                running = _ANALYSIS["running"]
                failed = _ANALYSIS["failed"]
            with GAME.lock:
                cur = _analysis_key(GAME)
            if key == cur and res is not None:
                st["how_you_could_have_won"] = res
            elif key == cur and running:
                st["how_you_could_have_won"] = {"pending": True}
            elif key == cur and failed:
                st["how_you_could_have_won"] = None
            else:
                _start_analysis(GAME)
                st["how_you_could_have_won"] = {"pending": True}
        return st

    def _serve_art(self, path):
        """Serve optimized art from app/static/img with a strict filename allowlist."""
        prefix = "/static/img/" if path.startswith("/static/img/") else "/img/"
        name = path[len(prefix):]
        if not re.fullmatch(r"[a-z0-9_-]+\.(webp|png)", name):
            return self.send(404, json.dumps({"error": "not found"}))
        img_dir = (STATIC / "img").resolve()
        target = (img_dir / name).resolve()
        if target.parent != img_dir or not target.is_file():
            return self.send(404, json.dumps({"error": "not found"}))
        ctype = "image/webp" if name.endswith(".webp") else "image/png"
        data = target.read_bytes()
        # Revalidate every time: art files keep their names across versions (v9 grim.webp was
        # the Iron Golem), so a long max-age left phones showing stale portraits.
        etag = '"' + hashlib.sha256(data).hexdigest()[:32] + '"'
        inm = (self.headers.get("If-None-Match") or "").strip()
        if inm and etag in [t.strip() for t in inm.split(",")]:
            self.send_response(304)
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _serve_audio(self, path):
        """Serve soundtrack/SFX audio with Range support for iOS Safari."""
        prefix = "/static/audio/" if path.startswith("/static/audio/") else "/audio/"
        name = path[len(prefix):]
        if not re.fullmatch(r"[a-z0-9_-]+\.(mp3|ogg|wav)", name):
            return self.send(404, json.dumps({"error": "not found"}))
        audio_dir = (STATIC / "audio").resolve()
        target = (audio_dir / name).resolve()
        if target.parent != audio_dir or not target.is_file():
            return self.send(404, json.dumps({"error": "not found"}))
        ext = name.rsplit(".", 1)[-1]
        ctype = {"mp3": "audio/mpeg", "ogg": "audio/ogg", "wav": "audio/wav"}[ext]
        data = target.read_bytes()
        total = len(data)
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
            if m:
                start_s, end_s = m.group(1), m.group(2)
                if start_s == "" and end_s:
                    length = int(end_s)
                    start = max(0, total - length)
                    end = total - 1
                else:
                    start = int(start_s) if start_s else 0
                    end = int(end_s) if end_s else total - 1
                if 0 <= start <= end < total:
                    chunk = data[start : end + 1]
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                    self.send_header("Content-Length", str(len(chunk)))
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(chunk)
                    return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(total))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            return self.send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")

        if path == "/favicon.ico":
            return self.send(204, b"", "image/x-icon")

        if path == "/health":
            lc = get_llm_status()
            return self.send(200, json.dumps({
                "ok": True,
                "llm": lc["alive"],
                "model": lc["model"],
                "uptime_s": round(time.time() - START_TIME, 1),
            }))

        if path == "/debug":
            lc = get_llm_status()
            return self.send(200, json.dumps({
                "ok": True,
                "llm": lc["alive"],
                "model": lc["model"],
                "timings": dict(getattr(llm, "LAST_TIMINGS", {})),
                "dusk": llm.dusk_stats(),
                "dusk_busy": dusk_in_flight(),
                "dusk_rejects": DUSK_REJECTS["count"],
                "analysis": analysis_debug(),
            }))

        if path == "/api/state":
            return self.send(200, json.dumps(self._enriched_state()))

        if path.startswith("/img/") or path.startswith("/static/img/"):
            return self._serve_art(path)

        if path.startswith("/audio/") or path.startswith("/static/audio/"):
            return self._serve_audio(path)

        if path.startswith("/sprite/") and path.endswith(".png"):
            name = path[len("/sprite/") : -len(".png")]
            emotion = (qs.get("emotion", ["NEUTRAL"])[0] or "NEUTRAL").upper()
            if emotion not in ("NEUTRAL", "HAPPY", "SHOCKED", "ANGRY"):
                emotion = "NEUTRAL"
            try:
                scale = max(1, min(6, int(qs.get("scale", ["3"])[0])))
            except ValueError:
                scale = 3
            glow = qs.get("glow", ["0"])[0] in ("1", "true", "yes")
            png = _render_sprite_png(name, emotion=emotion, scale=scale, glow=glow)
            if png is None:
                return self.send(404, json.dumps({"error": "sprite not found"}))
            return self.send(200, png, "image/png", cache=True)

        return self.send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            d = self.body_json()
        except ValueError as e:
            return self.send(400, json.dumps({"error": str(e)}))

        if path in ("/api/contribute", "/api/next-night") and dusk_in_flight():
            return _dusk_reject(self)

        if path in ("/api/new-game", "/api/reset"):
            seed = d.get("seed")
            if seed is not None:
                try:
                    seed = _require_int(d, "seed")
                except ValueError:
                    return self.send(400, json.dumps({"error": "seed must be an integer"}))
            level = d.get("level")
            if level is not None:
                try:
                    level = G.normalize_level(_require_int(d, "level"))
                except ValueError as e:
                    return self.send(400, json.dumps({"error": str(e)}))
            avatar = d.get("avatar")
            if avatar is not None:
                try:
                    avatar = G.normalize_avatar(avatar)
                except ValueError as e:
                    return self.send(400, json.dumps({"error": str(e)}))
            start = d.get("start", True)
            with GAME.lock:
                GAME.reset(seed=seed, level=level, avatar=avatar)
                if start:
                    GAME.start_game()
            if start:
                _populate_pledges(GAME)
            return self.send(200, json.dumps(self._enriched_state()))

        if path == "/api/config":
            level = d.get("level")
            avatar = d.get("avatar")
            try:
                if level is not None:
                    level = G.normalize_level(_require_int(d, "level"))
                if avatar is not None:
                    avatar = G.normalize_avatar(avatar)
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            with GAME.lock:
                if level is not None and level != GAME.level:
                    was_title = GAME.phase == "title"
                    GAME.reset(level=level, avatar=avatar)
                    if not was_title:
                        GAME.start_game()
                elif avatar is not None:
                    GAME.set_avatar(avatar)
            if GAME.phase == "dusk":
                _populate_pledges(GAME)
            return self.send(200, json.dumps(self._enriched_state()))

        if path == "/api/start":
            level = d.get("level")
            avatar = d.get("avatar")
            try:
                if level is not None:
                    level = G.normalize_level(_require_int(d, "level"))
                if avatar is not None:
                    avatar = G.normalize_avatar(avatar)
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            with GAME.lock:
                if level is not None and level != GAME.level:
                    GAME.reset(level=level, avatar=avatar)
                elif avatar is not None:
                    GAME.set_avatar(avatar)
                GAME.start_game()
            _populate_pledges(GAME)
            return self.send(200, json.dumps(self._enriched_state()))

        if path in ("/api/challenge", "/api/callout"):
            target = d.get("target")
            if target is not None and not isinstance(target, str):
                return self.send(400, json.dumps({"error": "target must be a string or null"}))
            try:
                GAME.set_challenge(target)
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            return self.send(200, json.dumps(self._enriched_state()))

        if path == "/api/lock-zero":
            return self.send(410, json.dumps({"error": "This action is no longer available"}))

        if path == "/api/contribute":
            try:
                amount = _require_int(d, "amount")
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            challenge = d.get("challenge") if "challenge" in d else None
            callout = d.get("callout") if "callout" in d else None
            for val in (challenge, callout):
                if val is not None and val is not False and not isinstance(val, str):
                    return self.send(400, json.dumps({"error": "challenge must be a string or null"}))
            try:
                record = GAME.submit_contribution(amount, challenge=challenge, callout=callout)
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            _populate_reveal_and_maybe_debrief(GAME, record)
            return self.send(200, json.dumps(self._enriched_state()))

        if path == "/api/next-night":
            try:
                new_phase = GAME.advance_night()
            except ValueError as e:
                return self.send(400, json.dumps({"error": str(e)}))
            if new_phase == "dusk":
                _populate_pledges(GAME)
            elif new_phase == "gameover":
                _populate_debrief(GAME)
                _start_analysis(GAME)
            return self.send(200, json.dumps(self._enriched_state()))

        return self.send(404, json.dumps({"error": "not found"}))


# Ensure initial title state has fallback pledges ready
_populate_pledges(GAME)


def main():
    _STOP.clear()
    threading.Thread(target=llm_monitor, daemon=True).start()
    srv = ReusableThreadingHTTPServer(("0.0.0.0", PORT), Handler)

    def _shutdown(signum, _frame):
        _STOP.set()
        threading.Thread(target=srv.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    print("Oakwood Beacon Council listening on http://0.0.0.0:%d" % PORT, flush=True)
    try:
        srv.serve_forever()
    finally:
        _STOP.set()
        srv.server_close()


if __name__ == "__main__":
    main()
