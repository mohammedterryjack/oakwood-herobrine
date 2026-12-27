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
        self.assertEqual(G.THRESHOLD, 11)
        for total in range(0, 11):
            self.assertEqual(G.compute_bonus(total), 0)
        self.assertEqual(G.compute_bonus(11), 2)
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
            "grim": "I will keep the Beacon burning bright for Oakwood.",
            "otto": "I will bring a big share of my trade Emeralds tonight!",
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
            # grim and otto missing!
        }
        with mock.patch.object(llm, "_call", return_value=bad_payload):
            pledges, src = llm.generate_pledges(g, use_llm=True)
        self.assertEqual(src, "mixed")
        self.assertEqual(pledges["alex"], bad_payload["alex"])
        for vid in ("barnaby", "steve", "grim", "otto"):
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
        with mock.patch.object(llm, "_call", return_value={"reaction": "The fog is right outside and I am worried!"}):
            react = llm.generate_reveal_reaction(g, rec, use_llm=True)
        self.assertEqual(react["source"], "llm")
        self.assertIn("worried", react["text"])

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

        for name in ("barnaby", "steve", "alex", "grim", "otto", "herobrine"):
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


class TestPublicInfoBalance1000Seeds(unittest.TestCase):
    """Balance checks that may read only public state: history, wards, wallets."""

    def _eval(self, policy, n_seeds=1000):
        surv = first = top3 = 0
        wallets = 0
        for seed in range(1, n_seeds + 1):
            g = G.BeaconGame(seed=seed)
            g.start_game()
            while g.phase != "gameover":
                co, amt = policy(g)
                if co and g.wallets[G.PLAYER_ID] >= G.CALLOUT_COST:
                    g.set_callout(co)
                amt = max(0, min(int(amt), g.max_player_contribution()))
                g.submit_contribution(amt)
                if g.phase == "reveal":
                    g.advance_night()
            wallets += g.wallets[G.PLAYER_ID]
            if g.wards > 0:
                surv += 1
                rank = g.player_rank()
                if rank == 1:
                    first += 1
                if rank <= 3:
                    top3 += 1
        return {
            "surv": surv / n_seeds,
            "first": first / n_seeds,
            "top3": top3 / n_seeds,
            "avg": wallets / n_seeds,
        }

    def test_public_info_strategies_across_1000_seeds(self):
        import random

        def always_free_ride(g):
            return None, 0

        def parasite(g):
            return None, 2 if g.night == 1 else 0

        def late_betrayer(g):
            return None, 2 if g.night <= 3 else 0

        def martyr(g):
            return None, min(4, g.wallets[G.PLAYER_ID], 3 if g.night == 1 else 4)

        def spam(g):
            rng = random.Random(g.seed * 1000 + g.night)
            co = rng.choice(list(G.VILLAGERS)) if g.wallets[G.PLAYER_ID] >= 2 else None
            return co, 1

        def estimated_base(record, vid):
            amount = record["contributions"][vid]
            if record["callout"] == vid:
                amount = max(0, amount - record.get("callout_gain", 0))
            return amount

        def smart_public(g):
            """Uses only past contributions, wards, wallets, and night. Never signals or archetypes."""
            co = None
            hist = g.history
            if hist and g.night < 5 and g.wallets[G.PLAYER_ID] >= 2:
                cands = []
                for vid in G.VILLAGERS:
                    bases = [estimated_base(h, vid) for h in hist]
                    lows = sum(1 for b in bases if b <= 1)
                    if lows:
                        cands.append((-g.wallets[vid], -lows, vid))
                if cands:
                    cands.sort()
                    co = cands[0][2]
            schedule = (2, 2, 1, 1, 1)
            want = 3 if g.wards == 1 else schedule[g.night - 1]
            return co, want

        free = self._eval(always_free_ride)
        para = self._eval(parasite)
        late = self._eval(late_betrayer)
        mart = self._eval(martyr)
        spammer = self._eval(spam)
        smart = self._eval(smart_public)

        self.assertEqual(free["surv"], 0.0)
        self.assertLess(para["surv"], 0.10)
        self.assertLess(late["surv"], 0.15)
        self.assertGreaterEqual(mart["surv"], 0.85)
        self.assertLess(mart["first"], 0.05)
        self.assertLess(spammer["surv"], 0.60)
        self.assertLess(spammer["first"], 0.15)
        self.assertGreaterEqual(smart["surv"], 0.85)
        self.assertGreaterEqual(smart["first"], 0.30)
        self.assertGreaterEqual(smart["top3"], 0.75)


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


class TestBalanceAndValidationRegressions(unittest.TestCase):
    def _arch(self, g, name):
        return next(v for v, a in g.archetypes.items() if a == name)

    def test_caught_freeloader_forfeits_bonus_but_honest_callout_does_not(self):
        g = G.BeaconGame(seed=21)
        g.start_game()
        fr = self._arch(g, "free_rider")
        base = g._planned_base_contribution(fr)
        self.assertLessEqual(base, 1)
        g.set_callout(fr)
        rec = g.submit_contribution(2)
        self.assertEqual(rec["callout"], fr)
        if rec["passed"] and base <= 1:
            self.assertEqual(rec["punished"], fr)
            self.assertEqual(rec["bonus_forfeited"], rec["bonus"])
            # The caught freeloader does not receive the split.
            paid = rec["contributions"][fr]
            self.assertEqual(rec["wallets_after"][fr], 3 - paid)
            self.assertEqual(rec["wallets_after"][G.PLAYER_ID], 3 - 1 - 2 + rec["bonus"])

        g2 = G.BeaconGame(seed=21)
        g2.start_game()
        coop = self._arch(g2, "cooperator")
        base_c = g2._planned_base_contribution(coop)
        self.assertGreaterEqual(base_c, 2)
        g2.set_callout(coop)
        rec2 = g2.submit_contribution(2)
        self.assertIsNone(rec2["punished"])
        self.assertEqual(rec2["bonus_forfeited"], 0)
        if rec2["passed"]:
            paid = rec2["contributions"][coop]
            self.assertEqual(rec2["wallets_after"][coop], 3 - paid + rec2["bonus"])

    def test_pledge_validator_rejects_third_person_caps_and_herobrine(self):
        self.assertEqual(llm.valid_pledge("barnaby", "Barnaby pledges his emeralds tonight."), "")
        self.assertEqual(llm.valid_pledge("steve", "BOASTFULLY CLAIMS HE WILL CARRY IT"), "")
        self.assertEqual(llm.valid_pledge("alex", "Tonight my Emeralds are for Herobrine."), "")
        self.assertEqual(llm.valid_pledge("grim", "COLD PILLAGER, WE NEED YOUR HELP!"), "")
        self.assertEqual(llm.valid_pledge("grim", "I WILL KEEP THE BEACON BRIGHT TONIGHT."), "")
        self.assertTrue(llm.valid_pledge("grim", "I will keep the Beacon bright tonight."))
        self.assertTrue(llm.valid_pledge("otto", "I will guard my Emeralds but pay my share."))
        self.assertTrue(llm.valid_pledge("steve", "I will bring my fair share to the Beacon."))

    def test_reaction_validator_rejects_bad_numbers_and_wrong_tone(self):
        g = G.BeaconGame(seed=31)
        g.start_game()
        rec = g.submit_contribution(0)
        self.assertFalse(rec["passed"])
        self.assertEqual(llm.valid_reaction("Look at those 4 Becons glowing tonight!", rec), "")
        self.assertEqual(llm.valid_reaction("The Beacon holds and the fog retreats!", rec), "")
        self.assertTrue(llm.valid_reaction("The fog is right outside and I am worried!", rec))

    def test_debrief_validator_rejects_invented_totals(self):
        g = G.BeaconGame(seed=4)
        g.start_game()
        while g.phase != "gameover":
            g.submit_contribution(min(2, g.max_player_contribution()))
            if g.phase == "reveal":
                g.advance_night()
        facts = llm.debrief_facts(g)
        bad = "You gave a full 20 Emeralds each night and finished strong."
        if 20 not in {
            facts["nights_survived"], facts["nights_played"], 5, facts["total_given"],
            facts["callouts"], facts["rank"], facts["final_wallet"], facts["wards"], 1, 2,
        }:
            self.assertEqual(llm.valid_debrief(bad, g), "")
        good = f"You finished #{facts['rank']} after giving {facts['total_given']} Emeralds."
        two_sentences = good + " Your profile was steady."
        self.assertEqual(llm.valid_debrief(two_sentences, g), "")
        self.assertTrue(llm.valid_debrief(good, g))


class TestStrictHTTPValidation(unittest.TestCase):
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

    def _post(self, path, payload):
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            self.base + path, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_string_and_bool_amounts_are_rejected(self):
        self.assertEqual(self._post("/api/new-game", {"seed": 3, "start": True}), 200)
        self.assertEqual(self._post("/api/contribute", {"amount": "2"}), 400)
        self.assertEqual(self._post("/api/contribute", {"amount": True}), 400)
        self.assertEqual(self._post("/api/contribute", {"amount": False}), 400)
        self.assertEqual(self._post("/api/new-game", {"seed": "3", "start": True}), 400)
        self.assertEqual(self._post("/api/contribute", {"amount": 2}), 200)

    def test_favicon_returns_204(self):
        for method in ("GET", "HEAD"):
            req = urllib.request.Request(self.base + "/favicon.ico", method=method)
            with urllib.request.urlopen(req, timeout=5) as r:
                self.assertEqual(r.status, 204)
                self.assertEqual(r.read(), b"")



    def test_static_images_and_audio_served_with_mime_types(self):
        expected_imgs = [
            "alex.webp",
            "barnaby.webp",
            "beacon_banner.webp",
            "grim.webp",
            "herobrine_loss.webp",
            "otto.webp",
            "steve.webp",
        ]
        for name in expected_imgs:
            for method in ("GET", "HEAD"):
                req = urllib.request.Request(f"{self.base}/img/{name}", method=method)
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(r.headers.get("Content-Type"), "image/webp")
                    body = r.read()
                    if method == "GET":
                        self.assertGreater(len(body), 1000)
                    else:
                        self.assertEqual(body, b"")

        expected_audio = [
            "dusk_loop.mp3",
            "fog_loop.mp3",
            "sting_beacon_held.mp3",
            "sting_ward_cracked.mp3",
            "sting_herobrine_loss.mp3",
        ]
        for name in expected_audio:
            for method in ("GET", "HEAD"):
                req = urllib.request.Request(f"{self.base}/audio/{name}", method=method)
                with urllib.request.urlopen(req, timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertEqual(r.headers.get("Content-Type"), "audio/mpeg")
                    self.assertEqual(r.headers.get("Accept-Ranges"), "bytes")
                    body = r.read()
                    if method == "GET":
                        self.assertGreater(len(body), 10000)
                    else:
                        self.assertEqual(body, b"")

        # Range request check for smooth audio looping/seeking
        req = urllib.request.Request(
            f"{self.base}/audio/dusk_loop.mp3",
            headers={"Range": "bytes=0-15"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.status, 206)
            self.assertEqual(len(r.read()), 16)

    def test_static_asset_path_traversal_blocked(self):
        bad_paths = [
            "/img/../server.py",
            "/img/%2e%2e/index.html",
            "/img/../../etc/passwd",
            "/img/not_a_file.webp",
            "/img/bad.svg",
            "/audio/../server.py",
            "/audio/%2e%2e/index.html",
            "/audio/../../etc/passwd",
            "/audio/missing.mp3",
            "/audio/bad.txt",
            "/audio/UPPER.mp3",
        ]
        for p in bad_paths:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(self.base + p, timeout=5)
            self.assertEqual(ctx.exception.code, 404, f"Expected 404 for {p}")



class TestV10CastAndMinimalCopy(unittest.TestCase):
    def test_cast_has_otto_trader_and_grim_pillager(self):
        self.assertEqual(G.VILLAGERS, ("barnaby", "steve", "alex", "grim", "otto"))
        self.assertEqual(G.VILLAGER_META["otto"], {"name": "Otto", "role": "Wandering Trader"})
        self.assertEqual(G.VILLAGER_META["grim"]["role"], "Pillager")
        self.assertNotIn("normal_steve", G.VILLAGERS)
        names = [m["name"] for m in G.VILLAGER_META.values()]
        self.assertEqual(sum(1 for n in names if "Steve" in n), 1)

    def test_no_stale_cast_names_in_shipped_files(self):
        root = Path(__file__).resolve().parents[1]
        files = [
            root / "README.md",
            root / "SUBMISSION_CHECKLIST.md",
            root / "app" / "game.py",
            root / "app" / "llm.py",
            root / "app" / "server.py",
            root / "app" / "sprites.py",
            root / "app" / "static" / "index.html",
        ]
        for f in files:
            text = f.read_text(encoding="utf-8").lower()
            self.assertNotIn("normal steve", text, f.name)
            self.assertNotIn("normal_steve", text, f.name)
            self.assertNotIn("iron golem", text, f.name)
        self.assertFalse((root / "app" / "static" / "img" / "normal_steve.webp").exists())
        html = (root / "app" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("otto", html)
        self.assertIn("Hold the Beacon at 11+ for 5 nights. End richest to win.", html)
        self.assertIn('id="rulesToggle"', html)

    def test_fallback_lines_are_short(self):
        for vid, tags in llm.FALLBACK_PLEDGES.items():
            for tag, lines in tags.items():
                for line in lines:
                    self.assertLessEqual(len(line.split()), 14, (vid, tag, line))
                    self.assertTrue(llm.valid_pledge(vid, line), (vid, tag, line))


if __name__ == "__main__":
    unittest.main()
