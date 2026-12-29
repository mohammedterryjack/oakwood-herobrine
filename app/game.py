"""Oakwood: Keep the Beacon Lit - Deterministic Public Goods / Free-Rider Engine (v11).

100% deterministic game-theory core supporting a 6-level progression ladder
(Lv 1 = 3 players up to Lv 6 = 8 players) and Steve/Alex player avatar choice.
Hidden archetypes are shuffled randomly across the AI cast on every run.
The local LLM never decides numbers, contributions, wallets, or win/loss state;
it only voices read-only Dusk Pledges from Python-assigned signal tags, Midnight
Reveal reactions, and the final debrief.
"""
import math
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
    "mabel": {"name": "Mabel", "role": "Shepherd"},
    "warden": {"name": "The Warden", "role": "Warden"},
}

ALL_VILLAGERS = tuple(VILLAGER_META.keys())

EMERALDS_PER_BEACON = 3

# Granular 6-level progression ladder (+1 AI player per level, zero repeated types).
# Every Beacon always requires EMERALDS_PER_BEACON (3) Emeralds; higher levels add more Beacons and nights.
LEVEL_CONFIGS = {
    1: {
        "level": 1,
        "title": "Village Gate",
        "villagers": ("barnaby", "otto"),
        "archetypes": ("copycat", "bluffer"),  # v26 balance: difficulty rises with level
        "beacons": 2,
        "threshold": 2 * EMERALDS_PER_BEACON,
        "max_nights": 6,
    },
    2: {
        "level": 2,
        "title": "Potion Watch",
        "villagers": ("barnaby", "otto", "witch"),
        "archetypes": ("cautious", "cautious", "bluffer"),  # v26 balance
        "beacons": 2,
        "threshold": 2 * EMERALDS_PER_BEACON,
        "max_nights": 10,
        "grace": 0,  # v26 balance: no warning night on Lv 2
    },
    3: {
        "level": 3,
        "title": "Raider Council",
        "villagers": ("barnaby", "otto", "witch", "grim"),
        "archetypes": ("cautious", "bluffer", "bluffer", "free_rider"),  # v26 balance
        "beacons": 2,
        "threshold": 2 * EMERALDS_PER_BEACON,
        "max_nights": 5,
    },
    4: {
        "level": 4,
        "title": "Iron Bastion",
        "villagers": ("barnaby", "otto", "witch", "grim", "golem"),
        "archetypes": ("cooperator", "copycat", "cautious", "bluffer", "free_rider"),  # v26 balance
        "beacons": 3,
        "threshold": 3 * EMERALDS_PER_BEACON,
        "max_nights": 7,  # v26 balance
    },
    5: {
        "level": 5,
        "title": "Nether Pact",
        "villagers": ("barnaby", "otto", "witch", "grim", "golem", "piglin"),
        "archetypes": ("copycat", "cautious", "cautious", "bluffer", "bluffer", "bluffer"),  # v26 balance
        "beacons": 4,
        "threshold": 4 * EMERALDS_PER_BEACON,
        "max_nights": 8,
    },
    6: {
        "level": 6,
        "title": "Deep Dark",
        "villagers": ("barnaby", "otto", "witch", "grim", "golem", "piglin", "mabel"),
        "archetypes": ("cooperator", "cooperator", "copycat", "cautious", "cautious", "bluffer", "free_rider"),  # v26 balance
        "beacons": 5,
        "threshold": 5 * EMERALDS_PER_BEACON,
        "max_nights": 7,
    },
    # v21: Lv 7 boss, "The Brink" - a 1v1 Game of Chicken against The Warden.
    7: {
        "level": 7,
        "title": "The Brink",
        "villagers": ("warden",),
        "archetypes": ("warden_boss",),
        "beacons": 1,
        "threshold": 3,
        "prices": (3, 4, 5),
        "max_nights": 3,
        "initial_emeralds": 4,
        "nightly_income": 2,
        "wards": 1,
        "chicken": True,
    },
}

MIN_LEVEL = 1
MAX_LEVEL = 7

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
        "desc": "Contributes 0-1. Sometimes stings back with a big pledge when it senses a Challenge.",
    },
    "bluffer": {
        "label": "Bluffer",
        "desc": "Boasts loudly about carrying Oakwood while paying 0-1. Sometimes sets a low-looking bait and pays big if Challenged.",
    },
    "warden_boss": {
        "label": "Brinkmanship Boss",
        "desc": "Plays a 3-night 1v1 Chicken game: remembers your pledges, tries to make you pay, and mixes honest and false Dusk tells.",
    },
    "cautious": {
        "label": "Cautious",
        "desc": "Pays 2-3 when Oakwood feels safe, but hoards if anyone freeloads or a Ward cracks.",
    },
}

MAX_NIGHTS = 5
INITIAL_EMERALDS = 3
NIGHTLY_INCOME = 2  # v16: tighter economy (was 3)
# v15: Beacon pledges are uncapped (0..your wallet) for the player and the AI.
# A Challenge compares and pays out at most CHALLENGE_CAP Emeralds per side, so a big
# wallet can clutch-save the Beacons but can never buy a guaranteed Challenge win.
CHALLENGE_CAP = 4
# Legacy name kept for imports/tests: it is the Challenge cap, not a pledge cap.
MAX_CONTRIBUTION = CHALLENGE_CAP
INITIAL_WARDS = 2
# Challenge wager (v11.1, capped in v15): free to declare, player-only.
# At the Midnight Reveal, after contributions are paid into the Beacon:
#   eff = min(pledge, CHALLENGE_CAP) for each side
#   eff_you > eff_them  -> you win:  target pays you min(eff_you, target wallet)
#   eff_you <= eff_them -> you lose (a draw counts as a loss): you pay target min(eff_them, your wallet)


def normalize_level(level):
    if level is None:
        return MIN_LEVEL
    if isinstance(level, bool) or not isinstance(level, int):
        raise ValueError(f"level must be an integer between {MIN_LEVEL} and {MAX_LEVEL}")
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
            "beacons": cfg["beacons"],
            "emeralds_per_beacon": EMERALDS_PER_BEACON,
            "threshold": cfg["threshold"],
            "max_nights": cfg["max_nights"],
            "wards": cfg.get("wards", INITIAL_WARDS),
            "boss": bool(cfg.get("chicken")),
            **({"prices": list(cfg["prices"]), "initial_emeralds": cfg["initial_emeralds"],
                "nightly_income": cfg["nightly_income"]} if cfg.get("chicken") else {}),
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
            self.base_beacons = cfg["beacons"]
            self.beacons = cfg["beacons"]
            self.base_threshold = self.base_beacons * EMERALDS_PER_BEACON
            self.threshold = self.beacons * EMERALDS_PER_BEACON
            self.max_nights = cfg["max_nights"]
            self.chicken = bool(cfg.get("chicken"))
            self.max_wards = cfg.get("wards", INITIAL_WARDS)
            # Herobrine's massacre: villagers taken when the first Ward cracks.
            self.alive = {vid: True for vid in self.villagers}
            self.killed_night = {}
            self.casualties = []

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
                for n in range(1, self.max_nights + 1)
                for vid in self.villagers
            }

            self.night = 1
            self.wards = self.max_wards

            # v26 unified Beacons (Lv 1-6): no Wards. Each unlit Beacon takes unlit/B of the
            # living AI villagers; the first dark night is a warning unless every Beacon is dark.
            self.lost = False
            self.dark_nights = 0
            self.warning_used = False
            self.warnings_left = int(cfg.get("grace", 1)) if not self.chicken else 0
            self.grace = self.warnings_left
            self._kr = random.Random(f"kill:{self.seed}")

            # v21 Lv 7 Chicken boss state (unused on Lv 1-6).
            self.chicken_intent = None    # Warden's secret preselected pledge (never public before Reveal)
            self.chicken_tell = None      # "bluff_hard" | "split" | "cautious"
            self.chicken_mood = None
            self._wr = random.Random(f"warden:{self.seed}")
            self._tr = random.Random(f"tell:{self.seed}")
            self.chicken_line = None
            self.chicken_honest = True
            self.chicken_lie_index = 0
            self.chicken_source = "fallback"
            self.phase = "title"  # "title" | "dusk" | "reveal" | "gameover"
            self.initial_emeralds = int(cfg.get("initial_emeralds", INITIAL_EMERALDS))
            self.nightly_income = int(cfg.get("nightly_income", NIGHTLY_INCOME))
            self.wallets = {pid: self.initial_emeralds for pid in self.all_players}
            self.history = []
            self.pending_challenge = None
            self.total_contributed = {pid: 0 for pid in self.all_players}
            self.player_challenges = []

            # LLM-populated read-only text (always has instant deterministic fallback)
            self.signals = {}
            self.pledges = {}
            self.pledge_source = "fallback"
            self.reveal_reaction = {"speaker": "", "text": "", "source": "fallback"}
            self.debrief = {"text": "", "source": "fallback"}
            self.llm_busy = False
            self.updated_at = time.time()

            # LLM-proposed secret bids for the pending night (vid -> clamped amount).
            self.llm_bids = {}
            self.llm_bid_night = None
            self.bid_sources = {}

            self._compute_signals()

    @property
    def alive_villagers(self):
        """Villagers still alive, in roster order (fallen ones are excluded from play)."""
        return tuple(vid for vid in self.villagers if self.alive.get(vid, True))

    def alive_player_ids(self):
        return (PLAYER_ID,) + self.alive_villagers

    @property
    def broken_beacons(self):
        return max(0, self.base_beacons - self.beacons)

    def in_crisis(self):
        """AI crisis flag. The shipped simulation ran the villagers' pledges with the legacy
        Ward state pinned, so a dark Beacon never triggered the old Ward-1 emergency
        behaviour; keep that here so play matches the balanced simulation."""
        return False

    @staticmethod
    def _stoch_round(x, rng):
        """Unbiased rounding: floor(x) or ceil(x) with probability equal to the fractional part."""
        f = math.floor(x + 1e-9)
        return f + (1 if rng.random() < x - f else 0)

    def _resolve_beacons(self, total):
        """v26 unified Beacons. Returns the night's Beacon outcome and applies deaths.

        lit = min(B, total // 3). Each unlit Beacon kills unlit/B of the living AI villagers
        (stochastic rounding, random victims); the player is never taken. Every Beacon dark
        kills every villager. The first dark night is a warning and kills nobody unless every
        Beacon is dark. Lv 1 only: after deaths the Beacon count rescales with the survivors
Lv 7 keeps its single Beacon: unlit means both crash, no warning.
        """
        B = self.beacons
        per = self.threshold if self.chicken else EMERALDS_PER_BEACON
        lit = min(B, total // per)
        unlit = B - lit
        pool = list(self.alive_villagers)
        killed = []
        warning = False
        all_dark = unlit >= B
        if self.chicken:
            if unlit > 0:
                self.lost = True
        elif unlit > 0:
            self.dark_nights += 1
            if self.warnings_left > 0 and not all_dark:
                self.warnings_left -= 1
                self.warning_used = True
                warning = True
                k = 0
            elif all_dark:
                k = len(pool)
            else:
                k = self._stoch_round(len(pool) * unlit / float(B), self._kr)
            k = min(k, len(pool))
            picked = set(self._kr.sample(pool, k)) if k else set()
            killed = [vid for vid in pool if vid in picked]  # stable roster order
        for vid in killed:
            self.alive[vid] = False
            self.killed_night[vid] = self.night
            self.casualties.append(vid)
        if killed and self.pending_challenge in killed:
            self.pending_challenge = None
        if not self.chicken and not self.alive_villagers:
            self.lost = True
        self.wards = 0 if self.lost else (self.max_wards if not self.in_crisis() else 1)
        return {
            "lit_beacons": lit,
            "unlit_beacons": unlit,
            "all_dark": bool(unlit > 0 and all_dark),
            "warning": warning,
            "dark_nights": self.dark_nights,
            "village_before": len(pool),
            "killed_this_night": killed,
        }

    def set_avatar(self, avatar):
        with self.lock:
            self.avatar = normalize_avatar(avatar)
            self.updated_at = time.time()
            return self.avatar

    def start_game(self):
        with self.lock:
            if self.phase == "title":
                self.phase = "dusk"
                if self.chicken:
                    self._chicken_begin_dusk()
                self.updated_at = time.time()

    def _last_night(self):
        return self.history[-1] if self.history else None

    def challenge_memory(self, vid):
        """Challenge history for villager `vid`, read only from `self.history`.

        A villager is "stung" when the player challenged them and won, and
        "beat" the player when the player challenged them and lost (a draw
        counts as a loss for the challenger).
        """
        times_challenged = 0
        times_shamed = 0
        for h in self.history:
            if h.get("challenge") == vid and h.get("challenge_result"):
                times_challenged += 1
                if h["challenge_result"].get("won"):
                    times_shamed += 1
        last = self._last_night()
        last_target = last.get("challenge") if last else None
        last_result = last.get("challenge_result") if last else None
        last_won = bool(last_result.get("won")) if last_result else None
        stance = None
        if last_target == vid and last_result:
            stance = "stung" if last_won else "beat"
        return {
            "last_challenge_target": last_target,
            "last_challenge_won": last_won,
            "stance": stance,
            "times_challenged": times_challenged,
            "times_shamed": times_shamed,
        }

    def begin_dusk_bids(self):
        """Clear any LLM bids so tonight starts from the deterministic engine."""
        with self.lock:
            self.llm_bids = {}
            self.llm_bid_night = None
            self.bid_sources = {}


    def _sane_llm_bid(self, vid, amt):
        """Light guardrail: stop an LLM bid that dumps far more than tonight's Beacon goal."""
        if amt > self.threshold + 3:
            planned = self._planned_base_contribution(vid)
            amt = min(amt, max(4, planned))
        return max(0, min(self.wallets[vid], amt))


    # ---- v31: Challenge is a read, not a guaranteed win (Lv 1-6) ----
    # Probability that a Free-Rider stings back or a Bluffer springs its bait.
    STING_CHANCE = 0.35
    BAIT_CHANCE = 0.30

    def challenge_counterplay(self, vid):
        """Secret, deterministic decision made at Dusk, shared by rules and LLM."""
        if self.chicken:
            return None
        arch = self.archetypes.get(vid)
        if arch not in ("free_rider", "bluffer") or not self.history:
            return None
        if self.wallets.get(vid, 0) < 3:
            return None
        last = self.history[-1]
        slot = self.villagers.index(vid)
        rng = random.Random(f"counter:{self.seed}:{self.level}:{self.night}:{slot}")
        roll = rng.random()
        chance = self.STING_CHANCE if arch == "free_rider" else self.BAIT_CHANCE
        if arch == "free_rider":
            recent = any(h.get("challenge") == vid for h in self.history[-2:])
            sensed = False
            prev = last.get("challenge")
            if prev and last["contributions"].get(prev, 9) <= 1:
                sensed = True
            if self.wallets[PLAYER_ID] >= 7:
                sensed = True
            if not (recent or sensed):
                return None
            if roll < chance:
                return {"kind": "sting", "amount": min(self.wallets[vid], 4 if self.level >= 4 else 3)}
            return None
        if last["contributions"].get(vid, 9) <= 1 and roll < chance:
            return {"kind": "bait", "amount": min(self.wallets[vid], 4 if self.level >= 4 else 3)}
        return None

    def counterplay_tell(self, vid):
        """Imperfect spoken cue: usually warns of a trap, sometimes cries wolf."""
        if self.chicken or self.archetypes.get(vid) not in ("free_rider", "bluffer"):
            return None
        slot = self.villagers.index(vid)
        rng = random.Random(f"cue:{self.seed}:{self.level}:{self.night}:{slot}")
        trap = self.challenge_counterplay(vid)
        roll = rng.random()
        if trap:
            if roll < 0.80:
                return "low_bait" if trap["kind"] == "bait" else "ready_sting"
            return None
        if roll < 0.12:
            return "low_bait" if self.archetypes[vid] == "bluffer" else "ready_sting"
        return None

    def llm_bid_band(self, vid):
        """Archetype band for an LLM bid: (low, high). The LLM may nudge inside it."""
        arch = self.archetypes.get(vid)
        last = self._last_night()
        if arch == "free_rider":
            # 0-1, and 2 only occasionally, as a bluff.
            hi = 2 if self.mood.get((self.night, vid), 1.0) < 0.25 else 1
            lo = 0
        elif arch == "bluffer":
            lo, hi = 0, 2
        elif arch == "cautious":
            lo, hi = 2, 3
        elif arch == "cooperator":
            lo, hi = 3, 4
        elif arch == "copycat":
            if last and last.get("contributions"):
                vals = list(last["contributions"].values())
                avg = sum(vals) / float(len(vals))
                lo, hi = max(0, int(math.floor(avg)) - 1), int(math.ceil(avg)) + 1
            else:
                lo, hi = 2, 3
        else:
            lo, hi = 0, max(0, self.wallets[vid])
        # Challenge counter-play can push the rules bid outside the usual band; keep that.
        planned = self._planned_base_contribution(vid)
        if self.challenge_memory(vid)["stance"] == "stung":
            hi = max(hi, planned)
            lo = min(lo, planned)
        crisis = bool(last and last.get("unlit_beacons", 0) > 0)
        if crisis and arch in ("cooperator", "cautious", "copycat"):
            step = 2 if last.get("all_dark") or last.get("unlit_beacons", 0) >= 2 else 1
            lo += step
            hi += step
        trap = self.challenge_counterplay(vid)
        if trap and self.pending_challenge == vid:
            lo = hi = trap["amount"]
        elif trap and trap["kind"] == "bait":
            lo, hi = 0, 1
        wallet = self.wallets[vid]
        lo = max(0, min(lo, wallet))
        hi = max(lo, min(hi, wallet))
        return lo, hi

    def clamp_llm_bid(self, vid, amt):
        lo, hi = self.llm_bid_band(vid)
        return max(lo, min(hi, int(amt)))

    def apply_llm_bids(self, bids, night):
        """Store LLM-proposed bids for `night`, clamped to 0..wallet (pledges are uncapped).

        Ignored unless the game is still in that night's Dusk, so a late reply can
        never change a night that was already resolved. Returns the stored bids.
        """
        with self.lock:
            if self.phase != "dusk" or night != self.night or not isinstance(bids, dict):
                return {}
            stored = {}
            for vid in self.alive_villagers:
                if vid not in bids:
                    continue
                amt = bids[vid]
                if isinstance(amt, bool) or not isinstance(amt, int):
                    continue
                stored[vid] = self._sane_llm_bid(vid, max(0, min(self.wallets[vid], amt)))
            self.llm_bids = stored
            self.llm_bid_night = night
            self.bid_sources = {
                vid: ("llm" if vid in stored else "fallback") for vid in self.alive_villagers
            }
            return dict(stored)

    def _villager_amount(self, vid):
        """Tonight's contribution for villager `vid`: the LLM bid if locked in, else deterministic."""
        if self.chicken:
            return self._chicken_warden_pledge()
        if self.llm_bid_night == self.night and vid in self.llm_bids:
            return max(0, min(self.wallets[vid], self.llm_bids[vid]))
        return self._planned_base_contribution(vid)

    def _planned_base_contribution(self, vid):
        """Deterministic contribution for villager `vid` tonight.

        Adaptive post-Challenge counter-play: a villager who lost a Challenge
        last night braces (often spiking) so a repeat Challenge draws or loses,
        and a villager who beat the challenger reacts in character. The brace
        lasts one night only; if nobody challenges them, they drift back.

        v15: pledges are uncapped (0..wallet). Villagers only go above 4 when
        pushed: a Ward-1 emergency (cooperator), a high group average (copycat),
        a fair share after being shamed, or retaliation against a Challenge bid
        above 4 (free-rider / bluffer). Normal nights stay in the crisp 0-4 range.
        """
        arch = self.archetypes[vid]
        wallet = self.wallets[vid]
        last = self._last_night()
        last_total = last["total"] if last else None
        anyone_zero = (
            any(c == 0 for c in last["contributions"].values()) if last else False
        )
        r = self.mood[(self.night, vid)]
        mem = self.challenge_memory(vid)
        stance = mem["stance"]
        n_alive = len(self.alive_player_ids())
        fair = max(1, math.ceil(self.threshold / n_alive))  # fair share of tonight's goal
        # What the player pledged on the most recent night this villager was Challenged (public info)
        last_chal_bid = None
        for h in reversed(self.history):
            if h.get("challenge") == vid and h.get("challenge_result"):
                last_chal_bid = h["challenge_result"]["you"]
                break

        if arch == "cooperator":
            if self.in_crisis():
                base = max(4, fair + 1)          # Ward-1 emergency: cover a fair share + 1
            elif self.night == 1 or (last_total is not None and last_total <= self.threshold + 2):
                base = 3
            else:
                base = 3 if r < 0.7 else 2
            if stance == "beat":
                base = max(base, 3)
            elif stance == "stung":
                base = max(4, fair)              # shamed: steps up to at least a fair share
        elif arch == "copycat":
            if last_total is None:
                base = 3
            else:
                avg = last_total / float(len(self.all_players))
                if avg >= 2.0:
                    base = max(3, int(round(avg)))  # mirrors the uncapped group average
                elif avg >= 1.65:
                    base = 2
                elif avg >= 1.25:
                    base = 1
                else:
                    base = 0
            if stance == "beat":
                base = max(base, 3)
            elif stance == "stung":
                base = max(3, base + 1)
        elif arch == "free_rider":
            if stance == "stung":
                spike = 3 if mem["times_shamed"] >= 2 else 2
                # trap scales with the bid that caught them: match it (a draw loses for the challenger)
                # only scales past the designed 2/3 trap when the Challenger bid above the old cap of 4
                base = max(spike, last_chal_bid or 0) if (last_chal_bid or 0) > CHALLENGE_CAP else spike
            elif stance == "beat":
                base = 1 if r < 0.3 else 0
            elif self.night == 1:
                base = 1 if r < 0.3 else 0
            else:
                base = 0
        elif arch == "bluffer":
            if stance == "stung":
                base = max(3, last_chal_bid or 0) if (last_chal_bid or 0) > CHALLENGE_CAP else 3
            elif stance == "beat":
                base = 0 if r < 0.3 else 1
            elif self.night == 1:
                base = 1
            elif self.in_crisis():
                base = 1
            else:
                base = 1 if r < 0.85 else 0
        elif arch == "cautious":
            if self.in_crisis():
                base = 1 if not anyone_zero else 0
            elif anyone_zero:
                base = 1
            elif self.night == 1:
                base = 2
            else:
                base = 3 if r < 0.75 else 2
            if stance == "stung":
                base = max(3, fair)              # stung into doing a fair share
            elif stance == "beat":
                base = 3 if r < 0.75 else 2
        else:
            base = 1

        if arch == "bluffer" and last is not None:
            trap = self.challenge_counterplay(vid)
            if trap and trap["kind"] == "bait":
                base = min(base, 1)
        return max(0, min(wallet, base))

    def _signal_tag_for(self, vid):
        """Strict read-only signal tag derived from hidden archetype + game state."""
        arch = self.archetypes[vid]
        last = self._last_night()
        anyone_zero = (
            any(c == 0 for c in last["contributions"].values()) if last else False
        )
        base = self._planned_base_contribution(vid)
        stance = self.challenge_memory(vid)["stance"]
        cue = self.counterplay_tell(vid)
        if cue:
            return cue

        if stance == "beat":
            return "vindicated"
        if stance == "stung":
            if arch in ("free_rider", "bluffer"):
                return "defensive_trap"
            return "shamed"

        if arch == "cooperator":
            return "pledge_high" if base >= 3 else "pledge_steady"
        if arch == "copycat":
            return "pledge_high" if (self.night > 1 and base >= 3) else "conditional"
        if arch == "free_rider":
            return "dodge"
        if arch == "bluffer":
            return "empty_boast"
        if arch == "cautious":
            if self.in_crisis() or anyone_zero:
                return "nervous"
            return "pledge_steady"
        return "pledge_steady"

    def _compute_signals(self):
        self.signals = {vid: self._signal_tag_for(vid) for vid in self.alive_villagers}

    # ------------------------------------------------------------------
    # v20: 1-on-1 Duel Lock. AIs may Challenge the player, never each other.
    # ------------------------------------------------------------------
    HONEST_CHALLENGERS = ("cooperator", "copycat", "cautious")
    AI_RARE_CHALLENGE = 0.15  # Free-Rider / Bluffer holding a spike (>=3) rarely calls you out

    def _avg_contrib(self, pid):
        vals = [h["contributions"][pid] for h in self.history if pid in h["contributions"]]
        return sum(vals) / len(vals) if vals else None

    def _player_trapped_last(self, vid):
        """True when the player Challenged `vid` last night and lost (a draw counts as a loss)."""
        last = self._last_night()
        if not last or last.get("challenge") != vid or not last.get("challenge_result"):
            return False
        return not last["challenge_result"].get("won")

    def _ai_challenge_proposals(self, contributions):
        """Villagers willing to Challenge the player tonight (same rules as the approved sim).

        Needs a previous night. The player's average pledge so far must be <= 1.5,
        and the player must still hold >= 2 Emeralds after tonight's pledge.
        Honest villagers propose when they pledge >= 2; a Free-Rider or Bluffer
        only rarely, and only while holding a spike (>= 3). A villager the player
        trapped last night does not call the player out.
        """
        if not self.history:
            return []
        if self.wallets[PLAYER_ID] < 2:
            return []
        avg = self._avg_contrib(PLAYER_ID)
        if avg is None or avg > 1.5:
            return []
        props = []
        for vid in self.alive_villagers:
            pledge = contributions[vid]
            if pledge < 2:
                continue
            if self.archetypes[vid] not in self.HONEST_CHALLENGERS:
                if pledge < 3:
                    continue
                rr = random.Random(f"{self.seed}-{self.night}-{'warden' if vid == 'mabel' else vid}-rare").random()
                if rr >= self.AI_RARE_CHALLENGE:
                    continue
            if self._player_trapped_last(vid):
                continue
            props.append(vid)
        return props

    def _pick_ai_challenger(self, props, contributions):
        """Highest pledge wins the duel lock; then higher wallet, then roster order."""
        if not props:
            return None
        order = {vid: i for i, vid in enumerate(self.villagers)}
        return sorted(
            props,
            key=lambda vid: (-contributions[vid], -self.wallets[vid], order[vid]),
        )[0]

    def _resolve_ai_challenge(self, challenger, contributions):
        """Standard Challenge stake, from the AI challenger's side.

        Strictly higher capped pledge wins. The winner collects their own capped
        pledge, limited by the loser's remaining wallet. A tie goes to the defender.
        """
        you = contributions[challenger]
        them = contributions[PLAYER_ID]
        eff_you = min(you, CHALLENGE_CAP)
        eff_them = min(them, CHALLENGE_CAP)
        if eff_you > eff_them:
            won = True
            paid = min(eff_you, self.wallets[PLAYER_ID])
            self.wallets[PLAYER_ID] -= paid
            self.wallets[challenger] += paid
        else:
            won = False
            paid = min(eff_them, self.wallets[challenger])
            self.wallets[challenger] -= paid
            self.wallets[PLAYER_ID] += paid
        return {
            "challenger_id": challenger,
            "target_id": PLAYER_ID,
            "initiator": "ai",
            "challenger": challenger,
            "target": PLAYER_ID,
            "challenger_pledge": you,
            "target_pledge": them,
            "eff_challenger": eff_you,
            "eff_target": eff_them,
            "challenge_cap": CHALLENGE_CAP,
            "capped": you > CHALLENGE_CAP or them > CHALLENGE_CAP,
            "won": won,
            "player_won": not won,
            "draw": eff_you == eff_them,
            "amount": paid,
            "delta": paid if won else -paid,
            "player_delta": -paid if won else paid,
        }

    def set_challenge(self, target):
        """Toggle or clear tonight's Challenge target before contributing (free to declare)."""
        with self.lock:
            if self.phase != "dusk":
                raise ValueError("can only Challenge during dusk")
            if self.chicken and target not in (None, ""):
                raise ValueError("Challenges are disabled on Lv 7 (1v1 Game of Chicken)")
            if target is None or target == "":
                self.pending_challenge = None
                self.updated_at = time.time()
                return None
            if target not in self.villagers:
                raise ValueError(f"unknown villager: {target}")
            if not self.alive.get(target, True):
                raise ValueError(f"{target} has fallen and cannot be Challenged")
            if self.pending_challenge == target:
                self.pending_challenge = None
                self.updated_at = time.time()
                return None
            self.pending_challenge = target
            self.updated_at = time.time()
            return self.pending_challenge

    # Backward-compatible alias for older clients.
    set_callout = set_challenge

    def max_player_contribution(self):
        """Largest pledge the player may make tonight: their whole wallet (uncapped since v15)."""
        return max(0, self.wallets[PLAYER_ID])

    def submit_contribution(self, amount, challenge=None, callout=None):
        """Lock in player's secret contribution (0..wallet) and optional Challenge for tonight."""
        with self.lock:
            if self.phase != "dusk":
                raise ValueError("not accepting contributions in phase " + self.phase)
            if not isinstance(amount, int) or isinstance(amount, bool):
                raise ValueError("amount must be an integer")

            if challenge is None and callout is not None:
                challenge = callout  # backward-compatible alias
            if self.chicken:
                for val in (challenge, callout):
                    if val not in (None, "", False):
                        raise ValueError("Challenges are disabled on Lv 7 (1v1 Game of Chicken)")
                challenge = callout = None
                self.pending_challenge = None
            if challenge is not None:
                if challenge == "" or challenge is False:
                    self.pending_challenge = None
                elif challenge in self.villagers and self.alive.get(challenge, True):
                    self.pending_challenge = challenge
                elif challenge in self.villagers:
                    self.pending_challenge = None
                else:
                    raise ValueError(f"unknown villager: {challenge}")

            target = self.pending_challenge
            if target and not self.alive.get(target, True):
                target = None
            avail = self.wallets[PLAYER_ID]
            if amount < 0 or amount > avail:
                raise ValueError(f"amount must be between 0 and {avail}")

            # 1) Everyone pays their own secret contribution into the Beacon.
            contributions = {PLAYER_ID: amount}
            for vid in self.alive_villagers:
                contributions[vid] = self._villager_amount(vid)
                if vid == target and not self.chicken:
                    # Same pre-decided sting/bait for rule-based and LLM pledges.
                    trap = self.challenge_counterplay(vid)
                    if trap:
                        contributions[vid] = min(self.wallets[vid], max(contributions[vid], trap["amount"]))
            for pid in self.alive_player_ids():
                self.wallets[pid] -= contributions[pid]
                self.total_contributed[pid] += contributions[pid]

            # 2) Resolve the Challenge wager on the revealed contributions.
            challenge_info = None
            shamed = None
            if target:
                you = contributions[PLAYER_ID]
                them = contributions[target]
                # v15: for the Challenge only, each pledge counts as at most CHALLENGE_CAP.
                eff_you = min(you, CHALLENGE_CAP)
                eff_them = min(them, CHALLENGE_CAP)
                if eff_you > eff_them:
                    won = True
                    paid = min(eff_you, self.wallets[target])
                    self.wallets[target] -= paid
                    self.wallets[PLAYER_ID] += paid
                    delta = paid
                    shamed = target
                else:
                    won = False
                    paid = min(eff_them, self.wallets[PLAYER_ID])
                    self.wallets[PLAYER_ID] -= paid
                    self.wallets[target] += paid
                    delta = -paid
                challenge_info = {
                    "challenger_id": PLAYER_ID,
                    "target_id": target,
                    "initiator": "player",
                    "target": target,
                    "you": you,
                    "them": them,
                    "eff_you": eff_you,
                    "eff_them": eff_them,
                    "challenge_cap": CHALLENGE_CAP,
                    "capped": you > CHALLENGE_CAP or them > CHALLENGE_CAP,
                    "won": won,
                    "draw": eff_you == eff_them,
                    "amount": paid,
                    "delta": delta,
                }
                self.player_challenges.append({
                    "night": self.night,
                    "target": target,
                    "archetype": self.archetypes[target],
                    "won": won,
                    "delta": delta,
                })

            # 2b) 1-on-1 Duel Lock: your Challenge locks the night. Only if you
            # did not Challenge anyone may one AI Challenge you.
            ai_challenge = None
            if not target and not self.chicken:
                props = self._ai_challenge_proposals(contributions)
                ai_id = self._pick_ai_challenger(props, contributions)
                if ai_id:
                    ai_challenge = self._resolve_ai_challenge(ai_id, contributions)

            # 3) Beacon outcome and bonus split.
            total = sum(contributions.values())
            passed = total >= self.threshold
            bonus = compute_bonus(total, self.threshold, len(self.alive_player_ids()))
            if passed:
                for pid in self.alive_player_ids():
                    self.wallets[pid] += bonus
            threshold_before = self.threshold
            beacons_before = self.beacons
            broken_beacons_before = self.broken_beacons
            outcome = self._resolve_beacons(total)
            killed_this_night = outcome["killed_this_night"]
            ward_cracked = unlit_any = outcome["unlit_beacons"] > 0

            record = {
                "night": self.night,
                "contributions": contributions,
                "challenge": target,
                "challenge_result": challenge_info,
                "shamed": shamed,
                "total": total,
                "threshold": threshold_before,
                "beacons": beacons_before,
                "beacons_before": beacons_before,
                "beacons_after": self.beacons,
                "base_beacons": self.base_beacons,
                "broken_beacons": self.broken_beacons,
                "broken_beacons_before": broken_beacons_before,
                "emeralds_per_beacon": threshold_before if self.chicken else EMERALDS_PER_BEACON,
                "passed": passed,
                "bonus": bonus,
                "ward_cracked": ward_cracked,
                "wards_after": self.wards,
                "lit_beacons": outcome["lit_beacons"],
                "unlit_beacons": outcome["unlit_beacons"],
                "all_dark": outcome["all_dark"],
                "warning": outcome["warning"],
                "dark_nights": outcome["dark_nights"],
                "village_before": outcome["village_before"],
                "lost_after": self.lost,
                "killed_this_night": list(killed_this_night),
                "casualties": list(self.casualties),
                "threshold_before": threshold_before,
                "threshold_after": self.threshold,
                "wallets_after": dict(self.wallets),
                "signals": dict(self.signals),
                "ai_challenge": ai_challenge,
                "ai_challenges": [ai_challenge] if ai_challenge else [],
            }
            if self.chicken:
                record.update(self._chicken_record_fields(contributions))
            self.history.append(record)
            self.pending_challenge = None
            self.reveal_reaction = {"speaker": "", "text": "", "source": "fallback"}

            if self.lost and (self.chicken or not killed_this_night):
                # Lv 7 crash keeps its old flow; a silent wipe is not expected, but stay safe.
                self.phase = "gameover"
            else:
                # v26: a wipeout still shows the Reveal (with the fallen) before the results.
                self.phase = "reveal"
            self.updated_at = time.time()
            return record

    def advance_night(self):
        """Move from reveal overlay to the next night (or end-of-game after the level's final night)."""
        with self.lock:
            if self.phase != "reveal":
                raise ValueError("can only advance from reveal phase")
            if self.night >= self.max_nights or self.lost:
                self.phase = "gameover"
                self.updated_at = time.time()
                return self.phase

            self.night += 1
            if self.chicken:
                self.threshold = LEVEL_CONFIGS[self.level]["prices"][self.night - 1]
                self.base_threshold = self.threshold
            for pid in self.alive_player_ids():
                self.wallets[pid] += self.nightly_income
            self.phase = "dusk"
            self.pending_challenge = None
            self._compute_signals()
            if self.chicken:
                self._chicken_begin_dusk()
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
                "alive": True if is_player else bool(self.alive.get(pid, True)),
                "killed_night": None if is_player else self.killed_night.get(pid),
                "archetype": None if is_player else self.archetypes[pid],
                "archetype_label": (
                    self.strategy_profile()["title"]
                    if is_player
                    else ARCHETYPE_INFO[self.archetypes[pid]]["label"]
                ),
            })
        if self.chicken:
            # Lv 7 Chicken: strict > for 1st place. An exact wallet tie is not a win,
            # so the Warden ranks ahead of the player on equal wallets.
            rows.sort(
                key=lambda r: (r["wallet"], r["total_contributed"], 0 if r["is_player"] else 1),
                reverse=True,
            )
        else:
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
        if self.lost:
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
        challenges_used = len(self.player_challenges)
        challenges_won = sum(1 for c in self.player_challenges if c["won"])
        survived = not self.lost

        if challenges_won >= 2 and survived:
            return {
                "id": "sharp_challenger",
                "title": "Sharp Challenger",
                "summary": "Read the freeloaders right and won Challenge wagers while keeping the Beacon lit.",
            }
        if challenges_used >= 2 and challenges_won == 0 and avg_contrib < 2.8:
            return {
                "id": "reckless_challenger",
                "title": "Reckless Challenger",
                "summary": "Picked Challenge fights you could not win and paid the wager to loyal villagers.",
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
                "amount": h["contributions"].get(vid),
                "fallen": vid not in h["contributions"],
                "challenged": h["challenge"] == vid,
                "challenge_won": (h["challenge"] == vid and bool(h["challenge_result"] and h["challenge_result"]["won"])),
            }
            for h in self.history
            if vid in h["contributions"]
        ]

    # ------------------------------------------------------------------
    # v17: post-game Game-Theory Analysis (only exposed once phase == "gameover")
    # ------------------------------------------------------------------
    BLUFF_SIGNALS = ("pledge_high", "empty_boast", "low_bait")

    def _player_strategy_label(self, you):
        """Short game-theory label for how the human played (gameover only)."""
        fair = you["fair_share_pct"]
        if fair < 60:
            return "Free-Rider"
        if you["challenges_won"] >= 1 and you["challenges_won"] >= you["challenges_lost"] and fair >= 60:
            return "Strategic Enforcer"
        if fair >= 130 and you["net_extraction"] < 0:
            return "Altruistic Carrier"
        if you["conditional_match_pct"] is not None and you["conditional_match_pct"] >= 60 and fair >= 60:
            return "Conditional Cooperator"
        if 80 <= fair <= 125:
            return "Conditional Cooperator"
        return "Opportunist"

    @staticmethod
    def _role_tag(p, is_player):
        if not is_player and p["bluff_count"] and p["bluff_rate_pct"] >= 50:
            return "Bluffer"
        if is_player and p["challenges_won"] >= 2 and p["challenges_won"] > p["challenges_lost"]:
            return "Enforcer"
        if p["fair_share_pct"] < 60 or (p["net_extraction"] > 0 and p["fair_share_pct"] < 80):
            return "Free-Rider"
        if p["net_extraction"] < 0 and p["fair_share_pct"] >= 110:
            return "Net Carrier"
        if not is_player and p["bluff_count"]:
            return "Bluffer"
        return "Balanced"

    def game_theory_stats(self):
        """Deterministic post-game analysis. Returns None unless the game is over,
        so hidden archetypes and Dusk signal tags never leak during play."""
        if self.phase != "gameover":
            return None
        hist = self.history
        nights_played = len(hist)
        lit_nights = sum(1 for h in hist if h["passed"])
        dark_nights = sum(1 for h in hist if not h["passed"])

        nights = []
        fair_sum = 0.0
        threshold_sum = 0
        bonuses_paid = 0
        max_bonus_pool = 0
        total_contributed = 0
        fair_owed = {pid: 0.0 for pid in self.all_players}
        alive_nights = {pid: 0 for pid in self.all_players}
        bonus_recv = {pid: 0 for pid in self.all_players}
        contrib_total = {pid: 0 for pid in self.all_players}
        for h in hist:
            contribs = h["contributions"]
            n_alive = max(1, len(contribs))
            fair = h["threshold"] / float(n_alive)
            fair_sum += fair
            threshold_sum += h["threshold"]
            total_contributed += h["total"]
            paid = h["bonus"] * n_alive if h["passed"] else 0
            bonuses_paid += paid
            if h["passed"]:
                max_bonus_pool += paid
            else:
                # What the group would have received had this night met its target.
                max_bonus_pool += compute_bonus(h["threshold"], h["threshold"], n_alive) * n_alive
            for pid, amt in contribs.items():
                alive_nights[pid] += 1
                fair_owed[pid] += fair
                contrib_total[pid] += amt
                if h["passed"]:
                    bonus_recv[pid] += h["bonus"]
            cr = h["challenge_result"]
            nights.append({
                "night": h["night"],
                "threshold": h["threshold"],
                "total": h["total"],
                "lit": bool(h["passed"]),
                "bonus": h["bonus"] if h["passed"] else 0,
                "wards_after": h["wards_after"],
                "ward_cracked": bool(h["ward_cracked"]),
                "casualties": list(h["killed_this_night"]),
                "alive_players": n_alive,
                "fair_share": round(fair, 2),
                "contributions": dict(contribs),
                "challenge": None if not cr else {
                    "challenger_id": PLAYER_ID,
                    "target_id": cr["target"],
                    "initiator": "player",
                    "target": cr["target"],
                    "won": bool(cr["won"]),
                    "transfer": cr["amount"],
                    "delta": cr["delta"],
                },
                "ai_challenge": None if not h.get("ai_challenge") else {
                    "challenger_id": h["ai_challenge"]["challenger_id"],
                    "target_id": PLAYER_ID,
                    "initiator": "ai",
                    "challenger": h["ai_challenge"]["challenger_id"],
                    "won": bool(h["ai_challenge"]["won"]),
                    "player_won": bool(h["ai_challenge"]["player_won"]),
                    "transfer": h["ai_challenge"]["amount"],
                    "delta": h["ai_challenge"]["delta"],
                    "player_delta": h["ai_challenge"]["player_delta"],
                },
            })

        # Player's conditional-cooperation: nights (after the first) where the player's
        # pledge stayed within 1 of the previous night's group average.
        cond_hits = 0
        cond_n = 0
        for i in range(1, nights_played):
            prev = hist[i - 1]["contributions"]
            cur = hist[i]["contributions"]
            if PLAYER_ID not in cur or not prev:
                continue
            prev_avg = sum(prev.values()) / float(len(prev))
            cond_n += 1
            if abs(cur[PLAYER_ID] - prev_avg) <= 1.0:
                cond_hits += 1
        cond_pct = round(100.0 * cond_hits / cond_n, 1) if cond_n else None

        players = []
        for pid in self.all_players:
            is_player = pid == PLAYER_ID
            n_alive = alive_nights[pid]
            total_c = contrib_total[pid]
            net_chal = 0
            won = lost = 0
            for h in hist:
                cr = h["challenge_result"]
                if cr:
                    if is_player:
                        net_chal += cr["delta"]
                        if cr["won"]:
                            won += 1
                        else:
                            lost += 1
                    elif cr["target"] == pid:
                        net_chal -= cr["delta"]
                        if cr["won"]:
                            lost += 1
                        else:
                            won += 1
                ac = h.get("ai_challenge")
                if not ac:
                    continue
                if is_player:
                    net_chal += ac["player_delta"]
                    if ac["player_won"]:
                        won += 1
                    else:
                        lost += 1
                elif ac["challenger_id"] == pid:
                    net_chal += ac["delta"]
                    if ac["won"]:
                        won += 1
                    else:
                        lost += 1
            if is_player:
                bluff_count = None
                bluff_rate = None
            else:
                bluff_count = 0
                for h in hist:
                    if pid not in h["contributions"]:
                        continue
                    sig = (h.get("signals") or {}).get(pid)
                    if sig in self.BLUFF_SIGNALS and h["contributions"][pid] <= 1:
                        bluff_count += 1
                bluff_rate = round(100.0 * bluff_count / n_alive, 1) if n_alive else 0.0
            p = {
                "id": pid,
                "name": AVATAR_META[self.avatar]["name"] if is_player else VILLAGER_META[pid]["name"],
                "avatar": self.avatar if is_player else pid,
                "is_player": is_player,
                "alive": True if is_player else bool(self.alive.get(pid, True)),
                "final_wallet": self.wallets[pid],
                "nights_alive": n_alive,
                "total_contributed": total_c,
                "avg_contribution": round(total_c / float(n_alive), 2) if n_alive else 0.0,
                "fair_share_owed": round(fair_owed[pid], 2),
                "fair_share_pct": round(100.0 * total_c / fair_owed[pid], 1) if fair_owed[pid] > 0 else 0.0,
                "bonuses_received": bonus_recv[pid],
                "net_extraction": bonus_recv[pid] - total_c,
                "bluff_count": bluff_count,
                "bluff_rate_pct": bluff_rate,
                "challenges_won": won,
                "challenges_lost": lost,
                "challenge_net": net_chal,
            }
            if is_player:
                p["conditional_match_pct"] = cond_pct
                p["archetype"] = self._player_strategy_label(p)
            else:
                p["archetype"] = ARCHETYPE_INFO[self.archetypes[pid]]["label"]
            p["role_tag"] = self._role_tag(p, is_player)
            players.append(p)

        summary = {
            "nights_played": nights_played,
            "beacons_lit_nights": lit_nights,
            "wards_lost": dark_nights,  # legacy key: dark nights under the unified Beacon rules
            "dark_nights": dark_nights,
            "total_contributed": total_contributed,
            "total_bonuses_paid": bonuses_paid,
            "avg_contribution_per_night": round(total_contributed / float(nights_played), 2) if nights_played else 0.0,
            "fair_share_per_night": round(fair_sum / float(nights_played), 2) if nights_played else 0.0,
            "group_cooperation_pct": round(100.0 * total_contributed / threshold_sum, 1) if threshold_sum else 0.0,
            "public_goods_efficiency_pct": round(100.0 * bonuses_paid / max_bonus_pool, 1) if max_bonus_pool else 0.0,
        }
        return {"summary": summary, "nights": nights, "players": players, "pareto": self.pareto_stats(players)}


    def lives_on_your_hands(self):
        """v32: blame for deaths, summed over the game.

        On each dark night that killed someone, split that night's deaths among the
        players who pledged that night, in proportion to how far each pledge fell
        below that night's fair share, max(0, fair - pledge). Fair share is the
        night's threshold divided by the players who pledged. If nobody fell short,
        split the deaths equally. Nights with no deaths, including a warning, add nothing.
        """
        blame = {pid: 0.0 for pid in self.all_players}
        for h in self.history:
            deaths = len(h.get("killed_this_night") or [])
            if deaths <= 0:
                continue
            contrib = h.get("contributions") or {}
            if not contrib:
                continue
            fair = h["threshold"] / float(len(contrib))
            short = {pid: max(0.0, fair - float(amount)) for pid, amount in contrib.items()}
            total_short = sum(short.values())
            if total_short <= 1e-12:
                share = deaths / float(len(contrib))
                for pid in contrib:
                    blame[pid] = blame.get(pid, 0.0) + share
            else:
                for pid, gap in short.items():
                    blame[pid] = blame.get(pid, 0.0) + deaths * gap / total_short
        return blame

    def pareto_stats(self, players):
        """v25: Pareto graph data for the post-game Game Theory tab.

        Each player sits at (Emeralds Given = total contributed, Emeralds Kept = final wallet).
        The cooperative optimum is everyone paying exactly their fair share every night so all
        Beacons stay lit with nothing wasted:
          given = sum over nights of threshold / players alive that night
          kept  = initial + nightly income x (nights - 1) - given + the lit-Beacon bonus each night
        (income arrives at the start of every night after the first). Lv 7 uses the same rule for
        the 1v1 split of that night's Beacon price (3, 4, then 5).
        """
        hist = self.history
        nights_played = len(hist)
        fair_given = 0.0
        fair_bonus = 0.0
        for h in hist:
            n_alive = max(1, len(h["contributions"]))
            fair_given += h["threshold"] / float(n_alive)
            fair_bonus += compute_bonus(h["threshold"], h["threshold"], n_alive)
        income_nights = max(0, nights_played - 1)
        kept = self.initial_emeralds + self.nightly_income * income_nights - fair_given + fair_bonus
        blame = self.lives_on_your_hands()
        pts = [{
            "id": p["id"],
            "name": "You" if p["is_player"] else ("Warden" if p["id"] == "warden" else p["name"]),
            "avatar": p["avatar"],
            "is_player": p["is_player"],
            "alive": p["alive"],
            "given": p["total_contributed"],
            "kept": p["final_wallet"],
            "lives": round(blame.get(p["id"], 0.0), 4),
        } for p in players]
        if self.chicken:
            # Lv 7 stays on Emeralds Given vs Emeralds Kept: more given and more kept are both better.
            front = []
            for a in pts:
                dominated = any(
                    b is not a and b["given"] >= a["given"] and b["kept"] >= a["kept"]
                    and (b["given"] > a["given"] or b["kept"] > a["kept"])
                    for b in pts
                )
                if not dominated:
                    front.append(a["id"])
            order = {p["id"]: p for p in pts}
            front.sort(key=lambda pid: (order[pid]["given"], order[pid]["kept"]))
        else:
            # Lv 1-6: fewer lives on your hands and more Emeralds kept are both better.
            front = []
            for a in pts:
                dominated = any(
                    b is not a and b["lives"] <= a["lives"] and b["kept"] >= a["kept"]
                    and (b["lives"] < a["lives"] or b["kept"] > a["kept"])
                    for b in pts
                )
                if not dominated:
                    front.append(a["id"])
            order = {p["id"]: p for p in pts}
            front.sort(key=lambda pid: (order[pid]["lives"], order[pid]["kept"]))
        result = {
            "mode": "chicken" if self.chicken else "public_goods",
            "points": pts,
            "frontier": front,
            "fair_share_total": round(fair_given, 2),
            "optimal": {
                "given": round(fair_given, 2),
                "lives": 0,
                "kept": round(kept, 2),
                "label": "Pareto Optimal",
            },
            "x_axis": "given" if self.chicken else "lives",
            "nights_played": nights_played,
            "income_earned": self.nightly_income * income_nights,
            "fair_bonus_total": fair_bonus,
        }
        if not self.chicken:
            board = self.leaderboard()
            result["first_place"] = board[0]["id"] if board else None
        return result


    # ------------------------------------------------------------------
    # v31: Lv 7 "The Brink" - a 3-night 1v1 Game of Chicken vs The Warden.
    # The local LLM chooses his pledge and tell; Python enforces the rules.
    # ------------------------------------------------------------------
    CHICKEN_HONESTY = 0.75
    CHICKEN_TELLS = ("bluff_hard", "cautious", "split")
    CHICKEN_CUE_PREFIX = {
        "bluff_hard": "I keep my ",
        "split": "Let us split ",
        "cautious": "I will carry ",
    }
    CHICKEN_TELL_LINES = {
        "bluff_hard": (
            "I keep my Emeralds close tonight.",
            "I keep my hands folded in silence.",
            "I keep my purse shut while you decide.",
        ),
        "split": (
            "Let us split the flame between us.",
            "Let us split the cost of tonight.",
            "Let us split this burden in silence.",
        ),
        "cautious": (
            "I will carry the flame through tonight.",
            "I will carry most of this weight.",
            "I will carry the light into dawn.",
        ),
    }

    def _chicken_category(self, amount, price=None):
        price = self.threshold if price is None else price
        if amount <= 1:
            return "bluff_hard"
        if amount >= (3 if price <= 3 else price - 1):
            return "cautious"
        return "split"

    @staticmethod
    def _chicken_hold(amount, price):
        # Hold: 0-1 Emeralds at every current Lv 7 price.
        return amount * 3 < price + 1

    def _chicken_expected_player(self):
        """Estimate tonight's player pledge from the share of the price paid before."""
        price = self.threshold
        pw = self.wallets[PLAYER_ID]
        if not self.history:
            return min(pw, 2)
        ratios = [min(1.0, h["contributions"][PLAYER_ID] / float(h["threshold"])) for h in self.history]
        avg = sum(ratios) / len(ratios)
        if self.night >= self.max_nights:
            # Final night: trust the whole record. A sudden generous last move is suspicious.
            share = avg
            if ratios[-1] > min(ratios):
                share = (avg + min(ratios)) / 2.0
        else:
            share = 0.5 * ratios[-1] + 0.5 * avg
        return max(0, min(pw, int(math.floor(price * share + 0.5))))

    def chicken_safe_range(self):
        """Valid pledges that neither waste Emeralds nor invite an obvious crash."""
        price = self.threshold
        ww = self.wallets["warden"]
        pw = self.wallets[PLAYER_ID]
        cap = max(0, min(ww, price))
        need = max(0, price - self._chicken_expected_player())
        forced = max(0, price - pw)
        tolerance = 0 if self.night >= self.max_nights else 1
        lo = min(cap, max(forced, need - tolerance, 0))
        # A single generous night is not proof the player will cover everything.
        if lo == 0 and self.history and any(
            h["contributions"][PLAYER_ID] < price for h in self.history[-1:]
        ):
            lo = min(cap, 1)
        if not self.history:
            lo = max(lo, min(cap, 1))
        hi = min(cap, max(lo, need + 1))
        return lo, hi

    def sanitize_chicken_pledge(self, amount):
        lo, hi = self.chicken_safe_range()
        v = max(lo, min(hi, int(amount)))
        if self.night >= self.max_nights:
            expected = self._chicken_expected_player()
            ww, pw = self.wallets["warden"], self.wallets[PLAYER_ID]
            if ww - v < pw - expected:
                # Don't hand the player the win when a smaller, still-safe pledge prevents it.
                for x in range(v - 1, lo - 1, -1):
                    if x + expected >= self.threshold and ww - x >= pw - expected:
                        return x
        return v

    def _chicken_mood_now(self):
        if not self.history:
            return "opening"
        if self.night >= self.max_nights:
            return "final"
        if self.wallets[PLAYER_ID] > self.wallets["warden"]:
            return "competitive"
        if self.wallets[PLAYER_ID] < self.wallets["warden"]:
            return "passive"
        return "neutral"

    def chicken_plan_distribution(self):
        """Rule-based fallback distribution over tonight's valid pledges."""
        lo, hi = self.chicken_safe_range()
        need = max(lo, min(hi, max(0, self.threshold - self._chicken_expected_player())))
        behind = self.wallets["warden"] < self.wallets[PLAYER_ID]
        risk = 0.45 if behind else 0.25
        extra = 0.0 if self.night >= self.max_nights else 0.15
        out = [0.0] * (self.threshold + 1)
        for pledge, weight in ((lo, risk), (need, 1.0 - risk - extra), (min(hi, need + 1), extra)):
            out[self.sanitize_chicken_pledge(pledge)] += weight
        return out

    @staticmethod
    def _chicken_sample(dist, rng):
        x = rng.random()
        acc = 0.0
        for i, pr in enumerate(dist):
            acc += pr
            if x < acc:
                return i
        return max(i for i, pr in enumerate(dist) if pr > 0)

    def _chicken_target_tell(self, intent):
        truth = self._chicken_category(intent)
        if self.chicken_honest:
            return truth
        others = [t for t in self.CHICKEN_TELLS if t != truth]
        return others[self.chicken_lie_index % len(others)]

    def _chicken_begin_dusk(self):
        """Dusk (after income): prepare a rule-based move and decide whether tonight's tell is honest."""
        self.chicken_mood = self._chicken_mood_now()
        self.chicken_intent = self._chicken_sample(self.chicken_plan_distribution(), self._wr)
        self.chicken_honest = self._tr.random() < self.CHICKEN_HONESTY
        self.chicken_lie_index = self._tr.randrange(2)
        self.chicken_tell = self._chicken_target_tell(self.chicken_intent)
        self.chicken_line = None
        self.chicken_source = "fallback"

    def apply_warden_decision(self, decision, night):
        """Apply a parsed LLM decision through the safety net. None keeps the rule fallback."""
        with self.lock:
            if not self.chicken or self.phase != "dusk" or night != self.night or not decision:
                return False
            amount = decision.get("pledge")
            if isinstance(amount, bool) or not isinstance(amount, int):
                return False
            self.chicken_intent = self.sanitize_chicken_pledge(amount)
            self.chicken_tell = self._chicken_target_tell(self.chicken_intent)
            line = str(decision.get("tell") or "").strip()
            prefix = self.CHICKEN_CUE_PREFIX[self.chicken_tell]
            # Keep the model's own words only when they match the required honesty.
            self.chicken_line = line if line.startswith(prefix) else None
            self.chicken_source = "llm" if self.chicken_line else "mixed"
            self.bid_sources = {"warden": "llm"}
            return True

    def _chicken_warden_pledge(self):
        return max(0, min(self.wallets["warden"], int(self.chicken_intent or 0)))

    def chicken_dusk_line(self):
        if self.chicken_line:
            return self.chicken_line
        tell = self.chicken_tell or "split"
        lines = self.CHICKEN_TELL_LINES.get(tell, self.CHICKEN_TELL_LINES["split"])
        return lines[(self.seed + self.night) % len(lines)]

    def _chicken_record_fields(self, contributions):
        a = contributions[PLAYER_ID]
        w = contributions["warden"]
        return {
            "tell": self.chicken_tell,
            "tell_line": self.chicken_dusk_line(),
            "tell_honest": self.chicken_tell == self._chicken_category(w),
            "warden_source": self.chicken_source,
            "player_move": "hold" if self._chicken_hold(a, self.threshold) else "swerve",
            "warden_move": "hold" if self._chicken_hold(w, self.threshold) else "swerve",
        }

    def _chicken_public(self):
        dusk = self.phase == "dusk"
        prices = list(LEVEL_CONFIGS[self.level]["prices"])
        return {
            "boss": "warden",
            "tell": self.chicken_tell if dusk and not self.llm_busy else None,
            "tell_line": self.chicken_dusk_line() if dusk and not self.llm_busy else None,
            "prices": prices,
            "price": self.threshold,
            "nights_left": max(0, self.max_nights - len(self.history)),
            "strict_first": True,
        }

    @staticmethod
    def _chicken_outcome(a, w, passed, price=3):
        if not passed:
            return "crash"
        ph, wh = BeaconGame._chicken_hold(a, price), BeaconGame._chicken_hold(w, price)
        if ph and not wh:
            return "you_held"
        if wh and not ph:
            return "warden_held"
        if ph and wh:
            return "both_held"
        return "both_swerved"

    def _chicken_analysis(self):
        nights = []
        counts = {"you": {"hold": 0, "swerve": 0}, "warden": {"hold": 0, "swerve": 0}}
        for h in self.history:
            a = h["contributions"][PLAYER_ID]
            w = h["contributions"]["warden"]
            price = h["threshold"]
            ym = "hold" if self._chicken_hold(a, price) else "swerve"
            wm = "hold" if self._chicken_hold(w, price) else "swerve"
            counts["you"][ym] += 1
            counts["warden"][wm] += 1
            nights.append({
                "night": h["night"],
                "price": price,
                "you": a,
                "warden": w,
                "you_move": ym,
                "warden_move": wm,
                "tell": h.get("tell"),
                "tell_line": h.get("tell_line"),
                "tell_honest": h.get("tell_honest"),
                "total": h["total"],
                "lit": bool(h["passed"]),
                "outcome": self._chicken_outcome(a, w, h["passed"], price),
                "wallets_after": {"you": h["wallets_after"][PLAYER_ID], "warden": h["wallets_after"]["warden"]},
            })
        pw, ww = self.wallets[PLAYER_ID], self.wallets["warden"]
        return {
            "nights": nights,
            "prices": list(LEVEL_CONFIGS[self.level]["prices"]),
            "you": counts["you"],
            "warden": counts["warden"],
            "survived": not self.lost,
            "final": {"you": pw, "warden": ww},
            "result": ("crash" if self.lost else "win" if pw > ww else "tie" if pw == ww else "loss"),
        }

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
                    "challenged": self.pending_challenge == vid,
                    "history": self.villager_history(vid),
                    "alive": bool(self.alive.get(vid, True)),
                    "killed_night": self.killed_night.get(vid),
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
                "max_nights": self.max_nights,
                "wards": self.wards,
                "max_wards": self.max_wards,
                "lost": self.lost,
                "dark_nights": self.dark_nights,
                "warning_used": self.warning_used,
                "emeralds_per_beacon": self.threshold if self.chicken else EMERALDS_PER_BEACON,
                "base_beacons": self.base_beacons,
                "beacons": self.beacons,
                "broken_beacons": self.broken_beacons,
                "threshold": self.threshold,
                "base_threshold": self.base_threshold,
                "casualties": list(self.casualties),
                "alive_players": len(self.alive_player_ids()),
                "nightly_income": self.nightly_income,
                "challenge_cost": 0,
                "challenge_cap": CHALLENGE_CAP,
                "player": {
                    "avatar": self.avatar,
                    "name": AVATAR_META[self.avatar]["name"],
                    "wallet": self.wallets[PLAYER_ID],
                    "max_contribution": self.max_player_contribution(),
                    "total_contributed": self.total_contributed[PLAYER_ID],
                    "pending_challenge": self.pending_challenge,
                    "can_challenge": not self.chicken,
                },
                "villagers": villagers,
                "last_night": last_night,
                "history": public_history,
                "pledge_source": self.pledge_source,
                "reveal_reaction": self.reveal_reaction,
                "llm_busy": self.llm_busy,
            }
            if self.chicken:
                out["chicken"] = self._chicken_public()
                out["challenges_enabled"] = False
                if self.phase == "dusk":
                    for item in villagers:
                        item["pledge"] = self.chicken_dusk_line()
            if self.phase == "gameover":
                out["gameover"] = {
                    "survived": not self.lost,
                    "outcome": self.outcome_tier(),
                    "rank": self.player_rank(),
                    "total_players": len(self.all_players),
                    "next_level": self.level + 1 if (not self.lost and self.level < MAX_LEVEL) else None,
                    "casualties": list(self.casualties),
                    "aced": bool(not self.lost and self.player_rank() == 1 and not self.casualties),
                    "leaderboard": self.leaderboard(),
                    "strategy_profile": self.strategy_profile(),
                    "challenges_used": len(self.player_challenges),
                    "challenges_won": sum(1 for c in self.player_challenges if c["won"]),
                    "challenge_net": sum(c["delta"] for c in self.player_challenges),
                    "debrief": self.debrief,
                }
                out["game_theory_stats"] = self.game_theory_stats()
                if self.chicken and out["game_theory_stats"]:
                    out["game_theory_stats"]["chicken"] = self._chicken_analysis()
            return out
