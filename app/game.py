"""Oakwood: Keep the Beacon Lit - Deterministic Public Goods / Free-Rider Engine.

100% deterministic game-theory core. The local LLM never decides numbers,
contributions, wallets, or win/loss state; it only voices read-only Dusk Pledges
from Python-assigned signal tags, Midnight Reveal reactions, and the final debrief.
"""
import random
import threading
import time

PLAYER_ID = "you"
VILLAGERS = ("barnaby", "steve", "alex", "grim", "normal_steve")
ALL_PLAYERS = (PLAYER_ID,) + VILLAGERS

VILLAGER_META = {
    "barnaby": {"name": "Barnaby", "role": "Librarian"},
    "steve": {"name": "Steve", "role": "Miner"},
    "alex": {"name": "Alex", "role": "Redstone Engineer"},
    "grim": {"name": "Grim", "role": "Iron Golem"},
    "normal_steve": {"name": "Normal Steve", "role": "Totally Normal Guy"},
}

ARCHETYPES = ("cooperator", "copycat", "free_rider", "bluffer", "cautious")
ARCHETYPE_INFO = {
    "cooperator": {
        "label": "Cooperator",
        "desc": "Loyal to the Beacon; reliably contributes 2-3 Emeralds (4 in a crisis).",
    },
    "copycat": {
        "label": "Conditional Cooperator",
        "desc": "Starts hopeful, then mirrors last night's group average contribution.",
    },
    "free_rider": {
        "label": "Free-Rider",
        "desc": "Contributes 0-1 unless Called Out tonight or shamed last night.",
    },
    "bluffer": {
        "label": "Bluffer",
        "desc": "Boasts loudly about carrying Oakwood while paying 0-1.",
    },
    "cautious": {
        "label": "Cautious",
        "desc": "Pays 2-3 when Oakwood feels safe, but hoards if anyone freeloads or a Ward cracks.",
    },
}

MAX_NIGHTS = 5
INITIAL_EMERALDS = 3
NIGHTLY_INCOME = 3
MAX_CONTRIBUTION = 4
THRESHOLD = 11
INITIAL_WARDS = 2
CALLOUT_COST = 1
CALLOUT_BOOST = 2
# Fehr & Gachter (2000) altruistic punishment: a Called Out villager whose
# own planned contribution was at most this much is a caught freeloader.
FREERIDER_BASE_MAX = 1


def compute_bonus(total):
    """1.5x public-goods return split evenly across 6 players (integer floor = total // 4)."""
    if total < THRESHOLD:
        return 0
    return (total * 3) // (2 * len(ALL_PLAYERS))


class BeaconGame:
    """Deterministic Public Goods / Free-Rider game state."""

    def __init__(self, seed=None):
        self.lock = threading.RLock()
        self.reset(seed)

    def reset(self, seed=None):
        with self.lock:
            if seed is None:
                seed = random.SystemRandom().randint(1, 999_999)
            self.seed = int(seed)
            self.rng = random.Random(self.seed)

            # Assign the 5 archetypes 1-to-1 to the 5 villagers
            types = list(ARCHETYPES)
            self.rng.shuffle(types)
            self.archetypes = dict(zip(VILLAGERS, types))

            # Deterministic per-night mood rolls so every seed has subtle variety
            self.mood = {
                (n, vid): self.rng.random()
                for n in range(1, MAX_NIGHTS + 1)
                for vid in VILLAGERS
            }

            self.night = 1
            self.wards = INITIAL_WARDS
            self.phase = "title"  # "title" | "dusk" | "reveal" | "gameover"
            self.wallets = {pid: INITIAL_EMERALDS for pid in ALL_PLAYERS}
            self.history = []
            self.pending_callout = None
            self.total_contributed = {pid: 0 for pid in ALL_PLAYERS}
            self.player_callouts = []

            # LLM-populated read-only text (always has instant deterministic fallback)
            self.signals = {}
            self.pledges = {}
            self.pledge_source = "fallback"
            self.reveal_reaction = {"speaker": "", "text": "", "source": "fallback"}
            self.debrief = {"text": "", "source": "fallback"}
            self.llm_busy = False
            self.updated_at = time.time()

            self._compute_signals()

    def start_game(self):
        with self.lock:
            if self.phase == "title":
                self.phase = "dusk"
                self.updated_at = time.time()

    def _last_night(self):
        return self.history[-1] if self.history else None

    def _planned_base_contribution(self, vid):
        """Deterministic base contribution for villager `vid` before any Call Out tonight."""
        arch = self.archetypes[vid]
        wallet = self.wallets[vid]
        last = self._last_night()
        last_total = last["total"] if last else None
        last_callout = last["callout"] if last else None
        anyone_zero = (
            any(c == 0 for c in last["contributions"].values()) if last else False
        )
        r = self.mood[(self.night, vid)]

        if arch == "cooperator":
            if self.wards < INITIAL_WARDS:
                base = 4
            elif self.night == 1 or (last_total is not None and last_total <= 13):
                base = 3
            else:
                base = 3 if r < 0.7 else 2
        elif arch == "copycat":
            if last_total is None:
                base = 3
            else:
                avg = last_total / float(len(ALL_PLAYERS))
                if avg >= 2.0:
                    base = 3
                elif avg >= 1.65:
                    base = 2
                elif avg >= 1.25:
                    base = 1
                else:
                    base = 0
        elif arch == "free_rider":
            if last_callout == vid:
                base = 1
            elif self.night == 1:
                base = 1 if r < 0.3 else 0
            else:
                base = 0
        elif arch == "bluffer":
            if last_callout == vid:
                base = 2
            elif self.night == 1:
                base = 1
            elif self.wards < INITIAL_WARDS:
                base = 1
            else:
                base = 1 if r < 0.85 else 0
        elif arch == "cautious":
            if self.wards < INITIAL_WARDS:
                base = 1 if not anyone_zero else 0
            elif anyone_zero:
                base = 1
            elif self.night == 1:
                base = 2
            else:
                base = 3 if r < 0.75 else 2
        else:
            base = 1

        return max(0, min(MAX_CONTRIBUTION, wallet, base))

    def _signal_tag_for(self, vid):
        """Strict read-only signal tag derived from hidden archetype + game state."""
        arch = self.archetypes[vid]
        last = self._last_night()
        last_callout = last["callout"] if last else None
        anyone_zero = (
            any(c == 0 for c in last["contributions"].values()) if last else False
        )
        base = self._planned_base_contribution(vid)

        if arch == "cooperator":
            return "pledge_high" if base >= 3 else "pledge_steady"
        if arch == "copycat":
            return "pledge_high" if (self.night > 1 and base >= 3) else "conditional"
        if arch == "free_rider":
            return "shamed" if last_callout == vid else "dodge"
        if arch == "bluffer":
            return "empty_boast"
        if arch == "cautious":
            if self.wards < INITIAL_WARDS or anyone_zero:
                return "nervous"
            return "pledge_steady"
        return "pledge_steady"

    def _compute_signals(self):
        self.signals = {vid: self._signal_tag_for(vid) for vid in VILLAGERS}

    def set_callout(self, target):
        """Toggle or clear tonight's Call Out target before contributing."""
        with self.lock:
            if self.phase != "dusk":
                raise ValueError("can only Call Out during dusk")
            if target is None or target == "":
                self.pending_callout = None
                self.updated_at = time.time()
                return None
            if target not in VILLAGERS:
                raise ValueError(f"unknown villager: {target}")
            if self.pending_callout == target:
                self.pending_callout = None
                self.updated_at = time.time()
                return None
            if self.wallets[PLAYER_ID] < CALLOUT_COST:
                raise ValueError("not enough Emeralds to Call Out")
            self.pending_callout = target
            self.updated_at = time.time()
            return self.pending_callout

    def max_player_contribution(self):
        cost = CALLOUT_COST if self.pending_callout else 0
        avail = max(0, self.wallets[PLAYER_ID] - cost)
        return min(MAX_CONTRIBUTION, avail)

    def submit_contribution(self, amount, callout=None):
        """Lock in player's secret contribution (and optional Call Out) for tonight."""
        with self.lock:
            if self.phase != "dusk":
                raise ValueError("not accepting contributions in phase " + self.phase)
            if not isinstance(amount, int) or isinstance(amount, bool):
                raise ValueError("amount must be an integer")

            if callout is not None:
                if callout == "" or callout is False:
                    self.pending_callout = None
                elif callout in VILLAGERS:
                    self.pending_callout = callout
                else:
                    raise ValueError(f"unknown villager: {callout}")

            target = self.pending_callout
            callout_spent = CALLOUT_COST if target else 0
            if callout_spent > self.wallets[PLAYER_ID]:
                raise ValueError("not enough Emeralds for Call Out")

            avail = self.wallets[PLAYER_ID] - callout_spent
            if amount < 0 or amount > MAX_CONTRIBUTION or amount > avail:
                raise ValueError(f"amount must be between 0 and {min(MAX_CONTRIBUTION, avail)}")

            contributions = {PLAYER_ID: amount}
            callout_gain = 0
            base_of_target = None
            for vid in VILLAGERS:
                base = self._planned_base_contribution(vid)
                if vid == target:
                    base_of_target = base
                    forced = min(MAX_CONTRIBUTION, self.wallets[vid], base + CALLOUT_BOOST)
                    callout_gain = forced - base
                    contributions[vid] = forced
                else:
                    contributions[vid] = base

            self.wallets[PLAYER_ID] -= callout_spent
            for pid in ALL_PLAYERS:
                self.wallets[pid] -= contributions[pid]
                self.total_contributed[pid] += contributions[pid]

            if target:
                self.player_callouts.append({
                    "night": self.night,
                    "target": target,
                    "archetype": self.archetypes[target],
                    "gain": callout_gain,
                })

            total = sum(contributions.values())
            passed = total >= THRESHOLD
            bonus = compute_bonus(total)
            ward_cracked = False

            # Caught freeloader: Called Out tonight AND their own planned base was <= 1.
            # They still pay the forced +2, but forfeit tonight's Beacon bonus split.
            # Calling Out an honest contributor (base >= 2) only costs the caller 1 Emerald.
            punished = None
            if target and base_of_target is not None and base_of_target <= FREERIDER_BASE_MAX:
                punished = target

            if passed:
                for pid in ALL_PLAYERS:
                    if pid == punished:
                        continue
                    self.wallets[pid] += bonus
            else:
                self.wards = max(0, self.wards - 1)
                ward_cracked = True

            record = {
                "night": self.night,
                "contributions": contributions,
                "callout": target,
                "callout_gain": callout_gain,
                "punished": punished,
                "bonus_forfeited": bonus if (punished and passed) else 0,
                "total": total,
                "threshold": THRESHOLD,
                "passed": passed,
                "bonus": bonus,
                "ward_cracked": ward_cracked,
                "wards_after": self.wards,
                "wallets_after": dict(self.wallets),
                "signals": dict(self.signals),
            }
            self.history.append(record)
            self.pending_callout = None
            self.reveal_reaction = {"speaker": "", "text": "", "source": "fallback"}

            if self.wards == 0:
                self.phase = "gameover"
            else:
                self.phase = "reveal"
            self.updated_at = time.time()
            return record

    def advance_night(self):
        """Move from reveal overlay to the next night (or end-of-game after Night 5)."""
        with self.lock:
            if self.phase != "reveal":
                raise ValueError("can only advance from reveal phase")
            if self.night >= MAX_NIGHTS or self.wards == 0:
                self.phase = "gameover"
                self.updated_at = time.time()
                return self.phase

            self.night += 1
            for pid in ALL_PLAYERS:
                self.wallets[pid] += NIGHTLY_INCOME
            self.phase = "dusk"
            self.pending_callout = None
            self._compute_signals()
            self.updated_at = time.time()
            return self.phase

    def leaderboard(self):
        """Return all 6 players sorted by wallet desc, then total contributed desc."""
        rows = []
        for pid in ALL_PLAYERS:
            is_player = pid == PLAYER_ID
            rows.append({
                "id": pid,
                "name": "You" if is_player else VILLAGER_META[pid]["name"],
                "role": "Beacon Council" if is_player else VILLAGER_META[pid]["role"],
                "wallet": self.wallets[pid],
                "total_contributed": self.total_contributed[pid],
                "is_player": is_player,
                "archetype": None if is_player else self.archetypes[pid],
                "archetype_label": (
                    self.strategy_profile()["title"]
                    if is_player
                    else ARCHETYPE_INFO[self.archetypes[pid]]["label"]
                ),
            })
        rows.sort(
            key=lambda r: (r["wallet"], r["total_contributed"], 1 if r["is_player"] else 0),
            reverse=True,
        )
        for idx, r in enumerate(rows, 1):
            r["rank"] = idx
        return rows

    def player_rank(self):
        for row in self.leaderboard():
            if row["is_player"]:
                return row["rank"]
        return len(ALL_PLAYERS)

    def outcome_tier(self):
        if self.wards == 0:
            return {"tier": "lost", "label": "Lost to Herobrine", "medal": "none"}
        rank = self.player_rank()
        if rank == 1:
            return {"tier": "gold", "label": "Master of Oakwood", "medal": "gold"}
        if rank <= 3:
            return {"tier": "silver", "label": "Beacon Keeper", "medal": "silver"}
        return {"tier": "bronze", "label": "Survivor", "medal": "bronze"}

    def strategy_profile(self):
        """Deterministic Game Theory Strategy Profile for the player."""
        nights_played = max(1, len(self.history))
        avg_contrib = self.total_contributed[PLAYER_ID] / float(nights_played)
        callouts_used = len(self.player_callouts)
        effective_callouts = sum(1 for c in self.player_callouts if c["gain"] >= 2)
        survived = self.wards > 0

        if callouts_used >= 2 and effective_callouts >= 2 and survived:
            return {
                "id": "altruistic_enforcer",
                "title": "Altruistic Enforcer",
                "summary": "Used costly punishment to police free-riders and keep Oakwood's Beacon lit.",
            }
        if avg_contrib >= 2.8:
            return {
                "id": "beacon_martyr",
                "title": "Beacon Martyr",
                "summary": "Carried the public good on your own shoulders while others pocketed Emeralds.",
            }
        if avg_contrib <= 0.8 and survived:
            return {
                "id": "calculated_free_rider",
                "title": "Calculated Free-Rider",
                "summary": "Let the village carry Oakwood's Beacon while hoarding Emeralds for yourself.",
            }
        if avg_contrib <= 1.0 and not survived:
            return {
                "id": "tragic_hoarder",
                "title": "Tragedy of the Commons",
                "summary": "Held back Emeralds until the Beacon collapsed and Herobrine claimed Oakwood.",
            }
        if avg_contrib >= 1.8 and survived:
            return {
                "id": "strategic_cooperator",
                "title": "Strategic Cooperator",
                "summary": "Balanced steady public contributions with sharp reads on the council.",
            }
        return {
            "id": "cautious_hedger",
            "title": "Cautious Hedger",
            "summary": "Played it safe between protecting the Beacon and guarding your own stash.",
        }

    def villager_history(self, vid):
        return [
            {
                "night": h["night"],
                "amount": h["contributions"][vid],
                "called_out": h["callout"] == vid,
            }
            for h in self.history
        ]

    def state(self):
        with self.lock:
            reveal_archetypes = self.phase == "gameover"
            villagers = []
            for vid in VILLAGERS:
                meta = VILLAGER_META[vid]
                item = {
                    "id": vid,
                    "name": meta["name"],
                    "role": meta["role"],
                    "wallet": self.wallets[vid],
                    "pledge": self.pledges.get(vid, ""),
                    "history": self.villager_history(vid),
                    "called_out": self.pending_callout == vid,
                }
                if reveal_archetypes:
                    arch = self.archetypes[vid]
                    item["archetype"] = arch
                    item["archetype_label"] = ARCHETYPE_INFO[arch]["label"]
                    item["archetype_desc"] = ARCHETYPE_INFO[arch]["desc"]
                villagers.append(item)

            # Public copies of the night records without the hidden signal tags,
            # which would otherwise reveal each villager's archetype early.
            public_history = [
                {k: v for k, v in h.items() if k != "signals"} for h in self.history
            ]
            last_night = public_history[-1] if public_history else None
            out = {
                "seed": self.seed,
                "phase": self.phase,
                "night": self.night,
                "max_nights": MAX_NIGHTS,
                "wards": self.wards,
                "max_wards": INITIAL_WARDS,
                "threshold": THRESHOLD,
                "nightly_income": NIGHTLY_INCOME,
                "callout_cost": CALLOUT_COST,
                "callout_boost": CALLOUT_BOOST,
                "player": {
                    "wallet": self.wallets[PLAYER_ID],
                    "max_contribution": self.max_player_contribution(),
                    "total_contributed": self.total_contributed[PLAYER_ID],
                    "pending_callout": self.pending_callout,
                    "can_callout": self.wallets[PLAYER_ID] >= CALLOUT_COST,
                },
                "villagers": villagers,
                "last_night": last_night,
                "history": public_history,
                "pledge_source": self.pledge_source,
                "reveal_reaction": self.reveal_reaction,
                "llm_busy": self.llm_busy,
            }
            if self.phase == "gameover":
                out["gameover"] = {
                    "survived": self.wards > 0,
                    "outcome": self.outcome_tier(),
                    "rank": self.player_rank(),
                    "leaderboard": self.leaderboard(),
                    "strategy_profile": self.strategy_profile(),
                    "callouts_used": len(self.player_callouts),
                    "debrief": self.debrief,
                }
            return out
