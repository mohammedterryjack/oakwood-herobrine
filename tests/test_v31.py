import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
sys.path.insert(0, str(APP))
import game as G
import llm
import server


def started(level=7, seed=1):
    g = G.BeaconGame(seed=seed, level=level)
    g.start_game()
    return g


class TestV31Lv7(unittest.TestCase):
    def test_three_nights_rising_prices_and_win(self):
        g = started()
        for night, price in enumerate((3, 4, 5), 1):
            self.assertEqual((g.night, g.threshold), (night, price))
            self.assertEqual(g.state()["emeralds_per_beacon"], price)
            g.chicken_intent = price - 1
            rec = g.submit_contribution(1)
            self.assertTrue(rec["passed"])
            self.assertEqual(rec["lit_beacons"], 1)
            g.advance_night()
        st = g.state()
        self.assertEqual(g.phase, "gameover")
        self.assertEqual(g.player_rank(), 1)
        ch = st["game_theory_stats"]["chicken"]
        self.assertEqual([n["price"] for n in ch["nights"]], [3, 4, 5])
        self.assertEqual(ch["result"], "win")

    def test_income_and_reset(self):
        g = started()
        g.chicken_intent = 2
        rec = g.submit_contribution(1)
        after = dict(rec["wallets_after"])
        g.advance_night()
        for pid in ("you", "warden"):
            self.assertEqual(g.wallets[pid], after[pid] + 2)
        g.reset(seed=1, level=1)
        self.assertEqual(g.wallets["you"], 3)
        self.assertEqual(g.state()["nightly_income"], 2)

    def test_later_night_below_new_price_crashes(self):
        g = started()
        g.chicken_intent = 2
        g.submit_contribution(1)
        g.advance_night()
        g.chicken_intent = 2
        rec = g.submit_contribution(1)  # 3 is not enough for the 4-Emerald night
        self.assertFalse(rec["passed"])
        self.assertEqual(rec["lit_beacons"], 0)
        self.assertTrue(g.lost)
        self.assertEqual(g.phase, "gameover")

    def test_prompt_includes_history_wallets_and_final_night(self):
        g = started(seed=4)
        first = g.chicken_dusk_line()
        g.chicken_intent = 1
        g.submit_contribution(2)
        g.advance_night()
        second = g.chicken_dusk_line()
        g.chicken_intent = 2
        g.submit_contribution(2)
        g.advance_night()
        prompt = "\n".join(m["content"] for m in llm.build_warden_messages(g))
        for text in ("Night 1: price 3", "Night 2: price 4", first, second,
                     "player pledged 2", "you pledged 1", "Tonight's price: 5",
                     "Nights left including tonight: 1", "FINAL night",
                     f"you have {g.wallets['warden']}", f"player has {g.wallets['you']}"):
            self.assertIn(text, prompt)

    def test_parse_and_safety_net(self):
        self.assertEqual(llm.parse_warden_response('[1,"I keep my Emeralds close tonight."]'),
                         {"pledge": 1, "tell": "I keep my Emeralds close tonight."})
        for bad in ("garbage", "[true,\"I keep my purse shut.\"]", '[1.5,"I keep my purse shut."]',
                    '[1,""]', '{"pledge":1}', None):
            self.assertIsNone(llm.parse_warden_response(bad))
        g = started()
        g.wallets = {"you": 1, "warden": 4}
        self.assertTrue(g.apply_warden_decision({"pledge": -5, "tell": "I keep my purse shut tonight."}, 1))
        self.assertEqual(g.chicken_intent, 2)
        g.apply_warden_decision({"pledge": 99, "tell": "I will carry the light tonight."}, 1)
        self.assertLessEqual(g.chicken_intent, 3)
        self.assertTrue(g.chicken_dusk_line().startswith(g.CHICKEN_CUE_PREFIX[g.chicken_tell]))

    def test_honesty_is_enforced(self):
        for honest in (True, False):
            g = started()
            g.chicken_honest = honest
            g.apply_warden_decision({"pledge": 2, "tell": "Let us split the cost tonight."}, 1)
            self.assertEqual(g.chicken_tell == g._chicken_category(g.chicken_intent), honest)

    def test_server_uses_llm_and_falls_back(self):
        for reply, expected in (('[2,"Let us split the cost tonight."]', True), ("bad", False)):
            g = started()
            before = (g.chicken_intent, g.chicken_dusk_line())
            with mock.patch.object(server, "get_llm_status", return_value={"alive": True}), \
                 mock.patch.object(llm, "_call", return_value=reply):
                server._populate_pledges(g, sync_llm=True)
            self.assertFalse(g.llm_busy)
            if expected:
                self.assertEqual(g.chicken_intent, 2)
                self.assertIn(g.pledge_source, ("llm", "mixed"))
            else:
                self.assertEqual((g.chicken_intent, g.chicken_dusk_line()), before)
                self.assertEqual(g.pledge_source, "fallback")


class TestV31Village(unittest.TestCase):
    def second_night(self, arch, chance):
        for seed in range(1, 100):
            g = started(level=6, seed=seed)
            vid = next(v for v in g.villagers if g.archetypes[v] == arch)
            g.llm_bids = {v: 3 for v in g.villagers}
            g.llm_bids[vid] = 0
            g.llm_bid_night = g.night
            g.submit_contribution(3, challenge=vid)
            if g.phase != "reveal":
                continue
            g.advance_night()
            g.wallets[vid] = max(g.wallets[vid], 4)
            with mock.patch.object(G.BeaconGame, "STING_CHANCE", chance), \
                 mock.patch.object(G.BeaconGame, "BAIT_CHANCE", chance):
                trap = g.challenge_counterplay(vid)
            return g, vid, trap
        self.fail("could not reach second night")

    def test_configured_chances(self):
        self.assertEqual(G.BeaconGame.STING_CHANCE, 0.35)
        self.assertEqual(G.BeaconGame.BAIT_CHANCE, 0.30)

    def test_sting_and_bait_apply_to_rule_and_llm_challenges(self):
        for arch, kind in (("free_rider", "sting"), ("bluffer", "bait")):
            g, vid, trap = self.second_night(arch, 1.0)
            self.assertEqual(trap["kind"], kind)
            g.llm_bids = {v: 3 for v in g.alive_villagers}
            g.llm_bids[vid] = 0
            g.llm_bid_night = g.night
            with mock.patch.object(G.BeaconGame, "STING_CHANCE", 1.0), \
                 mock.patch.object(G.BeaconGame, "BAIT_CHANCE", 1.0):
                g.set_challenge(vid)
                self.assertEqual(g.llm_bid_band(vid), (4, 4))
                rec = g.submit_contribution(min(3, g.wallets["you"]))
            self.assertEqual(rec["contributions"][vid], 4)

            g, vid, _ = self.second_night(arch, 1.0)
            with mock.patch.object(G.BeaconGame, "STING_CHANCE", 1.0), \
                 mock.patch.object(G.BeaconGame, "BAIT_CHANCE", 1.0):
                if kind == "bait":
                    self.assertLessEqual(g._planned_base_contribution(vid), 1)
                rec = g.submit_contribution(min(3, g.wallets["you"]), challenge=vid)
            self.assertGreaterEqual(rec["contributions"][vid], 4)

    def test_mabel_replaces_warden_on_lv6(self):
        self.assertIn("mabel", G.LEVEL_CONFIGS[6]["villagers"])
        for lv in range(1, 7):
            self.assertNotIn("warden", G.LEVEL_CONFIGS[lv]["villagers"])
        self.assertEqual(G.VILLAGER_META["mabel"], {"name": "Mabel", "role": "Shepherd"})
        self.assertTrue((APP / "static" / "img" / "mabel.webp").is_file())
        self.assertIn("shepherd", llm.PERSONAS["mabel"].lower())
        for tag in llm.FALLBACK_PLEDGES["warden"]:
            self.assertIn(tag, llm.FALLBACK_PLEDGES["mabel"])
        roles = {started(6, seed).archetypes["mabel"] for seed in range(1, 30)}
        self.assertGreater(len(roles), 3)
        self.assertNotIn("warden_boss", roles)
        g = started(6)
        self.assertIn("Mabel", llm.build_dusk_messages(g)[1]["content"])
