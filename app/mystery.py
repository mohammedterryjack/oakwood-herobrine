"""Procedural Herobrine mystery for Oakwood (v3 mechanics).

Three simple rules:
  1. One of the five villagers is Herobrine in disguise. Last night each villager
     was at exactly one of five places (Library, Tower, Smithy, Tavern, Square).
     Innocents tell the truth; Herobrine tells ONE lie about where he was, so two
     villagers claim the same place and nobody claims Herobrine's real place.
     Villagers also saw others; the four map omens (tunnel, dead tree, redstone
     torch, sand pyramid) each reveal where Herobrine really was.
  2. You get 8 actions (talking costs 1, inspecting omens is free) before midnight.
  3. Every conversation is a Bayesian Prisoner's Dilemma: 3 Cooperative
     Innocents reward TRUST with mutual cooperation (+2 clues, -1 Panic),
     1 Paranoid Innocent (Skeptic) tells the truth but defects on TRUST
     (-1 extra turn, +1 Panic) and respects PRESS, and 1 Herobrine exploits
     TRUST (-1 extra turn, +1 Panic, gives a lie) and rattles on PRESS.

Every generated case is checked by a brute-force solver: exactly one villager can
be the liar, and a short, human-style line of reasoning explains the contradiction.
"""
import random

NPCS = ["barnaby", "steve", "alex", "grim", "normal_steve"]
NAMES = {"barnaby": "Barnaby", "steve": "Steve", "alex": "Alex", "grim": "Grim",
         "normal_steve": "Normal Steve"}
PLACES = ["Library", "Tower", "Smithy", "Tavern", "Square"]
AT = {"Library": "at the Library", "Tower": "at the Tower", "Smithy": "at the Smithy",
      "Tavern": "at the Tavern", "Square": "in the Square"}
OMENS = ["tunnel", "tree", "torch", "pyramid"]
OMEN_NAME = {"tunnel": "2x2 tunnel", "tree": "dead tree", "torch": "redstone torch",
             "pyramid": "sand pyramid"}
TURNS = 8


def phase_for(left):
    if left >= 6:
        return "DAY"
    if left >= 3:
        return "DUSK"
    return "NIGHT"


class Case:
    def __init__(self, seed):
        self.seed = seed
        rng = random.Random(seed)
        self.culprit = rng.choice(NPCS)
        order = PLACES[:]
        rng.shuffle(order)
        self.loc = dict(zip(NPCS, order, strict=True))           # true place of each villager
        others = [p for p in PLACES if p != self.loc[self.culprit]]
        self.lie = rng.choice(others)                # where Herobrine CLAIMS he was
        self.claim = dict(self.loc)
        self.claim[self.culprit] = self.lie
        self.seen = {}
        for n in NPCS:
            pool = [o for o in NPCS if o != n]
            self.seen[n] = rng.choice(pool)
        # make sure at least one innocent saw Herobrine where he really was
        innocents = [n for n in NPCS if n != self.culprit]
        if not any(self.seen[w] == self.culprit for w in innocents):
            self.seen[rng.choice(innocents)] = self.culprit
        om = OMENS[:]
        rng.shuffle(om)
        self.omen_order = om
        # 1 random innocent is a Paranoid Innocent (Skeptic) who tells the truth
        # but defects on TRUST, keeping TRUST from being a trivial Herobrine detector.
        self.skeptic = rng.choice(innocents)

    # -------------------------------------------------------------- facts
    def disposition(self, n):
        """Bayesian hidden type: 'herobrine', 'skeptic', or 'coop'."""
        if n == self.culprit:
            return "herobrine"
        if n == self.skeptic:
            return "skeptic"
        return "coop"

    def true_place(self, n):
        return self.loc[n]

    def claimed_place(self, n):
        return self.claim[n]

    def saw(self, n):
        """(who, place) that n saw last night."""
        o = self.seen[n]
        return o, self.loc[o]

    def omen_place(self):
        return self.loc[self.culprit]

    def doubled_place(self):
        return self.lie

    def claimants(self, place, claims):
        return [n for n in NPCS if claims.get(n) == place]

    # -------------------------------------------------------------- solver
    def consistent_culprits(self, claims, sightings, omen_places):
        """Brute force: which villagers could be the single liar?

        claims: {npc: claimed place} for villagers whose alibi is known
        sightings: list of (witness, seen, place)
        omen_places: list of places the omens say Herobrine was at
        """
        ok = []
        for h in NPCS:
            good = True
            real = {}
            for n, p in claims.items():
                if n != h:
                    real[n] = p
            if h in claims:
                # the liar's claim must differ from his real place
                taken = set(real.values())
                left = [p for p in PLACES if p not in taken]
                if len(claims) == len(NPCS):
                    if len(left) != 1 or left[0] == claims[h]:
                        good = False
                    else:
                        real[h] = left[0]
                elif claims[h] in taken:
                    pass  # fine: he claims someone else's place
                elif len(left) == 1 and left[0] == claims[h] and len(claims) == len(NPCS) - 1:
                    good = False
            for (_w, s, p) in sightings:
                if s in real and real[s] != p:
                    good = False
                if s not in real:
                    real[s] = p
            # places are unique: no two villagers share a place
            vals = list(real.values())
            if len(vals) != len(set(vals)):
                good = False
            for op in omen_places:
                if h in real and real[h] != op:
                    good = False
                if h not in real:
                    others_places = {v for k, v in real.items() if k != h}
                    if op in others_places:
                        good = False
            if good:
                ok.append(h)
        return ok

    def solution_steps(self, claims, sightings, omen_places):
        """Human-readable deduction. Returns list of short lines or None."""
        # route A: a sighting puts X at P, but X claims somewhere else
        for (w, s, p) in sightings:
            if s in claims and claims[s] != p:
                return [f"{NAMES[w]} saw {NAMES[s]} {AT[p]},",
                        f"but {NAMES[s]} says: {AT[claims[s]]}!",
                        f"{NAMES[s]} lied, so {NAMES[s]} is Herobrine."]
        # route B: omen says Herobrine was at U; X was seen at U but claims elsewhere
        for op in omen_places:
            for (w, s, p) in sightings:
                if p == op and s in claims and claims[s] != op:
                    return [f"Omens: Herobrine was {AT[op]}.",
                            f"{NAMES[w]} saw {NAMES[s]} there, but",
                            f"{NAMES[s]} says: {AT[claims[s]]}. Caught!"]
        # route C: omen gives U; two villagers claim the same place F; the one
        # of them seen somewhere other than U/F... keep it simple: if exactly one
        # of the two double-claimants is known not to be at U via a sighting.
        if omen_places and len(claims) == len(NPCS):
            op = omen_places[0]
            dbl = [p for p in PLACES if sum(1 for n in NPCS if claims[n] == p) > 1]
            if dbl:
                cands = [n for n in NPCS if claims[n] == dbl[0]]
                cleared = set()
                for (_w, s, p) in sightings:
                    if s in cands and p != op:
                        cleared.add(s)
                rest = [c for c in cands if c not in cleared]
                if len(rest) == 1 and cleared:
                    o = next(iter(cleared))
                    return [f"Omens: Herobrine was {AT[op]}.",
                            f"{NAMES[o]} was seen elsewhere, so",
                            f"{NAMES[rest[0]]} is Herobrine!"]
        return None

    def lie_text(self):
        c = self.culprit
        return (f"{NAMES[c]} said '{AT[self.lie]}' but was really "
                f"{AT[self.loc[c]]}.")


def generate(seed=None):
    """Return a Case whose full evidence identifies exactly one culprit."""
    if seed is None:
        seed = random.randrange(1, 10**6)
    for k in range(200):
        c = Case(seed + k * 7919 if k else seed)
        claims = dict(c.claim)
        sightings = [(w,) + c.saw(w) for w in NPCS]
        ok = c.consistent_culprits(claims, sightings, [c.omen_place()])
        steps = c.solution_steps(claims, sightings, [c.omen_place()])
        if ok == [c.culprit] and steps:
            c.seed = seed
            return c
    raise RuntimeError("could not generate a solvable case")


if __name__ == "__main__":
    from collections import Counter
    cnt = Counter()
    for s in range(1, 2001):
        c = generate(s)
        cnt[c.culprit] += 1
        claims = dict(c.claim)
        assert c.consistent_culprits(claims, [(w,) + c.saw(w) for w in NPCS], [c.omen_place()]) == [c.culprit]
    print(cnt)
    for s in (1, 2, 3, 4, 5):
        c = generate(s)
        print("seed", s, "culprit", c.culprit, "loc", c.loc, "lie", c.lie, "seen", c.seen)
        print("  ", c.solution_steps(dict(c.claim), [(w,) + c.saw(w) for w in NPCS], [c.omen_place()]))
