"""v29: Next-button spam guard and the "How you could have won" analysis."""
import json
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "vendor"))

import analysis  # noqa: E402
import game as G  # noqa: E402
import llm  # noqa: E402
import server  # noqa: E402

HTML = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")


def finish(g, amount=2):
    g.start_game()
    while g.phase != "gameover":
        if g.phase == "dusk":
            g.submit_contribution(min(amount, g.wallets["you"]))
        else:
            g.advance_night()
    return g


class TestHowYouCouldHaveWon(unittest.TestCase):
    def test_analysis_shape_and_budget(self):
        for level in range(1, 7):
            g = finish(G.BeaconGame(seed=5, level=level))
            res = analysis.analyse(g)
            self.assertIsNotNone(res)
            self.assertGreaterEqual(res["rollouts"], 1000)
            self.assertLessEqual(res["rollouts"], 2000)
            self.assertLess(res["ms"], 1000)
            self.assertTrue(res["samples"])
            self.assertTrue(res["frontier"])
            xs = [p[0] for p in res["frontier"]]
            ys = [p[1] for p in res["frontier"]]
            self.assertEqual(xs, sorted(xs))
            self.assertEqual(ys, sorted(ys, reverse=True))
            # frontier points are non-dominated
            for a in res["frontier"]:
                for b in res["samples"]:
                    self.assertFalse(b[0] >= a[0] and b[1] >= a[1] and (b[0] > a[0] or b[1] > a[1]))
            if res["best"]:
                self.assertIn("instead of", res["best"]["summary"])
                self.assertTrue(any(n.get("costly") for n in res["best"]["nights"]))

    def test_pareto_crowns_the_leaderboard_winner(self):
        for level in range(1, 7):
            g = finish(G.BeaconGame(seed=3, level=level), amount=1)
            pa = g.state()["game_theory_stats"]["pareto"]
            self.assertEqual(pa["first_place"], g.leaderboard()[0]["id"])
            self.assertEqual({p["id"] for p in pa["points"]}, set(g.all_players))
        g = finish(G.BeaconGame(seed=4, level=7), amount=1)
        self.assertEqual(g.state()["game_theory_stats"]["pareto"]["mode"], "chicken")

    def test_ui_restores_all_players_above_compact_counterfactual(self):
        body = HTML.split("function renderHowWon(", 1)[1].split("function ", 1)[0]
        self.assertLess(body.index('id="paretoChart"'), body.index("How you could have won"))
        self.assertIn("paretoCompareSvg(pa, W, hw)", body)
        self.assertIn("howWonStrip(best)", body)
        self.assertNotIn("howWonSvg", HTML)

    def test_replay_uses_rules_not_llm(self):
        g = finish(G.BeaconGame(seed=9, level=2))
        with mock.patch.object(llm, "generate_dusk", side_effect=AssertionError("LLM used")):
            res = analysis.analyse(g, rollouts=1000)
        self.assertGreater(res["rollouts"], 100)

    def test_same_seed_is_deterministic(self):
        a = analysis.analyse(finish(G.BeaconGame(seed=4, level=3)))
        b = analysis.analyse(finish(G.BeaconGame(seed=4, level=3)))
        self.assertEqual(a["samples"], b["samples"])
        self.assertEqual((a["best"] or {}).get("summary"), (b["best"] or {}).get("summary"))

    def test_lv7_has_no_counterfactual(self):
        g = finish(G.BeaconGame(seed=4, level=7), amount=1)
        self.assertIsNone(analysis.analyse(g))

    def test_ui_has_new_analysis_and_team_optimum_label(self):
        for needle in ("How you could have won", "paretoCompareSvg", "pa-compare", "pa-drop",
                       "pa-crown", "hw-strip", "Team optimum"):
            self.assertIn(needle, HTML)
        self.assertNotIn("\u2605 Optimal", HTML)


class TestSpamGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def req(self, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        r = urllib.request.Request(self.base + path, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def wait_idle(self):
        for _ in range(100):
            if not server.dusk_in_flight():
                return
            time.sleep(0.05)

    def test_submit_and_next_rejected_while_dusk_generation_in_flight(self):
        self.wait_idle()
        gate = threading.Event()
        calls = []

        def slow(game_obj, use_llm=True):
            calls.append(1)
            gate.wait(5)
            vids = list(game_obj.alive_villagers)
            return {v: "I will help keep our Beacon shining." for v in vids}, "llm", {}

        with mock.patch.object(server, "get_llm_status", return_value={"alive": True, "model": "fake"}), \
                mock.patch.object(llm, "generate_dusk", side_effect=slow):
            try:
                code, st = self.req("/api/new-game", {"level": 1, "seed": 3})
                self.assertEqual(code, 200)
                for _ in range(50):
                    if calls:
                        break
                    time.sleep(0.02)
                self.assertTrue(server.dusk_in_flight())
                before = server.DUSK_REJECTS["count"]
                code, body = self.req("/api/contribute", {"amount": 1})
                self.assertEqual(code, 409)
                self.assertEqual(body["state"]["phase"], "dusk")
                code, _ = self.req("/api/next-night", {})
                self.assertEqual(code, 409)
                # spam: still one LLM call
                for _ in range(5):
                    self.req("/api/contribute", {"amount": 1})
                self.assertEqual(len(calls), 1)
                self.assertGreaterEqual(server.DUSK_REJECTS["count"], before + 7)
                # restart while busy does not start a second concurrent call
                self.req("/api/new-game", {"level": 2, "seed": 4})
                time.sleep(0.1)
                self.assertEqual(len(calls), 1)
            finally:
                gate.set()
            self.wait_idle()
            for _ in range(50):
                if len(calls) >= 2:
                    break
                time.sleep(0.02)
            self.assertEqual(len(calls), 2)  # the newest pending Dusk ran once afterwards
            code, st = self.req("/api/contribute", {"amount": 1})
            self.assertEqual(code, 200)
            self.assertEqual(st["phase"], "reveal")

    def test_debug_reports_analysis_timing(self):
        code, dbg = self.req("/debug")
        self.assertEqual(code, 200)
        self.assertIn("analysis", dbg)
        self.assertIn("ms", dbg["analysis"])
        self.assertIn("dusk_rejects", dbg)

    def test_ui_locks_submit_until_villagers_have_spoken(self):
        self.assertIn("function duskSpeechDone", HTML)
        self.assertIn("Villagers speaking", HTML)
        self.assertIn("btn.disabled = !ready", HTML)
        self.assertIn("r.status === 409", HTML)


if __name__ == "__main__":
    unittest.main()
