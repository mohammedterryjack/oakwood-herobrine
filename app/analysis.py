"""v29: "How you could have won" counterfactual replay (Lv 1-6).

After Game Over, replay the same seed with the rule-based villager pledges (no LLM)
and search alternative lines of player pledges. Each rollout ends at
(villagers alive, your final Emeralds). Pure Python, no LLM, budget well under 1 s.
"""
import copy
import random
import time

import game as G

ROLLOUTS = 1200
TIME_BUDGET_S = 0.8


def _clone(g):
    """Fast copy of a game in progress (history records are never mutated after append)."""
    c = copy.copy(g)
    c.alive = dict(g.alive)
    c.killed_night = dict(g.killed_night)
    c.casualties = list(g.casualties)
    c.wallets = dict(g.wallets)
    c.history = list(g.history)
    c.total_contributed = dict(g.total_contributed)
    c.player_challenges = list(g.player_challenges)
    c.llm_bids = {}
    c.bid_sources = {}
    c._kr = copy.copy(g._kr)
    c.rng = copy.copy(g.rng)
    return c


def _fresh(seed, level, avatar):
    g = G.BeaconGame(seed=seed, level=level, avatar=avatar)
    g._compute_signals = lambda: None  # signals only feed the LLM prompt
    g.start_game()
    return g


def _play_night(g, amount, challenge):
    amount = max(0, min(int(amount), g.wallets[G.PLAYER_ID]))
    if challenge and not g.alive.get(challenge, False):
        challenge = None
    g.submit_contribution(amount, challenge=challenge)
    if g.phase == "reveal":
        g.advance_night()


def _outcome(g, line):
    lost = bool(g.lost)
    rank = g.player_rank()
    return {
        "line": list(line),
        "alive": len(g.alive_villagers),
        "emeralds": int(g.wallets[G.PLAYER_ID]),
        "rank": rank,
        "lost": lost,
        "win": (not lost) and rank == 1,
        "taken": [len(h.get("killed_this_night") or []) for h in g.history],
    }


def _run_line(start, chooser, challenges):
    g = _clone(start)
    line = []
    while g.phase == "dusk" and len(line) < g.max_nights:
        night_idx = len(line)
        amt = chooser(g, night_idx)
        amt = max(0, min(int(amt), g.wallets[G.PLAYER_ID]))
        line.append(amt)
        ch = challenges[night_idx] if night_idx < len(challenges) else None
        _play_night(g, amt, ch)
    return _outcome(g, line)


def _fair(g):
    return max(1, -(-g.threshold // max(1, len(g.alive_player_ids()))))


def _ordinal(n):
    if 10 <= n % 100 <= 20:
        return "%dth" % n
    return "%d%s" % (n, {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def _frontier(points):
    """Non-dominated (more villagers alive and more Emeralds are both better)."""
    uniq = sorted(set(points), key=lambda p: (-p[0], -p[1]))
    front = []
    best_y = None
    for x, y in uniq:
        if best_y is None or y > best_y:
            front.append((x, y))
            best_y = y
    front.sort()
    return front


def analyse(game, rollouts=ROLLOUTS, budget_s=TIME_BUDGET_S):
    t0 = time.perf_counter()
    with game.lock:
        if game.chicken or game.phase != "gameover" or not game.history:
            return None
        seed, level, avatar = game.seed, game.level, game.avatar
        actual_line = [h["contributions"].get(G.PLAYER_ID, 0) for h in game.history]
        challenges = [h.get("challenge") for h in game.history]
        actual = {
            "alive": len(game.alive_villagers),
            "emeralds": int(game.wallets[G.PLAYER_ID]),
            "rank": game.player_rank(),
            "lost": bool(game.lost),
            "line": actual_line,
            "taken": [len(h.get("killed_this_night") or []) for h in game.history],
        }
    actual["win"] = (not actual["lost"]) and actual["rank"] == 1
    start = _fresh(seed, level, avatar)
    rng = random.Random(f"howwon:{seed}:{level}")
    results = []

    # Reference replay of your own line with the rule-based villagers.
    base = _run_line(start, lambda g, i: actual_line[i] if i < len(actual_line) else 0, challenges)
    results.append(base)

    fixed = [
        lambda g, i: 0,
        lambda g, i: 1,
        lambda g, i: 2,
        lambda g, i: 3,
        lambda g, i: _fair(g),
        lambda g, i: _fair(g) + 1,
        lambda g, i: g.wallets[G.PLAYER_ID],
        lambda g, i: 0 if i % 2 else _fair(g),
        lambda g, i: (actual_line[i] if i < len(actual_line) else 2),
    ]
    for f in fixed:
        results.append(_run_line(start, f, challenges))

    n_random = max(0, rollouts - len(results))
    for k in range(n_random):
        if k % 50 == 0 and time.perf_counter() - t0 > budget_s:
            break
        mode = k % 6
        if mode == 0:
            # Mutation of your own line.
            def ch(g, i, src=actual_line):
                v = src[i] if i < len(src) else 2
                return v + rng.choice((-2, -1, -1, 0, 1, 1, 2)) if rng.random() < 0.6 else v
        elif mode == 1:
            # Mutation of the best line so far (hill climbing).
            pool = [r for r in results if r["win"]] or results
            best = max(pool, key=lambda r: (r["win"], r["alive"], r["emeralds"]))
            src = best["line"]

            def ch(g, i, src=src):
                v = src[i] if i < len(src) else 2
                return v + rng.choice((-1, 0, 1)) if rng.random() < 0.5 else v
        elif mode == 2:
            p = rng.choice((0, 1, 2, 3, 4))
            ch = lambda g, i, p=p: p
        elif mode == 3:
            ch = lambda g, i: rng.randint(0, min(5, g.wallets[G.PLAYER_ID]))
        elif mode == 4:
            ch = lambda g, i: max(0, _fair(g) + rng.choice((-1, 0, 0, 1)))
        else:
            # Save early, give late (or the reverse).
            flip = rng.random() < 0.5
            ch = lambda g, i, flip=flip: (rng.randint(2, 4) if (i >= 2) == flip else rng.randint(0, 1))
        results.append(_run_line(start, ch, challenges))

    # Pick the recommendation, always judged against the game you actually played.
    def score(r):
        # wins first, then better rank, then villagers saved, then your Emeralds
        return (r["win"], -r["rank"] if not r["lost"] else -99, r["alive"], r["emeralds"])

    wins = [r for r in results if r["win"]]
    pick = None
    if actual["win"]:
        better = [r for r in wins if r["emeralds"] > actual["emeralds"]
                  or (r["emeralds"] == actual["emeralds"] and r["alive"] > actual["alive"])]
        if better:
            pick = max(better, key=lambda r: (r["emeralds"], r["alive"], -sum(r["line"])))
    elif wins:
        pick = max(wins, key=lambda r: (r["alive"], r["emeralds"], -sum(r["line"])))
    else:
        cand = max(results, key=lambda r: (score(r), -sum(r["line"])))
        if score(cand) > score(actual) and cand["line"] != actual["line"]:
            pick = cand

    pts = [(r["alive"], r["emeralds"]) for r in results]
    pts.append((actual["alive"], actual["emeralds"]))
    front = _frontier(pts)
    win_pts = sorted({(r["alive"], r["emeralds"]) for r in results if r["win"]} |
                     ({(actual["alive"], actual["emeralds"])} if actual["win"] else set()))

    best = None
    if pick is not None:
        target = None
        if win_pts:
            sx = max(1, max(p[0] for p in pts))
            sy = max(1, max(p[1] for p in pts))
            front_wins = [p for p in win_pts if p in set(front)] or win_pts
            target = min(front_wins, key=lambda p: ((p[0] - pick["alive"]) / sx) ** 2 + ((p[1] - pick["emeralds"]) / sy) ** 2)
        else:
            target = None  # nobody finished 1st: no arrow
        delta = pick["emeralds"] - actual["emeralds"]
        n = max(len(pick["line"]), len(actual_line))
        best = {
            "line": pick["line"],
            "alive": pick["alive"],
            "emeralds": pick["emeralds"],
            "rank": pick["rank"],
            "win": pick["win"],
            "lost": pick["lost"],
            "delta": delta,
            "arrow_to": list(target) if target else None,
        }
        give = ",".join(str(x) for x in pick["line"])
        was = ",".join(str(x) for x in actual_line)
        dd = "%s%d" % ("+" if delta >= 0 else "\u2212", abs(delta))
        if pick["lost"]:
            tail = "village lost, %d \U0001F48E (%s)" % (pick["emeralds"], dd)
        elif pick["win"]:
            tail = "1st with %d \U0001F48E (%s)" % (pick["emeralds"], dd)
        else:
            tail = "%s, %d alive, %d \U0001F48E (%s)" % (_ordinal(pick["rank"]), pick["alive"], pick["emeralds"], dd)
        best["summary"] = "Give %s instead of %s \u2192 %s" % (give, was, tail)
        # Night strip: your pledge vs the better line; costliest = most villagers lost, then biggest overpay.
        strip = []
        for i in range(n):
            you = actual_line[i] if i < len(actual_line) else None
            alt = pick["line"][i] if i < len(pick["line"]) else None
            taken = actual["taken"][i] if i < len(actual["taken"]) else 0
            strip.append({"night": i + 1, "you": you, "best": alt, "taken": taken})
        def cost(s):
            over = (s["you"] or 0) - (s["best"] if s["best"] is not None else (s["you"] or 0))
            return (s["taken"], abs(over))
        if strip:
            worst = max(range(len(strip)), key=lambda i: cost(strip[i]))
            strip[worst]["costly"] = True
        best["nights"] = strip

    elapsed = (time.perf_counter() - t0) * 1000.0
    return {
        "seed": seed,
        "level": level,
        "avatar": avatar,
        "villagers_total": len(G.LEVEL_CONFIGS[level]["villagers"]),
        "rollouts": len(results),
        "ms": round(elapsed, 1),
        "actual": actual,
        "samples": [[x, y] for x, y in pts],
        "frontier": [[x, y] for x, y in front],
        "win_points": [[x, y] for x, y in win_pts],
        "best": best,
        "rules_replay": {"alive": base["alive"], "emeralds": base["emeralds"], "rank": base["rank"]},
    }
