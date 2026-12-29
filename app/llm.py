"""Airtight Local LLM Layer for Oakwood: Keep the Beacon Lit (v11).

Uses llama.cpp llama-server (Qwen2.5-3B-Instruct on Jetson CUDA, or 1.5B on CPU).
ZERO mechanical coupling: Python decides all numbers, contributions, signal tags,
and outcomes deterministically. The LLM only voices:
  #1 Controlled Signal Generator: 1 batched call for active villagers' Dusk Pledges (2-7 AI).
  #2 Live Midnight Reveal Reaction: 1 short reaction referencing the exact night tally.
  #3 End-of-Game Strategy Debrief: 1-sentence game-theory analysis of the player's run.

Every call has strict JSON schema parsing, output sanitization, and instant varied
deterministic fallbacks so gameplay never stalls or breaks if the LLM is offline.
"""
import json
import os
import re
import sys
import urllib.request

import game as G

_VENDOR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)
try:
    import json_repair
except Exception:  # pragma: no cover - optional until the image vendors it
    json_repair = None

LLAMA_URL = os.environ.get("LLAMA_URL", "http://127.0.0.1:8092")
MAX_PLEDGE_CHARS = 96
MAX_REACTION_CHARS = 90
MAX_DEBRIEF_CHARS = 110

PERSONAS = {
    "barnaby": "Barnaby (bookish village elder; says 'Hrmm', talks about emeralds and ledgers)",
    "otto": "Otto (nervous Wandering Trader with his decorated llama; clings to his wares and Emeralds)",
    "witch": "Vesper (sly village alchemist; speaks of potions, brews, and dark omens)",
    "grim": "Grim (cold, calculating raider; terse, unimpressed, counts every Emerald)",
    "golem": "Bouldor (stoic mossy stone guardian; speaks in heavy, solemn, loyal phrases)",
    "piglin": "Bram (fierce Nether warrior; obsessed with shiny treasure and fierce bargains)",
    "mabel": "Mabel (practical, dry-humoured village shepherd; speaks of her sheep, counting the flock, and bringing everyone home)",
    "warden": "The Warden (ancient blind Deep Dark terror; speaks in eerie whispers of heartbeats and silence)",
}

SIGNAL_INSTRUCTIONS = {
    "pledge_high": "Give a confident, loyal pledge to put plenty of Emeralds into the Beacon tonight.",
    "pledge_steady": "Give a calm, steady promise to do your fair share for the Beacon tonight.",
    "conditional": "Say you are watching what the others pay and will match the group's effort.",
    "empty_boast": "Boast loudly and overconfidently that you will carry the whole Beacon yourself.",
    "dodge": "Make a slippery, evasive excuse to avoid committing Emeralds tonight.",
    "nervous": "Sound spooked by freeloaders or the creeping fog; hesitate about risking Emeralds.",
    "shamed": "Grumble awkwardly after losing a Challenge last night, promising to chip in a bit.",
    "low_bait": "Downplay your contribution and invite a Challenge, as a confident bluffer, without revealing your real pledge.",
    "ready_sting": "Dare the others to Challenge you tonight, without revealing your real pledge.",
    "defensive_trap": "Sound defensive and oddly generous after losing a Challenge last night, as if daring anyone to test you again.",
    "vindicated": "Sound smug and vindicated after winning a Challenge last night, brushing off any doubt.",
}

FALLBACK_PLEDGES = {
    "barnaby": {
        "pledge_high": [
            "Hrmm. My ledger is clear—I will fund the Beacon generously tonight.",
            "Hrmm! Take my best Emeralds; the fog will not touch my village.",
        ],
        "pledge_steady": [
            "Hrmm. Fair trade for safety—I will put in my usual share.",
            "Hrmm. Count me in for a steady hand at the Beacon tonight.",
        ],
        "conditional": [
            "Hrmm. I will see what everyone else offers before I open my pouch.",
            "Hrmm. I match the village rate—generous if you are, frugal if not.",
        ],
        "empty_boast": [
            "Hrmm! Relax, everyone—my vast treasury will single-handedly light Oakwood!",
            "Hrmm, I practically own the Beacon! Nobody gives more Emeralds than me!",
        ],
        "dodge": [
            "Hrmm... my Emerald chest is stuck behind heavy bookshelves tonight.",
            "Hrmm, tough market lately. I think the rest of you can cover it.",
        ],
        "nervous": [
            "Hrmm! Someone paid nothing last night—I am keeping my Emeralds close.",
            "Hrmm... the fog is thickening and folks are freeloading. I am wary.",
        ],
        "shamed": [
            "Hrmm. Fine, fine—after last night's fuss, I will toss a little in.",
            "Hrmm... alright, stop staring at my ledger. I will chip in something.",
        ],
        "defensive_trap": [
            "Hrmm. My ledger remembers last night's Challenge—watch me give properly.",
            "Hrmm, accuse me again if you dare; my pouch is open tonight.",
        ],
        "vindicated": [
            "Hrmm. Last night's Challenge proved my ledger honest; I carry on.",
            "Hrmm, I won that Challenge, so my word stands tonight.",
        ],
    },
    "otto": {
        "pledge_high": [
            "Even my llama knows we need light—I am funding the Beacon well!",
            "Take my finest Emeralds tonight! I cannot trade in the dark!",
        ],
        "pledge_steady": [
            "Fair deal for a safe camp—my llama and I will pay our share.",
            "Count me in for a reasonable share. Good for business.",
        ],
        "conditional": [
            "I will match whatever the village pays—no more, no less!",
            "Show me your Emeralds first, and I will match the group rate.",
        ],
        "empty_boast": [
            "Relax, friends! My caravan packs will light this whole Beacon alone!",
            "Nobody travels richer than me—I will carry Oakwood single-handedly!",
        ],
        "dodge": [
            "Oh dear, my llama sat on my Emerald saddlebag! Cover me tonight?",
            "Tough road through the hills—my pockets are terribly light tonight.",
        ],
        "nervous": [
            "My llama is spooked by freeloaders! I am holding my Emeralds tight!",
            "If the Beacons go dark, I am packing up—I dare not risk much!",
        ],
        "shamed": [
            "Alright, alright! Stop glaring at my llama—I will toss a bit in!",
            "Fine! You caught me—I will spare a little from my trade pouch.",
        ],
        "defensive_trap": [
            "You challenged me? Fine, my llama and I will show real generosity!",
            "Try that Challenge again—my trade pouch is surprisingly full tonight!",
        ],
        "vindicated": [
            "Ha! My llama and I beat that Challenge—no doubts about us!",
            "Told you I was honest! That Challenge proved it, friend.",
        ],
    },
    "witch": {
        "pledge_high": [
            "My brews need a bright flame—I will pour plenty into the Beacon.",
            "Take my Emeralds tonight; the dark mist spoils my finest potions.",
        ],
        "pledge_steady": [
            "A measured drop for a steady flame. I will pay my fair share.",
            "Balance in all things—I will contribute my usual share tonight.",
        ],
        "conditional": [
            "I will taste the council's generosity first, then match your measure.",
            "Give well and I will match you; stint and my pouch stays sealed.",
        ],
        "empty_boast": [
            "Stand back—my cauldron's fortune will blaze this Beacon all by itself!",
            "None of you can match my wealth; I will carry Oakwood alone!",
        ],
        "dodge": [
            "My reagents cost a fortune today—surely the rest of you can manage.",
            "My hands are busy stirring a hex; I cannot spare Emeralds tonight.",
        ],
        "nervous": [
            "Freeloaders sour the brew—I am keeping my Emeralds tucked away.",
            "The fog smells foul tonight; I will not waste gems on slackers.",
        ],
        "shamed": [
            "Hmph! Caught by the council... fine, I will spare a small pinch.",
            "Very well, stop pointing fingers—I will toss a little into the fire.",
        ],
        "defensive_trap": [
            "Challenge me, will you? My brew runs generous tonight—test me again.",
            "Last night's Challenge stung; tonight my cauldron pays handsomely.",
        ],
        "vindicated": [
            "My brew told the truth—that Challenge only proved me right.",
            "Vindicated by the Challenge; I keep my steady measure tonight.",
        ],
    },
    "grim": {
        "pledge_high": [
            "I want this Beacon blazing. Take my Emeralds and hold the line.",
            "No games tonight—I am putting serious weight into the fire.",
        ],
        "pledge_steady": [
            "I pay what I owe. My share goes in—do your part.",
            "Steady coin for a steady flame. Count me in.",
        ],
        "conditional": [
            "I match the table. Pull your weight and I will pull mine.",
            "Show me real coin from the rest of you, and I will match it.",
        ],
        "empty_boast": [
            "Stand aside—I will fund this whole Beacon myself without breaking stride.",
            "Save your breath. Nobody at this table drops more Emeralds than me.",
        ],
        "dodge": [
            "My stash stays with me tonight. Let the soft folk carry it.",
            "Not feeling generous tonight. You lot can cover the fire.",
        ],
        "nervous": [
            "Slackers at the table make me tighten my belt. Expect little from me.",
            "The Beacons are flickering and someone is coasting. I am holding back.",
        ],
        "shamed": [
            "Tch. You won that Challenge—fine, I will toss a little in tonight.",
            "Save the lecture. I will chip in something and we call it even.",
        ],
        "defensive_trap": [
            "Lost that Challenge. Fine—come test me again and see what I pay.",
            "You caught me once. Tonight I pay heavy; try me again.",
        ],
        "vindicated": [
            "I beat your Challenge. Doubt me again and pay for it.",
            "That Challenge settled nothing against me. I stay my course.",
        ],
    },
    "golem": {
        "pledge_high": [
            "I stand watch in stone. My Emeralds will keep the Beacon bright.",
            "Oakwood shall not fall. I give freely to the fire tonight.",
        ],
        "pledge_steady": [
            "Duty is steady. I will place my fair share by the Beacon.",
            "I hold my post and pay my share, same as always.",
        ],
        "conditional": [
            "I watch the village's resolve, and I will match its strength.",
            "Give as one, and my stone hands will match your offering.",
        ],
        "empty_boast": [
            "Fear nothing—my mighty vault alone will power this entire Beacon!",
            "Rest easy, small folk! I will carry every stone and Emerald myself!",
        ],
        "dodge": [
            "My stone pockets are jammed with moss tonight. Others must carry.",
            "I guard the gate with muscle, not Emeralds. Cover my share.",
        ],
        "nervous": [
            "Dark Beacons and empty hands make even stone hesitate.",
            "I see slackers in the shadows; I will hold my Emeralds close.",
        ],
        "shamed": [
            "You spoke true last night. I will add a little to the flame.",
            "Fair rebuke. My heavy hand will spare a small offering tonight.",
        ],
        "defensive_trap": [
            "Your Challenge struck stone. Tonight I give firmly; test me again.",
            "I remember the Challenge. My offering is heavy tonight.",
        ],
        "vindicated": [
            "The Challenge proved my loyalty. I stand firm tonight.",
            "Stone does not bend to doubt. I won, and I hold steady.",
        ],
    },
    "piglin": {
        "pledge_high": [
            "Keep the fire roaring! I will throw plenty of shiny gems in!",
            "Darkness ruins good loot—take my Emeralds and blaze the Beacon!",
        ],
        "pledge_steady": [
            "Fair bargain—I pay my share so we keep our treasure safe.",
            "A clean trade for a lit night. My share is ready.",
        ],
        "conditional": [
            "I trade like for like—match my grit and I will match your coin.",
            "Let us see how shiny your tribute is, and I will match the pile.",
        ],
        "empty_boast": [
            "Hah! My bastion hoard alone will drown this Beacon in bright Emeralds!",
            "Step back—nobody throws shinier treasure into the fire than me!",
        ],
        "dodge": [
            "My hoard stays in my belt tonight—go squeeze someone else's pouch!",
            "Bad bargain for me tonight. You lot can feed the fire.",
        ],
        "nervous": [
            "I smell cheaters at this table! I am clutching my shiny stash!",
            "Someone paid nothing and the fog creeps closer—I am holding back!",
        ],
        "shamed": [
            "Grr... sharp eyes on you. Fine, I will toss a scrap in.",
            "Alright, alright, keep your axe down—I will spare a little tonight.",
        ],
        "defensive_trap": [
            "Grr, that Challenge cost me! Tonight my shiny pile is big—try again!",
            "You won once. Come bargain again; I am paying heavy tonight!",
        ],
        "vindicated": [
            "Hah! I won that Challenge—my treasure stays proud tonight!",
            "Told you my bargain was fair! Challenge me again, I dare you!",
        ],
    },
    "mabel": {
        "pledge_high": ["My whole flock needs light, so I will give plenty.", "I am bringing my best Emeralds to keep us safe."],
        "pledge_steady": ["I always bring my share home with the flock.", "My wool money will pay our fair share tonight."],
        "conditional": ["I will follow the flock and give what we all give.", "My share depends on how much the rest of us give."],
        "empty_boast": ["My Emeralds alone could light every hill in Oakwood!", "I could buy this whole Beacon with my wool money!"],
        "dodge": ["My sheep ate into my savings, so I will give little.", "I have barely enough wool money to keep myself warm."],
        "nervous": ["My sheep are restless, and I am keeping my savings.", "I do not trust this fog with my little savings."],
        "shamed": ["I was caught out, so I will spare a little wool money.", "My flock saw me lose; I will give a bit now."],
        "defensive_trap": ["I learned my lesson and will give more tonight.", "My pouch is fuller tonight, come and test me."],
        "vindicated": ["I won that Challenge fairly, as my flock will tell you.", "My choice was right, and I am keeping my savings."],
    },
    "warden": {
        "pledge_high": [
            "I hear the dark creeping... I will feed the Beacon deeply tonight.",
            "Even the deep fears that fog. Take my Emeralds and burn bright.",
        ],
        "pledge_steady": [
            "Quiet footsteps, steady tribute. I will give my fair share tonight.",
            "I listen, and I will offer a measured share to the flame.",
        ],
        "conditional": [
            "I hear every coin dropped... I will echo what the council gives.",
            "Your heartbeats tell your greed; I will match the table's weight.",
        ],
        "empty_boast": [
            "Silence all of you—my deep-dark hoard alone will blaze this Beacon!",
            "Listen well: I will drown the fog in Emeralds all by myself!",
        ],
        "dodge": [
            "The deep keeps what it finds... let the surface folk pay tonight.",
            "My hands stay still in the dark. Others can feed the fire.",
        ],
        "nervous": [
            "I hear hollow pockets and dying Beacons... I will hold my stash.",
            "Someone gave nothing last night. My sculk heart tells me to wait.",
        ],
        "shamed": [
            "Hrrr... you sensed my silence. Fine, I will drop a little in.",
            "Your Challenge echoed loud. I will spare a small tribute tonight.",
        ],
        "defensive_trap": [
            "Your Challenge echoed... tonight I answer with a heavier tribute.",
            "Listen again if you dare; my offering is deep tonight.",
        ],
        "vindicated": [
            "Your Challenge faded. I heard it fail, and I remain.",
            "The dark remembers your lost Challenge. I am unmoved.",
        ],
    },
}

SCHEMA_REACTION = {
    "type": "object",
    "properties": {"reaction": {"type": "string"}},
    "required": ["reaction"],
    "additionalProperties": False,
}

SCHEMA_DEBRIEF = {
    "type": "object",
    "properties": {"debrief": {"type": "string"}},
    "required": ["debrief"],
    "additionalProperties": False,
}


def schema_pledges_for(villagers):
    return {
        "type": "object",
        "properties": {vid: {"type": "string"} for vid in villagers},
        "required": list(villagers),
        "additionalProperties": False,
    }


def llm_alive():
    try:
        with urllib.request.urlopen(LLAMA_URL + "/health", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def model_name():
    try:
        with urllib.request.urlopen(LLAMA_URL + "/v1/models", timeout=1.5) as r:
            data = json.loads(r.read())
            models = data.get("data") or []
            if models:
                mid = models[0].get("id", "")
                return os.path.basename(mid) if mid else "local-llm"
    except Exception:
        pass
    return ""


def clip(text, limit):
    text = re.sub(r"\s+", " ", (text or "").strip().strip('"').strip("'"))
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return (cut if len(cut) >= limit // 2 else text[: limit - 1]).rstrip(" ,;:") + "..."


_BAD_LEAKS = re.compile(
    r"(signal_tag|pledge_high|pledge_steady|empty_boast|free[-_ ]?rider|archetype|"
    r"cooperator|copycat|bluffer|cautious|json|system prompt|\[|\]|\{|\})",
    re.I,
)


def _valid_line(text, limit):
    if not isinstance(text, str):
        return ""
    t = clip(text, limit)
    if len(t) < 8:
        return ""
    if _BAD_LEAKS.search(t):
        return ""
    return t


PARSE_STATS = {"strict": 0, "salvage": 0, "repair": 0, "fail": 0}


LAST_TIMINGS = {}


def _log_timings(out, kind="llm"):
    """One compact server-side line with llama.cpp timings, for the Dusk call."""
    timings = out.get("timings") if isinstance(out, dict) else None
    if not isinstance(timings, dict):
        usage = out.get("usage") if isinstance(out, dict) else None
        if isinstance(usage, dict):
            timings = {
                "prompt_n": usage.get("prompt_tokens"),
                "predicted_n": usage.get("completion_tokens"),
            }
        else:
            return
    keys = ("prompt_n", "predicted_n", "predicted_per_second", "prompt_per_second")
    bits = [f"{k}={timings[k]}" for k in keys if k in timings and timings[k] is not None]
    LAST_TIMINGS.clear()
    LAST_TIMINGS.update({"kind": kind, **{k: timings[k] for k in keys if k in timings}})
    print(f"{kind}_timings " + " ".join(bits), flush=True)


def _call(messages, schema, max_tokens=220, temperature=0.5, timeout=25, grammar=None, kind="llm"):
    body = {
        "model": "local",
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        # v22: reuse the KV cache of the shared prompt prefix from the previous request
        # (llama-server also defaults this to true; sent explicitly).
        "cache_prompt": True,
    }
    if grammar:
        # Custom GBNF only. Do not also send response_format: a schema grammar allows optional whitespace.
        body["grammar"] = grammar
    else:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "oakwood", "strict": True, "schema": schema},
        }
    req = urllib.request.Request(
        LLAMA_URL + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    _log_timings(out, kind=kind)
    txt = out["choices"][0]["message"]["content"]
    if grammar:
        return txt if isinstance(txt, str) else ""
    parsed = _loads_lenient(txt)
    if isinstance(parsed, list):
        parsed = {"council": parsed}
    return parsed if isinstance(parsed, dict) else {}


COUNTERPLAY_LINES = {
    "barnaby": ("Hrmm, I have little; Challenge me if you dare!", "Hrmm, I am ready for a Challenge."),
    "otto": ("Oh dear, my little purse invites a Challenge!", "Oh dear, I am ready for a Challenge."),
    "witch": ("My empty vial invites you to Challenge me!", "My brew is ready for a Challenge."),
    "grim": ("My purse is light; Challenge me if you dare!", "I am ready for a Challenge."),
    "golem": ("My stone hides little; Challenge me if you dare!", "I am ready for a Challenge."),
    "piglin": ("My tiny treasure dares you to Challenge me!", "I am ready for a Challenge."),
    "mabel": ("My little wool money dares you to Challenge me!", "I am ready for a Challenge."),
}


def counterplay_line(vid, tag):
    pair = COUNTERPLAY_LINES.get(vid)
    if not pair or tag not in ("low_bait", "ready_sting"):
        return None
    return pair[0 if tag == "low_bait" else 1]


def fallback_pledge(vid, tag, seed=0, night=1):
    cue = counterplay_line(vid, tag)
    if cue:
        return cue
    char_pool = FALLBACK_PLEDGES.get(vid) or FALLBACK_PLEDGES["barnaby"]
    pool = char_pool.get(tag) or char_pool["pledge_steady"]
    idx = (int(seed) + int(night) + len(vid)) % len(pool)
    return pool[idx]


def _uppercase_ratio(text):
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if c.isupper()) / float(len(letters))


def _has_own_name(vid, text):
    name = G.VILLAGER_META[vid]["name"]
    if re.search(r"\b" + re.escape(name) + r"\b", text, re.I):
        return True
    return False


_NARRATION = re.compile(
    r"\b(claims|claimed|pledges|pledged|guarantees|guaranteed|ensures|ensured|boasts|boasted|says|said)\b",
    re.I,
)
_WILL_MATCH = re.compile(r"\bwill match\b", re.I)
_FIRST_PERSON_MATCH = re.compile(r"\b(i|we)\s+will match\b", re.I)
_FIRST_PERSON = re.compile(r"\b(i|i'm|i'll|i've|my|me|we|we're|we'll|our|us)\b", re.I)
_THIRD_PERSON = re.compile(r"\b(he|she|they|him|his|her|hers|their|them)\b", re.I)
_ROLE_BREAK = re.compile(r"\b(golem|pillager|wandering trader|witch|piglin|warden)\b", re.I)



def _dark_happened(game):
    """True only when last night actually left a Beacon unlit.

    An earlier dark night does not make a later "went dark" line true: the prompt
    states last night's result, and a recovered night must not be described as dark.
    """
    if not getattr(game, "history", None):
        return False
    return int(game.history[-1].get("unlit_beacons", 0) or 0) > 0


def _claims_darkness(text):
    return bool(re.search(r"\b(went dark|gone dark|dark beacon|beacons? (are|is) dark|another dark)", text or "", re.I))


def valid_pledge(vid, text):
    """Accept only a short first-person in-character Dusk Pledge; else return ''."""
    t = _valid_line(text, MAX_PLEDGE_CHARS)
    if not t:
        return ""
    if _has_own_name(vid, t):
        return ""
    if _NARRATION.search(t):
        return ""
    if _WILL_MATCH.search(t) and not _FIRST_PERSON_MATCH.search(t):
        return ""
    if re.search(r"herobrine", t, re.I):
        return ""
    if _ROLE_BREAK.search(t):
        return ""
    if re.search(r"\d", t):
        return ""
    # qwen2.5-3b often writes clean lines without I/my/we ("Let's keep the beacon lit.");
    # keep those, and only reject lines that talk about someone in the third person.
    if not _FIRST_PERSON.search(t) and _THIRD_PERSON.search(t):
        return ""
    if _uppercase_ratio(t) > 0.40:
        return ""
    if len(t.split()) > 14:
        return ""
    # Drop garbled fragments the 3B model sometimes emits; the fallback line is used instead.
    if re.match(r"^[^A-Za-z]+", t) or re.search(r"\bems\b", t, re.I):
        return ""
    return t


def build_pledge_messages(game):
    """Build 1 compact batched prompt for all active villagers' Dusk Pledges."""
    last = game.history[-1] if game.history else None
    vids = getattr(game, "alive_villagers", game.villagers)
    beacons = getattr(game, "beacons", max(1, game.threshold // G.EMERALDS_PER_BEACON))
    broken = getattr(game, "broken_beacons", 0)
    broken_txt = f" ({broken} Beacon{'s' if broken != 1 else ''} gone as the village shrank.)" if broken else ""
    if last is None:
        context = (
            f"Lv {game.level} Night 1/{game.max_nights}. Beacons: {beacons}. "
            f"Everyone starts with {G.INITIAL_EMERALDS} Emeralds and gets +{G.NIGHTLY_INCOME} each new night. {beacons} Beacons × {G.EMERALDS_PER_BEACON} = {game.threshold} Emeralds needed."
        )
    else:
        player_name = G.AVATAR_META[game.avatar]["name"]
        zeros = [
            player_name if pid == G.PLAYER_ID else G.VILLAGER_META[pid]["name"]
            for pid, amt in last["contributions"].items()
            if amt == 0
        ]
        zero_txt = f" Paid 0 last night: {', '.join(zeros)}." if zeros else " Nobody paid 0 last night."
        ward_txt = (
            (" A Beacon went dark as a WARNING; nobody fell." if last.get("warning") else f" {last.get('unlit_beacons', 1)} Beacon(s) went DARK!")
            if last["ward_cracked"]
            else f" Beacon held (+{last['bonus']} bonus each)."
        )
        context = (
            f"Lv {game.level} Night {game.night}/{game.max_nights}. Beacons: {beacons}. "
            f"Active Beacons: {beacons} × {G.EMERALDS_PER_BEACON} = {game.threshold} Emeralds.{broken_txt} "
            f"Last night total: {last['total']}/{last['threshold']}.{ward_txt}{zero_txt}"
        )

    lines = []
    for vid in vids:
        tag = game.signals.get(vid, "pledge_steady")
        instr = SIGNAL_INSTRUCTIONS.get(tag, SIGNAL_INSTRUCTIONS["pledge_steady"])
        lines.append(f"- {vid}: {PERSONAS[vid]} -> {instr}")

    keys_txt = ", ".join(vids)
    sysmsg = (
        f"You write short in-character Dusk Pledges for {len(vids)} council members in Oakwood, "
        "a Minecraft-style village keeping a Torch Beacon lit against the fog. "
        f"Return a JSON object with keys: {keys_txt}. "
        "Each value MUST be 1 crisp sentence, max 12 words, no numbers, "
        "matching that character's assigned attitude and voice. "
        "Always speak in FIRST PERSON ('I', 'my', 'we'). Never write your own name or third-person narration. "
        "No ALL-CAPS shouting."
    )
    usermsg = f"Beacon goal tonight: {game.threshold} Emeralds. " + context + "\nCouncil tonight:\n" + "\n".join(lines)
    return [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}]


DUSK_VOICES = {
    "barnaby": "Hrmm, my ledger shows our village needs light.",
    "otto": "Oh dear, I must keep my llama safe!",
    "witch": "My bubbling potions will banish this dreadful fog.",
    "grim": "I don't waste a single coin on losers.",
    "golem": "I stand like stone and guard our home.",
    "piglin": "My shiny treasure will make this Beacon roar!",
    "mabel": "I count my sheep and guard our flock.",
    "warden": "I hear your heartbeats trembling in the silence.",
}


ARCHETYPE_PLAY = {
    "cooperator": "Cooperator: loyal to the Beacon, usually gives 2-3, more when a Beacon has gone dark.",
    "copycat": "Conditional Cooperator: mirrors what the group gave last night.",
    "cautious": "Cautious: gives 2-3 when things feel safe, holds back after freeloading or a dark Beacon.",
    "bluffer": "Bluffer: boasts about carrying Oakwood but usually gives 0-1; sometimes baits a Challenge and then gives a lot.",
    "free_rider": "Free-Rider: gives 0-1 and keeps the Emeralds; sometimes stings back with a big pledge when expecting a Challenge.",
}


def schema_dusk_for(villagers):
    """Strict JSON schema: each villager returns {amount, pledge} from the same response."""
    return {
        "type": "object",
        "properties": {
            vid: {
                "type": "object",
                "properties": {
                    "amount": {"type": "integer", "minimum": 0},
                    "pledge": {"type": "string", "maxLength": 60},
                },
                "required": ["amount", "pledge"],
                "additionalProperties": False,
            }
            for vid in villagers
        },
        "required": list(villagers),
        "additionalProperties": False,
    }


def _history_lines(game):
    names = {G.PLAYER_ID: G.AVATAR_META[game.avatar]["name"]}
    for vid in game.villagers:
        names[vid] = G.VILLAGER_META[vid]["name"]
    lines = []
    for h in game.history[-3:]:
        gave = ", ".join(f"{names.get(pid, pid)} {amt}" for pid, amt in h["contributions"].items())
        ch = ""
        if h.get("challenge") and h.get("challenge_result"):
            cr = h["challenge_result"]
            ch = f"; {names.get(G.PLAYER_ID)} Challenged {names.get(h['challenge'], h['challenge'])} and " + (
                "won" if cr.get("won") else "lost"
            )
        outcome = "all Beacons lit" if h["passed"] else ("Beacon dark (warning)" if h.get("warning") else "Beacon dark")
        lines.append(f"Night {h['night']}: {gave}; total {h['total']}/{h['threshold']} {outcome}{ch}")
    return lines


def build_dusk_messages(game):
    """One compact batched prompt: live table state -> each villager's secret bid + spoken pledge."""
    vids = getattr(game, "alive_villagers", game.villagers)
    player_name = G.AVATAR_META[game.avatar]["name"]
    beacons = getattr(game, "beacons", max(1, game.threshold // G.EMERALDS_PER_BEACON))
    broken = getattr(game, "broken_beacons", 0)
    broken_note = f" ({broken} shattered)" if broken else ""
    head = (
        f"Lv {game.level} Night {game.night}/{game.max_nights}. Beacons: {beacons}. "
        f"Active Beacons: {beacons} × {G.EMERALDS_PER_BEACON} = {game.threshold} Emeralds{broken_note}. "
        f"{player_name} (the human) has {game.wallets[G.PLAYER_ID]} Emeralds."
    )
    rows = []
    for vid in vids:
        mem = game.challenge_memory(vid)
        arch = game.archetypes[vid]
        stance = {"stung": "lost a Challenge last night", "beat": "won a Challenge last night"}.get(mem["stance"], "not Challenged last night")
        challenge = ""
        if mem['times_challenged'] or mem['times_shamed'] or mem['stance'] in ("stung", "beat"):
            challenge = f" Challenged {mem['times_challenged']}x, caught {mem['times_shamed']}x; {stance}."
        secret = ""
        if not getattr(game, "chicken", False) and hasattr(game, "challenge_counterplay"):
            trap = game.challenge_counterplay(vid)
            if trap:
                secret = f" Secret plan: if Challenged tonight, give {trap['amount']} to beat the wager."
            cue = counterplay_line(vid, game.signals.get(vid))
            if cue:
                secret += f' Say exactly: "{cue}"'
        rows.append(
            f"- {vid}: {PERSONAS[vid].split(' (')[0]}. Speaks like: \"{DUSK_VOICES.get(vid, 'I will help our village tonight.')}\" "
            f"Secret persona: {ARCHETYPE_PLAY.get(arch, arch)} Wallet {game.wallets[vid]}.{challenge}{secret}"
        )
    hist = _history_lines(game)
    hist_txt = "\n".join(hist) if hist else "No nights played yet."
    keys_txt = ", ".join(vids)
    sysmsg = (
        f"You play {len(vids)} council members in Oakwood, a Minecraft-style village keeping a Torch Beacon lit "
        "against the fog. For EACH member decide tonight's secret bid and say their Dusk pledge. "
        "The bid is a whole number of Emeralds from 0 up to that member's own wallet (anyone may pledge any "
        "amount 0..wallet into the Beacons), chosen in character "
        "from their secret persona, wallet, dark Beacons so far, the Beacon goal and the recent history. Do not pledge far more than the Beacon goal. "
        "A Challenge compares and pays out at most 4 Emeralds per side, so pledging more than 4 helps the Beacons "
        "but never wins a Challenge by itself. "
        "The pledge is 1 short, complete sentence of 6 to 8 words (never more than 10), under 60 characters, no numbers. "
        "Each member speaks in their own style, like the example given for that member, but says a fresh sentence about tonight's Beacon. "
        "End it with . ! or ?. Write full, correctly spelled words. Every line must be "
        "spoken in first person (use 'I', 'my', 'we' or 'our'); "
        "it may promise honestly or bluff. Never reveal the secret persona, your own name, or JSON words. "
        f"Return one JSON array of exactly {len(vids)} pairs, in this order: {keys_txt}. "
        "Each pair is [amount,\"line\"] with no extra spaces. amount is one digit 0-9."
    )
    dark_last = 0
    if game.history:
        dark_last = int(game.history[-1].get("unlit_beacons", 0) or 0)
    if not game.history:
        dark_state = "No Beacon has gone dark yet."
    elif dark_last <= 0:
        dark_state = "No Beacon went dark last night."
    elif dark_last == 1:
        dark_state = "1 Beacon went dark last night."
    else:
        dark_state = f"{dark_last} Beacons went dark last night."
    head = head + " " + dark_state
    fallen = [G.VILLAGER_META[v]["name"] for v in getattr(game, "casualties", [])]
    dread = ("\nHerobrine took " + ", ".join(fallen) + " when a Beacon went dark. The survivors are afraid.") if fallen else ""
    usermsg = head + "\nCouncil tonight:\n" + "\n".join(rows) + "\nRecent nights:\n" + hist_txt + dread + "\nEach member now chooses a bid for their secret persona and says a short first-person sentence in their own voice, starting with I, my or we."
    return [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}]


def _loads_lenient(txt):
    """Parse model JSON, tolerating code fences, prose around it, or a reply cut off mid-JSON.

    A truncated reply keeps every villager entry that finished before the cut.
    """
    if not isinstance(txt, str):
        return {}
    s = txt.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    start = min([i for i in (s.find("{"), s.find("[")) if i >= 0], default=-1)
    if start < 0:
        return {}
    body = s[start:]
    end = max(body.rfind("}"), body.rfind("]"))
    if end > 0:
        try:
            return json.loads(body[: end + 1])
        except Exception:
            pass
    return _salvage_entries(body)


def _salvage_entries(body):
    """Pull complete "key": value pairs out of broken/truncated JSON text."""
    found = {}
    pattern = re.compile(
        r'"((?:\\.|[^"\\])*)"\s*:\s*(\{[^{}]*\}|"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?|true|false|null)',
        re.S,
    )
    for m in pattern.finditer(body):
        key = m.group(1)
        if _norm_key(key) not in _alias_table() and _norm_key(key) not in _WRAPPER_KEYS:
            continue  # inner fields such as "amount"/"pledge" of a salvaged entry
        try:
            found[key] = json.loads(m.group(2))
        except Exception:
            continue
    # Entries whose pledge string ran away and never closed: keep the finished amount.
    for m in re.finditer(r'"((?:\\.|[^"\\])*)"\s*:\s*\{[^{}]*?"(?:amount|bid)"\s*:\s*"?(-?\d+)"?', body, re.S):
        key = m.group(1)
        if key in found or _norm_key(key) not in _alias_table():
            continue
        found[key] = {"amount": int(m.group(2)), "pledge": ""}
    return found


_KEY_ALIASES = {}
_WRAPPER_KEYS = {"council", "villagers", "members", "response", "result", "data", "pledges", "bids", "dusk"}


def _norm_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _alias_table():
    if not _KEY_ALIASES:
        for vid, meta in G.VILLAGER_META.items():
            for alias in (vid, meta.get("name", ""), meta.get("role", "")):
                n = _norm_key(alias)
                if n:
                    _KEY_ALIASES.setdefault(n, vid)
            name = _norm_key(meta.get("name", ""))
            if name.startswith("the"):
                _KEY_ALIASES.setdefault(name[3:], vid)
    return _KEY_ALIASES


def _entry_vid(item):
    if not isinstance(item, dict):
        return None
    table = _alias_table()
    for k in ("id", "vid", "villager", "name", "character", "member", "key"):
        if k in item:
            vid = table.get(_norm_key(item[k]))
            if vid:
                return vid
    return None


def normalize_dusk_payload(parsed, vids):
    """Map an LLM reply onto villager ids.

    Accepts exact ids, ids in any case, display names ("Vesper", "The Warden"),
    role names, and wrappers such as {"council": {...}} or a list of
    {"name": ..., "amount": ..., "pledge": ...} entries.
    """
    table = _alias_table()
    out = {}
    wanted = set(vids)

    def put(key, value):
        vid = table.get(_norm_key(key))
        if vid in wanted and vid not in out:
            out[vid] = value

    def walk(node, depth=0):
        if depth > 3:
            return
        if isinstance(node, list):
            for item in node:
                if isinstance(item, dict):
                    vid = _entry_vid(item)
                    if vid in wanted and vid not in out:
                        out[vid] = item
                    else:
                        walk(item, depth + 1)
            return
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            if table.get(_norm_key(key)) in wanted:
                put(key, value)
        for key, value in node.items():
            if table.get(_norm_key(key)) in wanted:
                continue
            if isinstance(value, (dict, list)):
                walk(value, depth + 1)

    walk(parsed)
    return out


_AMOUNT_KEYS = ("amount", "bid", "emerald", "emeralds", "give", "contribution", "pledge_amount")
_PLEDGE_KEYS = ("pledge", "line", "text", "speech", "say", "quote", "message")


def _split_entry(entry):
    """Return (amount_or_None, pledge_text) from a villager entry of any accepted shape."""
    if isinstance(entry, dict):
        amt = None
        lowered = {str(k).lower(): v for k, v in entry.items()}
        for k in _AMOUNT_KEYS:
            if k in lowered:
                amt = _coerce_amount(lowered[k])
                if amt is not None:
                    break
        text = ""
        for k in _PLEDGE_KEYS:
            if isinstance(lowered.get(k), str):
                text = lowered[k]
                break
        return amt, text
    if isinstance(entry, bool):
        return None, ""
    if isinstance(entry, (int, float)):
        return _coerce_amount(entry), ""
    if isinstance(entry, str):
        amt = _coerce_amount(entry)
        if amt is not None:
            return amt, ""
        return None, entry  # old pledge-only shape: keep the line, bid falls back
    return None, ""


def _coerce_amount(value):
    """Return an int bid from an LLM value, or None if malformed."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        if re.fullmatch(r"\s*-?\d+\s*", value):
            return int(value)
        if re.fullmatch(r"\s*-?\d+\.0+\s*", value):
            return int(float(value))
        m = re.fullmatch(r"\s*(-?\d+)\s*(?:emeralds?)\s*", value, re.I)
        if m:
            return int(m.group(1))
    return None


def _strip_numbers(text):
    """Drop digit tokens from a pledge ("Hrmm, 2 more for our Beacon's safety.") so the line can be kept."""
    if not isinstance(text, str) or not re.search(r"\d", text):
        return ""
    t = re.sub(r"\s*\d+(?:\.\d+)?\s*", " ", text)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def _trim_words(text, max_words):
    """Shorten a long pledge to its first max_words words so a valid line is not thrown away."""
    if not isinstance(text, str):
        return ""
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]).rstrip(" ,;:") + "."



DUSK_OPENINGS = {
    "barnaby": ("Hrmm, ",),
    "otto": ("Oh dear, ",),
    "witch": ("My potions ",),
    "grim": ("My coins ",),
    "golem": ("My stone ",),
    "piglin": ("My treasure ",),
    "mabel": ("My sheep ",),
    "warden": ("In silence, ",),
}


def dusk_grammar(n, vids=None):
    """GBNF for exactly n pairs [amount,"line"]: first-person openings and terminal punctuation."""
    n = max(1, int(n))
    ids = list(vids or [])
    common = ("I ", "I'll ", "I'm ", "My ", "We ", "Our ", "We'll ", "Let us ")
    quote = r'"\""'
    rules = []
    names = []
    cache = {}
    for i in range(n):
        vid = ids[i] if i < len(ids) else None
        openings = DUSK_OPENINGS.get(vid, ())
        if openings not in cache:
            name = "pair" if not cache else f"pair{len(cache)}"
            cache[openings] = name
            groups = {}
            for opening in common + openings:
                groups.setdefault(len(opening.split()), []).append(json.dumps(opening))
            choices = []
            for size, values in sorted(groups.items()):
                # Total 5-10 words; the prompt steers toward 6-8.
                first = max(0, 5 - size - 1)
                last = 10 - size - 1
                choices.append("(" + " | ".join(values) + ")" + f" word (sep word){{{first},{last}}}")
            lines = [f'{name} ::= "[" amount "," {quote} ' + "(" + " | ".join(choices) + ")" + f' terminal {quote} "]"']
            rules.extend(lines)
        names.append(cache[openings])
    root = 'root ::= "[" ' + ' "," '.join(names) + ' "]"'
    return "\n".join([root] + rules + [
        "amount ::= [0-9]",
        r"word ::= [a-zA-Z] [a-zA-Z]{0,15} (apostrophe [a-zA-Z]{1,3})?",
        "apostrophe ::= [']",
        'sep ::= ","? " "',
        'terminal ::= "." | "!" | "?"',
        "",
    ])


def _positional_from_list(parsed, vids):
    """Map a fixed-order array of [amount, line] pairs onto vids. None if not that shape."""
    if isinstance(parsed, dict):
        for key in ("council", "villagers", "members", "response", "result", "data"):
            if isinstance(parsed.get(key), list):
                parsed = parsed[key]
                break
    if not isinstance(parsed, list) or not parsed:
        return None
    if not all(isinstance(item, (list, tuple)) for item in parsed):
        return None
    out = {}
    for i, vid in enumerate(vids):
        if i >= len(parsed):
            break
        item = parsed[i]
        amt = item[0] if len(item) >= 1 else None
        text = item[1] if len(item) >= 2 and isinstance(item[1], str) else ""
        out[vid] = {"amount": amt, "pledge": text}
    return out


_PAIR_DONE = re.compile(r'\[\s*([0-9])\s*,\s*"((?:\\.|[^"\\])*)"\s*\]')
_PAIR_OPEN = re.compile(r'\[\s*([0-9])\s*,\s*"((?:\\.|[^"\\])*)$')
_PAIR_AMOUNT_ONLY = re.compile(r'\[\s*([0-9])\s*,\s*$')


def _salvage_positional(txt, vids):
    """Keep complete positional pairs. Drop an unfinished line; keep a finished amount."""
    if not isinstance(txt, str):
        return {}
    found = []
    last_end = 0
    for m in _PAIR_DONE.finditer(txt):
        found.append({"amount": int(m.group(1)), "pledge": m.group(2)})
        last_end = m.end()
    tail = txt[last_end:]
    opened = _PAIR_OPEN.search(tail)
    if opened:
        found.append({"amount": int(opened.group(1)), "pledge": ""})
    else:
        only = _PAIR_AMOUNT_ONLY.search(tail)
        if only:
            found.append({"amount": int(only.group(1)), "pledge": ""})
    out = {}
    for i, vid in enumerate(vids):
        if i >= len(found):
            break
        out[vid] = found[i]
    return out


def _raw_ends_in_string(raw):
    in_string = False
    escape = False
    for ch in raw or "":
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
    return in_string


def _drop_repaired_truncation(raw, repaired, vids):
    """After json_repair, drop a trailing line or amount that the raw text never finished."""
    if not isinstance(repaired, dict):
        return repaired
    if _raw_ends_in_string(raw):
        for vid in reversed(list(vids)):
            if vid in repaired and isinstance(repaired[vid], dict):
                repaired[vid] = dict(repaired[vid])
                repaired[vid]["pledge"] = ""
                break
    if re.search(r"\[\s*[0-9]+\s*$", (raw or "").rstrip()):
        for vid in reversed(list(vids)):
            if vid in repaired:
                repaired.pop(vid, None)
                break
    return repaired


def parse_dusk_text(txt, vids):
    """Strict parse, then positional salvage, then json_repair. Returns vid -> entry."""
    if not isinstance(txt, str):
        PARSE_STATS["fail"] += 1
        return {}
    s = txt.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s).strip()
    try:
        parsed = json.loads(s)
        PARSE_STATS["strict"] += 1
        mapped = _positional_from_list(parsed, vids)
        if mapped is not None:
            return mapped
        if isinstance(parsed, list):
            return normalize_dusk_payload({"council": parsed}, vids)
        if isinstance(parsed, dict):
            return normalize_dusk_payload(parsed, vids)
        return {}
    except Exception:
        pass
    salvaged = _salvage_positional(s, vids)
    if salvaged:
        PARSE_STATS["salvage"] += 1
        print("dusk_parse salvage kept=%d" % len(salvaged), flush=True)
        return salvaged
    if json_repair is not None:
        try:
            repaired = json_repair.loads(s)
        except Exception:
            repaired = None
        mapped = _positional_from_list(repaired, vids) if repaired is not None else None
        if mapped is None and isinstance(repaired, list):
            mapped = normalize_dusk_payload({"council": repaired}, vids)
        elif mapped is None and isinstance(repaired, dict):
            mapped = normalize_dusk_payload(repaired, vids)
        if mapped:
            mapped = _drop_repaired_truncation(s, mapped, vids)
            PARSE_STATS["repair"] += 1
            print("dusk_parse repair kept=%d" % len(mapped), flush=True)
            return mapped
    PARSE_STATS["fail"] += 1
    print("dusk_parse fail", flush=True)
    return {}


_DUSK_DANGLING = {
    "a", "an", "the", "and", "or", "but", "to", "of", "for", "with", "my", "our", "your",
    "their", "its", "as", "at", "by", "from", "into", "than", "if", "because", "about",
    "will", "is", "are", "was", "were", "be", "can", "could", "would", "should", "very",
    "i'll", "i'm", "i've", "we're", "we'll", "we've", "let's", "it's", "that's", "not",
    "some", "every", "each", "more", "usual",
}
# "more" and "not" can finish a natural sentence ("I will give more."), so allow those.
_DUSK_DANGLING -= {"more", "not"}

_DUSK_MANGLED = re.compile(
    r"\b(umber|bea's|bea|beacls|beacl|beacs|beac|last's|treas|trea|emeral|emeralz|emaralds?)\b"
    r"|\bbeac(?!on\b|ons\b|on's\b|ons')[a-z']*",
    re.I,
)


def valid_dusk_line(vid, text):
    """Only accept a complete, well-formed compact Dusk sentence."""
    if not isinstance(text, str):
        return ""
    t = text.strip()
    if not t or len(t) > 80 or "\n" in t or "\r" in t:
        return ""
    if t[-1] not in ".!?":
        return ""
    if t.endswith("..") or re.search(r"[,;:'’\-]\s*[.!?]$", t):
        return ""
    if ".." in t or "…" in t or re.search(r"[^\w\s'’.,!?;:\-—]", t):
        return ""
    t = valid_pledge(vid, t)
    if not t:
        return ""
    words = t.split()
    if not 3 <= len(words) <= 12:
        return ""
    last = re.sub(r"[^A-Za-z'’]", "", words[-1]).replace("’", "'").lower()
    if not last or last in _DUSK_DANGLING or last.endswith("'s"):
        return ""
    normal = t.replace("’", "'")
    if _DUSK_MANGLED.search(normal):
        return ""
    # Single letters other than I or a, and stray mixed-case fragments.
    for word in re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", normal):
        if len(word) == 1 and word.lower() not in ("i", "a"):
            return ""
        if re.search(r"[a-z][A-Z]", word):
            return ""
    return t


DUSK_LINE_STATS = {"accepted": 0, "fallback": 0}


def _count_dusk_lines(accepted, fallback):
    DUSK_LINE_STATS["accepted"] += accepted
    DUSK_LINE_STATS["fallback"] += fallback


def dusk_stats():
    accepted = DUSK_LINE_STATS["accepted"]
    fallback = DUSK_LINE_STATS["fallback"]
    total = accepted + fallback
    return {
        "parse": dict(PARSE_STATS),
        "lines": {
            "accepted": accepted,
            "fallback": fallback,
            "llm_ratio": round(accepted / float(total), 3) if total else None,
        },
    }


def build_warden_messages(game):
    """Lv 7 Dusk prompt. The Warden sees only public, already revealed history."""
    with game.lock:
        price = game.threshold
        nights_left = game.max_nights - game.night + 1
        history = []
        for h in game.history:
            history.append(
                f'Night {h["night"]}: price {h["threshold"]}; player pledged {h["contributions"][G.PLAYER_ID]}; '
                f'you pledged {h["contributions"]["warden"]}; your tell: "{h.get("tell_line", "")}"'
            )
        lo, hi = game.chicken_safe_range()
        honesty = (
            "Your tell tonight should truthfully hint at your pledge."
            if game.chicken_honest else
            "Your tell tonight should mislead the player about your pledge."
        )
        final = (
            "This is the FINAL night. Judge the player by their whole record, not one sudden generous move; "
            "do not be bluffed into paying more than you need."
            if nights_left == 1 else
            "Think ahead to the rising prices on later nights."
        )
        system = (
            "You are The Warden, an ancient blind Deep Dark terror, playing a 3-night game of Chicken with the player. "
            "Each night both of you secretly pledge Emeralds. Together you must pay at least tonight's price, "
            "or the Beacon goes dark and you both lose. The player wins only by finishing with strictly more Emeralds than you. "
            "When the Beacon stays lit, both receive the same bonus. "
            "Strategy: you are the ultimate freeloader. Pay as little as you can, let the player carry the Beacon, "
            "and read the player's pattern from past nights. Never knowingly let the Beacon go dark. "
            "Speak in eerie, quiet first-person whispers. "
            'Return only compact JSON: [pledge,"tell"]. '
            "The tell is one short sentence. Start it with exactly one of these phrases: "
            '"I keep my " to suggest you pay little or nothing; '
            '"Let us split " to suggest sharing; '
            '"I will carry " to suggest you pay most of the price. '
            "Do not mention numbers in the tell."
        )
        user = (
            ("History:\n" + "\n".join(history) if history else "History: none, this is the first night.") + "\n"
            f"Night {game.night} of {game.max_nights}. Nights left including tonight: {nights_left}. "
            f"Prices: {', '.join(str(x) for x in G.LEVEL_CONFIGS[game.level]['prices'])}. Tonight's price: {price}.\n"
            f"Wallets: you have {game.wallets['warden']} Emeralds; the player has {game.wallets[G.PLAYER_ID]}.\n"
            f"Choose a pledge from {lo} to {hi}. {final} {honesty}"
        )
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]


WARDEN_LINES = {
    "bluff_hard": (
        "I keep my Emeralds close tonight.",
        "I keep my silence while you decide.",
        "I keep my purse shut in the dark.",
        "I keep my hands still beneath the fog.",
    ),
    "split": (
        "Let us split the flame between us.",
        "Let us split the cost of tonight.",
        "Let us split this burden in silence.",
        "Let us split the weight of the dark.",
    ),
    "cautious": (
        "I will carry the flame through tonight.",
        "I will carry most of this weight.",
        "I will carry the light into dawn.",
        "I will carry us past this darkness.",
    ),
}


def warden_grammar(lo=0, hi=5, allowed_tells=None, previous=None):
    rules = []
    branches = []
    used = set()
    for i in range(max(0, int(lo)), max(0, int(hi)) + 1):
        tell = None if allowed_tells is None else allowed_tells[i]
        name = f"turn{i}"
        if tell is None:
            lines = [line for group in WARDEN_LINES.values() for line in group]
        else:
            lines = WARDEN_LINES[tell]
        lines = [line for line in lines if line != previous]
        line_rule = "lineany" if tell is None else "line" + tell.replace("_", "")
        if line_rule not in used:
            rules.append(line_rule + " ::= " + " | ".join(json.dumps(json.dumps(line)) for line in lines))
            used.add(line_rule)
        rules.append(f'{name} ::= "[" "{i}" "," {line_rule} "]"')
        branches.append(name)
    return "\n".join(["root ::= " + " | ".join(branches)] + rules + [""])


def parse_warden_response(raw):
    """Parse [pledge, "short tell"]; also accepts an object with pledge and tell."""
    try:
        if isinstance(raw, str):
            txt = raw.strip()
            if txt.startswith("~~~"):
                txt = txt[3:].removeprefix("json").strip()
            if txt.endswith("~~~"):
                txt = txt[:-3].strip()
            fence = chr(96) * 3
            if txt.startswith(fence):
                txt = txt[3:].removeprefix("json").strip()
            if txt.endswith(fence):
                txt = txt[:-3].strip()
            raw = json.loads(txt)
        if isinstance(raw, list) and len(raw) == 2:
            amount, tell = raw
        elif isinstance(raw, dict):
            amount, tell = raw.get("pledge"), raw.get("tell")
        else:
            return None
        if isinstance(amount, bool) or not isinstance(amount, int):
            return None
        if not isinstance(tell, str):
            return None
        tell = " ".join(tell.split())
        if not tell or len(tell) > 120 or len(tell.split()) > 16:
            return None
        words = [w.strip(".,!?;:").lower() for w in tell.split()]
        if tell.count("I keep my") > 1 or any(re.search(r"[a-z][A-Z]", w) for w in tell.split()):
            return None
        content = [w for w in words if len(w) > 3]
        if len(content) != len(set(content)):
            return None
        if any(c.isdigit() for c in tell) or "<" in tell or ">" in tell:
            return None
        return {"pledge": amount, "tell": tell}
    except Exception:
        return None


def generate_warden_dusk(game):
    """One LLM call for The Warden. Returns a decision dict or None for the rule fallback."""
    with game.lock:
        messages = build_warden_messages(game)
        lo, hi = game.chicken_safe_range()
        # The referee decides whether tonight is honest; every branch binds the
        # model's sentence to the tell required by that pledge.
        allowed = {i: game._chicken_target_tell(i) for i in range(lo, hi + 1)}
        choices = "; ".join(
            f'{i} -> {game.CHICKEN_CUE_PREFIX[t].strip()} ...' for i, t in allowed.items()
        )
        messages[-1]["content"] += " Tonight's tell for each pledge: " + choices + "."
        previous = game.history[-1].get("tell_line") if game.history else None
    try:
        raw = _call(messages, None, max_tokens=64, temperature=0.6, timeout=40,
                    grammar=warden_grammar(lo, hi, allowed, previous), kind="warden_dusk")
        return parse_warden_response(raw)
    except Exception:
        return None


def generate_dusk(game, use_llm=True):
    """One batched LLM call for every villager's secret bid AND spoken pledge.

    Returns (pledges, source, bids). bids maps vid -> int (unclamped here; the game
    clamps to wallet bounds) and omits villagers whose amount was missing/malformed,
    so the game falls back to its deterministic engine for them.
    """
    if getattr(game, "chicken", False):
        decision = generate_warden_dusk(game) if use_llm else None
        with game.lock:
            if decision and game.apply_warden_decision(decision, game.night):
                return {"warden": game.chicken_dusk_line()}, game.chicken_source, {}
            return {"warden": game.chicken_dusk_line()}, "fallback", {}
    vids = getattr(game, "alive_villagers", game.villagers)
    fallbacks = {
        vid: fallback_pledge(vid, game.signals.get(vid, "pledge_steady"), game.seed, game.night)
        for vid in vids
    }
    if not use_llm:
        return fallbacks, "fallback", {}
    try:
        msgs = build_dusk_messages(game)
        # Live Lv 6 rounds previously hit 16 + 14 * n and lost the last villagers.
        # 7-8 word lines measured about 90-100 tokens for 7 villagers; 20 + 22 * n
        # (2 AI -> 64, 7 AI -> 174) leaves room for 10-word lines. Generation ends when JSON closes.
        max_tok = 20 + 22 * len(vids)
        parsed = _call(
            msgs, None, max_tokens=max_tok, temperature=0.6, timeout=40,
            grammar=dusk_grammar(len(vids), vids), kind="dusk",
        )
    except Exception:
        _count_dusk_lines(0, len(vids))
        return fallbacks, "fallback", {}
    if isinstance(parsed, str):
        entries = parse_dusk_text(parsed, vids)
    elif isinstance(parsed, list):
        entries = _positional_from_list(parsed, vids) or normalize_dusk_payload({"council": parsed}, vids)
    elif isinstance(parsed, dict):
        entries = _positional_from_list(parsed, vids)
        if entries is None:
            entries = normalize_dusk_payload(parsed, vids)
    else:
        _count_dusk_lines(0, len(vids))
        return fallbacks, "fallback", {}

    pledges, bids = {}, {}
    llm_hits = 0
    for vid in vids:
        amt, text = _split_entry(entries.get(vid))
        if amt is not None:
            # Archetype bands are the source of truth; the LLM only nudges inside the band.
            bids[vid] = game.clamp_llm_bid(vid, amt) if hasattr(game, "clamp_llm_bid") and not getattr(game, "chicken", False) else amt
        # Never cut a line into a shorter fragment: an invalid line falls back for this villager only.
        valid = valid_dusk_line(vid, text) or valid_dusk_line(vid, _strip_numbers(text))
        if valid and _claims_darkness(valid) and not _dark_happened(game):
            valid = ""
        cue = None if getattr(game, "chicken", False) else counterplay_line(vid, game.signals.get(vid))
        if valid and cue:
            pledges[vid] = cue
            llm_hits += 1
        elif valid:
            pledges[vid] = valid
            llm_hits += 1
        else:
            pledges[vid] = fallbacks[vid]
    _count_dusk_lines(llm_hits, len(vids) - llm_hits)
    print("dusk_lines accepted=%d fallback=%d total_accepted=%d total_fallback=%d salvage=%d repair=%d fail=%d" % (
        llm_hits, len(vids) - llm_hits, DUSK_LINE_STATS["accepted"], DUSK_LINE_STATS["fallback"],
        PARSE_STATS["salvage"], PARSE_STATS["repair"], PARSE_STATS["fail"]), flush=True)
    if llm_hits == len(vids):
        src = "llm"
    elif llm_hits > 0:
        src = "mixed"
    else:
        src = "fallback"
    return pledges, src, bids


def generate_pledges(game, use_llm=True):
    """Generate all active Dusk Pledges in 1 batched LLM call, with guaranteed fallback."""
    vids = getattr(game, "alive_villagers", game.villagers)
    fallbacks = {
        vid: fallback_pledge(vid, game.signals.get(vid, "pledge_steady"), game.seed, game.night)
        for vid in vids
    }
    if not use_llm:
        return fallbacks, "fallback"

    try:
        msgs = build_pledge_messages(game)
        # Scale max_tokens tightly to cast size (2 AI -> 116 tok, 7 AI -> 310 tok) for fast Jetson latency
        max_tok = min(310, 40 * len(vids) + 36)
        parsed = _call(msgs, schema_pledges_for(vids), max_tokens=max_tok, temperature=0.45, timeout=25)
    except Exception:
        return fallbacks, "fallback"

    result = {}
    llm_hits = 0
    for vid in vids:
        valid = valid_pledge(vid, parsed.get(vid, ""))
        if valid:
            result[vid] = valid
            llm_hits += 1
        else:
            result[vid] = fallbacks[vid]

    if llm_hits == len(vids):
        src = "llm"
    elif llm_hits > 0:
        src = "mixed"
    else:
        src = "fallback"
    return result, src


def _choose_reactor(game, record):
    vids = getattr(game, "alive_villagers", game.villagers)
    zeros = [v for v in vids if record["contributions"].get(v) == 0]
    if record["ward_cracked"]:
        if record.get("lost_after", record["wards_after"] == 0):
            for cand in ("warden", "grim", "otto", "barnaby"):
                if cand in vids:
                    return cand
        for cand in ("otto", "witch", "barnaby"):
            if cand in vids:
                return cand
    if record["contributions"].get(G.PLAYER_ID) == 0:
        for cand in ("witch", "grim", "otto", "barnaby"):
            if cand in vids:
                return cand
    if zeros:
        for cand in ("barnaby", "golem", "otto", "witch"):
            if cand in vids and cand not in zeros:
                return cand
    if record["total"] == record["threshold"]:
        for cand in ("grim", "golem", "otto", "barnaby"):
            if cand in vids:
                return cand
    return vids[-1]


def fallback_reveal_reaction(game, record):
    speaker = _choose_reactor(game, record)
    total = record["total"]
    thr = record["threshold"]
    player_name = G.AVATAR_META[game.avatar]["name"]
    zeros = [
        player_name if pid == G.PLAYER_ID else G.VILLAGER_META[pid]["name"]
        for pid, amt in record["contributions"].items()
        if amt == 0
    ]
    if record.get("lost_after", record["wards_after"] == 0):
        text = f"{total}/{thr}. The Beacon is out. White eyes are here."
    elif record["ward_cracked"]:
        who = f" {zeros[0]} paid 0." if zeros else ""
        text = f"Only {total}/{thr}. A Beacon went dark.{who}"
    elif record["contributions"].get(G.PLAYER_ID) == 0:
        text = f"{total}/{thr} held, +{record['bonus']} each. Nice coasting, councilor."
    elif zeros:
        text = f"{total}/{thr} held, +{record['bonus']} each. {zeros[0]} paid nothing."
    elif total == thr:
        text = f"Exactly {total}/{thr}. The Beacon holds, +{record['bonus']} each."
    else:
        text = f"{total}/{thr}. The Beacon holds, +{record['bonus']} each."
    return {"speaker": speaker, "text": clip(text, MAX_REACTION_CHARS), "source": "fallback"}


_FAIL_TONE = re.compile(
    r"\b(crack|cracked|failed|fails|short|lost|collapse|collapsed|doomed|closer|dark|darker|scared|afraid)\b",
    re.I,
)
_PASS_TONE = re.compile(
    r"\b(holds|held|saved|safe|retreats|retreated|bright|bravo|hooray|celebrate|thanks|thank)\b",
    re.I,
)


def valid_reaction(text, record):
    """Keep a short emotional reaction only if its numbers and tone match the tally."""
    t = _valid_line(text, MAX_REACTION_CHARS)
    if not t:
        return ""
    allowed = {int(record["total"]), int(record["threshold"]), int(record["bonus"])}
    for num in re.findall(r"\d+", t):
        if int(num) not in allowed:
            return ""
    if record["passed"]:
        if _FAIL_TONE.search(t) and not _PASS_TONE.search(t):
            return ""
        if re.search(r"\b(ward cracked|beacon failed|fell short)\b", t, re.I):
            return ""
    else:
        if _PASS_TONE.search(t) and not _FAIL_TONE.search(t):
            return ""
        if re.search(r"\b(beacon holds|fog retreats|we saved)\b", t, re.I):
            return ""
    words = t.split()
    if len(words) > 14:
        return ""
    return t


def _challenge_note(record):
    """One short factual clause about tonight's Challenge, flagging the 4-Emerald Challenge cap."""
    cr = record.get("challenge_result") if isinstance(record, dict) else None
    if not cr:
        return ""
    cap = cr.get("challenge_cap", G.CHALLENGE_CAP)
    note = " Challenge " + ("won" if cr.get("won") else "lost") + "."
    if cr.get("capped") or cr.get("you", 0) > cap or cr.get("them", 0) > cap:
        note += f" A pledge above {cap} counts as only {cap} for the Challenge."
    return note


def generate_reveal_reaction(game, record, use_llm=True):
    """Generate 1 short in-character Midnight Reveal reaction. Numbers stay in the UI tally."""
    fb = fallback_reveal_reaction(game, record)
    if not use_llm:
        return fb

    speaker = fb["speaker"]
    b_before = record.get("beacons_before", getattr(game, "beacons", 1))
    b_broken = max(0, b_before - record.get("beacons_after", b_before))
    if record["passed"]:
        outcome = f"All {b_before} Beacons HELD tonight and Herobrine's fog retreated."
        mood = "React with relief or pride."
    else:
        shatter = f" and {b_broken} Beacon{'s' if b_broken != 1 else ''} shattered" if b_broken else ""
        outcome = f"The Beacons FAILED tonight, some Beacons went dark{shatter}."
        mood = "React with worry or anger. Do not celebrate."
    sysmsg = (
        f"You are {PERSONAS[speaker]} in Oakwood. Write ONLY a short 5-9 word punchy emotional "
        "in-character reaction. Use ZERO numbers: the tally beside you already shows every exact number. "
        "Speak in first person or direct address, never narrate yourself in third person. "
        "Rules you know: anyone may pledge any amount from 0 up to their wallet into the Beacons, "
        "but a Challenge compares and pays out at most 4 Emeralds per side. "
        'Return JSON {"reaction": "..."}.'
    )
    usermsg = f"Lv {game.level} Night {record['night']} reveal. {outcome} {mood}" + _challenge_note(record)

    try:
        parsed = _call(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}],
            SCHEMA_REACTION,
            max_tokens=48,
            temperature=0.5,
            timeout=15,
        )
        valid = valid_reaction(parsed.get("reaction", ""), record)
        if valid:
            return {"speaker": speaker, "text": valid, "source": "llm"}
    except Exception:
        pass
    return fb


def fallback_debrief(game):
    profile = game.strategy_profile()
    rank = game.player_rank()
    contrib = game.total_contributed[G.PLAYER_ID]
    challenges = len(game.player_challenges)
    won = sum(1 for c in game.player_challenges if c["won"])
    wallet = game.wallets[G.PLAYER_ID]
    if getattr(game, "lost", game.wards == 0):
        text = f"Lv {game.level} {profile['title']}: {contrib} given, won {won} of {challenges} Challenges, and the village fell."
    else:
        text = f"Lv {game.level} {profile['title']}: #{rank}/{len(game.all_players)} with {wallet} Emeralds, {contrib} given."
    return {"text": clip(text, MAX_DEBRIEF_CHARS), "source": "fallback"}


def debrief_facts(game):
    nights_survived = len(game.history) if not getattr(game, "lost", game.wards == 0) else max(0, len(game.history) - 1)
    return {
        "level": game.level,
        "nights_survived": nights_survived,
        "nights_played": len(game.history),
        "total_given": game.total_contributed[G.PLAYER_ID],
        "challenges": len(game.player_challenges),
        "challenges_won": sum(1 for c in game.player_challenges if c["won"]),
        "rank": game.player_rank(),
        "total_players": len(game.all_players),
        "final_wallet": game.wallets[G.PLAYER_ID],
        "wards": game.wards,
        "dark_nights": getattr(game, "dark_nights", 0),
        "profile": game.strategy_profile()["title"],
    }


def valid_debrief(text, game):
    """Accept a 1-sentence debrief only if every integer in it is a real run fact."""
    t = _valid_line(text, MAX_DEBRIEF_CHARS)
    if not t:
        return ""
    facts = debrief_facts(game)
    allowed = {
        facts["level"],
        facts["nights_survived"],
        facts["nights_played"],
        game.max_nights,
        facts["total_given"],
        facts["challenges"],
        facts["challenges_won"],
        facts["rank"],
        facts["total_players"],
        facts["final_wallet"],
        facts["wards"],
        1,
        2,
    }
    for num in re.findall(r"\d+", t):
        if int(num) not in allowed:
            return ""
    sentences = [p for p in re.split(r"[.!?]+", t) if p.strip()]
    if len(sentences) > 1 or len(t.split()) > 14:
        return ""
    return t


def generate_debrief(game, use_llm=True):
    """Generate a 1-sentence Game Theory debrief at end of game."""
    fb = fallback_debrief(game)
    if not use_llm:
        return fb

    facts = debrief_facts(game)
    outcome = "survived" if not getattr(game, "lost", game.wards == 0) else "lost to Herobrine"
    sysmsg = (
        "You are a concise game-theory commentator wrapping up a Public Goods / Free-Rider game in Oakwood. "
        "Write exactly 1 punchy sentence of at most 12 words. Use only the integers given in the summary. "
        "Do not invent per-night totals, pot sizes, or any other number. "
        'Return JSON {"debrief": "..."}.'
    )
    usermsg = (
        f"level: {facts['level']}\n"
        f"outcome: {outcome}\n"
        f"nights_survived: {facts['nights_survived']}\n"
        f"nights_played: {facts['nights_played']}\n"
        f"total_given: {facts['total_given']}\n"
        f"challenges: {facts['challenges']}\n"
        f"challenges_won: {facts['challenges_won']}\n"
        f"rank: {facts['rank']} of {facts['total_players']}\n"
        f"final_wallet: {facts['final_wallet']}\n"
        f"dark_nights: {facts['dark_nights']}\n"
        f"profile: {facts['profile']}"
    )
    try:
        parsed = _call(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}],
            SCHEMA_DEBRIEF,
            max_tokens=76,
            temperature=0.4,
            timeout=20,
        )
        valid = valid_debrief(parsed.get("debrief", ""), game)
        if valid:
            return {"text": valid, "source": "llm"}
    except Exception:
        pass
    return fb
