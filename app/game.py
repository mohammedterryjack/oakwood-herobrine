"""Oakwood: Keep the Beacon Lit - Deterministic Public Goods / Free-Rider Engine (v11).

100% deterministic game-theory core supporting a 6-level progression ladder
(Lv 1 = 3 players up to Lv 6 = 8 players) and Steve/Alex player avatar choice.
Hidden archetypes are shuffled randomly across the AI cast on every run.
The local LLM never decides numbers, contributions, wallets, or win/loss state;
it only voices read-only Dusk Pledges from Python-assigned signal tags, Midnight
Reveal reactions, and the final debrief.
"""
import random
import threading
import time

PLAYER_ID = "you"
AVATARS = ("steve", "alex")
AVATAR_META = {
    "steve": {"name": "Steve", "role": "Beacon Council"},
    "alex": {"name": "Alex", "role": "Beacon Council"},
}

VILLAGER_META = {
    "barnaby": {"name": "Barnaby", "role": "Villager"},
    "otto": {"name": "Otto", "role": "Wandering Trader"},
    "witch": {"name": "Vesper", "role": "Witch"},
    "grim": {"name": "Grim", "role": "Pillager"},
    "golem": {"name": "Bouldor", "role": "Iron Golem"},
    "piglin": {"name": "Bram", "role": "Piglin"},
    "warden": {"name": "The Warden", "role": "Warden"},
}

ALL_VILLAGERS = tuple(VILLAGER_META.keys())

# Granular 6-level progression ladder (+1 AI player per level, zero repeated types).
LEVEL_CONFIGS = {
    1: {
        "level": 1,
        "title": "Village Gate",
        "villagers": ("barnaby", "otto"),
        "archetypes": ("cooperator", "free_rider"),
        "threshold": 5,
    },
    2: {
        "level": 2,
        "title": "Potion Watch",
        "villagers": ("barnaby", "otto", "witch"),
        "archetypes": ("cooperator", "copycat", "free_rider"),
        "threshold": 8,
    },
    3: {
        "level": 3,
        "title": "Raider Council",
        "villagers": ("barnaby", "otto", "witch", "grim"),
        "archetypes": ("cooperator", "copycat", "bluffer", "free_rider"),
        "threshold": 9,
    },
    4: {
        "level": 4,
        "title": "Iron Bastion",
        "villagers": ("barnaby", "otto", "witch", "grim", "golem"),
        "archetypes": ("cooperator", "copycat", "cautious", "bluffer", "free_rider"),
        "threshold": 11,
    },
    5: {
        "level": 5,
        "title": "Nether Pact",
        "villagers": ("barnaby", "otto", "witch", "grim", "golem", "piglin"),
        "archetypes": ("cooperator", "copycat", "copycat", "cautious", "bluffer", "free_rider"),
        "threshold": 14,
    },
    6: {
        "level": 6,
        "title": "Deep Dark",
        "villagers": ("barnaby", "otto", "witch", "grim", "golem", "piglin", "warden"),
        "archetypes": ("cooperator", "cooperator", "copycat", "copycat", "cautious", "bluffer", "free_rider"),
        "threshold": 17,
    },
}

MIN_LEVEL = 1
MAX_LEVEL = 6

# Default constants for backward compatibility
VILLAGERS = LEVEL_CONFIGS[4]["villagers"]
ALL_PLAYERS = (PLAYER_ID,) + VILLAGERS
THRESHOLD = LEVEL_CONFIGS[4]["threshold"]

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
INITIAL_WARDS = 2
CALLOUT_COST = 1
CALLOUT_BOOST = 2
# Fehr & Gachter (2000) altruistic punishment: a Called Out villager whose
# own planned contribution was at most this much is a caught freeloader.
FREERIDER_BASE_MAX = 1


def normalize_level(level):
    if level is None:
        return MIN_LEVEL
    if isinstance(level, bool) or not isinstance(level, int):
        raise ValueError("level must be an integer between 1 and 6")
    if level < MIN_LEVEL or level > MAX_LEVEL:
        raise ValueError(f"level must be between {MIN_LEVEL} and {MAX_LEVEL}")
    return level


def normalize_avatar(avatar):
    if avatar is None:
        return "steve"
    if not isinstance(avatar, str) or avatar.lower() not in AVATARS:
        raise ValueError("avatar must be 'steve' or 'alex'")
    return avatar.lower()


def compute_bonus(total, threshold=THRESHOLD, num_players=len(ALL_PLAYERS)):
    """1.5x public-goods return split evenly across all active players."""
    if total < threshold:
        return 0
    return (total * 3) // (2 * num_players)


def level_catalog():
    """Public metadata for all 6 levels (no hidden archetype leaks)."""
    out = []
    for lv in range(MIN_LEVEL, MAX_LEVEL + 1):
        cfg = LEVEL_CONFIGS[lv]
        out.append({
            "level": lv,
            "title": cfg["title"],
            "players": 1 + len(cfg["villagers"]),
            "threshold": cfg["threshold"],
            "villagers": [
                {"id": vid, "name": VILLAGER_META[vid]["name"], "role": VILLAGER_META[vid]["role"]}
                for vid in cfg["villagers"]
            ],
        })
    return out


class BeaconGame:
    """Deterministic Public Goods / Free-Rider game state across Lv 1-6."""

    def __init__(self, seed=None, level=MIN_LEVEL, avatar="steve"):
        self.lock = threading.RLock()
        self.avatar = normalize_avatar(avatar)
        self.level = normalize_level(level)
        self.reset(seed=seed, level=self.level, avatar=self.avatar)

    def reset(self, seed=None, level=None, avatar=None):
        with self.lock:
            if level is not None:
                self.level = normalize_level(level)
            if avatar is not None:
                self.avatar = normalize_avatar(avatar)

            cfg = LEVEL_CONFIGS[self.level]
            self.level_title = cfg["title"]
            self.villagers = cfg["villagers"]
            self.all_players = (PLAYER_ID,) + self.villagers
            self.threshold = cfg["threshold"]

            if seed is None:
                seed = random.SystemRandom().randint(1, 999_999)
            self.seed = int(seed)
            self.rng = random.Random(self.seed)

            # Shuffle hidden roles randomly across the active AI cast every run
            types = list(cfg["archetypes"])
            self.rng.shuffle(types)
            self.archetypes = dict(zip(self.villagers, types))

            # Deterministic per-night mood rolls so every seed has subtle variety
            self.mood = {
                (n, vid): self.rng.random()
                for n in range(1, MAX_NIGHTS + 1)
                for vid in self.villagers
            }

            self.night = 1
            self.wards = INITIAL_WARDS
            self.phase = "title"  # "title" | "dusk" | "reveal" | "gameover"
            self.wallets = {pid: INITIAL_EMERALDS for pid in self.all_players}
            self.history = []
            self.pending_callout = None
            self.total_contributed = {pid: 0 for pid in self.all_players}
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

    def set_avatar(self, avatar):
        with self.lock:
            self.avatar = normalize_avatar(avatar)
            self.updated_at = time.time()
            return self.avatar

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
            elif self.night == 1 or (last_total is not None and last_total <= self.threshold + 2):
                base = 3
            else:
                base = 3 if r < 0.7 else 2
        elif arch == "copycat":
            if last_total is None:
                base = 3
            else:
                avg = last_total / float(len(self.all_players))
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
        self.signals = {vid: self._signal_tag_for(vid) for vid in self.villagers}

    def set_callout(self, target):
        """Toggle or clear tonight's Call Out target before contributing."""
        with self.lock:
            if self.phase != "dusk":
                raise ValueError("can only Call Out during dusk")
            if target is None or target == "":
                self.pending_callout = None
                self.updated_at = time.time()
                return None
            if target not in self.villagers:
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
                elif callout in self.villagers:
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
            for vid in self.villagers:
                base = self._planned_base_contribution(vid)
                if vid == target:
                    base_of_target = base
                    forced = min(MAX_CONTRIBUTION, self.wallets[vid], base + CALLOUT_BOOST)
                    callout_gain = forced - base
                    contributions[vid] = forced
                else:
                    contributions[vid] = base

            self.wallets[PLAYER_ID] -= callout_spent
            for pid in self.all_players:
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
            passed = total >= self.threshold
            bonus = compute_bonus(total, self.threshold, len(self.all_players))
            ward_cracked = False

            # Caught freeloader: Called Out tonight AND their own planned base was <= 1.
            # They still pay the forced +2, but forfeit tonight's Beacon bonus split.
            # Calling Out an honest contributor (base >= 2) only costs the caller 1 Emerald.
            punished = None
            if target and base_of_target is not None and base_of_target <= FREERIDER_BASE_MAX:
                punished = target

            if passed:
                for pid in self.all_players:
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
                "threshold": self.threshold,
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
            for pid in self.all_players:
                self.wallets[pid] += NIGHTLY_INCOME
            self.phase = "dusk"
            self.pending_callout = None
            self._compute_signals()
            self.updated_at = time.time()
            return self.phase

    def leaderboard(self):
        """Return all active players sorted by wallet desc, then total contributed desc."""
        rows = []
        player_name = AVATAR_META[self.avatar]["name"]
        for pid in self.all_players:
            is_player = pid == PLAYER_ID
            rows.append({
                "id": pid,
                "avatar": self.avatar if is_player else pid,
                "name": player_name if is_player else VILLAGER_META[pid]["name"],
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
        return len(self.all_players)

    def outcome_tier(self):
        if self.wards == 0:
            return {"tier": "lost", "label": "Lost to Herobrine", "medal": "none"}
        rank = self.player_rank()
        if rank == 1:
            return {"tier": "gold", "label": "Master of Oakwood", "medal": "gold"}
        if rank <= max(2, len(self.all_players) // 2):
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
            for vid in self.villagers:
                meta = VILLAGER_META[vid]
                item = {
                    "id": vid,
                    "name": meta["name"],
                    "role": meta["role"],
                    "wallet": self.wallets[vid],
                    "pledge": self.pledges.get(vid, ""),
                    "called_out": self.pending_callout == vid,
                    "history": self.villager_history(vid),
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
                "level": self.level,
                "max_level": MAX_LEVEL,
                "level_title": self.level_title,
                "levels": level_catalog(),
                "phase": self.phase,
                "night": self.night,
                "max_nights": MAX_NIGHTS,
                "wards": self.wards,
                "max_wards": INITIAL_WARDS,
                "threshold": self.threshold,
                "nightly_income": NIGHTLY_INCOME,
                "callout_cost": CALLOUT_COST,
                "callout_boost": CALLOUT_BOOST,
                "player": {
                    "avatar": self.avatar,
                    "name": AVATAR_META[self.avatar]["name"],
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
                    "total_players": len(self.all_players),
                    "next_level": self.level + 1 if (self.wards > 0 and self.level < MAX_LEVEL) else None,
                    "leaderboard": self.leaderboard(),
                    "strategy_profile": self.strategy_profile(),
                    "callouts_used": len(self.player_callouts),
                    "debrief": self.debrief,
                }
            return out
