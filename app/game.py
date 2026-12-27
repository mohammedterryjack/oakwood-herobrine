"""Oakwood game logic (v3): procedural Herobrine mystery with emergent mechanics.

Rules
  1. One random villager is Herobrine in disguise and tells ONE lie about where
     he was last night. Innocents tell the truth once they trust you. Map omens
     (2x2 tunnel, dead tree, redstone torch, sand pyramid) reveal where
     Herobrine really was.
  2. 8 actions until midnight. Each dialogue reply costs 1; inspecting is free.
     Day -> Dusk -> Night as the clock runs down.
  3. Bayesian Prisoner's Dilemma: TRUST (cooperate), PRESS/CONFRONT (defect),
     and SILLY (safe screening probe), with Town Panic (0..3) and Lockdown at 3.
"""
import os
import sys
import random
import threading
import time
from collections import deque

import llm
import mystery as M
from renderer import TOWN

T = 16
NPCS = M.NPCS
NAMES = M.NAMES
NPC_POS = {"barnaby": (5, 4), "steve": (14, 4), "grim": (10, 4),
           "alex": (13, 9), "normal_steve": (17, 8)}

# Inspectable omens on the map: omen -> tiles it occupies
OMEN_TILES = {
    "tunnel": [(9, 6), (10, 6), (9, 7), (10, 7)],
    "tree": [(17, 9), (2, 9)],
    "torch": [(4, 6), (15, 6), (7, 9), (12, 9)],
    "pyramid": [(17, 11)],
}
TILE_OMEN = {t: o for o, ts in OMEN_TILES.items() for t in ts}

# On-screen control rectangles (x0, y0, x1, y1)
DPAD = {
    "up": (20, 184, 38, 202),
    "left": (2, 202, 20, 220),
    "right": (38, 202, 56, 220),
    "down": (20, 220, 38, 238),
}
BTN_TALK = (262, 188, 316, 211)
BTN_CLUES = (262, 215, 316, 238)

CHOICE_RECTS = [(6, 156, 313, 180), (6, 183, 313, 207), (6, 210, 313, 234)]
LEAVE_RECT = (262, 6, 313, 24)
INSPECT_OK = (110, 170, 210, 194)

SPEED = 84.0  # px per second
MAX_PANIC = 3
TACTICS = ["trust", "press", "silly"]
SILLY_AGAIN = {
    "barnaby": "SILLY: Still trading potatoes for gossip?",
    "steve": "SILLY: Did the chicken come back?",
    "alex": "SILLY: Could redstone toast a potato?",
    "grim": "SILLY: Do golems dream of emeralds?",
    "normal_steve": "SILLY: Blink three times if you're normal!",
}


def _inside(r, x, y):
    return r[0] <= x <= r[2] and r[1] <= y <= r[3]


def accuse_rect(i):
    y0 = 162 + i * 15
    return (176, y0, 314, y0 + 14)


class Game:
    def __init__(self, seed=None):
        self.lock = threading.RLock()
        self.next_seed = seed
        self.game_no = 0
        self.llm_ok = None
        self.frame_no = 0
        self.reset()

    def reset(self, seed=None):
        if seed is None:
            seed = self.next_seed
        self.next_seed = None
        self.game_no += 1
        self.case = M.generate(seed)
        self.rng = random.Random(self.case.seed * 31 + 7)
        self.mode = "title"
        self.px, self.py = 9 * T, 11 * T
        self.facing = "up"
        self.moving = False
        self.target = None
        self.path = []
        self.walk_after = None
        self.queued_dir = None
        self.step_t = 0.0
        self.left = M.TURNS
        self.panic = 0
        self.tactic_counts = {"trust": 0, "press": 0, "silly": 0, "confront": 0}
        self.defected_by = set()
        self.screened = {}
        self.mood = {n: "NEUTRAL" for n in NPCS}
        self.strikes = {n: 0 for n in NPCS}
        self.closed = {n: False for n in NPCS}
        self.met = {n: False for n in NPCS}
        self.known_claim = {}
        self.known_seen = {}
        self.omens_found = []
        self.glow_seen = set()
        self.memory = {n: [] for n in NPCS}
        self.conv = None
        self.inspect = None
        self.ending = None
        self.accuse_sel = None
        self.pressed = None
        self.pressed_until = 0
        self.last_tick = time.time()
        self.turns = 0
        self.latencies = []
        self.tok_s_samples = []
        self.last_tok_s = None
        self.llm_turns = 0
        self.fallback_turns = 0
        self.log = []
        self.toast = None
        self.toast_until = 0
        self.midnight = False
        self.speak_seq = 0
        self.speak_who = None

    # ------------------------------------------------------------ helpers
    @property
    def phase(self):
        return M.phase_for(self.left)

    def tile_of_player(self):
        return int((self.px + 8) // T), int((self.py + 18) // T)

    def solid(self, tx, ty):
        if not (0 <= tx < 20 and 0 <= ty < 15):
            return True
        if TOWN.solid[ty][tx]:
            return True
        for _n, (nx, ny) in NPC_POS.items():
            if (nx, ny) == (tx, ty):
                return True
        return False

    def nearby_npc(self):
        ptx, pty = self.tile_of_player()
        best, bd = None, 99
        for n, (nx, ny) in NPC_POS.items():
            dd = abs(nx - ptx) + abs(ny - pty)
            if dd <= 2 and dd < bd:
                best, bd = n, dd
        fx, fy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[self.facing]
        for n, (nx, ny) in NPC_POS.items():
            if (nx, ny) in [(ptx + fx * k, pty + fy * k) for k in (1, 2)]:
                return n
        return best

    def nearby_omen(self):
        ptx, pty = self.tile_of_player()
        fx, fy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[self.facing]
        for k in (1, 2):
            t = (ptx + fx * k, pty + fy * k)
            if t in TILE_OMEN:
                return TILE_OMEN[t]
        best, bd = None, 99
        for t, o in TILE_OMEN.items():
            dd = abs(t[0] - ptx) + abs(t[1] - pty)
            if dd <= 1 and dd < bd:
                best, bd = o, dd
        return best

    def face_towards(self, tx, ty):
        ptx, pty = self.tile_of_player()
        dx, dy = tx - ptx, ty - pty
        if abs(dx) > abs(dy):
            self.facing = "right" if dx > 0 else "left"
        elif dy:
            self.facing = "down" if dy > 0 else "up"

    def set_toast(self, text, secs=2.5):
        self.toast = text
        self.toast_until = time.time() + secs

    # ------------------------------------------------------------ movement
    def try_step(self, d, queue=False):
        if self.moving:
            if queue:
                self.queued_dir = d
            return
        self.queued_dir = None
        dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[d]
        self.facing = d
        ptx, pty = self.tile_of_player()
        nx, ny = ptx + dx, pty + dy
        if self.solid(nx, ny):
            return
        self.moving = True
        self.target = (nx * T, ny * T - 6)

    def bfs(self, start, goals):
        goals = set(goals)
        if start in goals:
            return []
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                nxt = (cur[0] + dx, cur[1] + dy)
                if nxt in prev or self.solid(*nxt):
                    continue
                prev[nxt] = cur
                if nxt in goals:
                    path = [nxt]
                    while prev[path[-1]] != start:
                        path.append(prev[path[-1]])
                    return list(reversed(path))
                q.append(nxt)
        return None

    def _adjacent_goals(self, tiles):
        goals = set()
        for (nx, ny) in tiles:
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                t = (nx + dx, ny + dy)
                if not self.solid(*t) and t not in tiles:
                    goals.add(t)
        return list(goals)

    def walk_to_tile(self, tx, ty, after=None):
        path = self.bfs(self.tile_of_player(), [(tx, ty)])
        if path is None:
            return False
        self.path = path
        self.walk_after = after
        self.queued_dir = None
        return True

    def walk_to_npc(self, n):
        goals = self._adjacent_goals([NPC_POS[n]])
        start = self.tile_of_player()
        if start in goals:
            self.start_conversation(n)
            return
        path = self.bfs(start, goals)
        if path is None:
            return
        self.path = path
        self.walk_after = ("talk", n)
        self.queued_dir = None

    def walk_to_omen(self, o):
        goals = self._adjacent_goals(OMEN_TILES[o])
        start = self.tile_of_player()
        if start in goals:
            self.inspect_omen(o)
            return
        path = self.bfs(start, goals)
        if path is None:
            return
        self.path = path
        self.walk_after = ("inspect", o)
        self.queued_dir = None

    def tick(self):
        with self.lock:
            now = time.time()
            dt = min(0.1, now - self.last_tick)
            self.last_tick = now
            self.frame_no += 1
            if self.pressed and now > self.pressed_until:
                self.pressed = None
            if self.toast and now > self.toast_until:
                self.toast = None
            if self.mode != "overworld":
                return
            if not self.moving and self.path:
                ntx, nty = self.path.pop(0)
                ptx, pty = self.tile_of_player()
                d = {(0, -1): "up", (0, 1): "down", (-1, 0): "left", (1, 0): "right"}.get((ntx - ptx, nty - pty))
                if d:
                    self.try_step(d)
                if not self.moving:
                    self.path = []
            if self.moving:
                tx, ty = self.target
                dist = SPEED * dt
                dx, dy = tx - self.px, ty - self.py
                if abs(dx) <= dist and abs(dy) <= dist:
                    self.px, self.py = tx, ty
                    self.moving = False
                    self.target = None
                    if not self.path and self.walk_after:
                        act = self.walk_after
                        self.walk_after = None
                        if act[0] == "talk":
                            nx, ny = NPC_POS[act[1]]
                            self.face_towards(nx, ny)
                            self.start_conversation(act[1])
                        elif act[0] == "inspect":
                            self._face_omen(act[1])
                            self.inspect_omen(act[1])
                    elif not self.path and self.queued_dir:
                        qd = self.queued_dir
                        self.queued_dir = None
                        self.try_step(qd)
                else:
                    if dx:
                        self.px += dist if dx > 0 else -dist
                    if dy:
                        self.py += dist if dy > 0 else -dist
                self.step_t += dt

    def _face_omen(self, o):
        ptx, pty = self.tile_of_player()
        best = min(OMEN_TILES[o], key=lambda t: abs(t[0] - ptx) + abs(t[1] - pty))
        self.face_towards(*best)

    # ------------------------------------------------------------ omens
    def inspect_omen(self, o):
        c = self.case
        place = c.omen_place()
        first = o not in self.omens_found
        if first:
            self.omens_found.append(o)
        self.inspect = {"omen": o, "place": place, "first": first,
                        "lines": llm.omen_lines(o, place)}
        self.mode = "inspect"
        self.path = []

    # ------------------------------------------------------------ notebook
    def sightings(self):
        return [(w,) + v for w, v in self.known_seen.items()]

    def omen_places(self):
        return [self.case.omen_place()] if self.omens_found else []

    def suspects_left(self):
        return self.case.consistent_culprits(dict(self.known_claim), self.sightings(), self.omen_places())

    def contradictions(self):
        """Short notebook lines for contradictions the player can see."""
        out = []
        claims = self.known_claim
        for (w, s, p) in self.sightings():
            if s in claims and claims[s] != p:
                out.append(f"! {NAMES[w]} saw {NAMES[s]} {M.AT[p]}")
                out.append(f"  but {NAMES[s]} says {M.AT[claims[s]]}")
        for p in M.PLACES:
            who = [n for n in NPCS if claims.get(n) == p]
            if len(who) > 1 and not out:
                out.append(f"! {' & '.join(NAMES[n] for n in who)}")
                out.append(f"  both say {M.AT[p]}")
        if not out:
            left = self.suspects_left()
            if len(left) == 1:
                # Hint that the case is solvable, without naming the culprit.
                out.append("! The clues now fit only one villager.")
                out.append("  Compare SAYS with SAW and the omens.")
        return out[:4]

    # ------------------------------------------------------------ conversation
    def confront_evidence(self, n):
        """Evidence that contradicts n's claimed alibi (or None)."""
        c = self.case
        if n not in self.known_claim:
            return None
        claim = self.known_claim[n]
        for (w, s, p) in self.sightings():
            if s == n and p != claim:
                return ("seen", w, p)
        if self.omens_found and c.omen_place() != claim:
            dbl = [m for m in NPCS if m != n and self.known_claim.get(m) == claim]
            if dbl:
                return ("omen", dbl[0], c.omen_place())
        dbl = [m for m in NPCS if m != n and self.known_claim.get(m) == claim]
        if dbl:
            return ("double", dbl[0], claim)
        return None

    def _confront_label(self, n, ev):
        if not ev:
            return llm.PRESS_LABEL[n]
        short = {k: ("N.Steve" if k == "normal_steve" else NAMES[k]) for k in NPCS}
        kind = ev[0]
        if kind == "seen":
            _, w, p = ev
            return f"CONFRONT: {short[w]} saw you {M.AT[p]}!"
        if kind == "omen":
            _, m, _op = ev
            claim = self.known_claim.get(n, "")
            return f"CONFRONT: {short[m]} also claims {claim}!"
        if kind == "double":
            _, m, claim = ev
            return f"CONFRONT: {short[m]} also says {claim}!"
        return "CONFRONT: Your story doesn't add up!"

    def strategy_profile(self):
        """Summarize the player's game-theory style for the ending screen."""
        t = self.tactic_counts["trust"]
        p = self.tactic_counts["press"] + self.tactic_counts["confront"]
        s = self.tactic_counts["silly"]
        if t + p + s == 0:
            return "Silent Observer"
        if t >= p + 2 and t >= s:
            return "Trust Builder"
        if p >= t + 2 and p >= s:
            return "Iron Interrogator"
        if s >= t and s >= p and s >= 2:
            return "Witty Screener"
        return "Sharp Strategist"

    def choice_labels(self, n):
        ev = self.confront_evidence(n)
        press = self._confront_label(n, ev)
        # Follow-up prompts change once the notebook already has this villager's
        # alibi / sighting, so repeated visits don't show the same three lines.
        if self.panic >= MAX_PANIC:
            trust = "TRUST: Locked (Panic 3/3! Use SILLY)"
        elif n in self.known_claim and n in self.known_seen:
            trust = "TRUST: Share notes & calm Oakwood."
        elif n in self.known_claim:
            trust = "TRUST: Share a clue - who did you see?"
        else:
            trust = llm.TRUST_LABEL[n]
        silly = llm.SILLY_LABEL[n]
        if self.memory[n]:
            silly = SILLY_AGAIN[n]
        return [trust, press, silly]

    def start_conversation(self, n):
        self.mode = "dialogue"
        self.path = []
        again = self.met[n]
        self.met[n] = True
        if self.closed[n]:
            text = llm.CLOSED_LINE[n]
            emo = "ANGRY"
        else:
            text = llm.greeting(n, again)
            emo = self.mood[n]
        self.conv = {
            "npc": n, "emotion": emo, "text": text,
            "choices": self.choice_labels(n), "thinking": False,
            "pending": None, "turn": 0, "flash": None, "flash_until": 0,
            "last_latency": None, "glow": n in self.glow_seen,
        }
        self.speak_seq += 1
        self.speak_who = n

    def _spend(self):
        self.left = max(0, self.left - 1)
        self.turns += 1

    def choose(self, idx):
        c = self.conv
        if not c or c["thinking"] or idx >= 3:
            return
        n = c["npc"]
        if self.closed[n] or self.left <= 0:
            return
        tactic = TACTICS[idx]
        if tactic == "trust" and self.panic >= MAX_PANIC:
            c["flash"] = "PANIC LOCKDOWN! USE SILLY/PRESS"
            c["flash_until"] = time.time() + 3.0
            return
        label = c["choices"][idx]
        self._spend()
        outcome = self._resolve(n, tactic)
        c["thinking"] = True
        c["picked"] = label
        c["turn"] += 1
        mem = list(self.memory[n])

        def work():
            t0 = time.time()
            try:
                res = llm.npc_line(n, tactic, label, outcome, mem)
            except Exception as e:
                # Never leave the dialogue stuck on "thinking" if the worker fails.
                sys.stderr.write("dialogue worker error: %r\n" % e)
                try:
                    reply = llm.fix_voice(n, llm._fallback_v3(n, outcome))
                except Exception:
                    reply = "..."
                res = {"reply": reply, "source": "fallback", "error": str(e)[:200]}
            res["latency"] = time.time() - t0
            with self.lock:
                if self.conv is c:
                    c["pending"] = (tactic, label, outcome, res)
        threading.Thread(target=work, daemon=True).start()

    def _resolve(self, n, tactic):
        """Resolve the Bayesian Prisoner's Dilemma payoff for (n, tactic)."""
        case = self.case
        disp = case.disposition(n)
        culprit = disp == "herobrine"
        ev = self.confront_evidence(n) if tactic == "press" else None
        out = {
            "tactic": tactic, "culprit": culprit, "disposition": disp,
            "payoff": None, "reveal": None, "slip": False, "closed": False,
            "glow": False, "confront": ev, "silly_kind": None,
            "screen": None, "panic_delta": 0, "extra_turn_lost": 0,
        }
        panic_delta = 0

        if tactic == "trust":
            self.tactic_counts["trust"] += 1
            if disp == "coop":
                # Mutual Cooperation: 2-for-1 info payoff and calms the town.
                out["payoff"] = "mutual_trust"
                self.mood[n] = "HAPPY"
                self.strikes[n] = 0
                panic_delta = -1
                if n not in self.known_claim and n not in self.known_seen:
                    out["reveal"] = "both"
                elif n not in self.known_claim:
                    out["reveal"] = "claim"
                elif n not in self.known_seen:
                    out["reveal"] = "seen"
            elif disp == "skeptic":
                # Paranoid Innocent defects: truthful single clue, stalls you (-1 turn, +1 Panic).
                out["payoff"] = "defected"
                self.mood[n] = "SHOCKED"
                self.defected_by.add(n)
                panic_delta = 1
                if self.left > 0:
                    self.left = max(0, self.left - 1)
                    out["extra_turn_lost"] = 1
                if n not in self.known_claim:
                    out["reveal"] = "claim"
                elif n not in self.known_seen:
                    out["reveal"] = "seen"
            else:
                # Herobrine exploits your trust: slick lie, sabotages clock (-1 turn, +1 Panic).
                out["payoff"] = "betrayed"
                self.mood[n] = "HAPPY"
                self.defected_by.add(n)
                panic_delta = 1
                if self.left > 0:
                    self.left = max(0, self.left - 1)
                    out["extra_turn_lost"] = 1
                if n not in self.known_claim:
                    out["reveal"] = "claim"
                elif n not in self.known_seen:
                    out["reveal"] = "seen"

        elif tactic == "press":
            self.tactic_counts["confront" if ev else "press"] += 1
            if disp == "herobrine":
                out["payoff"] = "press_hit"
                self.mood[n] = "ANGRY" if ev else "SHOCKED"
                out["glow"] = True
                self.glow_seen.add(n)
                out["slip"] = bool(ev)
                if n not in self.known_claim:
                    out["reveal"] = "claim"
                elif n not in self.known_seen:
                    out["reveal"] = "seen"
            elif disp == "skeptic":
                # Paranoid Innocent respects a firm detective: truthful answer, no Panic.
                out["payoff"] = "press_firm"
                self.mood[n] = "ANGRY" if ev else "NEUTRAL"
                if n not in self.known_claim:
                    out["reveal"] = "claim"
                elif n not in self.known_seen:
                    out["reveal"] = "seen"
            else:
                # Pressing a Cooperative Innocent breaks trust (+1 Panic unless confronting).
                out["payoff"] = "press_hurt"
                self.strikes[n] += 1
                if not ev:
                    panic_delta = 1
                if self.strikes[n] >= 2:
                    self.mood[n] = "ANGRY"
                    self.closed[n] = True
                    out["closed"] = True
                else:
                    self.mood[n] = "SHOCKED" if not ev else "ANGRY"
                    if n not in self.known_claim:
                        out["reveal"] = "claim"
                    elif ev and n not in self.known_seen:
                        out["reveal"] = "seen"

        else:  # silly (safe screening probe)
            self.tactic_counts["silly"] += 1
            r = self.rng.random()
            if self.panic >= 2:
                panic_delta = -1
            if disp == "coop":
                self.screened[n] = "warm"
                out["screen"] = "warm"
                out["payoff"] = "screen_warm"
                out["silly_kind"] = "laugh"
                self.mood[n] = "HAPPY"
                self.strikes[n] = 0
                if r < 0.5:
                    if n not in self.known_claim:
                        out["reveal"] = "claim"
                    elif n not in self.known_seen:
                        out["reveal"] = "seen"
            elif disp == "skeptic":
                self.screened[n] = "guarded"
                out["screen"] = "guarded"
                out["payoff"] = "screen_guarded"
                out["silly_kind"] = "guarded"
                self.mood[n] = "SHOCKED"
            else:
                self.screened[n] = "guarded"
                out["screen"] = "guarded"
                out["payoff"] = "screen_guarded"
                if r < 0.4:
                    out["silly_kind"] = "slip"
                    out["slip"] = True
                    self.mood[n] = "SHOCKED"
                    out["glow"] = True
                    self.glow_seen.add(n)
                else:
                    out["silly_kind"] = "guarded"
                    self.mood[n] = "NEUTRAL"

        old_panic = self.panic
        self.panic = max(0, min(MAX_PANIC, self.panic + panic_delta))
        out["panic_delta"] = self.panic - old_panic
        out["panic"] = self.panic

        if out["reveal"] == "both":
            self.known_claim[n] = case.claimed_place(n)
            self.known_seen[n] = case.saw(n)
        elif out["reveal"] == "claim":
            self.known_claim[n] = case.claimed_place(n)
        elif out["reveal"] == "seen":
            self.known_seen[n] = case.saw(n)
        out["emotion"] = self.mood[n]
        out["claim"] = case.claimed_place(n)
        out["saw"] = case.saw(n)
        out["known_claim"] = self.known_claim.get(n)
        return out

    def _apply_pending(self):
        c = self.conv
        if not c or not c["pending"]:
            return
        tactic, label, outcome, res = c["pending"]
        c["pending"] = None
        c["thinking"] = False
        n = c["npc"]
        c["emotion"] = outcome["emotion"]
        c["glow"] = c["glow"] or outcome["glow"]
        c["text"] = res["reply"]
        c["last_latency"] = res["latency"]
        self.latencies.append(res["latency"])
        if res.get("source") == "llm":
            self.llm_turns += 1
        else:
            self.fallback_turns += 1
        if res.get("tok_s") is not None:
            self.last_tok_s = res["tok_s"]
            self.tok_s_samples.append(res["tok_s"])
        self.memory[n].append((label, res["reply"]))
        self.memory[n] = self.memory[n][-3:]
        payoff = outcome.get("payoff")
        if outcome["closed"]:
            c["flash"] = "REFUSES TO TALK!"
        elif payoff in ("defected", "betrayed"):
            if outcome.get("extra_turn_lost"):
                c["flash"] = "DEFECTED! -1 TURN! PANIC+"
            else:
                c["flash"] = "DEFECTED! PANIC+"
        elif payoff == "mutual_trust":
            if outcome["reveal"] == "both":
                c["flash"] = "MUTUAL TRUST! +2 CLUES"
            elif outcome.get("panic_delta", 0) < 0:
                c["flash"] = "MUTUAL TRUST! PANIC -1"
            elif outcome["reveal"] == "claim":
                c["flash"] = "MUTUAL TRUST! ALIBI"
            elif outcome["reveal"] == "seen":
                c["flash"] = "MUTUAL TRUST! SIGHTING"
            else:
                c["flash"] = "MUTUAL TRUST!"
        elif outcome["glow"]:
            c["flash"] = "EYES FLICKER WHITE!"
        elif payoff == "press_hurt" and outcome.get("panic_delta", 0) > 0:
            c["flash"] = "ALIBI NOTED! PANIC+" if outcome["reveal"] == "claim" else "TRUST BROKEN! PANIC+"
        elif outcome.get("screen"):
            tag = "SEEMS WARM" if outcome["screen"] == "warm" else "GUARDED"
            if outcome.get("panic_delta", 0) < 0:
                c["flash"] = f"PANIC -1! {tag}"
            elif outcome["reveal"] == "claim":
                c["flash"] = f"ALIBI! {tag}"
            elif outcome["reveal"] == "seen":
                c["flash"] = f"SIGHTING! {tag}"
            else:
                c["flash"] = f"READ: {tag}"
        elif outcome["reveal"] == "claim":
            c["flash"] = "ALIBI NOTED!"
        elif outcome["reveal"] == "seen":
            c["flash"] = "SIGHTING NOTED!"
        else:
            c["flash"] = None
        if self.left in (1, 2) and not outcome["closed"]:
            warn = "LAST TURN!" if self.left == 1 else "2 TURNS LEFT!"
            c["flash"] = warn if not c["flash"] else c["flash"]
            c["warn"] = warn
        else:
            c["warn"] = None
        c["flash_until"] = time.time() + 3.0
        c["choices"] = self.choice_labels(n)
        self.speak_seq += 1
        self.speak_who = n
        self.log.append({"npc": n, "tactic": tactic, "choice": label, "emotion": c["emotion"],
                         "reply": res["reply"], "latency": round(res["latency"], 2),
                         "tok_s": res.get("tok_s"), "eval_tokens": res.get("eval_tokens"),
                         "source": res.get("source"), "reveal": outcome["reveal"],
                         "payoff": payoff, "panic": self.panic,
                         "extra_turn_lost": outcome.get("extra_turn_lost", 0),
                         "glow": outcome["glow"], "closed": outcome["closed"],
                         "left": self.left, "error": res.get("error")})

    def leave_conversation(self):
        self.conv = None
        if self.left <= 0 and self.ending is None:
            # midnight: one last chance to accuse from the notebook
            self.mode = "clues"
            self.accuse_sel = None
            self.midnight = True
        else:
            self.mode = "overworld"

    # ------------------------------------------------------------ accusation
    def _finish(self, accused, reason):
        case = self.case
        win = accused == case.culprit
        recorded = []
        for witness, seen in self.known_seen.items():
            who, place = seen[0], seen[1]
            if who == case.culprit:
                recorded.append((witness, who, place))
        sightings = recorded if recorded else [(w,) + case.saw(w) for w in NPCS]
        steps = case.solution_steps(dict(case.claim), sightings,
                                    [case.omen_place()]) or []
        self.ending = {"accused": accused, "win": win, "reason": reason, "left": self.left,
                       "culprit": case.culprit, "skeptic": case.skeptic,
                       "lie": case.lie, "real": case.loc[case.culprit],
                       "steps": steps, "seed": case.seed,
                       "glow": case.culprit in self.glow_seen,
                       "panic": self.panic, "style": self.strategy_profile(),
                       "tactic_counts": dict(self.tactic_counts)}
        self.mode = "ending"

    def _accuse(self):
        self._finish(self.accuse_sel, "accuse")

    # ------------------------------------------------------------ input
    def press(self, name):
        self.pressed = name
        self.pressed_until = time.time() + 0.15

    def handle_touch(self, x, y):
        with self.lock:
            x, y = int(x), int(y)
            m = self.mode
            if m == "title":
                self.mode = "overworld"
                return
            if m == "overworld":
                for d, r in DPAD.items():
                    if _inside(r, x, y):
                        self.press("dpad_" + d)
                        self.path = []
                        self.walk_after = None
                        self.try_step(d, queue=True)
                        return
                if _inside(BTN_TALK, x, y):
                    self.press("talk")
                    n = self.nearby_npc()
                    if n:
                        self.face_towards(*NPC_POS[n])
                        self.start_conversation(n)
                        return
                    o = self.nearby_omen()
                    if o:
                        self._face_omen(o)
                        self.inspect_omen(o)
                    return
                if _inside(BTN_CLUES, x, y):
                    self.press("clues")
                    self.mode = "clues"
                    self.accuse_sel = None
                    return
                tx, ty = x // T, y // T
                for n, pos in NPC_POS.items():
                    if pos == (tx, ty) or (pos[0] == tx and pos[1] - 1 == ty):
                        self.walk_to_npc(n)
                        return
                if (tx, ty) in TILE_OMEN:
                    self.walk_to_omen(TILE_OMEN[(tx, ty)])
                    return
                if not self.solid(tx, ty):
                    self.path = []
                    self.walk_after = None
                    self.walk_to_tile(tx, ty)
                return
            if m == "inspect":
                self.mode = "overworld"
                self.inspect = None
                return
            if m == "dialogue":
                c = self.conv
                if _inside(LEAVE_RECT, x, y):
                    self.press("leave")
                    self.leave_conversation()
                    return
                if c["thinking"]:
                    return
                for i, r in enumerate(CHOICE_RECTS):
                    if _inside(r, x, y):
                        self.press(f"choice{i}")
                        self.choose(i)
                        return
                return
            if m == "clues":
                if _inside((262, 4, 313, 20), x, y):
                    if self.midnight:
                        self._finish(None, "midnight")
                    else:
                        self.mode = "overworld"
                    return
                for i, n in enumerate(NPCS):
                    if _inside(accuse_rect(i), x, y):
                        self.press(f"accuse{i}")
                        self.accuse_sel = n
                        self.mode = "confirm"
                        return
                return
            if m == "confirm":
                if _inside((60, 146, 155, 168), x, y):
                    self._accuse()
                    return
                if _inside((165, 146, 260, 168), x, y):
                    self.mode = "clues"
                    return
                return
            if m == "ending":
                if _inside((100, 212, 220, 234), x, y):
                    self.reset()
                    self.mode = "overworld"
                return

    def handle_key(self, key):
        with self.lock:
            key = key.lower()
            dirs = {"arrowup": "up", "w": "up", "arrowdown": "down", "s": "down",
                    "arrowleft": "left", "a": "left", "arrowright": "right", "d": "right"}
            m = self.mode
            if m == "title":
                self.mode = "overworld"
                return
            if m == "overworld":
                if key in dirs:
                    self.path = []
                    self.walk_after = None
                    self.try_step(dirs[key], queue=True)
                elif key in (" ", "enter", "e"):
                    n = self.nearby_npc()
                    if n:
                        self.face_towards(*NPC_POS[n])
                        self.start_conversation(n)
                    else:
                        o = self.nearby_omen()
                        if o:
                            self.inspect_omen(o)
                elif key == "c":
                    self.mode = "clues"
                return
            if m == "inspect":
                self.mode = "overworld"
                self.inspect = None
                return
            if m == "dialogue":
                if key in ("escape", "backspace"):
                    self.leave_conversation()
                elif key in ("1", "2", "3"):
                    self.choose(int(key) - 1)
                return
            if m == "clues":
                if key in ("escape", "c", "backspace"):
                    if self.midnight:
                        self._finish(None, "midnight")
                    else:
                        self.mode = "overworld"
                elif key in ("1", "2", "3", "4", "5"):
                    idx = int(key) - 1
                    self.accuse_sel = NPCS[idx]
                    self.mode = "confirm"
                return
            if m == "confirm":
                if key == "escape":
                    self.mode = "clues"
                elif key == "enter":
                    self._accuse()
                return
            if m == "ending":
                if key in ("enter", " "):
                    self.reset()
                    self.mode = "overworld"

    def update_pending(self):
        with self.lock:
            self._apply_pending()

    def state(self):
        with self.lock:
            ptx, pty = self.tile_of_player()
            c = self.conv
            st = {
                "mode": self.mode,
                "player": [ptx, pty],
                "facing": self.facing,
                "npc": c["npc"] if c else None,
                "emotion": c["emotion"] if c else None,
                "glow": c["glow"] if c else None,
                "text": c["text"] if c else None,
                "choices": c["choices"] if c else None,
                "thinking": c["thinking"] if c else False,
                "speak_seq": self.speak_seq,
                "speak_who": self.speak_who,
                "ending": self.ending,
                "accuse_sel": self.accuse_sel,
                "nearby": self.nearby_npc() if self.mode == "overworld" else None,
                "nearby_omen": self.nearby_omen() if self.mode == "overworld" else None,
                "turns": self.turns,
                "left": self.left,
                "panic": self.panic,
                "max_panic": MAX_PANIC,
                "tactic_counts": dict(self.tactic_counts),
                "defected_by": sorted(self.defected_by),
                "screened": dict(self.screened),
                "phase": self.phase,
                "known_claim": dict(self.known_claim),
                "known_seen": {k: list(v) for k, v in self.known_seen.items()},
                "omens": list(self.omens_found),
                "inspect": self.inspect,
                "closed": [n for n in NPCS if self.closed[n]],
                "glow_seen": sorted(self.glow_seen),
                "contradictions": self.contradictions(),
                "suspects_left": self.suspects_left(),
                "latencies": [round(v, 2) for v in self.latencies],
                "telemetry": {
                    "last_latency": round(self.latencies[-1], 2) if self.latencies else None,
                    "avg_latency": round(sum(self.latencies) / len(self.latencies), 2) if self.latencies else None,
                    "last_tok_s": self.last_tok_s,
                    "avg_tok_s": round(sum(self.tok_s_samples) / len(self.tok_s_samples), 1) if self.tok_s_samples else None,
                    "llm_turns": self.llm_turns,
                    "fallback_turns": self.fallback_turns,
                },
                "log": self.log[-30:],
                # debug_seed is the case number shown in the UI.
                "debug_seed": self.case.seed,
                "midnight": self.midnight,
            }
            if os.environ.get("OAKWOOD_DEBUG") == "1" or self.mode == "ending":
                st["debug_culprit"] = self.case.culprit
                st["debug_skeptic"] = self.case.skeptic
                st["debug_loc"] = dict(self.case.loc)
                st["debug_lie"] = self.case.lie
            return st
