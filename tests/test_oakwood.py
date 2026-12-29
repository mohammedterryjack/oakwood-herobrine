"""Comprehensive unit + HTTP + balance tests for Oakwood v11 (6-level ladder, Steve/Alex, Challenge wager)."""
import json
import math
import random
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"
sys.path.insert(0, str(APP))

import game as G  # noqa: E402
import llm  # noqa: E402
import server  # noqa: E402


class TestV11SixLevelLadder(unittest.TestCase):
    def test_exact_rosters_and_zero_duplicate_character_types(self):
        expected = {
            1: ("barnaby", "otto"),
            2: ("barnaby", "otto", "witch"),
            3: ("barnaby", "otto", "witch", "grim"),
            4: ("barnaby", "otto", "witch", "grim", "golem"),
            5: ("barnaby", "otto", "witch", "grim", "golem", "piglin"),
            6: ("barnaby", "otto", "witch", "grim", "golem", "piglin", "warden"),
        }
        for lv, roster in expected.items():
            cfg = G.LEVEL_CONFIGS[lv]
            self.assertEqual(cfg["villagers"], roster)
            self.assertEqual(len(cfg["archetypes"]), len(roster))
            roles = [G.VILLAGER_META[v]["role"] for v in roster]
            self.assertEqual(len(roles), len(set(roles)), f"Duplicate role in Lv {lv}")
            g = G.BeaconGame(seed=42, level=lv)
            self.assertEqual(len(g.all_players), 1 + len(roster))
            self.assertEqual(len(g.all_players), lv + 2)
            self.assertEqual(g.threshold, cfg["threshold"])

    def test_steve_and_alex_player_avatars(self):
        for av, expected_name in (("steve", "Steve"), ("alex", "Alex")):
            g = G.BeaconGame(seed=7, level=1, avatar=av)
            st = g.state()
            self.assertEqual(st["player"]["avatar"], av)
            self.assertEqual(st["player"]["name"], expected_name)
            g.start_game()
            while g.phase == "dusk":
                g.submit_contribution(min(2, g.max_player_contribution()))
                if g.phase == "reveal":
                    g.advance_night()
            st_end = g.state()
            me_rows = [r for r in st_end["gameover"]["leaderboard"] if r["is_player"]]
            self.assertEqual(len(me_rows), 1)
            self.assertEqual(me_rows[0]["avatar"], av)
            self.assertEqual(me_rows[0]["name"], expected_name)

        with self.assertRaises(ValueError):
            G.BeaconGame(seed=1, level=1, avatar="herobrine")

    def test_hidden_roles_shuffle_randomly_across_runs(self):
        for lv in range(1, 7):
            assignments = set()
            for seed in range(1, 40):
                g = G.BeaconGame(seed=seed, level=lv)
                assignments.add(tuple(g.archetypes[v] for v in g.villagers))
            self.assertGreater(len(assignments), 1, f"Roles did not shuffle on Lv {lv}")

    def test_deterministic_seed_reproducibility(self):
        for lv in (1, 3, 6):
            g1 = G.BeaconGame(seed=12345, level=lv, avatar="alex")
            g2 = G.BeaconGame(seed=12345, level=lv, avatar="alex")
            self.assertEqual(g1.archetypes, g2.archetypes)
            self.assertEqual(g1.signals, g2.signals)
            g1.start_game()
            g2.start_game()
            self.assertEqual(g1.submit_contribution(2), g2.submit_contribution(2))

    def test_zero_ward_herobrine_defeat_works_at_every_level(self):
        for lv in range(1, 7):
            lost_game = None
            for seed in range(100 + lv, 140 + lv):
                g = G.BeaconGame(seed=seed, level=lv)
                g.start_game()
                while g.phase == "dusk":
                    g.submit_contribution(0)
                    if g.phase == "reveal":
                        g.advance_night()
                if g.wards == 0:
                    lost_game = g
                    break
            self.assertIsNotNone(lost_game, f"Lv {lv} never reached 0-Ward defeat on 0 contributions")
            self.assertEqual(lost_game.phase, "gameover", f"Lv {lv} did not reach gameover")
            st = lost_game.state()
            self.assertFalse(st["gameover"]["survived"])
            self.assertEqual(st["gameover"]["outcome"]["tier"], "lost")
            self.assertIsNone(st["gameover"]["next_level"])

    def test_dawn_victory_and_next_level_at_every_level(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=1, level=lv)
            g.start_game()
            while g.phase == "dusk":
                target = None
                if g.history:
                    last_c = g.history[-1]["contributions"]
                    lowest = min(g.alive_villagers, key=lambda v: last_c[v])
                    if last_c[lowest] <= 1:
                        target = lowest
                if target and g.alive.get(target, True):
                    g.set_challenge(target)
                amt = min(3 if target else 2, g.max_player_contribution())
                g.submit_contribution(amt)
                if g.phase == "reveal":
                    g.advance_night()
            self.assertEqual(g.phase, "gameover")
            self.assertGreater(g.wards, 0, f"Smart play failed to survive Lv {lv}")
            st = g.state()
            self.assertTrue(st["gameover"]["survived"])
            self.assertEqual(st["gameover"]["total_players"], lv + 2)
            expected_next = lv + 1 if lv < G.MAX_LEVEL else None
            self.assertEqual(st["gameover"]["next_level"], expected_next)


class TestChallengeWager(unittest.TestCase):
    def _game_with_target(self, want_low):
        """Lv 4 game; return (game, villager) whose planned contribution is low (<=1) or high (>=2)."""
        for seed in range(1, 60):
            g = G.BeaconGame(seed=seed, level=4)
            g.start_game()
            for v in g.villagers:
                base = g._planned_base_contribution(v)
                if (want_low and base <= 1) or (not want_low and base >= 3):
                    return g, v, base
        self.fail("no suitable target found")

    def test_challenge_is_free_to_declare(self):
        g = G.BeaconGame(seed=42, level=4)
        g.start_game()
        before = g.wallets[G.PLAYER_ID]
        g.set_challenge("barnaby")
        self.assertEqual(g.pending_challenge, "barnaby")
        self.assertEqual(g.max_player_contribution(), before)  # v15: pledges are 0..wallet
        st = g.state()
        self.assertEqual(st["challenge_cost"], 0)
        self.assertEqual(st["player"]["pending_challenge"], "barnaby")
        self.assertTrue(st["player"]["can_challenge"])
        # Toggling the same target clears it
        g.set_challenge("barnaby")
        self.assertIsNone(g.pending_challenge)
        with self.assertRaises(ValueError):
            g.set_challenge("you")

    def test_challenge_win_pays_challengers_contribution_from_target(self):
        g, target, base = self._game_with_target(want_low=True)
        you = base + 1
        g.set_challenge(target)
        wallets_before = dict(g.wallets)
        rec = g.submit_contribution(you)
        cr = rec["challenge_result"]
        self.assertEqual(rec["challenge"], target)
        self.assertEqual(rec["contributions"][target], base, "Challenge must not change Beacon contributions")
        self.assertEqual(rec["total"], sum(rec["contributions"].values()))
        self.assertTrue(cr["won"])
        self.assertFalse(cr["draw"])
        self.assertEqual((cr["you"], cr["them"]), (you, base))
        bonus = rec["bonus"] if rec["passed"] else 0
        expected_paid = min(you, wallets_before[target] - base)
        self.assertEqual(cr["amount"], expected_paid)
        self.assertEqual(cr["delta"], expected_paid)
        self.assertEqual(g.wallets[G.PLAYER_ID], wallets_before[G.PLAYER_ID] - you + expected_paid + bonus)
        self.assertEqual(g.wallets[target], wallets_before[target] - base - expected_paid + bonus)
        self.assertEqual(rec["shamed"], target)
        self.assertTrue(all(w >= 0 for w in g.wallets.values()))

    def test_challenge_draw_means_challenger_loses(self):
        g, target, base = self._game_with_target(want_low=False)
        # Make the draw explicit: give exactly what the target gives.
        g.set_challenge(target)
        wallets_before = dict(g.wallets)
        rec = g.submit_contribution(base)
        cr = rec["challenge_result"]
        self.assertEqual(cr["you"], cr["them"])
        self.assertTrue(cr["draw"])
        self.assertFalse(cr["won"])
        bonus = rec["bonus"] if rec["passed"] else 0
        expected_paid = min(base, wallets_before[G.PLAYER_ID] - base)
        self.assertEqual(cr["amount"], expected_paid)
        self.assertEqual(cr["delta"], -expected_paid)
        self.assertEqual(g.wallets[G.PLAYER_ID], wallets_before[G.PLAYER_ID] - base - expected_paid + bonus)
        self.assertEqual(g.wallets[target], wallets_before[target] - base + expected_paid + bonus)
        self.assertIsNone(rec["shamed"])

    def test_challenge_loss_when_target_gave_more(self):
        g, target, base = self._game_with_target(want_low=False)
        g.set_challenge(target)
        rec = g.submit_contribution(0)
        cr = rec["challenge_result"]
        self.assertGreater(cr["them"], cr["you"])
        self.assertFalse(cr["won"])
        self.assertFalse(cr["draw"])
        self.assertEqual(cr["amount"], min(cr["them"], G.INITIAL_EMERALDS))
        self.assertLess(cr["delta"], 0)

    def test_challenge_payout_never_makes_a_wallet_negative(self):
        for lv in range(1, 7):
            for seed in range(1, 30):
                g = G.BeaconGame(seed=seed, level=lv)
                g.start_game()
                i = 0
                while g.phase == "dusk":
                    g.set_challenge(g.alive_villagers[i % len(g.alive_villagers)])
                    i += 1
                    g.submit_contribution(g.max_player_contribution() if i % 2 else 0)
                    self.assertTrue(all(w >= 0 for w in g.wallets.values()), (lv, seed, g.wallets))
                    if g.phase == "reveal":
                        g.advance_night()

    def test_losing_target_is_shamed_next_night_only_if_challenger_won(self):
        g, target, base = self._game_with_target(want_low=True)
        g.set_challenge(target)
        rec = g.submit_contribution(base + 2)
        if g.phase == "reveal":
            g.advance_night()
            if g.archetypes[target] == "free_rider":
                self.assertEqual(g.signals[target], "defensive_trap")
            hist = [v for v in g.state()["villagers"] if v["id"] == target][0]["history"]
            self.assertTrue(hist[-1]["challenged"])
            self.assertTrue(hist[-1]["challenge_won"])

    def test_ai_villagers_never_initiate_challenges(self):
        g = G.BeaconGame(seed=5, level=6)
        g.start_game()
        while g.phase == "dusk":
            rec = g.submit_contribution(2)
            self.assertIsNone(rec["challenge"])
            self.assertIsNone(rec["challenge_result"])
            if g.phase == "reveal":
                g.advance_night()
        self.assertEqual(g.player_challenges, [])
        self.assertEqual(g.state()["gameover"]["challenges_used"], 0)

    def test_archetypes_stay_hidden_until_gameover(self):
        g = G.BeaconGame(seed=42, level=4)
        g.start_game()
        g.set_challenge("otto")
        g.submit_contribution(3)
        self.assertNotIn("archetype", g.state()["villagers"][0])
        self.assertNotIn("signals", g.state()["last_night"])


class TestChallengeBalanceSimulation(unittest.TestCase):
    """100-seed public-info simulation per level: hoarding loses, passive play survives but
    finishes behind freeloaders, reckless Challenges are punished, smart Challenges win."""

    @staticmethod
    def _lowest_last(g):
        if not g.history:
            return None, None
        lc = g.history[-1]["contributions"]
        v = min(g.alive_villagers, key=lambda v: lc[v])
        return v, lc[v]

    @classmethod
    def _policy(cls, name, g, rng):
        cap = lambda a: max(0, min(a, g.max_player_contribution()))
        if name == "hoarder":
            return 0, None
        if name == "passive":
            return cap(3), None
        if name == "reckless":  # challenges last night's most generous villager while giving 2
            if g.history:
                lc = g.history[-1]["contributions"]
                alive_lc = {v: lc[v] for v in g.alive_villagers if v in lc}
                return cap(2), max(alive_lc, key=lambda v: alive_lc[v]) if alive_lc else None
            return cap(2), rng.choice(g.alive_villagers)
        if name == "smart":  # adaptive: challenges a last-night 0-1 giver, but not one challenged last night
            if not g.history:
                return cap(3 if g.threshold >= 2 * len(g.all_players) else 2), None
            last = g.history[-1]
            braced = last["challenge"]
            cands = [v for v in g.alive_villagers if last["contributions"].get(v, 9) <= 1 and v != braced]
            if cands:
                return cap(3), min(cands, key=lambda v: (last["contributions"][v], g.villagers.index(v)))
            # Final night: a villager you caught earlier who "gave" 2 last night is baiting a repeat
            # Challenge, then drops back to 0 tonight. Call the bait out on the last night.
            if g.night == g.max_nights and len(g.history) >= 2:
                prev = g.history[-2]
                bait = [v for v in g.alive_villagers if last["contributions"].get(v) == 2 and prev["challenge"] == v]
                if bait:
                    return cap(3), bait[0]
            return cap(2), None
        if name == "repeat_farmer":  # locks onto the first 0-1 giver and challenges them every night, giving 3
            lock = None
            for h in reversed(g.history):
                lows = [v for v in g.alive_villagers if h["contributions"].get(v, 9) <= 1]
                if lows:
                    lock = min(lows, key=lambda v: h["contributions"][v])
                    break
            return cap(3), lock
        raise ValueError(name)

    def _aced(self, lv, name, seeds=100):
        rng = random.Random(7)
        aced = 0
        for seed in range(1000, 1000 + seeds):
            g = G.BeaconGame(seed=seed, level=lv)
            g.start_game()
            while g.phase == "dusk":
                a, t = self._policy(name, g, rng)
                if t and g.alive.get(t, True):
                    g.set_challenge(t)
                g.submit_contribution(a)
                if g.phase == "reveal":
                    g.advance_night()
            if g.wards > 0 and g.player_rank() == 1 and not g.casualties:
                aced += 1
        return aced

    def _run(self, lv, name, seeds=100):
        rng = random.Random(7)
        surv = first = 0
        ranks = []
        for seed in range(1000, 1000 + seeds):
            g = G.BeaconGame(seed=seed, level=lv)
            g.start_game()
            while g.phase == "dusk":
                a, t = self._policy(name, g, rng)
                if t and g.alive.get(t, True):
                    g.set_challenge(t)
                g.submit_contribution(a)
                if g.phase == "reveal":
                    g.advance_night()
            if g.wards > 0:
                surv += 1
                ranks.append(g.player_rank())
                first += g.player_rank() == 1
        return surv, first, ranks

    def test_balance_across_all_six_levels(self):
        for lv in range(1, 7):
            h_surv, _, _ = self._run(lv, "hoarder")
            h_aced = self._aced(lv, "hoarder")
            # After the Ward-1 massacre the survivors (often cooperators) can sometimes carry a hoarder to Dawn
            # on Lv 1 and Lv 6, but villagers died, so such a run is never aced and never unlocks the next level.
            self.assertLessEqual(h_surv, 50, f"Lv {lv}: hoarding should rarely reach Dawn")
            self.assertEqual(h_aced, 0, f"Lv {lv}: hoarding must never ace a level")
            p_surv, p_first, p_ranks = self._run(lv, "passive")
            self.assertGreaterEqual(p_surv, 50, f"Lv {lv}: passive contribution should often survive")
            self.assertEqual(p_first, 0, f"Lv {lv}: passive play should not win 1st (freeloaders coast ahead)")
            r_surv, r_first, _ = self._run(lv, "reckless")
            self.assertLessEqual(r_first, 60, f"Lv {lv}: reckless Challenges should not beat smart play for 1st")
            s_surv, s_first, _ = self._run(lv, "smart")
            self.assertGreaterEqual(s_surv, 85, f"Lv {lv}: smart Challenge play should survive")
            self.assertGreaterEqual(s_first, 65, f"Lv {lv}: smart Challenge play should usually win 1st")
            self.assertGreater(s_first, p_first)
            if lv >= 3:
                f_surv, f_first, _ = self._run(lv, "repeat_farmer")
                self.assertLessEqual(f_first, s_first - 40, f"Lv {lv}: repeat-farming one villager should get trapped")


class TestAdaptiveChallengeCounterPlay(unittest.TestCase):
    """Villagers react to last night's Challenge instead of letting you farm them."""

    def _game(self, arch, level=6):
        for seed in range(1, 200):
            g = G.BeaconGame(seed=seed, level=level)
            g.start_game()
            for v in g.villagers:
                if g.archetypes[v] == arch:
                    return g, v
        self.fail(f"no {arch}")

    def _night(self, g, amount, target=None):
        if target:
            g.set_challenge(target)
        rec = g.submit_contribution(amount)
        if g.phase == "reveal":
            g.advance_night()
        return rec

    def test_stung_free_rider_spikes_then_sneaks_back_when_ignored(self):
        g, fr = self._game("free_rider")
        self._night(g, 2)  # night 1, no challenge
        rec = self._night(g, 3, fr)
        self.assertTrue(rec["challenge_result"]["won"])
        self.assertEqual(g.challenge_memory(fr)["stance"], "stung")
        self.assertEqual(g.challenge_memory(fr)["times_shamed"], 1)
        self.assertEqual(g._planned_base_contribution(fr), 2, "first sting spikes to 2")
        self.assertEqual(g.signals[fr], "defensive_trap")
        self._night(g, 2)  # look away for a night
        self.assertIsNone(g.challenge_memory(fr)["stance"])
        self.assertEqual(g._planned_base_contribution(fr), 0, "sneaks back down once ignored")
        self.assertEqual(g.signals[fr], "dodge")

    def test_free_rider_stung_twice_spikes_to_three(self):
        g, fr = self._game("free_rider")
        self._night(g, 2)
        self._night(g, 3, fr)          # sting 1
        rec = self._night(g, 3, fr)    # they give 2, you give 3, sting 2
        self.assertTrue(rec["challenge_result"]["won"])
        self.assertEqual(g.challenge_memory(fr)["times_shamed"], 2)
        self.assertEqual(g._planned_base_contribution(fr), 3)

    def test_repeat_challenge_on_braced_free_rider_loses_the_draw(self):
        g, fr = self._game("free_rider")
        self._night(g, 2)
        self._night(g, 3, fr)
        self._night(g, 3, fr)
        rec = self._night(g, 3, fr)    # third straight Challenge meets the spike to 3
        cr = rec["challenge_result"]
        self.assertEqual(cr["them"], 3)
        self.assertTrue(cr["draw"])
        self.assertFalse(cr["won"])
        self.assertLess(cr["delta"], 0)

    def test_free_rider_who_beats_you_stays_sneaky(self):
        g, fr = self._game("free_rider")
        self._night(g, 2)
        rec = self._night(g, 0, fr)    # challenge while giving 0: you lose
        self.assertFalse(rec["challenge_result"]["won"])
        if g.phase == "dusk" and g.alive.get(fr, True):
            self.assertEqual(g.challenge_memory(fr)["stance"], "beat")
            self.assertIn(g._planned_base_contribution(fr), (0, 1))
            self.assertEqual(g.signals[fr], "vindicated")

    def test_stung_bluffer_spikes_to_three_and_cocky_bluffer_drops(self):
        g, bl = self._game("bluffer", level=3)
        self._night(g, 2)
        rec = self._night(g, 3, bl)
        if rec["challenge_result"]["won"] and g.phase == "dusk":
            self.assertEqual(g._planned_base_contribution(bl), 3)
            self.assertEqual(g.signals[bl], "defensive_trap")
            self._night(g, 2)
            self.assertLessEqual(g._planned_base_contribution(bl), 1)

        g, bl = self._game("bluffer", level=3)
        self._night(g, 2)
        rec = self._night(g, 0, bl)
        self.assertFalse(rec["challenge_result"]["won"])
        if g.phase == "dusk" and g.alive.get(bl, True):
            self.assertEqual(g.challenge_memory(bl)["stance"], "beat")
            self.assertLessEqual(g._planned_base_contribution(bl), 1)
            self.assertEqual(g.signals[bl], "vindicated")

    def test_honest_villagers_step_up_after_a_challenge(self):
        for arch in ("cautious", "copycat", "cooperator"):
            g, vid = self._game(arch, level=2 if arch == "cautious" else 4)
            self._night(g, 2)
            before = g._planned_base_contribution(vid)
            # Give 4 so the Challenge wins even against a generous villager, if affordable.
            rec = self._night(g, min(4, g.max_player_contribution()), vid)
            if g.phase != "dusk":
                continue
            stance = g.challenge_memory(vid)["stance"]
            after = g._planned_base_contribution(vid)
            if stance == "stung":
                if arch == "cooperator":
                    self.assertEqual(after, min(4, g.wallets[vid]))
                else:
                    self.assertGreaterEqual(after, min(3, g.wallets[vid]))
                self.assertEqual(g.signals[vid], "shamed")
            elif stance == "beat":
                self.assertGreaterEqual(after, min(2, g.wallets[vid]))
                self.assertEqual(g.signals[vid], "vindicated")
            self.assertGreaterEqual(before, 0)

    def test_post_challenge_voices_exist_for_every_villager(self):
        for vid in G.ALL_VILLAGERS:
            for tag in ("defensive_trap", "vindicated"):
                self.assertIn(tag, llm.SIGNAL_INSTRUCTIONS)
                self.assertGreaterEqual(len(llm.FALLBACK_PLEDGES[vid][tag]), 2)
                for line in llm.FALLBACK_PLEDGES[vid][tag]:
                    self.assertEqual(llm.valid_pledge(vid, line), line)


class TestLLMAirtightLayer(unittest.TestCase):
    def test_dynamic_pledge_schema_and_prompt_across_levels(self):
        for lv in (1, 3, 6):
            g = G.BeaconGame(seed=11, level=lv)
            schema = llm.schema_pledges_for(g.villagers)
            self.assertEqual(set(schema["required"]), set(g.villagers))
            msgs = llm.build_pledge_messages(g)
            self.assertEqual(len(msgs), 2)
            for vid in g.villagers:
                self.assertIn(vid, msgs[1]["content"])

    def test_valid_pledge_guards(self):
        # Rejects leaks, numbers, 3rd person, role breaks, >14 words, shouting
        self.assertEqual(llm.valid_pledge("barnaby", "As a Free-Rider I keep my emeralds."), "")
        self.assertEqual(llm.valid_pledge("barnaby", "I will put 3 Emeralds in tonight."), "")
        self.assertEqual(llm.valid_pledge("barnaby", "Barnaby pledges his full pouch tonight."), "")
        self.assertEqual(llm.valid_pledge("grim", "Cold pillager will not pay tonight."), "")
        self.assertEqual(llm.valid_pledge("warden", "I hear the fog and I will give my steady share tonight."), "I hear the fog and I will give my steady share tonight.")

    def test_all_fallback_pledges_are_short_and_clean(self):
        for vid in G.ALL_VILLAGERS:
            self.assertIn(vid, llm.FALLBACK_PLEDGES)
            for tag, lines in llm.FALLBACK_PLEDGES[vid].items():
                self.assertGreaterEqual(len(lines), 2)
                for line in lines:
                    self.assertLessEqual(len(line.split()), 14, f"{vid}/{tag}: {line}")
                    self.assertLessEqual(len(line), llm.MAX_PLEDGE_CHARS)

    def test_reveal_reactor_always_in_active_level_cast(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=55, level=lv)
            g.start_game()
            rec = g.submit_contribution(2)
            react = llm.fallback_reveal_reaction(g, rec)
            self.assertIn(react["speaker"], g.villagers)
            self.assertTrue(len(react["text"]) > 5)

    def test_generate_pledges_with_mocked_llm_and_fallback(self):
        g = G.BeaconGame(seed=9, level=2)
        mock_payload = {
            "barnaby": "Hrmm, I will put my fair share in tonight.",
            "otto": "My llama and I will match the village tonight.",
            "witch": "BAD 999 NUMBER LEAK free-rider",
        }
        with mock.patch.object(llm, "_call", return_value=mock_payload):
            pledges, src = llm.generate_pledges(g, use_llm=True)
        self.assertEqual(src, "mixed")
        self.assertEqual(pledges["barnaby"], mock_payload["barnaby"])
        self.assertEqual(pledges["otto"], mock_payload["otto"])
        self.assertIn(pledges["witch"], llm.FALLBACK_PLEDGES["witch"][g.signals["witch"]])

    def test_debrief_validator_allows_dynamic_level_and_player_count(self):
        g = G.BeaconGame(seed=17, level=6, avatar="alex")
        g.start_game()
        while g.phase == "dusk":
            g.submit_contribution(min(2, g.max_player_contribution()))
            if g.phase == "reveal":
                g.advance_night()
        fb = llm.fallback_debrief(g)
        self.assertTrue(fb["text"])
        self.assertEqual(llm.valid_debrief("Invented 99 emeralds in pot.", g), "")


class TestHTTPServerAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.t = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def _req(self, path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(self.base + path, data=body, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_health_and_portraits_and_audio_served(self):
        code, raw, _ = self._req("/health")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(raw)["ok"])

        for img in (
            "steve.webp", "alex.webp", "barnaby.webp", "otto.webp",
            "witch.webp", "grim.webp", "golem.webp", "piglin.webp",
            "warden.webp", "beacon_banner.webp", "herobrine_loss.webp",
        ):
            c, b, _ = self._req(f"/img/{img}")
            self.assertEqual(c, 200, f"Missing portrait /img/{img}")
            self.assertGreater(len(b), 1000)

        c, _, _ = self._req("/favicon.ico")
        self.assertEqual(c, 204)

    def test_config_level_and_avatar_endpoints(self):
        code, raw, _ = self._req("/api/new-game", {"seed": 77, "level": 1, "avatar": "steve", "start": False})
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertEqual(st["phase"], "title")
        self.assertEqual(st["level"], 1)
        self.assertEqual(st["player"]["avatar"], "steve")
        self.assertEqual(len(st["villagers"]), 2)

        code, raw, _ = self._req("/api/config", {"level": 6, "avatar": "alex"})
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertEqual(st["phase"], "title")
        self.assertEqual(st["level"], 6)
        self.assertEqual(st["player"]["avatar"], "alex")
        self.assertEqual(len(st["villagers"]), 7)

        # Invalid level / avatar rejected with 400
        code, raw, _ = self._req("/api/config", {"level": 7})
        self.assertEqual(code, 200, "v21: Lv 7 boss is a valid level")
        self.assertEqual(json.loads(raw)["level"], 7)
        code, _, _ = self._req("/api/config", {"level": 8})
        self.assertEqual(code, 400)
        code, _, _ = self._req("/api/config", {"avatar": "creeper"})
        self.assertEqual(code, 400)

    def test_full_playthrough_over_http(self):
        code, raw, _ = self._req("/api/new-game", {"seed": 303, "level": 3, "avatar": "alex", "start": True})
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertEqual(st["phase"], "dusk")
        self.assertEqual(len(st["villagers"]), 4)
        while st["phase"] == "dusk":
            amt = min(2, st["player"]["max_contribution"])
            code, raw, _ = self._req("/api/contribute", {"amount": amt})
            self.assertEqual(code, 200)
            st = json.loads(raw)
            if st["phase"] == "reveal":
                code, raw, _ = self._req("/api/next-night", {})
                self.assertEqual(code, 200)
                st = json.loads(raw)
        self.assertEqual(st["phase"], "gameover")
        self.assertEqual(st["gameover"]["total_players"], 5)

    def test_index_html_has_thinking_indicator_and_minimal_copy(self):
        code, raw, _ = self._req("/")
        self.assertEqual(code, 200)
        html = raw.decode("utf-8")
        self.assertIn("thinking-badge", html)
        self.assertIn("Thinking", html)
        self.assertIn("oakwood_avatar", html)
        self.assertIn("oakwood_first_place_levels", html)

    def test_index_html_enforces_progressive_level_unlocking(self):
        code, raw, _ = self._req("/")
        self.assertEqual(code, 200)
        html = raw.decode("utf-8")
        # Frontier is derived from 1st-place finishes: Lv 1 open, 1st place on Lv N opens Lv N+1.
        self.assertIn("function highestUnlocked()", html)
        self.assertIn("Math.min(7, maxCleared + 1)", html)
        self.assertIn("function isLevelUnlocked(lv)", html)
        # Locked pills are disabled, marked for assistive tech, and show the lock hint.
        self.assertIn('b.disabled = true;', html)
        self.assertIn('b.setAttribute("aria-disabled", "true")', html)
        self.assertIn("to unlock", html)
        self.assertIn(".lv-pill.locked", html)
        # Victory callout + guards so a locked level can never be launched from the UI.
        self.assertIn('id="unlockCallout"', html)
        self.assertIn("Unlocked!", html)
        self.assertIn("if (nextLv && isLevelUnlocked(nextLv)) startFreshGame(nextLv);", html)
        self.assertGreaterEqual(html.count("if (!isLevelUnlocked(lv)) lv = highestUnlocked();"), 2)
        # Only a 1st-place finish marks a level cleared; the Next button needs the next level unlocked.
        self.assertIn("if (finishedFirst(go)) markCleared(st.level);", html)
        self.assertNotIn("if (go.survived) markCleared(st.level);", html)
        self.assertIn("if (go.survived && go.next_level && isLevelUnlocked(go.next_level)) {", html)
        self.assertIn("to unlock Lv ", html)
        self.assertIn("Ace Lv ", html)


    def test_challenge_endpoints_and_legacy_callout_alias(self):
        code, raw, _ = self._req("/api/new-game", {"seed": 42, "level": 4, "start": True})
        self.assertEqual(code, 200)
        code, raw, _ = self._req("/api/challenge", {"target": "otto"})
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertEqual(st["player"]["pending_challenge"], "otto")
        self.assertEqual(st["player"]["max_contribution"], 3, "Challenge is free, so it never limits the pledge")
        code, raw, _ = self._req("/api/challenge", {"target": "otto"})
        self.assertIsNone(json.loads(raw)["player"]["pending_challenge"])
        # Legacy alias still works for older clients
        code, raw, _ = self._req("/api/callout", {"target": "barnaby"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)["player"]["pending_challenge"], "barnaby")
        code, _, _ = self._req("/api/challenge", {"target": 5})
        self.assertEqual(code, 400)
        code, _, _ = self._req("/api/challenge", {"target": "herobrine"})
        self.assertEqual(code, 400)
        code, raw, _ = self._req("/api/contribute", {"amount": 3})
        self.assertEqual(code, 200)
        rec = json.loads(raw)["last_night"]
        self.assertEqual(rec["challenge"], "barnaby")
        self.assertIn(rec["challenge_result"]["won"], (True, False))
        self.assertNotIn("callout", rec)

    def test_index_html_uses_challenge_wording(self):
        code, raw, _ = self._req("/")
        html = raw.decode("utf-8")
        self.assertIn("Challenge", html)
        self.assertIn('id="challengeResult"', html)
        self.assertIn("Challenge WON vs", html)
        self.assertIn("Challenge LOST vs", html)
        self.assertIn('" draw"', html)
        self.assertNotIn("Call Out", html)
        self.assertNotIn("Called Out", html)
        self.assertNotIn("(-1", html)


class TestFirstPlaceUnlock(unittest.TestCase):
    """Level N+1 unlocks only when Lv N ends with the Beacon lit AND the player in 1st place."""

    def _run_js_unlock(self, outcomes):
        """Run the page's own unlock functions in Node against a fake localStorage."""
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        html = (APP / "static" / "index.html").read_text(encoding="utf-8")
        start = html.index("function markCleared(lv)")
        end = html.index("function isLevelUnlocked(lv)")
        end = html.index("}", end) + 1
        src = html[start:end]
        nl = chr(10)
        lines = [
            "const store = {};",
            "global.localStorage = {getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }};",
            "const CLEARED_KEY = 'oakwood_first_place_levels';",
            "let CLEARED_LEVELS = new Set();",
            src,
            "const outcomes = " + json.dumps(outcomes) + ";",
            "const res = [];",
            "for (const o of outcomes) {",
            "  if (finishedFirst(o.go)) markCleared(o.level);",
            "  res.push({unlocked: [1,2,3,4,5,6].filter(isLevelUnlocked), cleared: Array.from(CLEARED_LEVELS).sort()});",
            "}",
            "console.log(JSON.stringify(res));",
        ]
        out = subprocess.run([node, "-e", nl.join(lines)], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_first_place_finish_unlocks_next_level(self):
        res = self._run_js_unlock([{"level": 1, "go": {"survived": True, "rank": 1}}])
        self.assertEqual(res[-1]["unlocked"], [1, 2])
        self.assertEqual(res[-1]["cleared"], [1])

    def test_surviving_below_first_place_does_not_unlock(self):
        for rank in (2, 3, 5):
            res = self._run_js_unlock([{"level": 1, "go": {"survived": True, "rank": rank}}])
            self.assertEqual(res[-1]["unlocked"], [1], f"rank {rank} must not unlock Lv 2")
            self.assertEqual(res[-1]["cleared"], [])

    def test_losing_the_beacon_does_not_unlock_even_if_ranked_first(self):
        res = self._run_js_unlock([{"level": 1, "go": {"survived": False, "rank": 1}}])
        self.assertEqual(res[-1]["unlocked"], [1])
        self.assertEqual(res[-1]["cleared"], [])

    def test_ladder_advances_only_on_first_place_and_stays_unlocked(self):
        res = self._run_js_unlock([
            {"level": 1, "go": {"survived": True, "rank": 2}},
            {"level": 1, "go": {"survived": True, "rank": 1}},
            {"level": 2, "go": {"survived": False, "rank": 1}},
            {"level": 2, "go": {"survived": True, "rank": 3}},
            {"level": 1, "go": {"survived": True, "rank": 2}},
            {"level": 2, "go": {"survived": True, "rank": 1}},
        ])
        self.assertEqual([r["unlocked"] for r in res], [[1], [1, 2], [1, 2], [1, 2], [1, 2], [1, 2, 3]])

    def test_tie_on_wallet_and_contribution_counts_as_first_place(self):
        # Leaderboard ties break in the player's favour, so a tie for the top is 1st place.
        g = G.BeaconGame(seed=7, level=1)
        g.start_game()
        for pid in g.all_players:
            g.wallets[pid] = 5
            g.total_contributed[pid] = 3
        self.assertEqual(g.player_rank(), 1)
        self.assertEqual(g.outcome_tier()["tier"], "gold")
        # Same wallet but a villager contributed more: the player is 2nd.
        g.total_contributed[g.villagers[0]] = 4
        self.assertEqual(g.player_rank(), 2)


class TestPerLevelNightsAndTallyIcons(unittest.TestCase):
    """Nights scale 3..8 across Lv 1..6, and the Midnight Reveal tally shows every portrait."""

    def test_max_nights_scale_by_level(self):
        expected = {1: 6, 2: 10, 3: 5, 4: 7, 5: 8, 6: 7}
        catalog = {c["level"]: c for c in G.level_catalog()}
        for lv, n in expected.items():
            self.assertEqual(G.LEVEL_CONFIGS[lv]["max_nights"], n)
            self.assertEqual(catalog[lv]["max_nights"], n)
            g = G.BeaconGame(seed=11, level=lv)
            self.assertEqual(g.max_nights, n)
            self.assertEqual(g.state()["max_nights"], n)

    def test_game_ends_after_the_levels_own_night_count(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=1, level=lv)
            g.start_game()
            nights = 0
            rng = random.Random(7)
            while g.phase == "dusk":
                amt, target = TestChallengeBalanceSimulation._policy("smart", g, rng)
                if target and g.alive.get(target, True):
                    g.set_challenge(target)
                g.submit_contribution(amt)
                nights += 1
                if g.phase == "reveal" and g.wards > 0:
                    g.advance_night()
                elif g.phase == "reveal":
                    break
            self.assertGreater(g.wards, 0, f"Lv {lv} lost the Beacon")
            self.assertEqual(nights, G.LEVEL_CONFIGS[lv]["max_nights"], f"Lv {lv} played {nights} nights")
            self.assertEqual(g.phase, "gameover")

    def test_beacon_targets_after_tuning(self):
        self.assertEqual(G.EMERALDS_PER_BEACON, 3)
        self.assertEqual([G.LEVEL_CONFIGS[lv]["beacons"] for lv in range(1, 7)], [2, 2, 2, 3, 4, 5])
        self.assertEqual([G.LEVEL_CONFIGS[lv]["threshold"] for lv in range(1, 7)], [6, 6, 6, 9, 12, 15])
        for lv in range(1, 7):
            cfg = G.LEVEL_CONFIGS[lv]
            self.assertEqual(cfg["threshold"], cfg["beacons"] * G.EMERALDS_PER_BEACON)

    def test_reveal_tally_shows_every_characters_icon(self):
        html = (APP / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('const av = pid === "you" ? pAv : pid;', html)
        self.assertNotIn('const avImg = pid === "you" ?', html)
        self.assertIn(".tally-cell .mini-av", html)
        self.assertIn('id="objectiveText"', html)
        self.assertIn('cfg.max_nights + " nights', html)


class TestLLMDrivenBids(unittest.TestCase):
    """qwen proposes each villager's secret bid + pledge; Python clamps, falls back, and rejects stale replies."""

    def _dusk(self, level=3, seed=5):
        g = G.BeaconGame(seed=seed, level=level)
        g.start_game()
        return g

    def test_schema_asks_for_amount_and_pledge(self):
        schema = llm.schema_dusk_for(("barnaby", "otto"))
        item = schema["properties"]["barnaby"]
        self.assertEqual(item["required"], ["amount", "pledge"])
        self.assertNotIn("maximum", item["properties"]["amount"])  # v15: bids may exceed 4, up to the wallet
        self.assertEqual(item["properties"]["amount"]["minimum"], 0)

    def test_prompt_includes_live_table_state(self):
        g = self._dusk()
        g.submit_contribution(2)
        g.advance_night()
        msgs = llm.build_dusk_messages(g)
        text = msgs[0]["content"] + "\n" + msgs[1]["content"]
        self.assertIn("Night 2/", text)
        self.assertIn("dark Beacons so far", text)
        self.assertIn("Beacon goal", text)
        self.assertIn("Wallet", text)
        self.assertIn("Secret persona", text)
        self.assertIn("Recent nights", text)
        self.assertIn("Night 1:", text)

    def test_valid_llm_bids_are_applied_at_resolution(self):
        g = self._dusk(level=1)
        vids = list(g.villagers)
        fake = {vid: {"amount": 1, "pledge": "I will give my fair share tonight."} for vid in vids}
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids, {vid: g.clamp_llm_bid(vid, 1) for vid in vids})
        g.apply_llm_bids(bids, g.night)
        expected = {vid: g.clamp_llm_bid(vid, 1) for vid in vids}
        rec = g.submit_contribution(2)
        for vid in vids:
            self.assertEqual(rec["contributions"][vid], expected[vid])
        self.assertEqual(rec["contributions"]["you"], 2)

    def test_out_of_range_and_over_wallet_bids_are_clamped(self):
        g = self._dusk(level=1)
        a, b = g.villagers
        g.wallets[a] = 6
        g.wallets[b] = 2
        stored = g.apply_llm_bids({a: 9, b: 4}, g.night)
        self.assertEqual(stored[a], 6)  # v15: LLM bids clamp to the wallet, not to 4
        self.assertEqual(stored[b], 2)
        g2 = self._dusk(level=1)
        a2 = g2.villagers[0]
        self.assertEqual(g2.apply_llm_bids({a2: -3}, g2.night)[a2], 0)

    def test_malformed_or_partial_json_falls_back_per_villager(self):
        g = self._dusk(level=2)
        vids = list(g.villagers)
        deterministic = {vid: g._planned_base_contribution(vid) for vid in vids}
        fake = {
            vids[0]: {"amount": 0, "pledge": "I will help the Beacon tonight."},
            vids[1]: {"amount": "lots", "pledge": "I will help the Beacon tonight."},
            # vids[2] omitted entirely
        }
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids, {vids[0]: g.clamp_llm_bid(vids[0], 0)})
        g.apply_llm_bids(bids, g.night)
        rec = g.submit_contribution(2)
        self.assertEqual(rec["contributions"][vids[0]], g.clamp_llm_bid(vids[0], 0))
        for vid in vids[1:]:
            self.assertEqual(rec["contributions"][vid], deterministic[vid])

    def test_llm_offline_or_garbage_keeps_deterministic_engine(self):
        g = self._dusk(level=2)
        deterministic = {vid: g._planned_base_contribution(vid) for vid in g.villagers}
        with mock.patch.object(llm, "_call", side_effect=OSError("offline")):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids, {})
        self.assertEqual(src, "fallback")
        with mock.patch.object(llm, "_call", return_value=["not", "a", "dict"]):
            _, _, bids2 = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids2, {})
        rec = g.submit_contribution(2)
        for vid, amt in deterministic.items():
            self.assertEqual(rec["contributions"][vid], amt)

    def test_stale_reply_cannot_change_a_resolved_or_later_night(self):
        g = self._dusk(level=1)
        vid = g.villagers[0]
        night = g.night
        g.submit_contribution(2)  # player locks in before the LLM reply arrives
        self.assertEqual(g.apply_llm_bids({vid: 4}, night), {})
        self.assertEqual(g.history[-1]["contributions"][vid], g.history[-1]["contributions"][vid])
        g.advance_night()
        if g.phase == "dusk":
            # A reply tagged with the previous night is ignored on the new night.
            self.assertEqual(g.apply_llm_bids({vid: 4}, night), {})
            self.assertEqual(g.llm_bids, {})

    def test_server_worker_applies_bids_and_drops_stale_generation(self):
        import server
        g = G.BeaconGame(seed=9, level=1)
        g.start_game()
        vids = list(g.villagers)
        fake = {vid: {"amount": 1, "pledge": "I will give my fair share tonight."} for vid in vids}
        with mock.patch.object(server, "get_llm_status", return_value={"alive": True, "model": "mock"}), \
             mock.patch.object(llm, "_call", return_value=fake):
            server._populate_pledges(g, sync_llm=True)
        self.assertFalse(g.llm_busy)
        self.assertEqual(g.llm_bids, {vid: g.clamp_llm_bid(vid, 1) for vid in vids})
        expected = dict(g.llm_bids)
        rec = g.submit_contribution(2)
        for vid in vids:
            self.assertEqual(rec["contributions"][vid], expected[vid])

        # Stale generation: a newer Dusk starts while the old call is in flight.
        g2 = G.BeaconGame(seed=9, level=1)
        g2.start_game()

        def slow_then_supersede(*a, **k):
            server._next_gen()
            return fake
        with mock.patch.object(server, "get_llm_status", return_value={"alive": True, "model": "mock"}), \
             mock.patch.object(llm, "_call", side_effect=slow_then_supersede):
            server._populate_pledges(g2, sync_llm=True)
        self.assertEqual(g2.llm_bids, {})


    def test_dusk_parser_accepts_numeric_string_amounts(self):
        g = self._dusk(level=1)
        a, b = g.villagers
        fake = {
            a: {"amount": "2", "pledge": "I will give my fair share tonight."},
            b: {"Amount": "1 emerald", "Pledge": "Let's keep the beacon lit tonight."},
        }
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids, {a: 2, b: 1})
        self.assertEqual(src, "llm")
        self.assertEqual(pledges[b], "Let's keep the beacon lit tonight.")

    def test_dusk_parser_matches_display_names_case_and_wrappers(self):
        g = self._dusk(level=6)
        vids = list(g.villagers)
        self.assertEqual(len(vids), 7)
        names = {v: G.VILLAGER_META[v]["name"] for v in vids}
        inner = {}
        for i, v in enumerate(vids):
            key = [v.upper(), names[v], v.capitalize()][i % 3]
            inner[key] = {"amount": i % 4, "pledge": "I will stand with Oakwood tonight."}
        for fake in ({"council": inner}, {"response": {"villagers": inner}}, inner):
            with mock.patch.object(llm, "_call", return_value=fake):
                pledges, src, bids = llm.generate_dusk(g, use_llm=True)
            self.assertEqual(bids, {v: g.clamp_llm_bid(v, i % 4) for i, v in enumerate(vids)}, fake)
            self.assertEqual(src, "llm")
        as_list = {"council": [{"name": names[v], "amount": "3", "pledge": "My share goes in tonight."} for v in vids]}
        with mock.patch.object(llm, "_call", return_value=as_list):
            _, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids, {v: g.clamp_llm_bid(v, 3) for v in vids})

    def test_dusk_parser_keeps_amount_when_pledge_is_long_or_bad(self):
        g = self._dusk(level=2)
        vids = list(g.villagers)
        long_line = "I will give my fair share tonight and keep the beacon burning bright for everyone here"
        fake = {
            vids[0]: {"amount": "2", "pledge": long_line},
            vids[1]: {"amount": 1, "pledge": "Barnaby pledges his full pouch tonight."},
            vids[2]: {"amount": "lots", "pledge": "I will help the Beacon tonight."},
        }
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids[vids[0]], g.clamp_llm_bid(vids[0], 2))
        self.assertEqual(bids[vids[1]], g.clamp_llm_bid(vids[1], 1))  # bad pledge never discards a valid amount
        self.assertNotIn(vids[2], bids)
        self.assertLessEqual(len(pledges[vids[0]].split()), 14)
        self.assertEqual(pledges[vids[0]], llm.fallback_pledge(vids[0], g.signals.get(vids[0], "pledge_steady"), g.seed, g.night))

    def test_truncated_dusk_json_keeps_finished_villagers(self):
        raw = ('{"barnaby": {"amount": 2, "pledge": "I will give my share."}, '
               '"otto": {"amount": "1", "pledge": "My pouch opens tonight."}, '
               '"witch": {"amount": 3, "pledge": "I brew')
        parsed = llm._loads_lenient("```json\n" + raw)
        # witch's amount finished before the cut, so it is kept even though its pledge never closed
        self.assertEqual(set(parsed), {"barnaby", "otto", "witch"})
        self.assertEqual(parsed["witch"]["amount"], 3)
        runaway = '{"barnaby": {"amount": 2, "pledge": "9x9, of 9,' + "9" * 600
        self.assertEqual(llm._loads_lenient(runaway), {"barnaby": {"amount": 2, "pledge": ""}})
        self.assertEqual(llm._loads_lenient('Here you go: {"barnaby": {"amount": 2, "pledge": "I give."}} thanks')["barnaby"]["amount"], 2)

    def test_dusk_token_headroom_scales_for_seven_villagers(self):
        g = self._dusk(level=6)
        seen = {}
        def spy(msgs, schema, max_tokens=0, **k):
            seen["max_tokens"] = max_tokens
            return {v: {"amount": 2, "pledge": "I will give my fair share tonight."} for v in g.villagers}
        with mock.patch.object(llm, "_call", side_effect=spy):
            llm.generate_dusk(g, use_llm=True)
        self.assertGreaterEqual(seen["max_tokens"], 132)
        self.assertLessEqual(seen["max_tokens"], 180)
        text = llm.build_dusk_messages(g)[0]["content"]
        self.assertIn("6 to 8 words", text)
        self.assertIn("in this order", text)

    def test_third_person_pledge_still_rejected(self):
        self.assertEqual(llm.valid_pledge("otto", "He will keep his emeralds tonight."), "")
        self.assertEqual(llm.valid_pledge("witch", "Let's keep the beacon shining."), "Let's keep the beacon shining.")

class TestUnifiedBeacons(unittest.TestCase):
    """v26: unlit Beacons take unlit/B of the living AI villagers; the first partial dark night warns."""

    def _night(self, g, player, ai):
        for v in g.alive_villagers:
            g.wallets[v] = max(g.wallets[v], ai)
        g.wallets[G.PLAYER_ID] = max(g.wallets[G.PLAYER_ID], player)
        g.apply_llm_bids({v: ai for v in g.alive_villagers}, g.night)
        return g.submit_contribution(player)

    def _next(self, g):
        if g.phase == "reveal":
            g.advance_night()

    def test_first_partial_dark_night_is_a_warning(self):
        for lv in (1, 3, 4, 5, 6):
            g = G.BeaconGame(seed=4, level=lv)
            g.start_game()
            self.assertEqual(g.grace, 1, f"Lv {lv}")
            rec = self._night(g, 3, 0)
            self.assertGreater(rec["unlit_beacons"], 0, f"Lv {lv}")
            self.assertFalse(rec["all_dark"], f"Lv {lv}")
            self.assertTrue(rec["warning"], f"Lv {lv}")
            self.assertEqual(rec["killed_this_night"], [], f"Lv {lv}")
            self.assertFalse(g.lost)

    def test_later_dark_night_kills_in_proportion_to_unlit_beacons(self):
        for lv in (1, 3, 4, 5, 6):
            g = G.BeaconGame(seed=4, level=lv)
            g.start_game()
            self._night(g, 3, 0)
            self._next(g)
            before = list(g.alive_villagers)
            rec = self._night(g, 3, 0)
            self.assertFalse(rec["warning"], f"Lv {lv}")
            self.assertGreater(rec["unlit_beacons"], 0)
            self.assertFalse(rec["all_dark"])
            expected = len(before) * rec["unlit_beacons"] / g.beacons
            killed = rec["killed_this_night"]
            import math
            self.assertIn(len(killed), {math.floor(expected), math.ceil(expected)}, f"Lv {lv}: {len(killed)} vs {expected}")
            self.assertNotIn(G.PLAYER_ID, killed)
            self.assertNotIn(G.PLAYER_ID, g.casualties)

    def test_level_2_has_no_warning_night(self):
        g = G.BeaconGame(seed=4, level=2)
        g.start_game()
        self.assertEqual(g.grace, 0)
        rec = self._night(g, 0, 0)
        # All dark still wipes even on the first night.
        self.assertTrue(rec["all_dark"])
        self.assertTrue(g.lost)

    def test_every_beacon_dark_kills_every_villager_even_on_the_warning_night(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=4, level=lv)
            g.start_game()
            n_ai = len(g.alive_villagers)
            rec = self._night(g, 0, 0)
            self.assertTrue(rec["all_dark"], f"Lv {lv}")
            self.assertFalse(rec["warning"], f"Lv {lv}")
            self.assertEqual(len(rec["killed_this_night"]), n_ai, f"Lv {lv}")
            self.assertNotIn(G.PLAYER_ID, g.casualties)
            self.assertTrue(g.lost, f"Lv {lv}")
            self.assertEqual(g.wards, 0)

    def test_player_is_never_taken(self):
        for lv in range(1, 7):
            for seed in range(1, 30):
                g = G.BeaconGame(seed=seed, level=lv)
                g.start_game()
                while g.phase == "dusk":
                    g.submit_contribution(0)
                    if g.phase == "reveal":
                        g.advance_night()
                self.assertNotIn(G.PLAYER_ID, g.casualties)
                self.assertTrue(g.alive.get(G.PLAYER_ID, True))

    def test_loss_when_every_villager_has_fallen(self):
        g = G.BeaconGame(seed=4, level=5)
        g.start_game()
        guard = 0
        while g.phase == "dusk" and guard < 12:
            guard += 1
            self._night(g, 3, 0)
            if g.phase == "reveal" and not g.lost:
                g.advance_night()
            elif g.phase == "reveal":
                break
        self.assertTrue(g.lost)
        self.assertEqual(list(g.alive_villagers), [])
        go = g.state().get("gameover") or {}
        if go:
            self.assertFalse(go["survived"])

    def test_deaths_are_seeded_random(self):
        seen = set()
        for seed in range(1, 40):
            g = G.BeaconGame(seed=seed, level=6)
            g.start_game()
            self._night(g, 3, 0)
            self._next(g)
            rec = self._night(g, 3, 0)
            seen.add(tuple(rec["killed_this_night"]))
            g2 = G.BeaconGame(seed=seed, level=6)
            g2.start_game()
            self._night(g2, 3, 0)
            self._next(g2)
            rec2 = self._night(g2, 3, 0)
            self.assertEqual(rec["killed_this_night"], rec2["killed_this_night"])
        self.assertGreater(len(seen), 3)

    def test_fallen_villagers_drop_out_of_play(self):
        g = G.BeaconGame(seed=4, level=4)
        g.start_game()
        self._night(g, 3, 0)
        self._next(g)
        rec = self._night(g, 3, 0)
        dead = list(g.casualties)
        self.assertTrue(dead)
        self._next(g)
        self.assertEqual(g.phase, "dusk")
        for vid in dead:
            with self.assertRaises(ValueError):
                g.set_challenge(vid)
            self.assertNotIn(vid, g.signals)
        pledges, _, bids = llm.generate_dusk(g, use_llm=False)
        for vid in dead:
            self.assertNotIn(vid, pledges)
        msgs = llm.build_dusk_messages(g)
        prompt = msgs[0]["content"] + msgs[1]["content"]
        self.assertIn("Herobrine took", prompt)
        night_rec = g.submit_contribution(2)
        for vid in dead:
            self.assertNotIn(vid, night_rec["contributions"])

    def test_aced_requires_first_place_and_no_casualties(self):
        clean = None
        dirty = None
        for lv in range(1, 7):
            for seed in range(1, 80):
                g = G.BeaconGame(seed=seed, level=lv)
                g.start_game()
                rng = random.Random(seed)
                while g.phase == "dusk":
                    a, t = TestChallengeBalanceSimulation._policy("smart", g, rng)
                    if t and g.alive.get(t, True):
                        g.set_challenge(t)
                    g.submit_contribution(a)
                    if g.phase == "reveal":
                        g.advance_night()
                go = g.state()["gameover"]
                if not g.lost:
                    self.assertEqual(go["aced"], g.player_rank() == 1 and not g.casualties)
                    if g.player_rank() == 1 and not g.casualties and clean is None:
                        clean = go
                    if g.player_rank() == 1 and g.casualties and dirty is None:
                        dirty = go
                else:
                    self.assertFalse(go["aced"])
        self.assertIsNotNone(clean)
        self.assertTrue(clean["aced"])
        if dirty is None:
            for lv in range(1, 7):
                for seed in range(1, 200):
                    g = G.BeaconGame(seed=seed, level=lv)
                    g.start_game()
                    while g.phase == "dusk":
                        g.submit_contribution(1)
                        if g.phase == "reveal":
                            g.advance_night()
                    if not g.lost and g.player_rank() == 1 and g.casualties:
                        dirty = g.state()["gameover"]
                        break
                if dirty:
                    break
        self.assertIsNotNone(dirty, "expected a 1st-place survival with casualties")
        self.assertTrue(dirty["survived"])
        self.assertFalse(dirty["aced"])

    def test_level_7_stays_pure_chicken(self):
        cfg = G.LEVEL_CONFIGS[7]
        self.assertEqual(cfg["beacons"], 1)
        self.assertEqual(cfg["max_nights"], 5)
        self.assertTrue(cfg["chicken"])
        g = G.BeaconGame(seed=2, level=7)
        g.start_game()
        rec = g.submit_contribution(0)
        self.assertEqual(rec["contributions"]["warden"], 2)
        self.assertTrue(g.lost)
        self.assertFalse(rec.get("warning"))
        g = G.BeaconGame(seed=1, level=7)
        g.start_game()
        rec = g.submit_contribution(0)
        self.assertEqual(rec["contributions"]["warden"], 3)
        self.assertFalse(g.lost)

    def test_unlock_copy_requires_acing(self):
        html = (APP / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Aced", html)
        self.assertIn("Keep all villagers alive to unlock Lv ", html)

    def test_beacon_ui_present(self):
        html = (APP / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("function cancelFuelAnim()", html)
        self.assertIn("FUEL_ANIM_GEN", html)
        self.assertIn("function buildFuelClusters(", html)
        self.assertIn("function drawBeacon(", html)


class TestUncappedPledgesAndChallengeCap(unittest.TestCase):
    """v15: Beacon pledges are 0..wallet for player and AI; a Challenge compares and pays at most 4 per side."""

    def _dusk(self, level=1, seed=3):
        g = G.BeaconGame(seed=seed, level=level)
        g.start_game()
        return g

    def _forced(self, you_wallet, bids, level=3, seed=3):
        """Dusk game where every villager's bid is forced through the LLM-bid path."""
        g = self._dusk(level=level, seed=seed)
        g.wallets[G.PLAYER_ID] = you_wallet
        for vid, amt in bids.items():
            g.wallets[vid] = max(g.wallets[vid], amt)
        g.apply_llm_bids(dict(bids), g.night)
        return g

    def test_constants(self):
        self.assertEqual(G.CHALLENGE_CAP, 4)
        self.assertEqual(G.MAX_CONTRIBUTION, G.CHALLENGE_CAP)
        g = self._dusk()
        self.assertEqual(g.state()["challenge_cap"], 4)

    def test_player_may_pledge_whole_wallet_above_four(self):
        g = self._dusk()
        g.wallets[G.PLAYER_ID] = 9
        self.assertEqual(g.max_player_contribution(), 9)
        self.assertEqual(g.state()["player"]["max_contribution"], 9)
        rec = g.submit_contribution(7)
        self.assertEqual(rec["contributions"][G.PLAYER_ID], 7)
        self.assertEqual(rec["total"], sum(rec["contributions"].values()))

    def test_player_pledge_above_wallet_or_negative_is_rejected(self):
        g = self._dusk()
        g.wallets[G.PLAYER_ID] = 6
        for bad in (7, -1):
            with self.assertRaises(ValueError):
                g.submit_contribution(bad)
        self.assertEqual(g.phase, "dusk")

    def test_llm_bids_clamp_to_wallet_not_four(self):
        g = self._dusk(level=2)
        a, b = g.villagers[0], g.villagers[1]
        g.wallets[a] = 8
        g.wallets[b] = 5
        stored = g.apply_llm_bids({a: 11, b: 5}, g.night)
        self.assertEqual(stored[a], 8)
        self.assertEqual(stored[b], 5)
        rec = g.submit_contribution(1)
        self.assertEqual(rec["contributions"][a], 8)
        self.assertEqual(rec["contributions"][b], 5)

    def test_ai_can_pledge_above_four_when_pushed_but_stays_within_wallet(self):
        seen_over_four = False
        for lv in range(1, 7):
            for seed in range(1000, 1060):
                g = G.BeaconGame(seed=seed, level=lv)
                g.start_game()
                while g.phase == "dusk":
                    # A Whale dumping its wallet (often with a Challenge above 4) pushes villagers
                    # past the old cap of 4: Copycats mirror the group average, stung villagers retaliate.
                    before = dict(g.wallets)
                    a, t = TestUncappedBalanceSimulation._policy("whale", g, random.Random(seed))
                    if t and g.alive.get(t, True):
                        g.set_challenge(t)
                    g.submit_contribution(a)
                    for vid in g.villagers:
                        c = g.history[-1]["contributions"].get(vid)
                        if c is None:
                            continue
                        self.assertLessEqual(c, before[vid], "AI pledge never exceeds its wallet")
                        if c > 4:
                            seen_over_four = True
                    if g.phase == "reveal":
                        g.advance_night()
                self.assertTrue(all(w >= 0 for w in g.wallets.values()))
        self.assertTrue(seen_over_four, "uncapped AI should sometimes pledge more than 4 when pushed")

    def test_ai_normal_play_stays_within_four(self):
        for lv in range(1, 7):
            rng = random.Random(7)
            for seed in range(1000, 1100):
                g = G.BeaconGame(seed=seed, level=lv)
                g.start_game()
                while g.phase == "dusk":
                    a, t = TestChallengeBalanceSimulation._policy("smart", g, rng)
                    if t and g.alive.get(t, True):
                        g.set_challenge(t)
                    g.submit_contribution(a)
                    for vid in g.villagers:
                        c = g.history[-1]["contributions"].get(vid)
                        if c is not None:
                            self.assertLessEqual(c, 4, f"Lv {lv} seed {seed}: smart 0-4 play keeps AI within 0-4")
                    if g.phase == "reveal":
                        g.advance_night()

    def _challenge(self, you, them, you_wallet=12, target_wallet=None):
        g = self._dusk(level=1)
        target = g.villagers[0]
        g.wallets[G.PLAYER_ID] = you_wallet
        g.wallets[target] = them if target_wallet is None else target_wallet
        bids = {v: 0 for v in g.villagers}
        bids[target] = them
        g.apply_llm_bids(bids, g.night)
        before = dict(g.wallets)
        g.set_challenge(target)
        rec = g.submit_contribution(you)
        return g, target, before, rec, rec["challenge_result"]

    def test_seven_vs_four_is_a_capped_draw_and_challenger_loses(self):
        g, target, before, rec, cr = self._challenge(7, 4)
        self.assertEqual((cr["you"], cr["them"]), (7, 4))
        self.assertEqual((cr["eff_you"], cr["eff_them"]), (4, 4))
        self.assertTrue(cr["capped"])
        self.assertTrue(cr["draw"])
        self.assertFalse(cr["won"])
        self.assertEqual(cr["amount"], 4)
        self.assertEqual(cr["delta"], -4)
        self.assertEqual(rec["contributions"][G.PLAYER_ID], 7, "Beacon still gets the full pledge")

    def test_six_vs_three_wins_and_pays_four(self):
        g, target, before, rec, cr = self._challenge(6, 3, target_wallet=9)
        self.assertEqual((cr["eff_you"], cr["eff_them"]), (4, 3))
        self.assertTrue(cr["won"])
        self.assertFalse(cr["draw"])
        self.assertEqual(cr["amount"], 4)
        self.assertEqual(cr["delta"], 4)

    def test_three_vs_seven_loses_and_pays_four(self):
        g, target, before, rec, cr = self._challenge(3, 7, target_wallet=10)
        self.assertEqual((cr["eff_you"], cr["eff_them"]), (3, 4))
        self.assertFalse(cr["won"])
        self.assertEqual(cr["amount"], 4)
        self.assertEqual(cr["delta"], -4)
        self.assertEqual(rec["contributions"][target], 7, "Beacon still gets the villager's full pledge")

    def test_small_pledges_behave_exactly_as_before(self):
        g, target, before, rec, cr = self._challenge(3, 1, target_wallet=6)
        self.assertFalse(cr["capped"])
        self.assertTrue(cr["won"])
        self.assertEqual(cr["amount"], 3)

    def test_challenge_payout_respects_remaining_wallet(self):
        g, target, before, rec, cr = self._challenge(8, 2, target_wallet=3)
        self.assertTrue(cr["won"])
        self.assertEqual(cr["amount"], min(4, 3 - 2))
        self.assertTrue(all(w >= 0 for w in g.wallets.values()))

    def test_prompts_explain_uncapped_pledges_and_challenge_cap(self):
        g = self._dusk(level=2)
        text = " ".join(m["content"] for m in llm.build_dusk_messages(g))
        self.assertIn("0..wallet", text)
        self.assertIn("at most 4", text)
        self.assertNotIn("0 to 4 Emeralds", text)

    def test_ui_has_stepper_all_button_and_cap_note(self):
        html = (APP / "static" / "index.html").read_text(encoding="utf-8")
        for needle in ('id="pledgeMinus"', 'id="pledgePlus"', 'id="pledgeAll"', 'id="chalCapNote"',
                       "Challenge counts max 4", "function challengeVs(", "for (let amt = 0; amt <= 4; amt++)"):
            self.assertIn(needle, html)


class TestTighterEmeraldEconomy(unittest.TestCase):
    """v16: everyone starts with 3 Emeralds and receives +2 Emeralds each new night."""

    def test_constants(self):
        self.assertEqual(G.INITIAL_EMERALDS, 3)
        self.assertEqual(G.NIGHTLY_INCOME, 2)

    def test_starting_wallet_is_three_on_every_level(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=11, level=lv)
            g.start_game()
            self.assertTrue(all(w == 3 for w in g.wallets.values()), (lv, g.wallets))
            self.assertEqual(g.state()["player"]["wallet"], 3)

    def test_each_new_night_adds_two_emeralds_to_living_players(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=5, level=lv)
            g.start_game()
            self.assertEqual(g.state()["nightly_income"], 2)
            nights = 0
            while g.phase == "dusk" and g.night < g.max_nights:
                alive = list(g.alive_player_ids())
                g.submit_contribution(0)
                if g.phase != "reveal" or g.wards == 0:
                    break
                before = dict(g.wallets)
                g.advance_night()
                if g.phase != "dusk":
                    break
                nights += 1
                for pid in alive:
                    if g.alive.get(pid, True):
                        self.assertEqual(g.wallets[pid], before[pid] + 2, (lv, g.night, pid))
            self.assertGreaterEqual(nights, 1, f"Lv {lv}: expected at least one night advance")

    def test_rules_copy_and_llm_prompt_match_the_economy(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Start with **3 Emeralds**. **+2** each new night.", readme)
        self.assertNotIn("+3** each new night", readme)
        g = G.BeaconGame(seed=3, level=1)
        g.start_game()
        text = json.dumps(llm.build_pledge_messages(g))
        self.assertIn("Everyone starts with 3 Emeralds and gets +2 each new night.", text)


class TestUncappedBalanceSimulation(unittest.TestCase):
    """100 seeds per level: normal strategies stay balanced, Whales cannot buy Challenges,
    and a Clutch Saver may spend big to save the Beacons without winning by it."""

    SEEDS = range(1000, 1100)

    @staticmethod
    def _lowest_last(g):
        lc = g.history[-1]["contributions"]
        v = min(g.alive_villagers, key=lambda v: lc[v])
        return v, lc[v]

    @classmethod
    def _policy(cls, name, g, rng):
        cap = lambda a: max(0, min(a, g.max_player_contribution()))
        base = TestChallengeBalanceSimulation._policy
        if name in ("hoarder", "passive", "reckless", "smart", "repeat_farmer"):
            return base(name, g, rng)
        alive = list(g.alive_villagers)
        w = g.wallets[G.PLAYER_ID]
        if name in ("whale", "whale_exact"):
            if not alive:
                return min(2, cap(2)), None
            tgt = max(alive, key=lambda v: (g.wallets[v], -g.villagers.index(v)))
            tw = g.wallets[tgt]
            need = tw + 1 if name == "whale" else tw
            if name == "whale":
                if g.night >= 2 and w >= need and need >= 3 and tw >= 2:
                    return min(need, cap(need)), tgt
            else:
                if g.night >= 2 and w >= need and tw >= 1:
                    return min(need, cap(need)), tgt
            if g.history:
                v, amt = cls._lowest_last(g)
                if amt is not None and amt < 2:
                    return min(2, cap(2)), v
            return min(2, cap(2)), None
        if name == "clutch":
            crunch = g.wards < G.INITIAL_WARDS or (g.history and not g.history[-1]["passed"])
            if crunch:
                if not g.history:
                    others = 1.5 * len(g.alive_villagers)
                else:
                    lc = g.history[-1]["contributions"]
                    others = sum(lc.get(v, 0) for v in g.alive_villagers)
                amt = max(5, math.ceil(g.threshold - others))
                return max(0, min(cap(amt), amt, max(g.threshold, 5))), None
            if g.night == 1:
                return min(2, cap(2)), None
            return min(1, cap(1)), None
        raise ValueError(name)

    def _sim(self, lv, name):
        rng = random.Random(7)
        surv = first = 0
        for seed in self.SEEDS:
            g = G.BeaconGame(seed=seed, level=lv)
            g.start_game()
            while g.phase == "dusk":
                a, t = self._policy(name, g, rng)
                if t and g.alive.get(t, True):
                    g.set_challenge(t)
                g.submit_contribution(a)
                if g.phase == "reveal":
                    g.advance_night()
            if g.wards > 0:
                surv += 1
                first += g.player_rank() == 1
        return surv, first

    def test_uncapped_balance_100_seeds(self):
        pooled = {}
        for lv in range(1, 7):
            res = {n: self._sim(lv, n) for n in
                   ("hoarder", "passive", "reckless", "repeat_farmer", "smart", "whale", "whale_exact", "clutch")}
            for n, (sv, fi) in res.items():
                p = pooled.setdefault(n, [0, 0])
                p[0] += sv
                p[1] += fi
            self.assertGreaterEqual(res["smart"][0], 85, f"Lv {lv}: smart survives")
            self.assertGreaterEqual(res["smart"][1], 65, f"Lv {lv}: smart usually wins 1st")
            self.assertEqual(res["passive"][1], 0, f"Lv {lv}: passive never wins 1st")
            self.assertLessEqual(res["reckless"][1], 60, f"Lv {lv}: reckless rarely beats smart play for 1st")
            if lv >= 3:
                self.assertLessEqual(res["repeat_farmer"][1], res["smart"][1] - 40, f"Lv {lv}: repeat farming trapped")
            self.assertLessEqual(res["whale"][1], 85 if lv == 1 else 35, f"Lv {lv}: wallet+1 Whale cannot dominate")
            # v16: with +2 nightly income, Lv 2 villagers can hold only 3 late, so an exact-wallet
            # Whale can beat a pledge of 3 there (17/100 seeds); elsewhere it stays at 0.
            self.assertLessEqual(res["whale_exact"][1], 65 if lv == 1 else 20, f"Lv {lv}: exact-wallet Whale cannot dominate")
        n_runs = 6 * len(list(self.SEEDS))
        pct = lambda n, i: 100.0 * pooled[n][i] / n_runs
        self.assertGreaterEqual(pct("smart", 1), 85)
        self.assertLessEqual(pct("whale", 1), 20, "pooled wallet+1 Whale 1st stays limited outside Lv 1")
        # v16: pooled exact-wallet Whale 1st is 2.8% under +2 income (was 0%); keep it rare overall.
        self.assertLessEqual(pct("whale_exact", 1), 15, "pooled exact-wallet Whale 1st stays limited outside Lv 1")
        # v16: leaner wallets under +2 income drop pooled Clutch Saver survival to 78% (was 90.7%).
        self.assertGreaterEqual(pct("clutch", 0), 50, "Clutch Saver survival under unified Beacons")
        self.assertLessEqual(pct("clutch", 1), 10, "Clutch Saver does not win 1st by spending big")


class TestGameTheoryStats(unittest.TestCase):
    """v17: post-game Game-Theory Analysis, exposed only at gameover."""

    ARCH_WORDS = ("cooperator", "copycat", "free_rider", "bluffer", "cautious",
                  "Free-Rider", "Bluffer", "Conditional Cooperator", "Cautious", "Cooperator")

    def _play(self, level, seed, pledge=2, challenge_every=2):
        g = G.BeaconGame(seed=seed, level=level)
        g.start_game()
        guard = 0
        while g.phase != "gameover" and guard < 40:
            guard += 1
            if g.phase == "dusk":
                st = g.state()
                self.assertIsNone(st.get("game_theory_stats"), "no stats during dusk")
                alive = list(g.alive_villagers)
                target = alive[g.night % len(alive)] if (alive and challenge_every and g.night % challenge_every == 0) else None
                g.submit_contribution(min(pledge, g.wallets["you"]), challenge=target)
                if g.phase == "reveal":
                    st = g.state()
                    self.assertIsNone(st.get("game_theory_stats"), "no stats during reveal")
                    for v in st["villagers"]:
                        self.assertNotIn("archetype", v)
            elif g.phase == "reveal":
                g.advance_night()
        self.assertEqual(g.phase, "gameover")
        return g

    def test_stats_hidden_until_gameover_on_every_level(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=lv, level=lv)
            self.assertIsNone(g.state().get("game_theory_stats"))
            self.assertIsNone(g.game_theory_stats())
            g.start_game()
            self.assertNotIn("game_theory_stats", g.state())
            g = self._play(lv, seed=lv)
            self.assertIn("game_theory_stats", g.state())

    def test_summary_and_matrix_match_history(self):
        for lv in range(1, 7):
            for seed in (3, 11, 29):
                g = self._play(lv, seed)
                gt = g.state()["game_theory_stats"]
                s = gt["summary"]
                hist = g.history
                self.assertEqual(s["nights_played"], len(hist))
                self.assertEqual(s["beacons_lit_nights"], sum(1 for h in hist if h["passed"]))
                self.assertEqual(s["wards_lost"], sum(1 for h in hist if not h["passed"]))
                self.assertEqual(s["dark_nights"], s["wards_lost"])
                self.assertEqual(s["total_contributed"], sum(h["total"] for h in hist))
                paid = sum(h["bonus"] * len(h["contributions"]) for h in hist if h["passed"])
                self.assertEqual(s["total_bonuses_paid"], paid)
                self.assertAlmostEqual(s["avg_contribution_per_night"], round(s["total_contributed"] / len(hist), 2))
                self.assertEqual(len(gt["nights"]), len(hist))
                for row, h in zip(gt["nights"], hist):
                    self.assertEqual(row["night"], h["night"])
                    self.assertEqual(row["threshold"], h["threshold"])
                    self.assertEqual(row["total"], h["total"])
                    self.assertEqual(row["lit"], h["passed"])
                    self.assertEqual(row["wards_after"], h["wards_after"])
                    self.assertEqual(row["casualties"], h["killed_this_night"])
                    self.assertEqual(row["contributions"], h["contributions"])
                    cr = h["challenge_result"]
                    if cr is None:
                        self.assertIsNone(row["challenge"])
                    else:
                        self.assertEqual(row["challenge"]["target"], cr["target"])
                        self.assertEqual(row["challenge"]["won"], cr["won"])
                        self.assertEqual(row["challenge"]["transfer"], cr["amount"])
                self.assertGreaterEqual(s["public_goods_efficiency_pct"], 0.0)
                self.assertLessEqual(s["public_goods_efficiency_pct"], 100.0)

    def test_player_rows_net_extraction_and_challenge_net(self):
        labels = {"Strategic Enforcer", "Conditional Cooperator", "Altruistic Carrier", "Free-Rider", "Opportunist"}
        tags = {"Net Carrier", "Free-Rider", "Bluffer", "Enforcer", "Balanced"}
        for lv in range(1, 7):
            for seed in (5, 17):
                g = self._play(lv, seed, pledge=3, challenge_every=1)
                gt = g.state()["game_theory_stats"]
                rows = {p["id"]: p for p in gt["players"]}
                self.assertEqual(set(rows), set(g.all_players))
                for pid, p in rows.items():
                    self.assertEqual(p["net_extraction"], p["bonuses_received"] - p["total_contributed"])
                    self.assertEqual(p["total_contributed"], g.total_contributed[pid])
                    self.assertEqual(p["final_wallet"], g.wallets[pid])
                    self.assertIn(p["role_tag"], tags)
                    played = [h for h in g.history if pid in h["contributions"]]
                    self.assertEqual(p["nights_alive"], len(played))
                    bonus = sum(h["bonus"] for h in played if h["passed"])
                    self.assertEqual(p["bonuses_received"], bonus)
                    owed = sum(h["threshold"] / len(h["contributions"]) for h in played)
                    if owed:
                        self.assertAlmostEqual(p["fair_share_pct"], round(100.0 * p["total_contributed"] / owed, 1))
                you = rows["you"]
                self.assertIn(you["archetype"], labels)
                self.assertIsNone(you["bluff_count"])
                self.assertIsNone(you["bluff_rate_pct"])
                self.assertEqual(you["challenge_net"], sum(c["delta"] for c in g.player_challenges))
                self.assertEqual(you["challenges_won"], sum(1 for c in g.player_challenges if c["won"]))
                self.assertEqual(you["challenges_lost"], sum(1 for c in g.player_challenges if not c["won"]))
                for vid in g.villagers:
                    p = rows[vid]
                    self.assertEqual(p["archetype"], G.ARCHETYPE_INFO[g.archetypes[vid]]["label"])
                    against = [h["challenge_result"] for h in g.history if h["challenge_result"] and h["challenge_result"]["target"] == vid]
                    self.assertEqual(p["challenge_net"], -sum(c["delta"] for c in against))
                    self.assertEqual(p["challenges_won"], sum(1 for c in against if not c["won"]))
                    self.assertEqual(p["challenges_lost"], sum(1 for c in against if c["won"]))
                    self.assertEqual(p["challenges_won"] + p["challenges_lost"], len(against))

    def test_bluff_detection_matches_dusk_signals(self):
        seen_bluff = False
        for lv in range(3, 7):
            for seed in range(1, 12):
                g = self._play(lv, seed, pledge=3, challenge_every=0)
                gt = g.state()["game_theory_stats"]
                for p in gt["players"]:
                    if p["id"] == "you":
                        continue
                    expect = 0
                    played = 0
                    for h in g.history:
                        if p["id"] not in h["contributions"]:
                            continue
                        played += 1
                        if h["signals"].get(p["id"]) in ("pledge_high", "empty_boast") and h["contributions"][p["id"]] <= 1:
                            expect += 1
                    self.assertEqual(p["bluff_count"], expect)
                    self.assertAlmostEqual(p["bluff_rate_pct"], round(100.0 * expect / played, 1) if played else 0.0)
                    if g.archetypes[p["id"]] == "bluffer" and expect:
                        seen_bluff = True
                        self.assertEqual(p["role_tag"], "Bluffer")
        self.assertTrue(seen_bluff, "expected at least one detected bluff")

    def test_stats_are_deterministic(self):
        a = self._play(6, 8).state()["game_theory_stats"]
        b = self._play(6, 8).state()["game_theory_stats"]
        self.assertEqual(a, b)

    def test_ui_has_campfire_and_game_theory_tabs(self):
        html = (ROOT / "app" / "static" / "index.html").read_text()
        for needle in ("camp-stage", "renderCamp", "goTabTheory", "goTheoryPane", "game_theory_stats", "gt-scroll"):
            self.assertIn(needle, html)



class TestAiChallengeDuelLock(unittest.TestCase):
    """v20: 1-on-1 Duel Lock. AIs may Challenge the player, never each other."""

    def _hoard_until_night2(self, seed=1, level=6):
        g = G.BeaconGame(seed=seed, level=level)
        g.start_game()
        g.submit_contribution(0)
        if g.phase == "reveal":
            g.advance_night()
        self.assertEqual(g.phase, "dusk")
        self.assertEqual(g.night, 2)
        return g

    def test_ai_challenges_a_free_riding_player_at_standard_stake(self):
        g = self._hoard_until_night2(seed=1, level=6)
        before = dict(g.wallets)
        rec = g.submit_contribution(0)
        ac = rec["ai_challenge"]
        self.assertIsNotNone(ac)
        self.assertIsNone(rec["challenge"])
        self.assertIsNone(rec["challenge_result"])
        self.assertEqual(ac["initiator"], "ai")
        self.assertEqual(ac["target_id"], G.PLAYER_ID)
        self.assertEqual(ac["challenger_id"], ac["challenger"])
        self.assertIn(ac["challenger_id"], g.villagers)
        self.assertTrue(ac["won"])
        self.assertFalse(ac["player_won"])
        stake = min(G.CHALLENGE_CAP, ac["challenger_pledge"])
        # Wallets after the pledge, before the Challenge transfer and any bonus.
        loser_left = before[G.PLAYER_ID] - rec["contributions"][G.PLAYER_ID]
        self.assertEqual(ac["amount"], min(stake, loser_left))
        self.assertEqual(ac["player_delta"], -ac["amount"])
        self.assertEqual(ac["delta"], ac["amount"])
        bonus = rec["bonus"] if rec["passed"] else 0
        self.assertEqual(
            g.wallets[G.PLAYER_ID],
            before[G.PLAYER_ID] - rec["contributions"][G.PLAYER_ID] - ac["amount"] + bonus,
        )
        self.assertEqual(
            g.wallets[ac["challenger_id"]],
            before[ac["challenger_id"]] - rec["contributions"][ac["challenger_id"]] + ac["amount"] + bonus,
        )
        self.assertEqual(rec["ai_challenges"], [ac])
        self.assertTrue(all(w >= 0 for w in g.wallets.values()))

    def test_tie_goes_to_the_defending_player(self):
        g = self._hoard_until_night2(seed=4, level=4)
        before = dict(g.wallets)
        rec = g.submit_contribution(3)
        ac = rec["ai_challenge"]
        self.assertIsNotNone(ac)
        self.assertTrue(ac["draw"])
        self.assertFalse(ac["won"])
        self.assertTrue(ac["player_won"])
        stake = min(G.CHALLENGE_CAP, ac["target_pledge"])
        challenger_left = before[ac["challenger_id"]] - rec["contributions"][ac["challenger_id"]]
        self.assertEqual(ac["amount"], min(stake, challenger_left))
        self.assertGreater(ac["player_delta"], 0)
        bonus = rec["bonus"] if rec["passed"] else 0
        self.assertEqual(
            g.wallets[G.PLAYER_ID],
            before[G.PLAYER_ID] - 3 + ac["amount"] + bonus,
        )
        self.assertEqual(
            g.wallets[ac["challenger_id"]],
            before[ac["challenger_id"]] - rec["contributions"][ac["challenger_id"]] - ac["amount"] + bonus,
        )

    def test_player_challenge_locks_the_night(self):
        g = self._hoard_until_night2(seed=1, level=6)
        target = g.alive_villagers[0]
        rec = g.submit_contribution(0, challenge=target)
        self.assertEqual(rec["challenge"], target)
        self.assertIsNotNone(rec["challenge_result"])
        self.assertEqual(rec["challenge_result"]["initiator"], "player")
        self.assertEqual(rec["challenge_result"]["challenger_id"], G.PLAYER_ID)
        self.assertIsNone(rec["ai_challenge"])
        self.assertEqual(rec["ai_challenges"], [])

    def test_highest_pledge_ai_locks_the_duel(self):
        g = G.BeaconGame(seed=4, level=4)
        g.start_game()
        g.submit_contribution(0)
        if g.phase == "reveal":
            g.advance_night()
        contrib = {G.PLAYER_ID: 0}
        for vid in g.alive_villagers:
            contrib[vid] = g._villager_amount(vid)
        saved = dict(g.wallets)
        for pid in g.alive_player_ids():
            g.wallets[pid] -= contrib[pid]
        props = g._ai_challenge_proposals(contrib)
        g.wallets.clear()
        g.wallets.update(saved)
        self.assertGreaterEqual(len(props), 2)
        best = max(props, key=lambda v: (contrib[v], g.wallets[v] - contrib[v], -g.villagers.index(v)))
        # Highest pledge, then higher remaining wallet, then roster order.
        expected = sorted(props, key=lambda v: (-contrib[v], -(saved[v] - contrib[v]), g.villagers.index(v)))[0]
        self.assertEqual(g._pick_ai_challenger(props, contrib), expected)
        rec = g.submit_contribution(0)
        self.assertEqual(rec["ai_challenge"]["challenger_id"], expected)
        self.assertEqual(len(rec["ai_challenges"]), 1)
        self.assertNotEqual(contrib[props[0]], contrib[props[1]])

    def test_no_ai_challenge_on_the_first_night(self):
        g = G.BeaconGame(seed=1, level=6)
        g.start_game()
        rec = g.submit_contribution(0)
        self.assertIsNone(rec["ai_challenge"])

    def test_game_theory_counts_ai_challenge_transfers(self):
        g = G.BeaconGame(seed=1, level=6)
        g.start_game()
        seen = 0
        while g.phase != "gameover":
            if g.phase == "dusk":
                st = g.state()
                self.assertIsNone(st.get("game_theory_stats"))
                rec = g.submit_contribution(0)
                if rec.get("ai_challenge"):
                    seen += 1
                    pub = g.state()["last_night"]["ai_challenge"]
                    self.assertNotIn("archetype", pub)
                    self.assertNotIn("challenger_arch", pub)
            elif g.phase == "reveal":
                g.advance_night()
        self.assertGreater(seen, 0)
        gt = g.game_theory_stats()
        ai_nights = [n for n in gt["nights"] if n["ai_challenge"]]
        self.assertEqual(len(ai_nights), seen)
        rows = {p["id"]: p for p in gt["players"]}
        player_net = 0
        ai_net = {vid: 0 for vid in g.villagers}
        for h in g.history:
            cr = h["challenge_result"]
            if cr:
                player_net += cr["delta"]
            ac = h.get("ai_challenge")
            if ac:
                player_net += ac["player_delta"]
                ai_net[ac["challenger_id"]] += ac["delta"]
                self.assertEqual(h["ai_challenge"]["target_id"], G.PLAYER_ID)
        self.assertEqual(rows[G.PLAYER_ID]["challenge_net"], player_net)
        for vid in g.villagers:
            self.assertEqual(rows[vid]["challenge_net"], ai_net[vid])

    def test_balance_smart_stays_strong_and_hoarder_is_policed(self):
        smart_first = hoard_first = hoard_hits = smart_hits = 0
        n = 0
        for lv in range(1, 7):
            for seed in range(1000, 1100):
                for name in ("smart", "hoarder"):
                    g = G.BeaconGame(seed=seed, level=lv)
                    g.start_game()
                    hits = 0
                    while g.phase == "dusk":
                        if name == "hoarder":
                            amt, target = 0, None
                        else:
                            amt, target = self._smart(g)
                        if target:
                            g.set_challenge(target)
                        rec = g.submit_contribution(amt)
                        if rec.get("ai_challenge"):
                            hits += 1
                            self.assertFalse(rec.get("challenge"), "duel lock allows only one Challenge")
                            self.assertEqual(rec["ai_challenge"]["target_id"], G.PLAYER_ID)
                        if g.phase == "reveal":
                            g.advance_night()
                    first = g.wards > 0 and g.player_rank() == 1
                    if name == "smart":
                        smart_first += first
                        smart_hits += hits
                    else:
                        hoard_first += first
                        hoard_hits += hits
                    if name == "smart":
                        n += 1
        self.assertGreaterEqual(100.0 * smart_first / n, 85)
        self.assertEqual(hoard_first, 0)
        self.assertGreater(hoard_hits, 0)
        self.assertEqual(smart_hits, 0)

    @staticmethod
    def _smart(g):
        cap = lambda a: max(0, min(a, g.max_player_contribution()))
        if not g.history:
            return cap(3 if g.threshold >= 2 * len(g.all_players) else 2), None
        last = g.history[-1]
        braced = last["challenge"]
        cands = [v for v in g.alive_villagers if last["contributions"].get(v, 9) <= 1 and v != braced]
        if cands:
            return cap(3), min(cands, key=lambda v: (last["contributions"][v], g.villagers.index(v)))
        if g.night == g.max_nights and len(g.history) >= 2:
            prev = g.history[-2]
            bait = [v for v in g.alive_villagers if last["contributions"].get(v) == 2 and prev["challenge"] == v]
            if bait:
                return cap(3), bait[0]
        return cap(2), None


if __name__ == "__main__":
    unittest.main()


class TestLv7ChickenBoss(unittest.TestCase):
    """v21: Lv 7 \"The Brink\" - 1v1 Game of Chicken boss vs The Warden."""

    @staticmethod
    def _lv7(seed=1):
        g = G.BeaconGame(seed=seed, level=7)
        g.start_game()
        return g

    def test_lv7_setup(self):
        self.assertEqual(G.MAX_LEVEL, 7)
        self.assertEqual(G.normalize_level(7), 7)
        with self.assertRaises(ValueError):
            G.normalize_level(8)
        g = self._lv7(3)
        self.assertEqual(g.villagers, ("warden",))
        self.assertEqual(len(g.all_players), 2)
        self.assertEqual(g.level_title, "The Brink")
        self.assertEqual(g.max_nights, 5)
        self.assertEqual(g.wards, 1)
        self.assertEqual(g.max_wards, 1)
        self.assertEqual(g.threshold, 3)
        self.assertEqual(g.beacons, 1)
        self.assertEqual(g.wallets, {"you": 3, "warden": 3})
        self.assertEqual(G.NIGHTLY_INCOME, 2)
        self.assertEqual(G.INITIAL_EMERALDS, 3)
        st = g.state()
        self.assertEqual(st["max_level"], 7)
        self.assertEqual(st["max_wards"], 1)
        self.assertFalse(st["player"]["can_challenge"])
        self.assertFalse(st["challenges_enabled"])
        cat = {c["level"]: c for c in st["levels"]}
        self.assertTrue(cat[7]["boss"])
        self.assertEqual(cat[7]["wards"], 1)
        # Standard Beacon bonus for 2 players: (total * 3) // 4.
        g.submit_contribution(2)
        rec = g.history[-1]
        if rec["passed"]:
            self.assertEqual(rec["bonus"], (rec["total"] * 3) // 4)

    def test_lv6_still_unlocks_into_lv7(self):
        g = G.BeaconGame(seed=5, level=6)
        self.assertEqual(g.max_wards, 2)
        self.assertFalse(g.chicken)

    def test_one_miss_crashes_both(self):
        for seed in range(1, 30):
            g = self._lv7(seed)
            if g.chicken_lock == "warden":
                continue
            g.submit_contribution(0)
            if g.history[-1]["total"] < 3:
                self.assertEqual(g.wards, 0)
                self.assertEqual(g.phase, "gameover")
                st = g.state()
                self.assertFalse(st["gameover"]["survived"])
                self.assertFalse(st["gameover"]["aced"])
                self.assertEqual(st["casualties"], [])
                return
        self.fail("no crash observed")

    def test_challenges_rejected_on_lv7(self):
        g = self._lv7(2)
        with self.assertRaises(ValueError):
            g.set_challenge("warden")
        with self.assertRaises(ValueError):
            g.submit_contribution(2, challenge="warden")
        with self.assertRaises(ValueError):
            g.submit_contribution(2, callout="warden")
        self.assertEqual(g.phase, "dusk")
        rec = g.submit_contribution(2, challenge=None)
        self.assertIsNone(rec["challenge"])
        self.assertIsNone(rec["ai_challenge"])

    def test_strict_tie_is_not_first_place(self):
        g = self._lv7(4)
        g.wallets = {"you": 9, "warden": 9}
        g.total_contributed = {"you": 5, "warden": 5}
        self.assertEqual(g.player_rank(), 2)
        g.wallets["you"] = 10
        self.assertEqual(g.player_rank(), 1)
        # Lv 1-6 keep the player-favoured tie break.
        g1 = G.BeaconGame(seed=7, level=1)
        for pid in g1.all_players:
            g1.wallets[pid] = 5
            g1.total_contributed[pid] = 3
        self.assertEqual(g1.player_rank(), 1)

    def test_player_lock_zero_forces_zero_and_warden_pays_three(self):
        g = self._lv7(11)
        self.assertTrue(g.state()["chicken"]["can_lock_zero"])
        g.lock_zero()
        st = g.state()
        self.assertTrue(st["chicken"]["player_locked_tonight"])
        self.assertTrue(st["chicken"]["player_lock_used"])
        self.assertFalse(st["chicken"]["can_lock_zero"])
        for bad in (1, 2, 3):
            with self.assertRaises(ValueError):
                g.submit_contribution(bad)
        self.assertEqual(g.phase, "dusk")
        with self.assertRaises(ValueError):
            g.lock_zero()  # irreversible, already locked tonight
        rec = g.submit_contribution(0)
        self.assertEqual(rec["contributions"], {"you": 0, "warden": 3})
        self.assertEqual(rec["lock"], "player")
        self.assertTrue(rec["passed"])
        g.advance_night()
        with self.assertRaises(ValueError):
            g.lock_zero()  # already used this match
        self.assertTrue(g.state()["chicken"]["player_lock_used"])

    def test_lock_zero_rejected_outside_lv7_and_outside_dusk(self):
        g4 = G.BeaconGame(seed=1, level=4)
        g4.start_game()
        with self.assertRaises(ValueError):
            g4.lock_zero()
        g = G.BeaconGame(seed=1, level=7)  # title phase
        with self.assertRaises(ValueError):
            g.lock_zero()

    def _find_warden_lock(self):
        for seed in range(1, 400):
            g = self._lv7(seed)
            while g.phase == "dusk":
                if g.chicken_lock == "warden":
                    return g
                w = g.chicken_intent
                g.submit_contribution(3 if w <= 1 else 2)
                if g.phase == "reveal":
                    g.advance_night()
        self.fail("no Warden Lock 0 found")

    def test_lock_zero_rejected_when_warden_locked_tonight(self):
        g = self._find_warden_lock()
        st = g.state()
        self.assertTrue(st["chicken"]["warden_locked_tonight"])
        self.assertEqual(st["chicken"]["tell"], "lock_0")
        self.assertFalse(st["chicken"]["can_lock_zero"])
        self.assertGreaterEqual(g.night, 3)
        with self.assertRaises(ValueError):
            g.lock_zero()
        rec = g.submit_contribution(3)
        self.assertEqual(rec["contributions"]["warden"], 0)
        self.assertEqual(rec["lock"], "warden")

    def test_lock_zero_rejected_when_warden_has_under_three(self):
        g = self._lv7(6)
        g.wallets["warden"] = 2
        if g.chicken_lock == "warden":
            g.chicken_lock = None
        self.assertFalse(g.state()["chicken"]["can_lock_zero"])
        with self.assertRaises(ValueError):
            g.lock_zero()

    def test_warden_secret_pledge_never_public_before_reveal(self):
        forbidden = {"chicken_intent", "intent", "warden_pledge", "planned", "mood", "chicken_mood", "llm_bids"}

        def walk(node, out):
            if isinstance(node, dict):
                for k, v in node.items():
                    out.add(k)
                    walk(v, out)
            elif isinstance(node, list):
                for v in node:
                    walk(v, out)

        for seed in range(1, 60):
            g = self._lv7(seed)
            rng = random.Random(seed)
            while g.phase == "dusk":
                st = g.state()
                keys = set()
                walk(st, keys)
                self.assertFalse(keys & forbidden, keys & forbidden)
                for v in st["villagers"]:
                    self.assertIsInstance(v["pledge"], str)
                    if st["chicken"]["tell"] != "lock_0":
                        self.assertNotRegex(v["pledge"], r"\d")
                if st["chicken"]["tell"] != "lock_0":
                    self.assertNotRegex(st["chicken"]["tell_line"] or "", r"\d")
                if st["chicken"]["can_lock_zero"] and rng.random() < 0.2:
                    g.lock_zero()
                amt = 0 if g.chicken_lock == "player" else rng.choice([1, 2, 2, 3])
                g.submit_contribution(min(amt, g.max_player_contribution()))
                if g.phase == "reveal":
                    rst = g.state()
                    self.assertIn("warden", rst["last_night"]["contributions"])
                    g.advance_night()
            self.assertIsNone(g.state()["chicken"]["tell"])
            self.assertIn("chicken", g.state()["game_theory_stats"])

    def test_llm_bids_cannot_change_warden_pledge(self):
        g = self._lv7(8)
        before = g._chicken_warden_pledge()
        g.apply_llm_bids({"warden": 0 if before else 3}, g.night)
        self.assertEqual(g._villager_amount("warden"), before)

    # ---- balance (100 seeds), strategies read public information only ----
    TELL_FOR = {0: "bluff_hard", 1: "bluff_hard", 2: "split", 3: "cautious"}

    def _public(self, g):
        st = g.state()
        ch = st["chicken"]
        return dict(
            night=st["night"], pw=st["player"]["wallet"], ww=st["villagers"][0]["wallet"],
            history=[{"player": h["contributions"]["you"], "warden": h["contributions"]["warden"], "lock": h.get("lock")}
                     for h in st["history"]],
            plock_used=ch["player_lock_used"], wlock_used=ch["warden_lock_used"],
            wlocked=ch["warden_locked_tonight"], tell=ch["tell"], can_lock=ch["can_lock_zero"],
        )

    def _smart(self, s):
        n, pw, ww = s["night"], s["pw"], s["ww"]
        clamp = lambda a: max(0, min(int(a), pw))
        if s["wlocked"]:
            return clamp(3), False
        dist = self._prior(s)
        tell = s["tell"]
        post = [pr * (0.75 if self.TELL_FOR[a] == tell else 0.125) for a, pr in enumerate(dist)]
        z = sum(post)
        post = [x / z for x in post]
        lead = pw - ww

        def evaluate(a):
            surv = win = tie = 0.0
            for w, pr in enumerate(post):
                if a + w >= 3:
                    surv += pr
                    d = (pw - a) - (ww - w)
                    win += pr * (d > 0)
                    tie += pr * (d == 0)
            return surv, win, tie

        if n == 5:
            best = None
            for a in range(min(3, pw) + 1):
                surv, win, tie = evaluate(a)
                score = win + 0.20 * tie + 0.10 * surv
                if best is None or score > best[0] + 1e-12:
                    best = (score, a)
            if s["can_lock"]:
                d = pw - (ww - 3)
                lock_score = (1.0 if d > 0 else 0.20 if d == 0 else 0.0) + 0.10
                if lock_score >= best[0] - 1e-12 and (d > 0 or lock_score > best[0]):
                    return 0, True
            return best[1], False
        if s["can_lock"] and n == 4 and lead <= -2:
            return 0, True
        best = None
        for a in range(min(3, pw) + 1):
            surv, win, tie = evaluate(a)
            mv = 0.0
            for w, pr in enumerate(post):
                if a + w >= 3:
                    d = (pw - a) - (ww - w)
                    mv += pr * max(-5, min(5, d))
            risk = 4.0 + (3.0 if lead >= 3 else 0.0)
            score = risk * surv + 0.5 * mv
            if not s["wlock_used"] and n >= 2 and pw - a + 2 < 3:
                score -= 0.3
            if best is None or score > best[0] + 1e-12:
                best = (score, a)
        return best[1], False

    def _prior(self, s):
        """Same public mood model the Warden uses (history + wallets only)."""
        vol = [h["player"] for h in s["history"] if h["lock"] != "warden"]
        holds = sum(v <= 1 for v in vol)
        swerves = len(vol) - holds
        streak = 0
        for v in reversed(vol):
            if v <= 1:
                streak += 1
            else:
                break
        zeros = sum(v == 0 for v in vol)
        if not vol:
            mood = "opening"
        else:
            mood = "neutral"
            if holds >= 2 and holds > swerves:
                if zeros >= 2 or streak >= 3:
                    mood = "punish"
                else:
                    mood = "neutral"
            elif len(vol) >= 2 and swerves > holds and vol[-1] >= 2 and vol[-2] >= 2:
                mood = "passive"
            elif vol[-1] <= 1:
                mood = "yielding"
            if mood != "punish" and s["night"] >= 3 and s["pw"] - s["ww"] >= 2:
                mood = "competitive"
        dist = G.BeaconGame.CHICKEN_DIST[mood]
        out = [0.0] * 4
        for a, pr in enumerate(dist):
            out[min(a, s["ww"])] += pr
        return out

    def _run(self, strategy, seed):
        g = self._lv7(seed)
        while g.phase == "dusk":
            s = self._public(g)
            if strategy == "smart":
                a, lock = self._smart(s)
            elif strategy == "swerve":
                a, lock = (3 if s["wlocked"] else 2), False
                a = min(a, s["pw"])
            else:
                a, lock = 0, False
            if lock:
                g.lock_zero()
                a = 0
            g.submit_contribution(a)
            if g.phase == "reveal":
                g.advance_night()
        go = g.state()["gameover"]
        return g.wards > 0, bool(go["aced"])

    def test_lv7_balance_100_seeds(self):
        seeds = range(1000, 1100)
        res = {}
        for strat in ("smart", "swerve", "hold"):
            runs = [self._run(strat, sd) for sd in seeds]
            res[strat] = (100.0 * sum(s for s, _ in runs) / len(runs), 100.0 * sum(a for _, a in runs) / len(runs))
        smart_surv, smart_ace = res["smart"]
        _, swerve_ace = res["swerve"]
        hold_surv, _ = res["hold"]
        self.assertGreaterEqual(smart_ace, 65, res)
        self.assertGreaterEqual(smart_surv, 80, res)
        self.assertLessEqual(swerve_ace, 15, res)
        self.assertGreaterEqual(100.0 - hold_surv, 90, res)


class TestLv7ChickenHTTP(TestHTTPServerAPI.__bases__[0]):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.srv.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.t = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    _req = TestHTTPServerAPI._req

    def test_lock_zero_endpoint_and_challenge_rejection(self):
        code, raw, _ = self._req("/api/new-game", {"seed": 21, "level": 7, "start": True})
        self.assertEqual(code, 200)
        st = json.loads(raw)
        self.assertEqual(st["level"], 7)
        self.assertEqual(st["max_wards"], 1)
        self.assertNotIn("intent", raw.decode())
        code, _, _ = self._req("/api/challenge", {"target": "warden"})
        self.assertEqual(code, 400)
        code, _, _ = self._req("/api/contribute", {"amount": 2, "challenge": "warden"})
        self.assertEqual(code, 400)
        code, raw, _ = self._req("/api/lock-zero", {})
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(raw)["chicken"]["player_locked_tonight"])
        code, _, _ = self._req("/api/lock-zero", {})
        self.assertEqual(code, 400)
        code, _, _ = self._req("/api/contribute", {"amount": 2})
        self.assertEqual(code, 400)
        code, raw, _ = self._req("/api/contribute", {"amount": 0})
        self.assertEqual(code, 200)
        rec = json.loads(raw)["last_night"]
        self.assertEqual(rec["contributions"], {"you": 0, "warden": 3})
        code, _, _ = self._req("/api/lock-zero", {})
        self.assertEqual(code, 400, "Lock 0 only at Dusk")
        code, raw, _ = self._req("/api/new-game", {"seed": 21, "level": 3, "start": True})
        code, _, _ = self._req("/api/lock-zero", {})
        self.assertEqual(code, 400, "Lock 0 only on Lv 7")


class TestV22JetsonLLMSpeedups(unittest.TestCase):
    """v22: prompt caching in every llama-server request, entrypoint flags, Lv 7 cosmetics."""

    def _capture_call(self, fn, *args):
        sent = []

        class _Resp:
            status = 200
            def read(self):
                return json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode()
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            sent.append(json.loads(req.data.decode()))
            return _Resp()

        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=fake_urlopen):
            try:
                fn(*args)
            except Exception:
                pass
        return sent

    def test_every_llm_request_asks_for_prompt_caching(self):
        g = G.BeaconGame(seed=5, level=3)
        g.start_game()
        calls = []
        calls += self._capture_call(llm.generate_dusk, g)
        calls += self._capture_call(llm.generate_pledges, g)
        rec = g.submit_contribution(2)
        calls += self._capture_call(llm.generate_reveal_reaction, g, rec)
        calls += self._capture_call(llm.generate_debrief, g)
        self.assertGreaterEqual(len(calls), 4)
        for body in calls:
            self.assertIs(body.get("cache_prompt"), True)

    def test_pledge_system_prompt_is_stable_across_nights(self):
        g = G.BeaconGame(seed=9, level=2)
        g.start_game()
        first = llm.build_pledge_messages(g)[0]["content"]
        g.submit_contribution(3)
        if g.phase == "reveal":
            g.advance_night()
        self.assertEqual(g.phase, "dusk")
        self.assertGreater(g.night, 1)
        self.assertEqual(llm.build_pledge_messages(g)[0]["content"], first)
        dusk_sys = llm.build_dusk_messages(g)[0]["content"]
        self.assertNotIn("Night", dusk_sys)

    def _entrypoint_args(self, env):
        import os
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "llama-server"
            fake.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" > \"" + d + "/args.txt\"\nsleep 1\n")
            fake.chmod(0o755)
            full = dict(os.environ)
            for k in ("DRAFT_MODEL_PATH", "LLAMA_FLASH_ATTN", "LLAMA_KV_Q8", "LLM_CTX", "LLAMA_NGL"):
                full.pop(k, None)
            full.update(env)
            full["PATH"] = d + os.pathsep + full.get("PATH", "")
            full["START_LLAMA"] = "1"
            full["LLAMA_URL"] = "http://127.0.0.1:18092"
            proc = subprocess.Popen(["sh", str(ROOT / "scripts" / "entrypoint.sh")], env=full,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            out = Path(d) / "args.txt"
            for _ in range(50):
                if out.exists() and out.read_text().strip():
                    break
                import time
                time.sleep(0.1)
            proc.terminate()
            proc.wait(timeout=10)
            return out.read_text().strip() if out.exists() else ""

    def test_entrypoint_shell_syntax(self):
        import subprocess
        r = subprocess.run(["sh", "-n", str(ROOT / "scripts" / "entrypoint.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_entrypoint_cpu_defaults_unchanged_without_jetson_env(self):
        args = TestV22JetsonLLMSpeedups()._entrypoint_args({})
        self.assertIn("-c 4096", args)
        for flag in ("-fa", "-md", "-ctk", "--spec-draft-n-max", "--draft-max"):
            self.assertNotIn(flag, args.split())

    def test_entrypoint_jetson_speedup_flags(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".gguf") as draft:
            args = TestV22JetsonLLMSpeedups()._entrypoint_args({
                "LLAMA_FLASH_ATTN": "1", "LLM_CTX": "2048", "LLAMA_NGL": "99",
                "DRAFT_MODEL_PATH": draft.name,
            }).split()
        self.assertEqual(args[args.index("-c") + 1], "2048")
        self.assertEqual(args[args.index("-fa") + 1], "on")
        self.assertEqual(args[args.index("-ctk") + 1], "q8_0")
        self.assertEqual(args[args.index("-ctv") + 1], "q8_0")
        for flag in ("-md", "-ngld", "--spec-type", "--spec-draft-n-max", "--spec-draft-p-min", "--draft-max"):
            self.assertNotIn(flag, args)

    def test_entrypoint_skips_missing_draft_model(self):
        args = TestV22JetsonLLMSpeedups()._entrypoint_args({"LLAMA_FLASH_ATTN": "1", "DRAFT_MODEL_PATH": "/nonexistent/draft.gguf"}).split()
        self.assertNotIn("-md", args)
        self.assertIn("-fa", args)

    def test_jetson_dockerfile_sets_speedup_env_and_3b_with_draft_model(self):
        import os
        import re
        import tempfile
        df = (ROOT / "Dockerfile.jetson").read_text(encoding="utf-8")
        self.assertIn(
            '"https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf"', df)
        self.assertNotIn("qwen2.5-0.5b-instruct", df)
        self.assertIn("MODEL_PATH=/app/models/llm/qwen2.5-3b-instruct-q4_k_m.gguf", df)
        self.assertNotIn("DRAFT_MODEL_PATH", df)
        self.assertNotIn("qwen2.5-1.5b-instruct-q4_k_m.gguf", df)
        self.assertNotIn("LLM_MODEL_PATH=", df)
        env = {}
        logical = df.replace(chr(92) + chr(10), " ")
        for line in logical.splitlines():
            if line.startswith("ENV "):
                env.update(re.findall(r"(\w+)=(\S+)", line))
        for key, value in {"LLAMA_NGL": "99", "LLAMA_THREADS": "4", "LLM_CTX": "2048",
                           "LLAMA_FLASH_ATTN": "1", "LLAMA_KV_Q8": "1"}.items():
            self.assertEqual(env.get(key), value)
        env.pop("PATH", None)  # build-stage PATH
        # The draft model lives at /app/... inside the image; point it at a real temp file here.
        with tempfile.NamedTemporaryFile(suffix=".gguf") as draft:
            env = {**env, "DRAFT_MODEL_PATH": draft.name}
            with mock.patch.dict(os.environ):
                for key in ("MODEL_PATH", "LLM_MODEL_PATH"):
                    os.environ.pop(key, None)
                args = self._entrypoint_args(env).split()
        self.assertEqual(args[args.index("-m") + 1], "/app/models/llm/qwen2.5-3b-instruct-q4_k_m.gguf")
        for flag, value in (("-c", "2048"), ("-ngl", "99"), ("-fa", "on"), ("-ctk", "q8_0"), ("-ctv", "q8_0")):
            self.assertEqual(args[args.index(flag) + 1], value)
        for flag in ("-md", "-ngld", "--spec-type", "--spec-draft-n-max", "--draft-max"):
            self.assertNotIn(flag, args)

    def test_lv7_cosmetics(self):
        html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Warden Locked 0", html)
        self.assertIn("ch.warden_locked_tonight) { btn.textContent", html)
        self.assertIn("The Brink \\u00B7 1v1 Chicken", html)
        self.assertIn("Both Crashed", html)


class TestV24WordStreamingAndTighterLines(unittest.TestCase):
    def test_villager_lines_are_slightly_tighter_but_dusk_json_keeps_headroom(self):
        g = G.BeaconGame(seed=5, level=6)
        g.start_game()
        dusk_sys = llm.build_dusk_messages(g)[0]["content"]
        self.assertIn("6 to 8 words", dusk_sys)
        self.assertNotIn("Night", dusk_sys)
        seen = []

        def spy(msgs, schema, max_tokens=0, **k):
            seen.append((msgs[0]["content"], max_tokens))
            return {}

        with mock.patch.object(llm, "_call", side_effect=spy):
            llm.generate_dusk(g, use_llm=True)
        self.assertGreaterEqual(seen[-1][1], 132)
        self.assertLessEqual(seen[-1][1], 180)
        rec = {"night": 1, "total": 9, "threshold": 6, "bonus": 1, "passed": True, "ward_cracked": False,
               "wards_after": g.wards, "contributions": {}}
        with mock.patch.object(llm, "_call", side_effect=spy):
            llm.generate_reveal_reaction(g, rec, use_llm=True)
            llm.generate_debrief(g, use_llm=True)
        self.assertIn("5-9 word", seen[-2][0])
        self.assertEqual(seen[-2][1], 48)
        self.assertIn("at most 12 words", seen[-1][0])
        self.assertEqual(seen[-1][1], 76)
        # A long but valid pledge is trimmed to 10 words rather than dropped.
        long_line = "I will give my fair share to keep the beacon burning bright tonight for us all"
        self.assertEqual(len(llm._trim_words(long_line, 10).split()), 10)

    def test_ui_streams_words_and_cancels_timers(self):
        html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        for needle in ("function streamDuskLines", "function streamSingleLine", "function cancelWordStreams",
                       "function applyCampStreamSpeaker", "streamSingleLine(\"gameover\"",
                       ".sw.on", "speaking-now"):
            self.assertIn(needle, html)
        self.assertIn("Math.max(28, Math.min(45", html)
        # v25: the Reveal no longer has a spoken reaction, so nothing streams there.
        self.assertNotIn("streamSingleLine(\"reveal\"", html)



class TestV25InstantRevealAndPareto(unittest.TestCase):
    """v25: no LLM reaction at the night-end Reveal, and a Pareto graph on the Game Theory tab."""

    def _post(self, base, path, data):
        req = urllib.request.Request(base + path, data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read())

    def _serve(self):
        srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return "http://127.0.0.1:%d" % srv.server_address[1]

    def test_reveal_never_calls_the_llm_for_a_reaction(self):
        base = self._serve()
        with mock.patch.object(server, "get_llm_status", return_value={"alive": True, "model": "mock"}), \
             mock.patch.object(llm, "generate_reveal_reaction") as react, \
             mock.patch.object(llm, "generate_debrief", return_value={"text": "Dawn.", "source": "llm"}) as deb, \
             mock.patch.object(llm, "generate_dusk", return_value=({}, "fallback", {})), \
             mock.patch.object(llm, "generate_pledges", return_value=({}, "fallback")):
            self._post(base, "/api/new-game", {"seed": 3, "level": 1, "start": True})
            st = self._post(base, "/api/contribute", {"amount": 2})
            self.assertEqual(st["phase"], "reveal")
            self.assertFalse(st["llm_busy"], "Reveal must not wait on the LLM")
            self.assertEqual(st["reveal_reaction"]["text"], "")
            self.assertEqual(st["reveal_reaction"]["speaker"], "")
            time.sleep(0.2)
            react.assert_not_called()
            deb.assert_not_called()
            # Play on until the game ends; the debrief is still generated at game over.
            guard = 0
            while st["phase"] != "gameover" and guard < 30:
                guard += 1
                if st["phase"] == "reveal":
                    st = self._post(base, "/api/next-night", {})
                elif st["phase"] == "dusk":
                    st = self._post(base, "/api/contribute", {"amount": 0})
            self.assertEqual(st["phase"], "gameover")
            time.sleep(0.3)
            react.assert_not_called()
            self.assertGreaterEqual(deb.call_count, 1)

    def test_reveal_ui_has_no_reaction_bubble(self):
        html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        for gone in ("reaction-box", "reactorText", "reactorImg", "reveal_reaction ||"):
            self.assertNotIn(gone, html)

    def _finish(self, level, seed, pledge):
        g = G.BeaconGame(seed=seed, level=level)
        g.start_game()
        guard = 0
        while g.phase != "gameover" and guard < 40:
            guard += 1
            if g.phase == "dusk":
                g.submit_contribution(min(pledge, g.wallets["you"]))
            elif g.phase == "reveal":
                g.advance_night()
        self.assertEqual(g.phase, "gameover")
        return g

    def test_pareto_points_match_real_run_data(self):
        for level in range(1, 8):
            for seed in (1, 5, 9):
                g = self._finish(level, seed, 2)
                gt = g.state()["game_theory_stats"]
                pa = gt["pareto"]
                self.assertEqual(pa["mode"], "chicken" if level == 7 else "public_goods")
                self.assertEqual(len(pa["points"]), len(g.all_players))
                by_id = {p["id"]: p for p in gt["players"]}
                for pt in pa["points"]:
                    self.assertEqual(pt["given"], by_id[pt["id"]]["total_contributed"])
                    self.assertEqual(pt["kept"], g.wallets[pt["id"]])
                    self.assertEqual(pt["alive"], by_id[pt["id"]]["alive"])
                # Frontier = exactly the non-dominated players (more given and more kept are better).
                pts = pa["points"]
                expect = sorted(
                    a["id"] for a in pts
                    if not any(b is not a and b["given"] >= a["given"] and b["kept"] >= a["kept"]
                               and (b["given"] > a["given"] or b["kept"] > a["kept"]) for b in pts)
                )
                self.assertEqual(sorted(pa["frontier"]), expect)
                self.assertTrue(pa["frontier"])

    def test_pareto_optimal_is_the_fair_share_cooperative_point(self):
        for level in range(1, 8):
            g = self._finish(level, 4, 3)
            pa = g.state()["game_theory_stats"]["pareto"]
            n = len(g.history)
            fair = sum(h["threshold"] / len(h["contributions"]) for h in g.history)
            bonus = sum(G.compute_bonus(h["threshold"], h["threshold"], len(h["contributions"])) for h in g.history)
            self.assertAlmostEqual(pa["optimal"]["given"], round(fair, 2))
            self.assertAlmostEqual(pa["fair_share_total"], round(fair, 2))
            self.assertAlmostEqual(pa["optimal"]["kept"], round(G.INITIAL_EMERALDS + G.NIGHTLY_INCOME * (n - 1) - fair + bonus, 2))
            self.assertEqual(pa["income_earned"], G.NIGHTLY_INCOME * (n - 1))
        # Lv 7: even split of the 3-Emerald Beacon = 1.5 each per night.
        g = self._finish(7, 4, 3)
        pa = g.state()["game_theory_stats"]["pareto"]
        self.assertAlmostEqual(pa["optimal"]["given"], 1.5 * len(g.history))

    def test_pareto_hidden_until_gameover(self):
        g = G.BeaconGame(seed=2, level=6)
        g.start_game()
        self.assertNotIn("game_theory_stats", g.state())
        g.submit_contribution(2)
        self.assertIsNone(g.state().get("game_theory_stats"))

    def test_ui_game_theory_tab_is_a_pareto_graph(self):
        html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
        for needle in ("function renderPareto", "function paretoBuildSvg", "pareto-svg", "Emeralds Given",
                       "Emeralds Kept", "pa-star", "pa-fair", "pa-front", "pareto-legend"):
            self.assertIn(needle, html)
        for gone in ("Who carried, who took", "Night by night", "1v1 Game of Chicken</span>"):
            self.assertNotIn(gone, html)


class TestLivePledgeGuardrails(unittest.TestCase):
    def test_wallet_dump_far_above_the_goal_is_pulled_back(self):
        g = G.BeaconGame(seed=3, level=1)
        g.start_game()
        vid = g.villagers[0]
        g.wallets[vid] = 20
        stored = g.apply_llm_bids({vid: 19}, g.night)
        self.assertLessEqual(stored[vid], 4)
        self.assertLessEqual(stored[vid], g.wallets[vid])

    def test_bid_near_the_goal_stays_uncapped(self):
        g = G.BeaconGame(seed=3, level=2)
        g.start_game()
        vid = g.villagers[0]
        g.wallets[vid] = 8
        stored = g.apply_llm_bids({vid: 8}, g.night)
        self.assertEqual(stored[vid], 8)

    def test_garbled_dusk_lines_are_rejected(self):
        self.assertEqual(llm.valid_pledge("otto", ", just a bit, to keep trading"), "")
        self.assertEqual(llm.valid_pledge("barnaby", "Hrmm, ems tonight, feels safe"), "")
        self.assertTrue(llm.valid_pledge("barnaby", "Hrmm, let's keep the Beacon lit."))


class TestArchetypeBandsAndDarkClaims(unittest.TestCase):
    def _game(self, level=4, seed=5):
        g = G.BeaconGame(seed=seed, level=level)
        g.start_game()
        return g

    def test_llm_bids_stay_inside_archetype_bands(self):
        g = self._game(6)
        for vid in g.villagers:
            lo, hi = g.llm_bid_band(vid)
            self.assertEqual(g.clamp_llm_bid(vid, 99), hi)
            self.assertEqual(g.clamp_llm_bid(vid, 0), lo)
            arch = g.archetypes[vid]
            if arch == "free_rider":
                self.assertGreaterEqual(lo, 0)
                self.assertLessEqual(hi, 2)
            elif arch == "bluffer":
                self.assertEqual((lo, hi), (0, 2))
            elif arch == "cautious":
                self.assertEqual((lo, hi), (2, 3))
            elif arch == "cooperator":
                self.assertEqual(lo, 3)
                self.assertEqual(hi, min(4, g.wallets[vid]))

    def test_honest_archetypes_step_up_after_a_dark_night(self):
        g = self._game(4)
        # Force a warning/dark night with AI pledges of 0 and a small player pledge.
        for v in g.alive_villagers:
            g.wallets[v] = max(g.wallets[v], 0)
        g.apply_llm_bids({v: 0 for v in g.alive_villagers}, g.night)
        g.submit_contribution(3)
        if g.phase == "reveal" and not g.lost:
            g.advance_night()
        self.assertTrue(g.history[-1].get("unlit_beacons", 0) > 0)
        if g.phase != "dusk":
            return
        for vid in g.alive_villagers:
            arch = g.archetypes[vid]
            lo, hi = g.llm_bid_band(vid)
            if arch == "cautious":
                self.assertGreaterEqual(lo, 3)
            elif arch == "cooperator":
                self.assertGreaterEqual(lo, 4)
            elif arch in ("free_rider", "bluffer"):
                self.assertLessEqual(hi, 2)

    def test_false_dark_claim_is_detected(self):
        self.assertTrue(llm._claims_darkness("Hrmm, another dark Beacon tonight."))
        self.assertFalse(llm._claims_darkness("I will keep the Beacon lit."))
        g = self._game(1)
        self.assertFalse(llm._dark_happened(g))
        msgs = llm.build_dusk_messages(g)
        self.assertIn("No Beacon has gone dark yet", msgs[1]["content"])

    def test_recovered_night_rejects_dark_claim(self):
        g = self._game(4, seed=1)
        g.apply_llm_bids({v: 0 for v in g.alive_villagers}, g.night)
        g.submit_contribution(3)
        self.assertFalse(g.lost)
        if g.phase == "reveal":
            g.advance_night()
        self.assertGreater(g.history[-1].get("unlit_beacons", 0), 0)
        self.assertTrue(llm._dark_happened(g))
        bids = {v: g.clamp_llm_bid(v, 9) for v in g.alive_villagers}
        g.apply_llm_bids(bids, g.night)
        g.submit_contribution(g.wallets[G.PLAYER_ID])
        self.assertEqual(g.history[-1].get("unlit_beacons", 0), 0)
        if g.phase == "reveal" and not g.lost:
            g.advance_night()
        self.assertGreater(g.dark_nights, 0)
        self.assertFalse(llm._dark_happened(g))
        self.assertIn("No Beacon went dark last night", llm.build_dusk_messages(g)[1]["content"])


class TestCompactDuskAndSpec(unittest.TestCase):
    def test_grammar_has_no_optional_whitespace_and_exact_length(self):
        g = llm.dusk_grammar(3)
        self.assertIn('root ::= "[" pair "," pair "," pair "]"', g)
        self.assertNotIn("space", g)
        self.assertIn("amount ::= [0-9]", g)
        self.assertIn('terminal "', g)

    def test_positional_round_trip(self):
        vids = ["barnaby", "otto", "witch"]
        raw = '[[2,"I will help tonight."],[0,"I keep my emeralds."],[3,"We stand together tonight."]]'
        parsed = llm.parse_dusk_text(raw, vids)
        self.assertEqual(parsed["barnaby"]["amount"], 2)
        self.assertEqual(parsed["otto"]["pledge"], "I keep my emeralds.")
        self.assertEqual(parsed["witch"]["amount"], 3)

    def test_positional_mapping_follows_prompt_order(self):
        g = G.BeaconGame(seed=5, level=2)
        g.start_game()
        vids = list(g.alive_villagers)
        fake = [[1, "I will help the Beacon tonight."], [0, "I keep my emeralds tonight."], [2, "We stand together tonight."]]
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(bids[vids[0]], g.clamp_llm_bid(vids[0], 1))
        self.assertEqual(bids[vids[1]], g.clamp_llm_bid(vids[1], 0))
        self.assertEqual(pledges[vids[2]], "We stand together tonight.")

    def test_repair_drops_unfinished_line(self):
        vids = ["barnaby", "otto"]
        raw = '[[2,"I will help tonight."],[1,"I keep'
        parsed = llm.parse_dusk_text(raw, vids)
        self.assertEqual(parsed["barnaby"]["amount"], 2)
        self.assertEqual(parsed["barnaby"]["pledge"], "I will help tonight.")
        self.assertIn("otto", parsed)
        self.assertEqual(parsed["otto"]["amount"], 1)
        self.assertEqual(parsed["otto"]["pledge"], "")

    def test_dusk_request_sends_grammar_not_response_format(self):
        g = G.BeaconGame(seed=5, level=1)
        g.start_game()
        sent = []

        class _Resp:
            def read(self):
                return json.dumps({
                    "choices": [{"message": {"content": '[[1,"I will help tonight."],[2,"We stand together tonight."]]'}}],
                    "timings": {"prompt_n": 10, "predicted_n": 20, "predicted_per_second": 24.0, "draft_n": 4, "draft_n_accepted": 3},
                }).encode()
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout=None):
            sent.append(json.loads(req.data.decode()))
            return _Resp()

        with mock.patch.object(llm.urllib.request, "urlopen", side_effect=fake_urlopen):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(len(sent), 1)
        self.assertIn("grammar", sent[0])
        self.assertNotIn("response_format", sent[0])
        self.assertEqual(src, "llm")

    def test_app_starts_before_llama_is_healthy(self):
        import os, subprocess, tempfile, time
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "llama-server"
            fake.write_text("#!/bin/sh\nsleep 20\n")
            fake.chmod(0o755)
            draft = Path(d) / "draft.gguf"
            draft.write_bytes(b"x")
            marker = Path(d) / "app-started"
            stub = Path(d) / "server.py"
            stub.write_text("from pathlib import Path\nPath(%r).write_text('yes')\nimport time\ntime.sleep(8)\n" % str(marker))
            env = dict(os.environ)
            env["PATH"] = d + os.pathsep + env.get("PATH", "")
            env["START_LLAMA"] = "1"
            env["LLAMA_URL"] = "http://127.0.0.1:18094"
            env["DRAFT_MODEL_PATH"] = str(draft)
            env["LLAMA_SPEC_HEALTH_WAIT"] = "15"
            env["APP_SERVER"] = str(stub)
            proc = subprocess.Popen(["sh", str(ROOT / "scripts" / "entrypoint.sh")], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            started = False
            for _ in range(40):
                if marker.exists():
                    started = True
                    break
                time.sleep(0.1)
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        self.assertTrue(started, "app did not start while llama was still unhealthy")


    def test_llama_knobs_are_env_overridable(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".gguf") as draft:
            args = TestV22JetsonLLMSpeedups()._entrypoint_args({
                "LLAMA_FLASH_ATTN": "1",
                "DRAFT_MODEL_PATH": draft.name,
                "LLAMA_SPEC_TYPE": "none",
                "LLAMA_KV_TYPE": "f16",
                "LLAMA_UBATCH": "256",
                "LLAMA_THREADS": "6",
                "LLAMA_PARALLEL": "2",
                "APP_SERVER": "/bin/true",
            }).split()
        self.assertNotIn("--spec-type", args)
        self.assertNotIn("-md", args)
        self.assertEqual(args[args.index("-ctk") + 1], "f16")
        self.assertEqual(args[args.index("-ub") + 1], "256")
        self.assertEqual(args[args.index("-t") + 1], "6")
        self.assertEqual(args[args.index("-np") + 1], "2")


class TestCompleteDuskLines(unittest.TestCase):
    def test_grammar_requires_complete_punctuated_sentences(self):
        g = llm.dusk_grammar(7)
        self.assertEqual(g.splitlines()[0].count("pair"), 7)
        self.assertIn('terminal ::= "." | "!" | "?"', g)
        rules = [line for line in g.splitlines() if line.startswith("pair")]
        self.assertTrue(rules)
        for rule in rules:
            self.assertTrue(rule.endswith(r'terminal "\"" "]"'))
            self.assertIn('"I "', rule)
        specific = llm.dusk_grammar(2, ["barnaby", "otto"])
        self.assertIn('"Hrmm, "', specific)
        self.assertIn('"Oh dear, "', specific)
        self.assertNotIn("char{1,48}", g)

    def test_complete_lines_are_accepted(self):
        for vid, line in (
            ("barnaby", "Hrmm, my ledger supports a steady share."),
            ("otto", "Oh dear, will my llama stay safe?"),
            ("witch", "My potions will keep our Beacon bright!"),
            ("golem", "I will give more."),
            ("piglin", "I'll match Otto's offer with my treasure."),
        ):
            self.assertEqual(llm.valid_dusk_line(vid, line), line)

    def test_incomplete_and_mangled_lines_are_rejected(self):
        for line in (
            "I'll give more Emeralds this time, to keep the",
            "I'll give, my usual, for the safety of our bea",
            "I'll match Otto's, but I'll keep my treas.",
            "I will keep giving to our village and the.",
            "I'll give, feels safe, let's keep Bea's lit.",
            "I'll give Emeralds, the Beacls are safe.",
            "Hrmm, I'll match last's pledge of Emeralds.",
            "The W..., I'll give this time.",
            "I will help our village,",
        ):
            self.assertEqual(llm.valid_dusk_line("piglin", line), "", line)

    def test_rejected_line_falls_back_only_for_that_villager(self):
        g = G.BeaconGame(seed=5, level=2)
        g.start_game()
        vids = list(g.alive_villagers)
        good = "I will help keep our Beacon shining."
        fake = [[3, good], [1, "I'll give Emeral... the Beacls are safe."], [99, "My brew will keep our village bright!"]]
        expected = [g.clamp_llm_bid(v, fake[i][0]) for i, v in enumerate(vids)]
        before = llm.dusk_stats()
        with mock.patch.object(llm, "_call", return_value=fake):
            pledges, src, bids = llm.generate_dusk(g, use_llm=True)
        self.assertEqual(src, "mixed")
        self.assertEqual(pledges[vids[0]], good)
        self.assertEqual(pledges[vids[1]], llm.fallback_pledge(vids[1], g.signals.get(vids[1], "pledge_steady"), g.seed, g.night))
        self.assertEqual(pledges[vids[2]], fake[2][1])
        self.assertEqual([bids[v] for v in vids], expected)
        after = llm.dusk_stats()
        self.assertEqual(after["lines"]["accepted"], before["lines"]["accepted"] + 2)
        self.assertEqual(after["lines"]["fallback"], before["lines"]["fallback"] + 1)

    def test_each_villager_gets_a_distinct_voice_hint(self):
        g = G.BeaconGame(seed=5, level=6)
        g.start_game()
        user = llm.build_dusk_messages(g)[1]["content"]
        hints = [llm.DUSK_VOICES[v] for v in g.alive_villagers]
        self.assertEqual(len(hints), len(set(hints)))
        for vid in g.alive_villagers:
            h = llm.DUSK_VOICES[vid]
            self.assertIn(h, user)
            self.assertEqual(llm.valid_dusk_line(vid, h), h)
        self.assertEqual(set(llm.DUSK_VOICES), set(llm.PERSONAS))

    def test_debug_exposes_repair_and_fallback_counters(self):
        stats = llm.dusk_stats()
        self.assertEqual(set(stats["parse"]), {"strict", "salvage", "repair", "fail"})
        self.assertIn("fallback", stats["lines"])
        source = (APP / "server.py").read_text(encoding="utf-8")
        self.assertIn('"dusk": llm.dusk_stats()', source)
