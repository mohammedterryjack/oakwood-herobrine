"""Comprehensive automated test suite for Oakwood: Herobrine? (Tiny Town).

Uses only Python stdlib unittest (plus PIL/numpy) so it runs both under
'python3 -m unittest' and 'pytest' with zero extra test dependencies.
"""
import io
import json
import os
import sys
import time
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from PIL import Image

APP_DIR = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP_DIR))

import game as G  # noqa: E402
import llm  # noqa: E402
import mystery as M  # noqa: E402
import renderer  # noqa: E402
import server  # noqa: E402


class TestMystery(unittest.TestCase):
    def test_200_seeds_unique_solvable(self):
        culprits = set()
        for seed in range(1, 201):
            c = M.generate(seed)
            culprits.add(c.culprit)
            claims = dict(c.claim)
            sightings = [(w,) + c.saw(w) for w in M.NPCS]
            ok = c.consistent_culprits(claims, sightings, [c.omen_place()])
            self.assertEqual(ok, [c.culprit], f"seed {seed}")
            steps = c.solution_steps(claims, sightings, [c.omen_place()])
            self.assertTrue(steps and len(steps) >= 2)
            self.assertNotEqual(c.lie, c.loc[c.culprit])
        self.assertEqual(culprits, set(M.NPCS))

    def test_phase_for(self):
        self.assertEqual(M.phase_for(8), "DAY")
        self.assertEqual(M.phase_for(6), "DAY")
        self.assertEqual(M.phase_for(5), "DUSK")
        self.assertEqual(M.phase_for(3), "DUSK")
        self.assertEqual(M.phase_for(2), "NIGHT")
        self.assertEqual(M.phase_for(0), "NIGHT")


class TestLLM(unittest.TestCase):
    def test_faithful_claim_and_seen(self):
        out_claim = {"reveal": "claim", "claim": "Tower", "known_claim": "Tower"}
        self.assertTrue(llm._faithful("Last night I was at the Tower.", "barnaby", out_claim))
        self.assertFalse(llm._faithful("Last night I was at the Library.", "barnaby", out_claim))
        self.assertFalse(llm._faithful("I was NOT at the Tower.", "barnaby", out_claim))
        self.assertFalse(llm._faithful("I am Herobrine, at the Tower.", "barnaby", out_claim))

        out_seen = {"reveal": "seen", "saw": ("steve", "Smithy"), "known_claim": "Tower"}
        self.assertTrue(llm._faithful("I saw Steve at the Smithy!", "alex", out_seen))
        self.assertFalse(llm._faithful("I saw Normal Steve at the Smithy!", "alex", out_seen))
        self.assertFalse(llm._faithful("I didn't see Steve at the Smithy.", "alex", out_seen))
        self.assertFalse(llm._faithful("I saw Alex at the Smithy.", "alex", out_seen))

    def test_faithful_non_reveal_blocks_hallucinated_places(self):
        out_none = {"reveal": None, "known_claim": "Tower"}
        self.assertTrue(llm._faithful("Haha, good one detective!", "steve", out_none))
        self.assertTrue(llm._faithful("Still hanging out near the Tower.", "steve", out_none))
        self.assertTrue(llm._faithful("That tunnel in the town square is creepy!", "steve", out_none))
        self.assertFalse(llm._faithful("I was actually at the Library.", "steve", out_none))
        self.assertFalse(llm._faithful("I went to the bakery for moon pies.", "steve", out_none))

    def test_clip_preserves_revealed_clue(self):
        outcome = {"reveal": "claim", "claim": "Smithy", "saw": ("alex", "Tower"),
                   "tactic": "charm", "culprit": False, "closed": False, "slip": False,
                   "known_claim": "Smithy"}
        long_reply = ("Oh detective, you are so kind and wonderful and I love talking to you about "
                      "everything in Oakwood for a very long time! Last night I was at the Smithy.")
        with mock.patch.object(llm, "_call", return_value=({"emotion": "HAPPY", "reply": long_reply}, {"tok_s": 28.4, "eval_tokens": 35})):
            res = llm.npc_line("barnaby", "charm", "CHARM: Hi", outcome, [])
        self.assertEqual(res["source"], "llm")
        self.assertLessEqual(len(res["reply"]), llm.MAX_REPLY)
        self.assertIn("smithy", res["reply"].lower())
        self.assertIn("hrm", res["reply"].lower())
        self.assertEqual(res["tok_s"], 28.4)

    def test_fallback_on_network_error(self):
        outcome = {"reveal": "claim", "claim": "Tavern", "saw": ("steve", "Square"),
                   "tactic": "charm", "culprit": False, "closed": False, "slip": False,
                   "known_claim": "Tavern"}
        with mock.patch.object(llm, "_call", side_effect=OSError("connection refused")):
            res = llm.npc_line("grim", "charm", "CHARM: Hi", outcome, [])
        self.assertEqual(res["source"], "fallback")
        self.assertTrue(res["reply"].isupper())
        self.assertIn("TAVERN", res["reply"])

    def test_soft_admission_only_blocks_the_culprit(self):
        reply = "You caught me, I was at the Library last night."
        innocent = {"reveal": "claim", "claim": "Library", "known_claim": "Library",
                    "culprit": False}
        culprit = dict(innocent, culprit=True)
        self.assertTrue(llm._faithful(reply, "normal_steve", innocent))
        self.assertFalse(llm._faithful(reply, "normal_steve", culprit))
        self.assertTrue(llm._conflicts(reply, "normal_steve", culprit))
        # An explicit Herobrine confession is rejected for everyone.
        self.assertFalse(llm._faithful("I am Herobrine, at the Library.", "steve", innocent))

        with mock.patch.object(llm, "_call", return_value=(
                {"emotion": "HAPPY", "reply": reply}, {"tok_s": 22.5})):
            res = llm.npc_line("normal_steve", "charm", "CHARM: Hi", innocent, [])
        self.assertEqual(res["source"], "llm")
        self.assertIn("library", res["reply"].lower())


class TestGame(unittest.TestCase):
    def test_omen_inspection_is_free(self):
        g = G.Game(seed=42)
        g.mode = "overworld"
        left_before = g.left
        g.inspect_omen("tunnel")
        self.assertEqual(g.mode, "inspect")
        self.assertEqual(g.left, left_before)
        self.assertIn("tunnel", g.omens_found)
        g.handle_key(" ")
        self.assertEqual(g.mode, "overworld")

    def test_press_closes_innocent_and_glows_culprit(self):
        g = G.Game(seed=7)
        culprit = g.case.culprit
        innocent = next(n for n in G.NPCS if n != culprit)

        out_c = g._resolve(culprit, "press")
        self.assertTrue(out_c["glow"])
        self.assertIn(culprit, g.glow_seen)

        out_i1 = g._resolve(innocent, "press")
        self.assertFalse(out_i1["closed"])
        out_i2 = g._resolve(innocent, "press")
        self.assertTrue(out_i2["closed"])
        self.assertTrue(g.closed[innocent])

    def test_midnight_flow_and_keyboard_accuse(self):
        g = G.Game(seed=11)
        g.mode = "overworld"
        g.start_conversation("barnaby")
        g.left = 0
        g.leave_conversation()
        self.assertEqual(g.mode, "clues")
        self.assertTrue(g.midnight)

        g.handle_key("1")
        self.assertEqual(g.mode, "confirm")
        self.assertEqual(g.accuse_sel, "barnaby")
        g.handle_key("Escape")
        self.assertEqual(g.mode, "clues")

        g.handle_key("Escape")
        self.assertEqual(g.mode, "ending")
        self.assertFalse(g.ending["win"])
        self.assertEqual(g.ending["reason"], "midnight")

    def test_win_and_lose_endings_and_reset(self):
        g = G.Game(seed=19)
        culprit = g.case.culprit
        innocent = next(n for n in G.NPCS if n != culprit)

        g.accuse_sel = culprit
        g._accuse()
        self.assertEqual(g.mode, "ending")
        self.assertTrue(g.ending["win"])

        g.reset(seed=19)
        self.assertEqual(g.mode, "title")
        self.assertEqual(g.left, M.TURNS)
        g.accuse_sel = innocent
        g._accuse()
        self.assertEqual(g.mode, "ending")
        self.assertFalse(g.ending["win"])

    def test_render_all_modes_produces_valid_320x240(self):
        g = G.Game(seed=23)
        self.assertEqual(renderer.render(g).size, (320, 240))
        g.mode = "overworld"
        self.assertEqual(renderer.render(g).size, (320, 240))
        g.inspect_omen("pyramid")
        self.assertEqual(renderer.render(g).size, (320, 240))
        g.start_conversation("normal_steve")
        self.assertEqual(renderer.render(g).size, (320, 240))
        g.mode = "clues"
        g.midnight = False
        self.assertEqual(renderer.render(g).size, (320, 240))
        g.midnight = True
        self.assertEqual(renderer.render(g).size, (320, 240))
        g.accuse_sel = "steve"
        g.mode = "confirm"
        self.assertEqual(renderer.render(g).size, (320, 240))
        g._finish(g.case.culprit, "accuse")
        self.assertEqual(renderer.render(g).size, (320, 240))
        g._finish(None, "midnight")
        self.assertEqual(renderer.render(g).size, (320, 240))


class TestHTTPServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.GAME = G.Game(seed=101)
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()

    def _post(self, path, payload):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=raw,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())

    def test_endpoints_and_error_handling(self):
        code, ct, body = self._get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ct)
        self.assertIn(b"OAKWOOD: HEROBRINE?", body)

        code, ct, body = self._get("/health")
        self.assertEqual(code, 200)
        h = json.loads(body)
        self.assertTrue(h["ok"])
        self.assertIn("uptime_s", h)

        code, ct, body = self._get("/frame.png?scale=2")
        self.assertEqual(code, 200)
        self.assertIn("image/png", ct)
        im = Image.open(io.BytesIO(body))
        self.assertEqual(im.size, (640, 480))

        code, st = self._post("/api/key", {"key": " "})
        self.assertEqual(code, 200)
        self.assertEqual(st["mode"], "overworld")
        self.assertIn("telemetry", st)

        code, st = self._post("/api/reset", {"seed": 555})
        self.assertEqual(code, 200)
        self.assertEqual(st["debug_seed"], 555)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/reset", {"seed": "not_an_int"})
        self.assertEqual(ctx.exception.code, 400)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/touch", b"{bad json")
        self.assertEqual(ctx.exception.code, 400)

        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get("/does-not-exist")
        self.assertEqual(ctx.exception.code, 404)



class TestRoughEdgeFixes(unittest.TestCase):
    def test_win_steps_use_recorded_witness(self):
        g = G.Game(seed=913957)
        culprit = g.case.culprit
        canonical = [w for w in G.NPCS if g.case.saw(w)[0] == culprit]
        self.assertTrue(canonical)
        recorded_witness = next(w for w in canonical if w != canonical[0])
        place = g.case.loc[culprit]
        g.known_seen[recorded_witness] = (culprit, place)
        g.accuse_sel = culprit
        g._accuse()
        steps = " ".join(g.ending["steps"])
        self.assertIn(M.NAMES[recorded_witness] + " saw", steps)
        self.assertNotIn(M.NAMES[canonical[0]] + " saw", steps)

    def test_win_steps_fall_back_to_case_sightings(self):
        g = G.Game(seed=913957)
        culprit = g.case.culprit
        canonical = [w for w in G.NPCS if g.case.saw(w)[0] == culprit]
        g.accuse_sel = culprit
        g._accuse()
        steps = " ".join(g.ending["steps"])
        self.assertTrue(any(M.NAMES[w] in steps for w in canonical))

    def test_press_fallback_is_not_an_accusation(self):
        outcome = {"reveal": None, "claim": "Tavern", "saw": ("steve", "Square"),
                   "tactic": "press", "culprit": False, "closed": False, "slip": False,
                   "known_claim": None}
        reply = llm._fallback_v3("grim", outcome)
        self.assertNotIn("accusing", reply.lower())
        self.assertNotIn("already told you", reply.lower())
        self.assertTrue(reply.strip())

    def test_debug_spoilers_hidden_until_ending_or_env(self):
        g = G.Game(seed=7)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OAKWOOD_DEBUG", None)
            st = g.state()
            self.assertEqual(st["debug_seed"], 7)
            self.assertNotIn("debug_culprit", st)
            self.assertNotIn("debug_loc", st)
            self.assertNotIn("debug_lie", st)
            g.accuse_sel = g.case.culprit
            g._accuse()
            ended = g.state()
            self.assertEqual(ended["debug_culprit"], g.case.culprit)
            self.assertIn("debug_loc", ended)
            self.assertIn("debug_lie", ended)
        g.reset(seed=7)
        with mock.patch.dict(os.environ, {"OAKWOOD_DEBUG": "1"}):
            st = g.state()
            self.assertEqual(st["debug_culprit"], g.case.culprit)


class TestHTTPFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.GAME = G.Game(seed=101)
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _head(self, path):
        req = urllib.request.Request(self.base + path, method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()

    def _post_error(self, path, payload):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        req = urllib.request.Request(self.base + path, data=raw,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_head_routes(self):
        for path, ctype in (("/", "text/html"), ("/health", "application/json"),
                            ("/api/state", "application/json"), ("/frame.png", "image/png")):
            code, ct, body = self._head(path)
            self.assertEqual(code, 200, path)
            self.assertIn(ctype, ct)
            self.assertEqual(body, b"")
        code, ct, body = self._head("/does-not-exist")
        self.assertEqual(code, 404)
        self.assertEqual(body, b"")

    def test_clean_validation_errors(self):
        code, body = self._post_error("/api/touch", {"x": "nope", "y": 1})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "x must be an integer")
        self.assertNotIn("invalid literal", body["error"])

        code, body = self._post_error("/api/touch", {"y": 1})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "x must be an integer")

        code, body = self._post_error("/api/touch", {"x": 1, "y": "nope"})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "y must be an integer")

        code, body = self._post_error("/api/key", {"key": 12})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "key must be a non-empty string")

        code, body = self._post_error("/api/key", {})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "key must be a non-empty string")

        code, body = self._post_error("/api/key", {"key": ""})
        self.assertEqual(code, 400)
        self.assertEqual(body["error"], "key must be a non-empty string")

class TestPolishFixes(unittest.TestCase):
    def test_dialogue_worker_crash_does_not_stick_on_thinking(self):
        g = G.Game(seed=3)
        g.mode = "overworld"
        g.start_conversation("barnaby")

        def boom(*_a, **_k):
            raise RuntimeError("worker exploded")

        with mock.patch.object(llm, "npc_line", side_effect=boom):
            g.handle_key("1")
            deadline = time.time() + 3
            while time.time() < deadline:
                g.update_pending()
                if not g.conv["thinking"]:
                    break
                time.sleep(0.02)
        self.assertFalse(g.conv["thinking"])
        self.assertTrue(g.conv["text"].strip())
        self.assertEqual(g.log[-1]["source"], "fallback")
        self.assertIn("worker exploded", g.log[-1]["error"])

    def test_touch_pad_can_accuse_villagers_four_and_five(self):
        html = (APP_DIR / "static" / "index.html").read_text()
        for key in ("4", "5", "Enter"):
            self.assertIn(f'data-key="{key}"', html)


class TestHTTPPolishFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.GAME = G.Game(seed=101)
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _reset(self, raw):
        req = urllib.request.Request(self.base + "/api/reset", data=raw,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_reset_seed_rejects_bool_float_and_infinity(self):
        for raw in (b'{"seed": true}', b'{"seed": false}', b'{"seed": 2.7}',
                    b'{"seed": Infinity}', b'{"seed": -Infinity}', b'{"seed": 1e400}',
                    b'{"seed": NaN}', b'{"seed": [1]}'):
            code, body = self._reset(raw)
            self.assertEqual(code, 400, raw)
            self.assertEqual(body["error"], "seed must be an integer", raw)

    def test_reset_seed_accepts_ints_and_digit_strings(self):
        code, body = self._reset(b'{"seed": 42}')
        self.assertEqual(code, 200)
        self.assertEqual(body["debug_seed"], 42)
        code, body = self._reset(b'{"seed": "7"}')
        self.assertEqual(code, 200)
        self.assertEqual(body["debug_seed"], 7)
        code, body = self._reset(b'{"seed": null}')
        self.assertEqual(code, 200)
        self.assertIn("debug_seed", body)

    def _raw(self, payload):
        import socket
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(payload)
        s.settimeout(3)
        data = b""
        try:
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
        except socket.timeout:
            pass
        s.close()
        return data

    def test_oversized_body_closes_connection_instead_of_desync(self):
        big = b'{"x": 1, "pad": "' + b"a" * 70000 + b'"}'
        req = (b"POST /api/touch HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
               b"Content-Length: %d\r\n\r\n" % len(big)) + big
        req += b"GET /health HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"
        out = self._raw(req)
        self.assertIn(b"400", out.split(b"\r\n", 1)[0])
        self.assertIn(b"request body too large", out)
        # Server closed the connection (the read loop ended without timing out).
        # The leftover body must not be parsed as a second request.
        self.assertEqual(out.count(b"HTTP/1.1 "), 1)
        self.assertNotIn(b"414", out.split(b"\r\n", 1)[0])

    def test_invalid_content_length_is_400_and_closes(self):
        out = self._raw(b"POST /api/key HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n")
        self.assertIn(b"400", out.split(b"\r\n", 1)[0])
        self.assertIn(b"invalid Content-Length", out)


class TestEndingTextFits(unittest.TestCase):
    """Every ending-screen line must stay inside the 320 px frame with margin."""

    TEXT_COLORS = {(24, 24, 32), (150, 30, 30), (90, 90, 104), (120, 120, 132), (190, 40, 40)}
    # Panel inner fill runs from x=9 to x=310; keep text at least 6 px inside it.
    LEFT_MIN = 12
    RIGHT_MAX = 304

    def _seeds_by_culprit(self):
        found = {}
        for seed in range(0, 400):
            cul = M.generate(seed).culprit
            found.setdefault(cul, seed)
            if len(found) == len(G.NPCS):
                break
        self.assertEqual(set(found), set(G.NPCS))
        return found

    def _assert_text_inside(self, img, label):
        px = img.convert("RGB").load()
        hits = []
        for y in range(110, 201):
            for x in range(320):
                if px[x, y] in self.TEXT_COLORS:
                    hits.append(x)
        self.assertTrue(hits, f"{label}: no ending text found")
        self.assertGreaterEqual(min(hits), self.LEFT_MIN, f"{label}: text starts at x={min(hits)}")
        self.assertLessEqual(max(hits), self.RIGHT_MAX, f"{label}: text reaches x={max(hits)}")

    def test_ending_lines_fit_for_every_villager(self):
        for cul, seed in self._seeds_by_culprit().items():
            for kind in ("win", "wrong", "midnight"):
                g = G.Game(seed=seed)
                self.assertEqual(g.case.culprit, cul)
                if kind == "win":
                    g.accuse_sel = cul
                    g._accuse()
                elif kind == "wrong":
                    g.accuse_sel = next(n for n in G.NPCS if n != cul)
                    g._accuse()
                else:
                    g._finish(None, "midnight")
                img = renderer.render(g)
                self.assertEqual(img.size, (320, 240))
                self._assert_text_inside(img, f"{M.NAMES[cul]} {kind} seed {seed}")
                for step in g.ending["steps"]:
                    for line in renderer.wrap(step, renderer.ENDING_TEXT_W):
                        end = renderer.ENDING_TEXT_X + renderer.text_width(line)
                        self.assertLessEqual(end, self.RIGHT_MAX, f"{step!r} -> {line!r}")

    def test_normal_steve_win_line_is_not_truncated(self):
        seed = self._seeds_by_culprit()["normal_steve"]
        g = G.Game(seed=seed)
        g.accuse_sel = "normal_steve"
        g._accuse()
        joined = " ".join(g.ending["steps"])
        self.assertIn("Normal Steve", joined)
        self.assertNotIn("..", joined)
        line = "Normal Steve lied, so Normal Steve is Herobrine."
        self.assertEqual(renderer.wrap(line, renderer.ENDING_TEXT_W), [line])
        self.assertLessEqual(14 + renderer.text_width(line), self.RIGHT_MAX)

    def test_overlong_ending_step_wraps_instead_of_clipping(self):
        g = G.Game(seed=5)
        g.accuse_sel = g.case.culprit
        g._accuse()
        g.ending["steps"] = [
            "Grim saw Normal Steve at the Smithy,",
            "but Normal Steve says: in the Square!",
            "Normal Steve lied, so Normal Steve is Herobrine and the case is closed for good.",
        ]
        self._assert_text_inside(renderer.render(g), "wrapped overlong step")

    def test_lowercase_g_is_distinct_from_a(self):
        import font
        g_rows = font.GLYPHS["g"]
        a_rows = font.GLYPHS["a"]
        self.assertNotEqual(g_rows, a_rows)
        # The descender curls back to the left, unlike the single-storey 'a'.
        self.assertEqual(g_rows[-1], ".###.", g_rows)  # descender curls left
        self.assertIn("Eyes glowed WHITE!", Path(APP_DIR / "renderer.py").read_text())

    def test_misplaced_self_location_is_detected(self):
        bad = [
            ("I was at the Tavern, having a pint, when I saw Grim.", "Library"),
            ("I saw Grim at the Tavern. I heard about it, but I was at the Tavern gossiping instead.", "Library"),
            ("Tower? You must be confused, I was home all night.", "Tower"),
            ("At home, watching the sunset.", "Library"),
            ("On my bed, dreaming of treasure!", "Library"),
        ]
        for text, claim in bad:
            self.assertTrue(llm._misplaced_self(text, {"claim": claim}), text)
        good = [
            ("Last night I was at the Library, solving mysteries instead.", "Library"),
            ("I saw Steve at the Tower last night.", "Smithy"),
            ("I was in the Square, silly!", "Square"),
            ("I saw Normal Steve in the Square.", "Tower"),
        ]
        for text, claim in good:
            self.assertFalse(llm._misplaced_self(text, {"claim": claim}), text)

    def test_closed_villager_gets_a_clear_refusal(self):
        outcome = {"tactic": "press", "culprit": False, "closed": True, "slip": False,
                   "reveal": None, "claim": "Library", "saw": ("grim", "Square"),
                   "known_claim": "Library"}
        orig = llm._call
        llm._call = lambda *a, **k: ({"reply": "I said, blinked if you were!"}, {})
        try:
            res = llm.npc_line("normal_steve", "press", "PRESS: Where were you last night?", outcome, [])
        finally:
            llm._call = orig
        self.assertEqual(res["reply"], llm.CLOSED_LINE["normal_steve"])

    def test_misleading_alibi_reply_is_repaired(self):
        outcome = {"tactic": "charm", "culprit": False, "closed": False, "slip": False,
                   "reveal": "seen", "claim": "Library", "saw": ("grim", "Tavern"),
                   "known_claim": "Library"}
        orig = llm._call
        llm._call = lambda *a, **k: ({"reply": "I was at the Tavern, having a pint, when I saw Grim."}, {})
        try:
            res = llm.npc_line("steve", "charm", "CHARM: hi", outcome, [])
        finally:
            llm._call = orig
        self.assertNotIn("I was at the Tavern", res["reply"])
        self.assertIn("Grim", res["reply"])
        self.assertIn("Tavern", res["reply"])

    def test_first_press_of_innocent_reveals_alibi_second_closes(self):
        g = G.Game(seed=7)
        innocent = next(n for n in G.NPCS if n != g.case.culprit)
        out1 = g._resolve(innocent, "press")
        self.assertEqual(out1["reveal"], "claim")
        self.assertEqual(g.known_claim[innocent], g.case.claimed_place(innocent))
        self.assertFalse(out1["closed"])
        out2 = g._resolve(innocent, "press")
        self.assertTrue(out2["closed"])

    def test_followup_choices_change_after_clues(self):
        g = G.Game(seed=11)
        n = "barnaby"
        first = g.choice_labels(n)
        self.assertEqual(first[0], llm.CHARM_LABEL[n])
        g.known_claim[n] = g.case.claimed_place(n)
        second = g.choice_labels(n)
        self.assertIn("who did you see", second[0].lower())
        g.known_seen[n] = g.case.saw(n)
        g.memory[n].append(("x", "y"))
        third = g.choice_labels(n)
        self.assertIn("calm oakwood", third[0].lower())
        self.assertNotEqual(third[2], first[2])
        self.assertTrue(third[2].startswith("SILLY:"))

    def test_notebook_does_not_name_the_only_suspect(self):
        g = G.Game(seed=11)
        # Learn enough that only one suspect remains, without asking that suspect.
        c = g.case
        for n in G.NPCS:
            if n != c.culprit:
                g.known_claim[n] = c.claimed_place(n)
        g.omens_found.append("tunnel")
        for w in G.NPCS:
            g.known_seen[w] = c.saw(w)
        left = g.suspects_left()
        lines = " ".join(g.contradictions())
        if len(left) == 1 and "fits only one" in lines:
            self.assertNotIn(M.NAMES[left[0]], lines)

    def test_low_turn_warning_is_set_after_reply(self):
        g = G.Game(seed=3)
        g.mode = "overworld"
        g.start_conversation("alex")
        g.left = 3
        c = g.conv
        outcome = g._resolve("alex", "charm")
        g.left = 2
        c["pending"] = ("charm", "CHARM: x", outcome, {"reply": "Hi.", "source": "fallback", "latency": 0.1})
        g.update_pending()
        self.assertEqual(c.get("warn"), "2 TURNS LEFT!")
        g.left = 1
        c["pending"] = ("charm", "CHARM: x", outcome, {"reply": "Hi.", "source": "fallback", "latency": 0.1})
        g.update_pending()
        self.assertEqual(c.get("warn"), "LAST TURN!")
        img = renderer.render(g)
        self.assertEqual(img.size, (320, 240))

    def test_confirm_screen_dims_notebook_and_renders(self):
        g = G.Game(seed=21)
        g.mode = "confirm"
        g.accuse_sel = "barnaby"
        img = renderer.render(g)
        self.assertEqual(img.size, (320, 240))
        # Corner of the notebook outside the confirm panel should be darkened.
        px = img.getpixel((8, 30))
        self.assertLess(sum(px), 420)



class TestGameplaySmoothnessPass(unittest.TestCase):
    def test_reset_clears_speak_seq_who_and_queued_dir(self):
        g = G.Game(seed=101)
        g.mode = "overworld"
        g.start_conversation("barnaby")
        self.assertGreater(g.speak_seq, 0)
        self.assertEqual(g.speak_who, "barnaby")
        g.queued_dir = "right"
        g.reset(seed=202)
        self.assertEqual(g.speak_seq, 0)
        self.assertIsNone(g.speak_who)
        self.assertIsNone(g.queued_dir)

    def test_input_buffered_walking_chains_next_step(self):
        g = G.Game(seed=101)
        g.mode = "overworld"
        start = g.tile_of_player()
        g.try_step("right", queue=True)
        self.assertTrue(g.moving)
        # Queue another step while still mid-tile
        g.try_step("right", queue=True)
        self.assertEqual(g.queued_dir, "right")
        # Advance ticks until first step completes; queued step should start automatically
        for _ in range(40):
            g.last_tick -= 0.05
            g.tick()
            if not g.moving:
                break
        end = g.tile_of_player()
        self.assertEqual(end[0], start[0] + 2)
        self.assertEqual(end[1], start[1])

    def test_closed_villager_skips_llm_call(self):
        outcome = {"tactic": "press", "culprit": False, "reveal": None, "slip": False,
                   "closed": True, "claim": "Tower", "saw": ("alex", "Library")}
        with mock.patch.object(llm, "_call", side_effect=AssertionError("LLM should not be called")):
            res = llm.npc_line("barnaby", "press", "PRESS: Where?", outcome, [])
        self.assertEqual(res["reply"], llm.CLOSED_LINE["barnaby"])
        self.assertEqual(res["source"], "scripted")

    def test_vague_alibi_reply_is_repaired_to_first_person(self):
        outcome = {"tactic": "charm", "culprit": False, "reveal": "claim", "slip": False,
                   "closed": False, "claim": "Tavern", "saw": ("alex", "Library")}
        fake = ({"emotion": "HAPPY", "reply": "Tavern's always buzzing with tales."}, {"tok_s": 25.0})
        with mock.patch.object(llm, "_call", return_value=fake):
            res = llm.npc_line("barnaby", "charm", "CHARM: Hi", outcome, [])
        self.assertEqual(res["source"], "llm")
        self.assertTrue(res.get("repaired"))
        self.assertIn("I was at the Tavern", res["reply"])

    def test_hard_confess_blocks_dug_by_me_and_glowing_eyes(self):
        out_inn = {"culprit": False}
        out_cul = {"culprit": True}
        self.assertTrue(llm._confesses("Square got dug by me, then rebuilt!", out_inn))
        self.assertTrue(llm._confesses("My eyes, they're glowing, I suppose.", out_cul))
        self.assertFalse(llm._confesses("I was at the Square last night.", out_inn))

    def test_confront_label_names_specific_contradiction(self):
        g = G.Game(seed=101)
        g.known_claim["normal_steve"] = "Smithy"
        g.known_seen["alex"] = ("normal_steve", "Tower")
        labels = g.choice_labels("normal_steve")
        self.assertEqual(labels[1], "CONFRONT: Alex saw you at the Tower!")
        # Double-alibi fallback
        g2 = G.Game(seed=101)
        g2.known_claim["barnaby"] = "Library"
        g2.known_claim["grim"] = "Library"
        labels2 = g2.choice_labels("barnaby")
        self.assertIn("Grim", labels2[1])
        self.assertIn("Library", labels2[1])

    def test_renderer_thinking_check_and_double_alibi_notebook(self):
        g = G.Game(seed=101)
        g.mode = "overworld"
        # Stand next to tunnel omen at (8, 6) facing right
        g.px, g.py = 8 * G.T, 6 * G.T - 6
        g.facing = "right"
        img1 = renderer.render(g)
        self.assertEqual(img1.size, (320, 240))
        # Dialogue thinking state with picked question
        g.start_conversation("alex")
        g.conv["thinking"] = True
        g.conv["picked"] = "CHARM: Nice redstone work, Alex!"
        img2 = renderer.render(g)
        self.assertEqual(img2.size, (320, 240))
        # Notebook with double alibi
        g.known_claim["barnaby"] = "Library"
        g.known_claim["grim"] = "Library"
        g.mode = "clues"
        img3 = renderer.render(g)
        self.assertEqual(img3.size, (320, 240))


class TestBayesianGameTheory(unittest.TestCase):
    def test_deterministic_skeptic_distinct_from_culprit(self):
        for s in range(1, 51):
            c1 = M.generate(s)
            c2 = M.generate(s)
            self.assertEqual(c1.skeptic, c2.skeptic)
            self.assertNotEqual(c1.skeptic, c1.culprit)
            disps = [c1.disposition(n) for n in M.NPCS]
            self.assertEqual(disps.count("herobrine"), 1)
            self.assertEqual(disps.count("skeptic"), 1)
            self.assertEqual(disps.count("coop"), 3)

    def test_trust_payoff_matrix(self):
        g = G.Game(seed=42)
        coop = [n for n in M.NPCS if g.case.disposition(n) == "coop"][0]
        skep = g.case.skeptic
        hero = g.case.culprit

        # Mutual Cooperation vs Cooperative Innocent: 2-for-1 clues + calms Panic
        g.panic = 2
        g._spend()
        out_c = g._resolve(coop, "trust")
        self.assertEqual(out_c["payoff"], "mutual_trust")
        self.assertEqual(out_c["reveal"], "both")
        self.assertEqual(out_c["extra_turn_lost"], 0)
        self.assertEqual(out_c["panic_delta"], -1)
        self.assertEqual(g.panic, 1)
        self.assertIn(coop, g.known_claim)
        self.assertIn(coop, g.known_seen)

        # Defection vs Paranoid Innocent (Skeptic): truthful claim only, -1 extra turn, +1 Panic
        before_left = g.left
        g._spend()
        out_s = g._resolve(skep, "trust")
        self.assertEqual(out_s["payoff"], "defected")
        self.assertEqual(out_s["reveal"], "claim")
        self.assertEqual(out_s["extra_turn_lost"], 1)
        self.assertEqual(g.left, before_left - 2)
        self.assertEqual(g.panic, 2)
        self.assertIn(skep, g.defected_by)
        self.assertEqual(g.known_claim[skep], g.case.true_place(skep))
        self.assertNotIn(skep, g.known_seen)

        # Betrayal vs Herobrine: lie claim only, -1 extra turn, +1 Panic
        before_left = g.left
        g._spend()
        out_h = g._resolve(hero, "trust")
        self.assertEqual(out_h["payoff"], "betrayed")
        self.assertEqual(out_h["reveal"], "claim")
        self.assertEqual(out_h["extra_turn_lost"], 1)
        self.assertEqual(g.left, before_left - 2)
        self.assertEqual(g.panic, 3)
        self.assertIn(hero, g.defected_by)
        self.assertEqual(g.known_claim[hero], g.case.lie)
        self.assertNotIn(hero, g.known_seen)

    def test_press_and_confront_payoff_matrix(self):
        g = G.Game(seed=42)
        coop = [n for n in M.NPCS if g.case.disposition(n) == "coop"][0]
        skep = g.case.skeptic
        hero = g.case.culprit

        # Pressing Herobrine rattles (glow), 0 Panic
        out_h = g._resolve(hero, "press")
        self.assertEqual(out_h["payoff"], "press_hit")
        self.assertTrue(out_h["glow"])
        self.assertEqual(out_h["panic_delta"], 0)
        self.assertEqual(g.panic, 0)

        # Pressing Skeptic is respected: truthful claim then seen, 0 Panic, never closes
        out_s1 = g._resolve(skep, "press")
        out_s2 = g._resolve(skep, "press")
        self.assertEqual(out_s1["payoff"], "press_firm")
        self.assertEqual(out_s1["reveal"], "claim")
        self.assertEqual(out_s2["reveal"], "seen")
        self.assertFalse(out_s2["closed"])
        self.assertEqual(g.panic, 0)

        # Pressing Cooperative Innocent breaks trust (+1 Panic), 2nd press closes
        out_c1 = g._resolve(coop, "press")
        self.assertEqual(out_c1["payoff"], "press_hurt")
        self.assertEqual(out_c1["panic_delta"], 1)
        self.assertEqual(g.panic, 1)
        out_c2 = g._resolve(coop, "press")
        self.assertTrue(out_c2["closed"])
        self.assertEqual(g.panic, 2)

        # Confronting with contradiction evidence raises 0 Panic
        coop2 = [n for n in M.NPCS if g.case.disposition(n) == "coop" and n != coop][0]
        g.known_claim[coop2] = g.case.claimed_place(coop2)
        other = [n for n in M.NPCS if n != coop2][0]
        g.known_claim[other] = g.known_claim[coop2]  # force double-alibi evidence
        p_before = g.panic
        out_cf = g._resolve(coop2, "press")
        self.assertIsNotNone(out_cf["confront"])
        self.assertEqual(out_cf["panic_delta"], 0)
        self.assertEqual(g.panic, p_before)

    def test_panic_lockdown_blocks_trust_and_silly_calms(self):
        g = G.Game(seed=42)
        coop = [n for n in M.NPCS if g.case.disposition(n) == "coop"][0]
        skep = g.case.skeptic
        g.panic = G.MAX_PANIC
        g.start_conversation(coop)
        self.assertIn("Locked", g.conv["choices"][0])
        left_before = g.left
        g.choose(0)  # TRUST blocked by Lockdown — must NOT spend a turn
        self.assertEqual(g.left, left_before)
        self.assertFalse(g.conv["thinking"])
        self.assertIn("LOCKDOWN", g.conv["flash"])

        # SILLY screens reliably and calms Panic from 3 -> 2
        out_w = g._resolve(coop, "silly")
        self.assertEqual(out_w["screen"], "warm")
        self.assertEqual(out_w["panic_delta"], -1)
        self.assertEqual(g.panic, 2)
        out_g = g._resolve(skep, "silly")
        self.assertEqual(out_g["screen"], "guarded")
        self.assertEqual(g.panic, 1)

    def test_extra_turn_drain_clamps_cleanly_at_zero(self):
        g = G.Game(seed=42)
        g.left = 1
        g._spend()  # left -> 0
        out = g._resolve(g.case.culprit, "trust")
        self.assertEqual(out["extra_turn_lost"], 0)
        self.assertEqual(g.left, 0)

    def test_llm_faithful_for_both_reveal(self):
        outcome = {
            "tactic": "trust", "culprit": False, "disposition": "coop",
            "payoff": "mutual_trust", "reveal": "both",
            "claim": "Library", "saw": ("alex", "Tavern"), "known_claim": "Library",
        }
        good = "I trust you! Last night I was at the Library, and I saw Alex at the Tavern."
        bad_missing_seen = "I trust you! Last night I was at the Library."
        bad_extra_place = "Last night I was at the Library, saw Alex at the Tavern, then visited the Tower."
        self.assertTrue(llm._faithful(good, "barnaby", outcome))
        self.assertFalse(llm._faithful(bad_missing_seen, "barnaby", outcome))
        self.assertFalse(llm._faithful(bad_extra_place, "barnaby", outcome))
        self.assertTrue(llm._conflicts(bad_extra_place, "barnaby", outcome))
        self.assertFalse(llm._misplaced_self(good, outcome))

    def test_strategy_profile_and_ending_fields(self):
        g = G.Game(seed=42)
        self.assertEqual(g.strategy_profile(), "Silent Observer")
        g.tactic_counts = {"trust": 4, "press": 1, "silly": 0, "confront": 0}
        self.assertEqual(g.strategy_profile(), "Trust Builder")
        g.tactic_counts = {"trust": 0, "press": 3, "silly": 0, "confront": 1}
        self.assertEqual(g.strategy_profile(), "Iron Interrogator")
        g.tactic_counts = {"trust": 2, "press": 2, "silly": 1, "confront": 0}
        self.assertEqual(g.strategy_profile(), "Sharp Strategist")
        g._finish(g.case.culprit, "accuse")
        self.assertEqual(g.ending["style"], "Sharp Strategist")
        self.assertEqual(g.ending["skeptic"], g.case.skeptic)
        img = renderer.render(g)
        self.assertEqual(img.size, (320, 240))

    def test_50_seed_balance_and_solvability(self):
        smart_wins = 0
        press_lockdowns = 0
        for seed in range(1, 51):
            # Smart mixed strategy
            g = G.Game(seed=seed)
            g.inspect_omen("tunnel")
            for n in M.NPCS:
                if g.left <= 0 or len(g.suspects_left()) == 1:
                    break
                if g.panic >= G.MAX_PANIC:
                    g._spend()
                    g._resolve(n, "silly")
                    if g.left <= 0 or len(g.suspects_left()) == 1:
                        break
                g._spend()
                g._resolve(n, "trust")
            for n in list(g.defected_by):
                if g.left <= 0 or len(g.suspects_left()) == 1:
                    break
                if n not in g.known_seen:
                    g._spend()
                    g._resolve(n, "press")
            if g.suspects_left() == [g.case.culprit]:
                smart_wins += 1

            # Spamming PRESS triggers Panic Lockdown
            gp = G.Game(seed=seed)
            for n in M.NPCS:
                gp._spend()
                gp._resolve(n, "press")
            if gp.panic >= G.MAX_PANIC:
                press_lockdowns += 1

        self.assertGreaterEqual(smart_wins, 46, f"Expected >=46/50 smart wins, got {smart_wins}")
        self.assertEqual(press_lockdowns, 50)


if __name__ == "__main__":
    unittest.main()
