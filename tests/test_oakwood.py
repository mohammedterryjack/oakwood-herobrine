"""Comprehensive unit + HTTP + balance tests for Oakwood v11 (6-level ladder + Steve/Alex)."""
import json
import sys
import threading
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
            g = G.BeaconGame(seed=100 + lv, level=lv)
            g.start_game()
            while g.phase == "dusk":
                g.submit_contribution(0)
                if g.phase == "reveal":
                    g.advance_night()
            self.assertEqual(g.phase, "gameover", f"Lv {lv} did not reach gameover")
            self.assertEqual(g.wards, 0, f"Lv {lv} did not lose on 0 contributions")
            st = g.state()
            self.assertFalse(st["gameover"]["survived"])
            self.assertEqual(st["gameover"]["outcome"]["tier"], "lost")
            self.assertIsNone(st["gameover"]["next_level"])

    def test_dawn_victory_and_next_level_at_every_level(self):
        for lv in range(1, 7):
            g = G.BeaconGame(seed=200 + lv, level=lv)
            g.start_game()
            while g.phase == "dusk":
                target = None
                if g.history and g.wallets[G.PLAYER_ID] >= G.CALLOUT_COST:
                    last_c = g.history[-1]["contributions"]
                    lowest = min(g.villagers, key=lambda v: last_c[v])
                    if last_c[lowest] <= 1:
                        target = lowest
                if target:
                    g.set_callout(target)
                amt = min(2, g.max_player_contribution())
                g.submit_contribution(amt)
                if g.phase == "reveal":
                    g.advance_night()
            self.assertEqual(g.phase, "gameover")
            self.assertGreater(g.wards, 0, f"Smart play failed to survive Lv {lv}")
            st = g.state()
            self.assertTrue(st["gameover"]["survived"])
            self.assertEqual(st["gameover"]["total_players"], lv + 2)
            expected_next = lv + 1 if lv < 6 else None
            self.assertEqual(st["gameover"]["next_level"], expected_next)

    def test_callout_mechanics_and_freerider_punishment(self):
        g = G.BeaconGame(seed=42, level=4)
        g.start_game()
        fr = [v for v, a in g.archetypes.items() if a == "free_rider"][0]
        g.set_callout(fr)
        self.assertEqual(g.pending_callout, fr)
        self.assertEqual(g.max_player_contribution(), G.INITIAL_EMERALDS - G.CALLOUT_COST)
        rec = g.submit_contribution(2)
        self.assertEqual(rec["callout"], fr)
        self.assertEqual(rec["punished"], fr)
        self.assertGreaterEqual(rec["callout_gain"], 2)
        # Archetypes stay hidden during dusk/reveal and are revealed only at gameover
        self.assertNotIn("archetype", g.state()["villagers"][0])
        self.assertNotIn("signals", g.state()["last_night"])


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
        code, _, _ = self._req("/api/config", {"level": 7})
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
        self.assertIn("oakwood_cleared_levels", html)

    def test_index_html_enforces_progressive_level_unlocking(self):
        code, raw, _ = self._req("/")
        self.assertEqual(code, 200)
        html = raw.decode("utf-8")
        # Frontier is derived from cleared levels: Lv 1 open, beating Lv N opens Lv N+1.
        self.assertIn("function highestUnlocked()", html)
        self.assertIn("Math.min(6, maxCleared + 1)", html)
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


if __name__ == "__main__":
    unittest.main()
