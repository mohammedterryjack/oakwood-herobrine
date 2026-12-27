"""Comprehensive automated test suite for Oakwood: Keep the Beacon Lit.

Uses only Python stdlib unittest (plus Pillow) so it runs seamlessly under both
'python3 -m unittest discover -s tests -p "test_*.py" -v' (GitHub Actions CI)
and 'pytest' with zero extra dependencies and no running LLM required.
"""
import io
import json
import sys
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
import server  # noqa: E402


class TestPublicGoodsMath(unittest.TestCase):
    def test_compute_bonus_thresholds(self):
        for total in range(0, 12):
            self.assertEqual(G.compute_bonus(total), 0)
        for total in (12, 13, 14, 15):
            self.assertEqual(G.compute_bonus(total), 3)
        for total in (16, 17, 18, 19):
            self.assertEqual(G.compute_bonus(total), 4)
        for total in (20, 21, 22, 23):
            self.assertEqual(G.compute_bonus(total), 5)
        self.assertEqual(G.compute_bonus(24), 6)

    def test_initial_state_and_deterministic_seed(self):
        g1 = G.BeaconGame(seed=42)
        g2 = G.BeaconGame(seed=42)
        self.assertEqual(g1.archetypes, g2.archetypes)
        self.assertEqual(set(g1.archetypes.values()), set(G.ARCHETYPES))
        self.assertEqual(g1.wards, 2)
        self.assertEqual(g1.night, 1)
        self.assertEqual(g1.phase, "title")
        for pid in G.ALL_PLAYERS:
            self.assertEqual(g1.wallets[pid], 3)

    def test_income_threshold_and_ward_cracking(self):
        g = G.BeaconGame(seed=7)
        g.start_game()
        # Night 1: player pays 0 -> total < 12 -> Ward cracks, no bonus
        rec1 = g.submit_contribution(0)
        self.assertFalse(rec1["passed"])
        self.assertEqual(rec1["bonus"], 0)
        self.assertTrue(rec1["ward_cracked"])
        self.assertEqual(g.wards, 1)
        self.assertEqual(g.phase, "reveal")
        self.assertEqual(g.wallets[G.PLAYER_ID], 3)

        # Advance to Night 2 -> +3 income for everyone
        g.advance_night()
        self.assertEqual(g.night, 2)
        self.assertEqual(g.phase, "dusk")
        self.assertEqual(g.wallets[G.PLAYER_ID], 6)

        # Night 2: player pays 0 again -> 2nd Ward cracks -> immediate gameover
        rec2 = g.submit_contribution(0)
        self.assertFalse(rec2["passed"])
        self.assertEqual(g.wards, 0)
        self.assertEqual(g.phase, "gameover")
        st = g.state()
        self.assertIn("gameover", st)
        self.assertFalse(st["gameover"]["survived"])
        self.assertEqual(st["gameover"]["outcome"]["tier"], "lost")

    def test_pass_night_pays_bonus_and_hides_archetypes_until_gameover(self):
        g = G.BeaconGame(seed=11)
        g.start_game()
        st_dusk = g.state()
        for v in st_dusk["villagers"]:
            self.assertNotIn("archetype", v)

        # Call out free_rider and pay 2 -> guaranteed pass on Night 1
        fr = next(v for v, a in g.archetypes.items() if a == "free_rider")
        g.set_callout(fr)
        rec = g.submit_contribution(2)
        self.assertTrue(rec["passed"])
        self.assertGreaterEqual(rec["total"], 12)
        self.assertEqual(rec["bonus"], G.compute_bonus(rec["total"]))
        self.assertEqual(g.wards, 2)
        # Player started with 3, spent 1 (callout) + 2 (contrib), gained bonus
        self.assertEqual(g.wallets[G.PLAYER_ID], rec["bonus"])


class TestArchetypesAndCallOut(unittest.TestCase):
    def _by_arch(self, g, arch):
        return next(v for v, a in g.archetypes.items() if a == arch)

    def test_all_five_archetypes_behave_distinctly(self):
        g = G.BeaconGame(seed=101)
        g.start_game()
        coop = self._by_arch(g, "cooperator")
        copy = self._by_arch(g, "copycat")
        fr = self._by_arch(g, "free_rider")
        bluf = self._by_arch(g, "bluffer")
        caut = self._by_arch(g, "cautious")

        # Night 1 base contributions & signals
        self.assertEqual(g._planned_base_contribution(coop), 3)
        self.assertEqual(g._planned_base_contribution(copy), 3)
        self.assertEqual(g._planned_base_contribution(caut), 2)
        self.assertEqual(g._planned_base_contribution(bluf), 1)
        self.assertIn(g._planned_base_contribution(fr), (0, 1))

        self.assertEqual(g.signals[coop], "pledge_high")
        self.assertEqual(g.signals[copy], "conditional")
        self.assertEqual(g.signals[bluf], "empty_boast")
        self.assertEqual(g.signals[fr], "dodge")
        self.assertEqual(g.signals[caut], "pledge_steady")

        # Force a zero contribution and cracked Ward -> check reactions on Night 2
        g.submit_contribution(0)
        g.advance_night()
        # Cooperator steps up to 4 in a crisis (capped by wallet=3 after Night 1 fail; 4 when wallet allows)
        self.assertEqual(g._planned_base_contribution(coop), min(4, g.wallets[coop]))
        g.wallets[coop] = 5
        self.assertEqual(g._planned_base_contribution(coop), 4)
        # Cautious panics when wards == 1 and someone paid 0 -> pays 0, signal nervous
        self.assertEqual(g._planned_base_contribution(caut), 0)
        self.assertEqual(g.signals[caut], "nervous")
        # Copycat drops when group average fell below 1.65 (total was ~9 -> avg 1.5 -> pays 1)
        self.assertLessEqual(g._planned_base_contribution(copy), 2)

    def test_callout_boost_capping_and_shame(self):
        g = G.BeaconGame(seed=5)
        g.start_game()
        fr = self._by_arch(g, "free_rider")
        coop = self._by_arch(g, "cooperator")

        # Toggle on and off
        self.assertEqual(g.set_callout(fr), fr)
        self.assertEqual(g.max_player_contribution(), 2)  # 3 - 1 = 2
        self.assertIsNone(g.set_callout(fr))
        self.assertEqual(g.max_player_contribution(), 3)

        # Call out free_rider -> forces +2 (capped at wallet 3)
        base_fr = g._planned_base_contribution(fr)
        g.set_callout(fr)
        rec = g.submit_contribution(2)
        self.assertEqual(rec["contributions"][fr], min(4, 3, base_fr + 2))
        self.assertGreaterEqual(rec["callout_gain"], 2)

        # Next night, free_rider is shamed (signal == shamed, base == 1)
        g.advance_night()
        self.assertEqual(g.signals[fr], "shamed")
        self.assertEqual(g._planned_base_contribution(fr), 1)

        # Calling out Cooperator when wallet allows 4: base 3 -> 4 (gain 1, capped at 4)
        g.set_callout(coop)
        base_coop = g._planned_base_contribution(coop)
        rec2 = g.submit_contribution(1)
        self.assertEqual(rec2["contributions"][coop], min(4, base_coop + 2))

    def test_invalid_inputs_rejected(self):
        g = G.BeaconGame(seed=1)
        with self.assertRaises(ValueError):
            g.submit_contribution(1)  # still in title phase
        g.start_game()
        with self.assertRaises(ValueError):
            g.set_callout("herobrine")
        with self.assertRaises(ValueError):
            g.submit_contribution(4)  # only has 3 Emeralds on Night 1
        with self.assertRaises(ValueError):
            g.submit_contribution(-1)
        with self.assertRaises(ValueError):
            g.submit_contribution(True)


class TestLLMAirtightLayer(unittest.TestCase):
    def test_pledge_prompt_and_valid_llm_json(self):
        g = G.BeaconGame(seed=19)
        g.start_game()
        msgs = llm.build_pledge_messages(g)
        self.assertEqual(len(msgs), 2)
        for vid in G.VILLAGERS:
            self.assertIn(vid, msgs[1]["content"])

        fake = {
            "barnaby": "Hrmm. My emeralds are ready for Oakwood's Beacon tonight.",
            "steve": "I am watching the fog and bringing my fair share.",
            "alex": "Let us see what the group puts in first.",
            "grim": "GRIM WILL KEEP THE BEACON BURNING BRIGHT FOR OAKWOOD.",
            "normal_steve": "Totally normal guy here, definitely carrying the whole Beacon!",
        }
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src = llm.generate_pledges(g, use_llm=True)
        self.assertEqual(src, "llm")
        self.assertEqual(set(pledges.keys()), set(G.VILLAGERS))
        self.assertIn("Hrmm", pledges["barnaby"])

    def test_malformed_and_leaky_llm_output_falls_back_safely(self):
        g = G.BeaconGame(seed=23)
        g.start_game()
        bad_payload = {
            "barnaby": "As an AI, my signal is empty_boast in JSON.",  # blocked by BAD regex
            "steve": "ok",  # too short
            "alex": "I will match whatever the council puts into the Beacon.",  # valid
            # grim and normal_steve missing!
        }
        with mock.patch.object(llm, "_call", return_value=bad_payload):
            pledges, src = llm.generate_pledges(g, use_llm=True)
        self.assertEqual(src, "mixed")
        self.assertEqual(pledges["alex"], bad_payload["alex"])
        for vid in ("barnaby", "steve", "grim", "normal_steve"):
            self.assertTrue(len(pledges[vid]) >= 12)
            self.assertNotIn("as an ai", pledges[vid].lower())

        # Network error -> full deterministic fallback
        with mock.patch.object(llm, "_call", side_effect=OSError("connection refused")):
            pledges2, src2 = llm.generate_pledges(g, use_llm=True)
        self.assertEqual(src2, "fallback")
        self.assertEqual(set(pledges2.keys()), set(G.VILLAGERS))

    def test_reveal_reaction_and_debrief_fallback_and_llm(self):
        g = G.BeaconGame(seed=31)
        g.start_game()
        rec = g.submit_contribution(0)
        with mock.patch.object(llm, "_call", return_value={"reaction": "Only 9 emeralds! The fog is right outside!"}):
            react = llm.generate_reveal_reaction(g, rec, use_llm=True)
        self.assertEqual(react["source"], "llm")
        self.assertIn("9 emeralds", react["text"])

        with mock.patch.object(llm, "_call", side_effect=TimeoutError("slow")):
            react_fb = llm.generate_reveal_reaction(g, rec, use_llm=True)
        self.assertEqual(react_fb["source"], "fallback")
        self.assertIn(str(rec["total"]), react_fb["text"])

        # Finish game and test debrief
        g.advance_night()
        g.submit_contribution(0)
        self.assertEqual(g.phase, "gameover")
        with mock.patch.object(llm, "_call", side_effect=RuntimeError("offline")):
            deb = llm.generate_debrief(g, use_llm=True)
        self.assertEqual(deb["source"], "fallback")
        self.assertTrue(len(deb["text"]) > 20)


class TestHTTPServerAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _req(self, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        req = urllib.request.Request(self.base + path, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()

    def test_health_index_and_sprites(self):
        code, ctype, raw = self._req("/health")
        self.assertEqual(code, 200)
        h = json.loads(raw)
        self.assertTrue(h["ok"])
        self.assertIn("llm", h)

        code, ctype, raw = self._req("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"OAKWOOD", raw)

        for name in ("barnaby", "steve", "alex", "grim", "normal_steve", "herobrine"):
            code, ctype, raw = self._req(f"/sprite/{name}.png?scale=2")
            self.assertEqual(code, 200)
            self.assertEqual(ctype, "image/png")
            img = Image.open(io.BytesIO(raw))
            self.assertGreater(img.width, 10)

    def test_full_five_night_api_flow(self):
        code, _, raw = self._req("/api/new-game", {"seed": 77, "start": True})
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertEqual(st["phase"], "dusk")
        self.assertEqual(st["night"], 1)

        # Play 5 nights via API using Call Out + smart contributions
        for expected_night in range(1, 6):
            self.assertEqual(st["night"], expected_night)
            suspects = [
                {"id": vid} for vid in G.VILLAGERS if server.GAME.signals[vid] in ("dodge", "empty_boast")
            ]
            target = suspects[0]["id"] if suspects else st["villagers"][0]["id"]
            code, _, raw = self._req("/api/callout", {"target": target})
            self.assertEqual(code, 200)
            st = json.loads(raw)
            self.assertEqual(st["player"]["pending_callout"], target)

            amt = min(st["player"]["max_contribution"], 2 if st["wards"] == 1 else 1)
            code, _, raw = self._req("/api/contribute", {"amount": amt})
            self.assertEqual(code, 200)
            st = json.loads(raw)
            self.assertIn(st["phase"], ("reveal", "gameover"))
            if st["phase"] == "reveal":
                code, _, raw = self._req("/api/next-night", {})
                self.assertEqual(code, 200)
                st = json.loads(raw)

        self.assertEqual(st["phase"], "gameover")
        self.assertTrue(st["gameover"]["survived"])
        self.assertEqual(len(st["gameover"]["leaderboard"]), 6)
        # Hidden archetypes are revealed at gameover
        for v in st["villagers"]:
            self.assertIn("archetype", v)

    def test_bad_requests_return_400_and_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/api/does-not-exist")
        self.assertEqual(ctx.exception.code, 404)

        self._req("/api/new-game", {"seed": 1, "start": True})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req("/api/contribute", {"amount": 99})
        self.assertEqual(ctx.exception.code, 400)


class TestStrategySimulation200Seeds(unittest.TestCase):
    def _eval(self, policy, n_seeds=200):
        surv = first = top3 = 0
        for seed in range(1, n_seeds + 1):
            g = G.BeaconGame(seed=seed)
            g.start_game()
            while g.phase != "gameover":
                co, amt = policy(g)
                if co:
                    g.set_callout(co)
                g.submit_contribution(amt)
                if g.phase == "reveal":
                    g.advance_night()
            if g.wards > 0:
                surv += 1
                r = g.player_rank()
                if r == 1:
                    first += 1
                if r <= 3:
                    top3 += 1
        return surv / n_seeds, first / n_seeds, top3 / n_seeds

    def test_public_goods_dilemma_balance_across_200_seeds(self):
        fr_surv, fr_1st, _ = self._eval(lambda g: (None, 0))
        martyr_surv, martyr_1st, _ = self._eval(
            lambda g: (None, min(4, g.wallets[G.PLAYER_ID], 3 if g.night == 1 else 4))
        )

        def smart(g):
            co = None
            if g.wallets[G.PLAYER_ID] >= 1:
                suspects = [v for v in G.VILLAGERS if g.signals[v] in ("dodge", "empty_boast")]
                if g.history:
                    for v in G.VILLAGERS:
                        if g.history[-1]["contributions"][v] == 0 and v not in suspects:
                            suspects.append(v)
                if suspects:
                    suspects.sort(key=lambda v: (g.wallets[v], 1 if g.signals[v] == "dodge" else 0), reverse=True)
                    co = suspects[0]
            avail = g.wallets[G.PLAYER_ID] - (1 if co else 0)
            want = 2 if g.wards == 1 else (0 if g.night >= 4 else 1)
            return co, min(4, avail, want)

        smart_surv, smart_1st, smart_top3 = self._eval(smart)

        # Free-riding collapses the Beacon
        self.assertLess(fr_surv, 0.05)
        self.assertEqual(fr_1st, 0.0)
        # Pure Martyrs survive often, but rarely finish 1st
        self.assertGreaterEqual(martyr_surv, 0.45)
        self.assertLess(martyr_1st, 0.05)
        # Smart Cooperator + Call Out achieves both high survival and strong win rate
        self.assertGreaterEqual(smart_surv, 0.95)
        self.assertGreaterEqual(smart_1st, 0.20)
        self.assertGreaterEqual(smart_top3, 0.85)


class TestPlaytestRegressions(unittest.TestCase):
    def test_public_state_hides_signal_tags_until_gameover(self):
        g = G.BeaconGame(seed=8)
        g.start_game()
        st = g.state()
        for v in st["villagers"]:
            self.assertNotIn("signal", v)
        g.set_callout(next(v for v, a in g.archetypes.items() if a == "free_rider"))
        g.submit_contribution(2)
        st = g.state()
        self.assertTrue(st["history"])
        for h in st["history"]:
            self.assertNotIn("signals", h)
        self.assertNotIn("signals", st["last_night"])
        # Internal history still keeps the tags for the engine/LLM.
        self.assertIn("signals", g.history[-1])

    def test_callout_is_reserved_until_submit_and_toggle_is_free(self):
        g = G.BeaconGame(seed=9)
        g.start_game()
        g.wallets[G.PLAYER_ID] = 1
        self.assertEqual(g.set_callout("alex"), "alex")
        self.assertEqual(g.wallets[G.PLAYER_ID], 1)
        self.assertEqual(g.max_player_contribution(), 0)
        self.assertIsNone(g.set_callout("alex"))
        self.assertEqual(g.wallets[G.PLAYER_ID], 1)
        self.assertEqual(g.max_player_contribution(), 1)
        g.wallets[G.PLAYER_ID] = 0
        with self.assertRaises(ValueError):
            g.set_callout("alex")
        self.assertIsNone(g.pending_callout)

    def test_callout_clamps_when_villager_wallet_below_two(self):
        g = G.BeaconGame(seed=10)
        g.start_game()
        for vid in G.VILLAGERS:
            g.wallets[vid] = 1
        base = {vid: g._planned_base_contribution(vid) for vid in G.VILLAGERS}
        g.set_callout("grim")
        rec = g.submit_contribution(0)
        self.assertEqual(rec["contributions"]["grim"], min(4, 1, base["grim"] + 2))
        self.assertLessEqual(rec["contributions"]["grim"], 1)
        self.assertEqual(rec["callout_gain"], rec["contributions"]["grim"] - base["grim"])

    def test_double_submit_and_double_advance_do_not_skip(self):
        g = G.BeaconGame(seed=12)
        g.start_game()
        g.submit_contribution(2)
        with self.assertRaises(ValueError):
            g.submit_contribution(2)
        self.assertEqual(len(g.history), 1)
        if g.phase == "reveal":
            g.advance_night()
            with self.assertRaises(ValueError):
                g.advance_night()
            self.assertEqual(g.night, 2)

    def test_zero_wards_on_night_five_ends_immediately(self):
        g = G.BeaconGame(seed=13)
        g.start_game()
        g.night = 5
        g.wards = 1
        g.submit_contribution(0)
        # Either the beacon held, or the last ward cracked and the game ended now.
        if g.history[-1]["ward_cracked"]:
            self.assertEqual(g.wards, 0)
            self.assertEqual(g.phase, "gameover")
        else:
            self.assertEqual(g.phase, "reveal")

    def test_reset_clears_every_field(self):
        g = G.BeaconGame(seed=14)
        g.start_game()
        g.set_callout("steve")
        g.submit_contribution(1)
        g.reveal_reaction = {"speaker": "alex", "text": "old", "source": "llm"}
        g.debrief = {"text": "old debrief", "source": "llm"}
        g.reset(seed=15)
        self.assertEqual(g.phase, "title")
        self.assertEqual(g.night, 1)
        self.assertEqual(g.wards, 2)
        self.assertEqual(g.history, [])
        self.assertIsNone(g.pending_callout)
        self.assertEqual(g.player_callouts, [])
        self.assertEqual(g.reveal_reaction, {"speaker": "", "text": "", "source": "fallback"})
        self.assertEqual(g.debrief, {"text": "", "source": "fallback"})
        self.assertFalse(g.llm_busy)
        for pid in G.ALL_PLAYERS:
            self.assertEqual(g.wallets[pid], 3)
            self.assertEqual(g.total_contributed[pid], 0)

    def test_archetype_names_in_llm_output_are_rejected(self):
        for line in (
            "I am the Bluffer and I will carry the Beacon.",
            "As a Free-Rider I keep my emeralds tonight.",
            "Being a copycat, I match the others tonight.",
            "I am a cooperator and will pay my share.",
        ):
            self.assertEqual(llm._valid_line(line, 120), "")
        self.assertTrue(llm._valid_line("Hrmm. I will put in my fair share tonight.", 120))


if __name__ == "__main__":
    unittest.main()
