"""Airtight Local LLM Layer for Oakwood: Keep the Beacon Lit.

Uses llama.cpp llama-server (Qwen2.5-3B-Instruct on Jetson CUDA, or 1.5B on CPU).
ZERO mechanical coupling: Python decides all numbers, contributions, signal tags,
and outcomes deterministically. The LLM only voices:
  #1 Controlled Signal Generator: 1 batched call for 5 Dusk Pledges from strict tags.
  #3 Live Midnight Reveal Reaction: 1 short reaction referencing the exact night tally.
  #3 End-of-Game Strategy Debrief: 1-sentence game-theory analysis of the player's run.

Every call has strict JSON schema parsing, output sanitization, and instant varied
deterministic fallbacks so gameplay never stalls or breaks if the LLM is offline.
"""
import json
import os
import random
import re
import urllib.request

import game as G

LLAMA_URL = os.environ.get("LLAMA_URL", "http://127.0.0.1:8092")
MAX_PLEDGE_CHARS = 96
MAX_REACTION_CHARS = 90
MAX_DEBRIEF_CHARS = 110

PERSONAS = {
    "barnaby": "Barnaby (librarian villager; says 'Hrmm', talks about emeralds and ledgers)",
    "steve": "Steve (jittery blocky miner; nervous about Herobrine's fog and white eyes)",
    "alex": "Alex (sharp, slightly sarcastic redstone engineer; practical and observant)",
    "grim": "Grim (cold, calculating Pillager raider; terse, unimpressed, counts every Emerald)",
    "otto": "Otto (nervous, paranoid Wandering Trader; clings to his Emeralds, panics when Wards crack)",
}

SIGNAL_INSTRUCTIONS = {
    "pledge_high": "Give a confident, loyal pledge to put plenty of Emeralds into the Beacon tonight.",
    "pledge_steady": "Give a calm, steady promise to do your fair share for the Beacon tonight.",
    "conditional": "Say you are watching what the others pay and will match the group's effort.",
    "empty_boast": "Boast loudly and overconfidently that you will carry the whole Beacon yourself.",
    "dodge": "Make a slippery, evasive excuse to avoid committing Emeralds tonight.",
    "nervous": "Sound spooked by freeloaders or the creeping fog; hesitate about risking Emeralds.",
    "shamed": "Grumble awkwardly after being called out last night, promising to chip in a bit.",
}

FALLBACK_PLEDGES = {
    "barnaby": {
        "pledge_high": [
            "Hrmm. My ledger is clear—I will fund the Beacon generously tonight.",
            "Hrmm! Take my best Emeralds; the fog will not touch my library.",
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
            "Hrmm! Relax, everyone—my vast library treasury will single-handedly light Oakwood!",
            "Hrmm, I practically own the Beacon! Nobody gives more Emeralds than me!",
        ],
        "dodge": [
            "Hrmm... my Emerald chest is stuck behind some very heavy bookshelves tonight.",
            "Hrmm, tough market lately. I think the rest of you can cover it.",
        ],
        "nervous": [
            "Hrmm! Someone paid zero last night—I am keeping my Emeralds close.",
            "Hrmm... the fog is thickening and folks are freeloading. I am wary.",
        ],
        "shamed": [
            "Hrmm. Fine, fine—after last night's fuss, I will toss a little in.",
            "Hrmm... alright, stop staring at my ledger. I will chip in something.",
        ],
    },
    "steve": {
        "pledge_high": [
            "I mined extra Emeralds today. I want that Beacon blazing all night!",
            "Take plenty from me! I am NOT seeing glowing white eyes tonight!",
        ],
        "pledge_steady": [
            "I have got my fair share ready for the Beacon. Let us stay safe.",
            "Count on me for a solid pledge tonight—just keep the fog back.",
        ],
        "conditional": [
            "I will put in what everyone else puts in, if we all pitch in.",
            "If the group pays up, I will match you emerald for emerald.",
        ],
        "empty_boast": [
            "Don't even worry! I am a master miner—I will practically fill the Beacon myself!",
            "Relax, I have stacks of Emeralds! Nobody carries Oakwood like I do!",
        ],
        "dodge": [
            "Uh, my pockets have a hole from mining. Maybe you guys got this?",
            "I left my spare Emeralds deep in the cave, sorry! Next night for sure!",
        ],
        "nervous": [
            "Did you see the fog?! I am too scared to spend all my Emeralds!",
            "Someone held out on us... what if the Beacon fails even if I pay?",
        ],
        "shamed": [
            "Okay, okay, you caught me last night! I will put something in, I swear!",
            "Alright, stop glaring! I dug up a little to toss in tonight.",
        ],
    },
    "alex": {
        "pledge_high": [
            "I ran the math—we need fuel, so I am putting in heavy tonight.",
            "No shortcuts on Beacon wiring. I am covering a big share tonight.",
        ],
        "pledge_steady": [
            "Standard load keeps the wards intact. I will put in my fair share.",
            "Steady input, steady light. You can count on my usual contribution.",
        ],
        "conditional": [
            "I calibrate to the group average. Pull your weight and I will match it.",
            "Show me real numbers at the Beacon and I will scale up with everyone.",
        ],
        "empty_boast": [
            "Please, my redstone budget dwarfs yours—I will carry the whole Beacon tonight!",
            "Sit back and watch an engineer work; I have got the threshold handled solo!",
        ],
        "dodge": [
            "My Emeralds are tied up in redstone prototypes. You folks can cover tonight.",
            "Technically the Beacon needs little. I think the rest can manage.",
        ],
        "nervous": [
            "Someone paid zero and the Wards wobble. I am not dumping my stash.",
            "Trust is down and the fog is up. I am hedging my Emeralds tonight.",
        ],
        "shamed": [
            "Point taken from last night. Fine, I will allocate a small share tonight.",
            "Alright, alright, message received. I am pitching in a bit this round.",
        ],
    },
    "grim": {
        "pledge_high": [
            "I pay well tonight. A lit Beacon keeps my raids profitable.",
            "My crossbow guards the Beacon. I fund it heavily tonight.",
        ],
        "pledge_steady": [
            "I pay my share. Nothing more, nothing less.",
            "A steady pledge from me. I keep my ledgers balanced.",
        ],
        "conditional": [
            "I match whatever the village pays. I do not fund fools.",
            "Show me your Emeralds first, and I will match them.",
        ],
        "empty_boast": [
            "I alone will carry this Beacon. The rest of you are baggage.",
            "Leave the Beacon to me. I raid, I pay, I win.",
        ],
        "dodge": [
            "My Emeralds are out on a raid. Cover it yourselves tonight.",
            "I owe nothing tonight. Let the softer villagers pay.",
        ],
        "nervous": [
            "Someone paid zero. I will not waste my Emeralds on cowards.",
            "The fog creeps closer. I keep my pouch shut tonight.",
        ],
        "shamed": [
            "You called me out. Fine. I pay a little tonight.",
            "Noted. I will toss in a few Emeralds tonight.",
        ],
    },
    "otto": {
        "pledge_high": [
            "Take my Emeralds, please! I cannot lose another Ward!",
            "I pay big tonight! Keep the fog away from my trade cart!",
        ],
        "pledge_steady": [
            "I will pay my fair share. Please let the Beacon hold.",
            "My usual share goes in. I hope everyone else pays too.",
        ],
        "conditional": [
            "I watch the others first. I only match what they pay.",
            "If the village pays up, I will match it. Maybe.",
        ],
        "empty_boast": [
            "Relax, my trade profits will light the whole Beacon alone!",
            "I am the richest trader here! I will carry everyone tonight!",
        ],
        "dodge": [
            "My Emeralds are tied up in trade goods. Maybe skip me?",
            "My business is slow. Surely the others can cover tonight?",
        ],
        "nervous": [
            "Someone freeloaded! I am clutching my Emeralds tight tonight.",
            "The Wards feel shaky. I cannot risk my precious Emeralds.",
        ],
        "shamed": [
            "Please, no more shouting! I will chip in a little tonight.",
            "Fine, you caught me. I will add a few Emeralds tonight.",
        ],
    },
}

SCHEMA_PLEDGES = {
    "type": "object",
    "properties": {vid: {"type": "string"} for vid in G.VILLAGERS},
    "required": list(G.VILLAGERS),
}

SCHEMA_REACTION = {
    "type": "object",
    "properties": {"reaction": {"type": "string"}},
    "required": ["reaction"],
}

SCHEMA_DEBRIEF = {
    "type": "object",
    "properties": {"debrief": {"type": "string"}},
    "required": ["debrief"],
}

_UNI = {
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "…": "...", " ": " ",
}
BAD = re.compile(
    r"(as an ai|\bjson\b|\bsignal\b|\barchetype\b|prompt:|instruction|free_rider|empty_boast|pledge_high"
    r"|\bbluffer\b|free[- ]?rider|\bcopycat\b|\bcooperator\b|conditional cooperator|pledge_steady)",
    re.I,
)


def llm_alive():
    try:
        with urllib.request.urlopen(LLAMA_URL + "/health", timeout=2) as r:
            return json.loads(r.read()).get("status") == "ok"
    except Exception:
        return False


def model_name():
    try:
        with urllib.request.urlopen(LLAMA_URL + "/props", timeout=2) as r:
            p = json.loads(r.read())
        return os.path.basename(p.get("model_path", "") or "")
    except Exception:
        return ""


def clean(s):
    s = str(s)
    for k, v in _UNI.items():
        s = s.replace(k, v)
    s = s.encode("ascii", "ignore").decode()
    s = re.sub(r"\s+", " ", s).strip()
    return s.strip('"').strip()


def clip(s, n):
    s = clean(s)
    if len(s) <= n:
        return s
    cut = s[:n]
    ends = [m.end() for m in re.finditer(r"[.!?](\s|$)", cut)]
    if ends and ends[-1] > n * 0.45:
        return cut[: ends[-1]].strip()
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > 0 else cut).rstrip(",;:") + "..."


def _valid_line(text, max_len):
    t = clip(text, max_len)
    if len(t) < 8 or BAD.search(t):
        return ""
    return t


def _call(msgs, schema, max_tokens, temperature=0.75, timeout=25):
    body = {
        "messages": msgs,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "cache_prompt": True,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "oakwood_out", "schema": schema},
        },
    }
    req = urllib.request.Request(
        LLAMA_URL + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read())
    txt = out["choices"][0]["message"]["content"]
    try:
        parsed = json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt, re.S)
        parsed = json.loads(m.group(0)) if m else {}
    return parsed if isinstance(parsed, dict) else {}


def fallback_pledge(vid, tag, seed=0, night=1):
    pool = FALLBACK_PLEDGES.get(vid, {}).get(tag) or FALLBACK_PLEDGES[vid]["pledge_steady"]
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
    # Broken-character address to a role, e.g. "COLD PILLAGER, WE NEED YOUR HELP!"
    if re.search(r"\b(golem|pillager|wandering trader)\b", t, re.I):
        return ""
    if not _FIRST_PERSON.search(t):
        return ""
    # Nobody shouts in narration caps.
    if _uppercase_ratio(t) > 0.40:
        return ""
    if len(t.split()) > 14:
        return ""
    return t


def build_pledge_messages(game):
    """Build the single batched prompt for all 5 villagers' Dusk Pledges."""
    last = game.history[-1] if game.history else None
    if last is None:
        context = (
            f"Night 1 of {G.MAX_NIGHTS}. Wards: {game.wards}/{G.INITIAL_WARDS}. "
            f"Everyone starts with 3 Emeralds. Beacon needs {G.THRESHOLD}."
        )
    else:
        zeros = [
            "You" if pid == G.PLAYER_ID else G.VILLAGER_META[pid]["name"]
            for pid, amt in last["contributions"].items()
            if amt == 0
        ]
        zero_txt = f" Paid 0 last night: {', '.join(zeros)}." if zeros else " Nobody paid 0 last night."
        ward_txt = (
            " A Ward CRACKED!"
            if last["ward_cracked"]
            else f" Beacon held (+{last['bonus']} bonus each)."
        )
        context = (
            f"Night {game.night} of {G.MAX_NIGHTS}. Wards: {game.wards}/{G.INITIAL_WARDS}. "
            f"Last night total: {last['total']}/{G.THRESHOLD}.{ward_txt}{zero_txt}"
        )

    examples = {
        "pledge_high": 'Example: "I will put plenty of my Emeralds into the Beacon tonight."',
        "pledge_steady": 'Example: "I will give my fair share to the Beacon tonight."',
        "conditional": 'Example: "I am watching the others, and I will match what we all give."',
        "empty_boast": 'Example: "Relax, I will carry the whole Beacon by myself tonight!"',
        "dodge": 'Example: "My pouch is empty tonight, so maybe the others can cover it."',
        "nervous": 'Example: "I am scared of the fog and I might hold my Emeralds back."',
        "shamed": 'Example: "Fine, you caught me, so I will chip in a little tonight."',
    }
    lines = []
    for vid in G.VILLAGERS:
        tag = game.signals.get(vid, "pledge_steady")
        instr = SIGNAL_INSTRUCTIONS.get(tag, SIGNAL_INSTRUCTIONS["pledge_steady"])
        lines.append(
            f"- {vid}: {PERSONAS[vid]} -> {instr} {examples.get(tag, examples['pledge_steady'])}"
        )

    sysmsg = (
        "You write short in-character Dusk Pledges for 5 villagers in Oakwood, a Minecraft-style village "
        f"keeping a Torch Beacon lit ({G.THRESHOLD} Emeralds) against Herobrine's fog. "
        "Return a JSON object with keys barnaby, steve, alex, grim, otto. "
        "Each value MUST be 1 crisp sentence, max 12 words, no numbers or exact Emerald counts, "
        "and MUST match that villager's assigned attitude and voice. "
        "Always speak in FIRST PERSON ('I', 'my', 'we'). Never write your own name or describe yourself in third person. "
        "Never say the Emeralds are for Herobrine. No ALL-CAPS shouting."
    )
    usermsg = context + "\nVillagers tonight:\n" + "\n".join(lines)
    return [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}]


def generate_pledges(game, use_llm=True):
    """Generate 5 Dusk Pledges in 1 batched LLM call, with guaranteed fallback."""
    fallbacks = {
        vid: fallback_pledge(vid, game.signals.get(vid, "pledge_steady"), game.seed, game.night)
        for vid in G.VILLAGERS
    }
    if not use_llm:
        return fallbacks, "fallback"

    try:
        msgs = build_pledge_messages(game)
        parsed = _call(msgs, SCHEMA_PLEDGES, max_tokens=220, temperature=0.45, timeout=25)
    except Exception:
        return fallbacks, "fallback"

    result = {}
    llm_hits = 0
    for vid in G.VILLAGERS:
        valid = valid_pledge(vid, parsed.get(vid, ""))
        if valid:
            result[vid] = valid
            llm_hits += 1
        else:
            result[vid] = fallbacks[vid]

    if llm_hits == len(G.VILLAGERS):
        src = "llm"
    elif llm_hits > 0:
        src = "mixed"
    else:
        src = "fallback"
    return result, src


def _choose_reactor(record):
    zeros = [v for v in G.VILLAGERS if record["contributions"][v] == 0]
    if record["ward_cracked"]:
        return "grim" if record["wards_after"] == 0 else "steve"
    if record["contributions"][G.PLAYER_ID] == 0:
        return "alex"
    if zeros:
        return "barnaby" if "barnaby" not in zeros else "alex"
    if record["total"] == G.THRESHOLD:
        return "grim"
    return "alex"


def fallback_reveal_reaction(record):
    speaker = _choose_reactor(record)
    total = record["total"]
    zeros = [
        "You" if pid == G.PLAYER_ID else G.VILLAGER_META[pid]["name"]
        for pid, amt in record["contributions"].items()
        if amt == 0
    ]
    if record["wards_after"] == 0:
        text = f"{total}/{G.THRESHOLD}. The Beacon is out. White eyes are here."
    elif record["ward_cracked"]:
        who = f" {zeros[0]} paid 0." if zeros else ""
        text = f"Only {total}/{G.THRESHOLD}. A Ward cracked.{who}"
    elif record["contributions"][G.PLAYER_ID] == 0:
        text = f"{total}/{G.THRESHOLD} held, +{record['bonus']} each. Nice coasting, councilor."
    elif zeros:
        text = f"{total}/{G.THRESHOLD} held, +{record['bonus']} each. {zeros[0]} paid nothing."
    elif total == G.THRESHOLD:
        text = f"Exactly {total}/{G.THRESHOLD}. The Beacon holds, +{record['bonus']} each."
    else:
        text = f"{total}/{G.THRESHOLD}. The Beacon holds, +{record['bonus']} each."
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


def generate_reveal_reaction(game, record, use_llm=True):
    """Generate 1 short in-character Midnight Reveal reaction. Numbers stay in the UI tally."""
    fb = fallback_reveal_reaction(record)
    if not use_llm:
        return fb

    speaker = fb["speaker"]
    if record["passed"]:
        outcome = "The Beacon HELD tonight and Herobrine's fog retreated."
        mood = "React with relief or pride."
    else:
        outcome = "The Beacon FAILED tonight and a Beacon Ward cracked."
        mood = "React with worry or anger. Do not celebrate."
    sysmsg = (
        f"You are {PERSONAS[speaker]} in Oakwood. Write ONLY a short 6-12 word emotional "
        "in-character reaction. Use ZERO numbers: the tally beside you already shows every exact number. "
        "Speak in first person or direct address, never narrate yourself in third person. "
        'Return JSON {"reaction": "..."}.'
    )
    usermsg = f"Night {record['night']} reveal. {outcome} {mood}"

    try:
        parsed = _call(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}],
            SCHEMA_REACTION,
            max_tokens=60,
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
    callouts = len(game.player_callouts)
    wallet = game.wallets[G.PLAYER_ID]
    if game.wards == 0:
        text = f"{profile['title']}: {contrib} given, {callouts} Call Outs, and the Wards fell."
    else:
        text = f"{profile['title']}: #{rank} with {wallet} Emeralds, {contrib} given, {callouts} Call Outs."
    return {"text": clip(text, MAX_DEBRIEF_CHARS), "source": "fallback"}


def debrief_facts(game):
    """Exact integers the debrief is allowed to mention."""
    nights_played = len(game.history)
    nights_held = sum(1 for h in game.history if h["passed"])
    return {
        "nights_survived": nights_held if game.wards > 0 else nights_played,
        "nights_played": nights_played,
        "total_given": game.total_contributed[G.PLAYER_ID],
        "callouts": len(game.player_callouts),
        "rank": game.player_rank(),
        "final_wallet": game.wallets[G.PLAYER_ID],
        "wards": game.wards,
        "profile": game.strategy_profile()["title"],
    }


def valid_debrief(text, game):
    """Reject a debrief that invents any number outside the ground-truth set."""
    t = _valid_line(text, MAX_DEBRIEF_CHARS)
    if not t:
        return ""
    facts = debrief_facts(game)
    allowed = {
        facts["nights_survived"],
        facts["nights_played"],
        5,
        facts["total_given"],
        facts["callouts"],
        facts["rank"],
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
    outcome = "survived" if game.wards > 0 else "lost to Herobrine"
    sysmsg = (
        "You are a concise game-theory commentator wrapping up a Public Goods / Free-Rider game in Oakwood. "
        "Write exactly 1 punchy sentence of at most 14 words. Use only the integers given in the summary. "
        "Do not invent per-night totals, pot sizes, or any other number. "
        'Return JSON {"debrief": "..."}.'
    )
    usermsg = (
        f"outcome: {outcome}\n"
        f"nights_survived: {facts['nights_survived']}\n"
        f"nights_played: {facts['nights_played']}\n"
        f"total_given: {facts['total_given']}\n"
        f"callouts: {facts['callouts']}\n"
        f"rank: {facts['rank']}\n"
        f"final_wallet: {facts['final_wallet']}\n"
        f"wards: {facts['wards']}\n"
        f"profile: {facts['profile']}"
    )
    try:
        parsed = _call(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}],
            SCHEMA_DEBRIEF,
            max_tokens=110,
            temperature=0.4,
            timeout=20,
        )
        valid = valid_debrief(parsed.get("debrief", ""), game)
        if valid:
            return {"text": valid, "source": "llm"}
    except Exception:
        pass
    return fb
