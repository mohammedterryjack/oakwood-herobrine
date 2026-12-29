import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import game as G


def blank(level=3):
    g = G.BeaconGame(seed=1, level=level)
    g.start_game()
    return g


class TestLivesOnYourHands(unittest.TestCase):
    def test_proportional_shortfall(self):
        g = blank()
        # fair share 2. Shortfalls: you 2, barnaby 1, otto 0. Deaths 3.
        g.history = [{
            "threshold": 6,
            "contributions": {"you": 0, "barnaby": 1, "otto": 2},
            "killed_this_night": ["a", "b", "c"],
        }]
        blame = g.lives_on_your_hands()
        self.assertAlmostEqual(blame["you"], 2.0)
        self.assertAlmostEqual(blame["barnaby"], 1.0)
        self.assertAlmostEqual(blame["otto"], 0.0)

    def test_equal_split_when_nobody_below_fair_share(self):
        g = blank()
        g.history = [{
            "threshold": 6,
            "contributions": {"you": 2, "barnaby": 3, "otto": 4},
            "killed_this_night": ["a", "b"],
        }]
        blame = g.lives_on_your_hands()
        for pid in ("you", "barnaby", "otto"):
            self.assertAlmostEqual(blame[pid], 2 / 3)

    def test_warning_and_lit_nights_add_nothing(self):
        g = blank()
        g.history = [
            {"threshold": 6, "contributions": {"you": 0, "barnaby": 0, "otto": 0}, "killed_this_night": [], "warning": True},
            {"threshold": 6, "contributions": {"you": 3, "barnaby": 3, "otto": 3}, "killed_this_night": []},
        ]
        blame = g.lives_on_your_hands()
        self.assertEqual(sum(blame.values()), 0)

    def test_blame_sums_across_death_nights(self):
        g = blank()
        g.history = [
            {"threshold": 6, "contributions": {"you": 0, "barnaby": 2, "otto": 4}, "killed_this_night": ["barnaby"]},
            {"threshold": 6, "contributions": {"you": 0, "otto": 4}, "killed_this_night": ["otto"]},
        ]
        blame = g.lives_on_your_hands()
        # night 1 fair 2, shortfalls you 2, others 0, one death -> you 1
        # night 2 fair 3, shortfalls you 3, otto 0, one death -> you 1
        self.assertAlmostEqual(blame["you"], 2.0)
        self.assertAlmostEqual(blame["barnaby"], 0.0)
        self.assertAlmostEqual(blame["otto"], 0.0)

    def test_frontier_prefers_fewer_lives_and_more_kept(self):
        g = blank(level=1)
        g.history = [{
            "threshold": 6,
            "contributions": {"you": 0, "barnaby": 0, "otto": 6},
            "killed_this_night": ["barnaby"],
        }]
        g.wallets = {"you": 8, "barnaby": 1, "otto": 4}
        g.phase = "gameover"
        players = [
            {"id": "you", "is_player": True, "avatar": "steve", "alive": True, "total_contributed": 0, "final_wallet": 8, "name": "Steve"},
            {"id": "barnaby", "is_player": False, "avatar": "barnaby", "alive": False, "total_contributed": 0, "final_wallet": 1, "name": "Barnaby"},
            {"id": "otto", "is_player": False, "avatar": "otto", "alive": True, "total_contributed": 6, "final_wallet": 4, "name": "Otto"},
        ]
        pa = g.pareto_stats(players)
        self.assertEqual(pa["x_axis"], "lives")
        self.assertEqual(pa["optimal"]["lives"], 0)
        by = {p["id"]: p for p in pa["points"]}
        self.assertAlmostEqual(by["you"]["lives"] + by["barnaby"]["lives"] + by["otto"]["lives"], 1.0)
        # you and barnaby share the death; otto gave enough and kept less than you, so you dominates them if lives equal and kept higher
        self.assertIn("you", pa["frontier"])

    def test_lv7_axis_stays_emeralds_given(self):
        g = G.BeaconGame(seed=2, level=7)
        g.start_game()
        while g.phase != "gameover":
            if g.phase == "dusk":
                g.submit_contribution(min(2, g.wallets["you"]))
            elif g.phase == "reveal":
                g.advance_night()
            else:
                break
        pa = g.state()["game_theory_stats"]["pareto"]
        self.assertEqual(pa["mode"], "chicken")
        self.assertEqual(pa["x_axis"], "given")


if __name__ == "__main__":
    unittest.main()
