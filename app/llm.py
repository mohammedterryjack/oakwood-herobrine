"""Airtight Local LLM Layer for Oakwood: Keep the Beacon Lit.

Uses llama.cpp llama-server (Qwen2.5-3B-Instruct on Jetson CUDA, or 1.5B on CPU).
ZERO mechanical coupling: Python decides all numbers, contributions, signal tags,
and outcomes deterministically. The LLM only voices:
  #1 Controlled Signal Generator: 1 batched call for 5 Dusk Pledges from strict tags.
  #3 Live Midnight Reveal Reaction: 1 short reaction referencing the exact night tally.
  #3 End-of-Game Strategy Debrief: 2-sentence game-theory analysis of the player's run.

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
MAX_REACTION_CHARS = 130
MAX_DEBRIEF_CHARS = 260

PERSONAS = {
    "barnaby": "Barnaby (librarian villager; says 'Hrmm', talks about emeralds and ledgers)",
    "steve": "Steve (jittery blocky miner; nervous about Herobrine's fog and white eyes)",
    "alex": "Alex (sharp, slightly sarcastic redstone engineer; practical and observant)",
    "grim": "Grim (gentle iron golem; speaks in warm ALL-CAPS, protects Oakwood)",
    "normal_steve": "Normal Steve (shady guy in sunglasses insisting he is totally normal)",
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
            "Hrmm! Take my best Emeralds; Herobrine will not touch my library.",
        ],
        "pledge_steady": [
            "Hrmm. Fair trade for safety—I will put in my usual share.",
            "Hrmm. Count me in for a steady hand at the Beacon tonight.",
        ],
        "conditional": [
            "Hrmm. Let us see what everyone else pledges before I open my pouch.",
            "Hrmm. I match the village rate—generous if you are, frugal if not.",
        ],
        "empty_boast": [
            "Hrmm! Relax, everyone—my vast library treasury will single-handedly light Oakwood!",
            "Hrmm, I practically own the Beacon! Nobody gives more Emeralds than me!",
        ],
        "dodge": [
            "Hrmm... my Emerald chest is stuck behind some very heavy bookshelves tonight.",
            "Hrmm, tough market lately. Surely the rest of you have the Beacon covered?",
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
            "I mined extra Emeralds today—keep that Beacon blazing so Herobrine stays out!",
            "Take plenty from me! I am NOT seeing glowing white eyes tonight!",
        ],
        "pledge_steady": [
            "I have got my fair share ready for the Beacon. Let us stay safe.",
            "Count on me for a solid pledge tonight—just keep the fog back.",
        ],
        "conditional": [
            "I will put in what everyone else puts in... we are all pitching in, right?",
            "Tell me the group is paying up and I will match you emerald for emerald.",
        ],
        "empty_boast": [
            "Don't even worry! I am a master miner—I will practically fill the Beacon myself!",
            "Relax, I have stacks of Emeralds! Nobody carries Oakwood like Steve!",
        ],
        "dodge": [
            "Uh, my pockets have a hole in them from mining... maybe you guys got this?",
            "I left my spare Emeralds deep in the cave, sorry! Next night for sure!",
        ],
        "nervous": [
            "Did you see the fog?! People are slacking and I am too scared to spend it all!",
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
            "Technically the Beacon only needs twelve—surely five of you can manage.",
        ],
        "nervous": [
            "Someone paid zero and the wards are wobbling. Not dumping my stash into a sinkhole.",
            "Trust is down and the fog is up. I am hedging my Emeralds tonight.",
        ],
        "shamed": [
            "Point taken from last night. Fine, I will allocate a small share tonight.",
            "Alright, alright, message received. I am pitching in a bit this round.",
        ],
    },
    "grim": {
        "pledge_high": [
            "I PROTECT OAKWOOD. TAKE MY EMERALDS AND KEEP THE BEACON BRIGHT.",
            "THE FOG WILL NOT PASS. GRIM GIVES GENEROUSLY FOR THE VILLAGE.",
        ],
        "pledge_steady": [
            "GRIM WILL DO HIS STEADY PART FOR OAKWOOD TONIGHT.",
            "MY EMERALDS ARE READY FOR THE BEACON, LITTLE FRIENDS.",
        ],
        "conditional": [
            "IF THE VILLAGE STANDS TOGETHER, GRIM WILL MATCH YOUR STRENGTH.",
            "I WATCH HOW OAKWOOD GIVES. SHOW HEART AND GRIM GIVES TOO.",
        ],
        "empty_boast": [
            "FEAR NOT! MIGHTY GRIM WILL CARRY THE ENTIRE BEACON ALONE TONIGHT!",
            "NO ONE GIVES MORE THAN IRON GRIM! LEAVE THE WHOLE POT TO ME!",
        ],
        "dodge": [
            "MY IRON HANDS ARE FULL OF POPPIES TONIGHT. MAYBE OTHERS CAN PAY.",
            "GRIM FORGOT HIS EMERALD POUCH BY THE GARDEN. NEXT TIME, FRIENDS.",
        ],
        "nervous": [
            "THE FOG CREEPED CLOSER AND SOMEONE GAVE ZERO. GRIM IS WORRIED.",
            "A WARD FEELS WEAK... GRIM DOES NOT KNOW WHO TO TRUST TONIGHT.",
        ],
        "shamed": [
            "GRIM HEARD YOUR CALL LAST NIGHT. I WILL GIVE A LITTLE TONIGHT.",
            "SORRY, FRIENDS. GRIM WILL TRY HARDER AT THE BEACON TONIGHT.",
        ],
    },
    "normal_steve": {
        "pledge_high": [
            "Totally normal generous guy here—putting big Emeralds into the Beacon tonight.",
            "Count on Normal Steve for a huge pledge. Nothing shady, just pure civic pride.",
        ],
        "pledge_steady": [
            "Just a normal villager doing a normal, steady share for the Beacon.",
            "I will chip in the usual amount. Totally standard, totally reliable.",
        ],
        "conditional": [
            "I just do whatever the normal crowd does. You guys go big, I match.",
            "Let us see the group vibe first—Normal Steve always mirrors the room.",
        ],
        "empty_boast": [
            "Relax! Normal Steve is loaded—I will practically light the Beacon all by myself!",
            "Who needs anyone else? Normal Steve is dropping a massive pile tonight, trust me!",
        ],
        "dodge": [
            "Whoa, left my wallet in my other totally normal pants. You guys got this, right?",
            "Normal guys keep an emergency stash, you know? Maybe skip me tonight.",
        ],
        "nervous": [
            "Yikes, someone freeloaded and the fog looks real. Keeping my normal Emeralds safe.",
            "Not loving these vibes—if the Beacon cracks, I am keeping my stash.",
        ],
        "shamed": [
            "Whoa, okay, no need to shout! Normal Steve will toss a little something in.",
            "Alright, alright, you called me out. I will chip in a totally normal bit.",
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


def build_pledge_messages(game):
    """Build the single batched prompt for all 5 villagers' Dusk Pledges."""
    last = game.history[-1] if game.history else None
    if last is None:
        context = f"Night 1 of {G.MAX_NIGHTS}. Wards: {game.wards}/{G.INITIAL_WARDS}. Everyone starts with 3 Emeralds. Beacon needs {G.THRESHOLD}."
    else:
        zeros = [
            "You" if pid == G.PLAYER_ID else G.VILLAGER_META[pid]["name"]
            for pid, amt in last["contributions"].items()
            if amt == 0
        ]
        zero_txt = f" Paid 0 last night: {', '.join(zeros)}." if zeros else " Nobody paid 0 last night."
        ward_txt = " A Ward CRACKED!" if last["ward_cracked"] else f" Beacon held (+{last['bonus']} bonus each)."
        context = (
            f"Night {game.night} of {G.MAX_NIGHTS}. Wards: {game.wards}/{G.INITIAL_WARDS}. "
            f"Last night total: {last['total']}/{G.THRESHOLD}.{ward_txt}{zero_txt}"
        )

    lines = []
    for vid in G.VILLAGERS:
        tag = game.signals.get(vid, "pledge_steady")
        instr = SIGNAL_INSTRUCTIONS.get(tag, SIGNAL_INSTRUCTIONS["pledge_steady"])
        lines.append(f"- {vid}: {PERSONAS[vid]} -> {instr}")

    sysmsg = (
        "You write short in-character Dusk Pledges for 5 villagers in Oakwood, a Minecraft-style village "
        "keeping a Torch Beacon lit (12 Emeralds) against Herobrine's fog. "
        "Return a JSON object with keys barnaby, steve, alex, grim, normal_steve. "
        "Each value MUST be 1 crisp sentence, max 14 words, no numbers or exact Emerald counts, "
        "and MUST match that villager's assigned attitude and voice. Grim speaks in ALL-CAPS."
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
        parsed = _call(msgs, SCHEMA_PLEDGES, max_tokens=220, temperature=0.75, timeout=25)
    except Exception:
        return fallbacks, "fallback"

    result = {}
    llm_hits = 0
    for vid in G.VILLAGERS:
        raw = parsed.get(vid, "")
        valid = _valid_line(raw, MAX_PLEDGE_CHARS)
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
        text = f"THE BEACON IS OUT AT {total}/{G.THRESHOLD}... WHITE EYES ARE IN OAKWOOD!"
    elif record["ward_cracked"]:
        who = f" ({', '.join(zeros)} paid 0!)" if zeros else ""
        text = f"Only {total}/{G.THRESHOLD}! A Beacon Ward just cracked and Herobrine's fog moved closer!{who}"
    elif record["contributions"][G.PLAYER_ID] == 0:
        text = f"We scraped {total}/{G.THRESHOLD} for +{record['bonus']} each—nice zero-Emerald coast, councilor."
    elif zeros:
        names = ", ".join(zeros)
        text = f"Hrmm! {total}/{G.THRESHOLD} saved the Beacon (+{record['bonus']} each), while {names} paid nothing!"
    elif total == G.THRESHOLD:
        text = f"EXACTLY {total}/{G.THRESHOLD}! THE BEACON HOLDS AND EVERYONE EARNS +{record['bonus']} EMERALDS!"
    else:
        text = f"Solid {total}/{G.THRESHOLD} tonight! The fog retreats and everyone pockets +{record['bonus']} Emeralds."
    return {"speaker": speaker, "text": clip(text, MAX_REACTION_CHARS), "source": "fallback"}


def generate_reveal_reaction(game, record, use_llm=True):
    """Generate 1 sharp in-character Midnight Reveal reaction referencing exact numbers."""
    fb = fallback_reveal_reaction(record)
    if not use_llm:
        return fb

    speaker = fb["speaker"]
    tally = ", ".join(
        f"{'You' if pid == G.PLAYER_ID else G.VILLAGER_META[pid]['name']}:{amt}"
        for pid, amt in record["contributions"].items()
    )
    callout_txt = ""
    if record["callout"]:
        cname = G.VILLAGER_META[record["callout"]]["name"]
        callout_txt = f" Player Called Out {cname} (+{record['callout_gain']} forced)."

    outcome = (
        f"Beacon HELD ({record['total']}/{G.THRESHOLD}), +{record['bonus']} Emerald bonus each."
        if record["passed"]
        else f"Beacon FAILED ({record['total']}/{G.THRESHOLD})! Ward cracked! Wards left: {record['wards_after']}/2."
    )
    sysmsg = (
        f"You are {PERSONAS[speaker]} in Oakwood. Write ONE sharp 1-sentence reaction (max 20 words) "
        'to tonight\'s exact Beacon tally. Reference the real numbers or who paid 0. Return JSON {"reaction": "..."}.'
    )
    usermsg = f"Night {record['night']} reveal. Tally: {tally}. {outcome}{callout_txt}"

    try:
        parsed = _call(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}],
            SCHEMA_REACTION,
            max_tokens=70,
            temperature=0.75,
            timeout=15,
        )
        valid = _valid_line(parsed.get("reaction", ""), MAX_REACTION_CHARS)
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
        text = (
            f"Profile: {profile['title']}. With {contrib} Emeralds contributed and {callouts} Call Outs, "
            f"free-riding drained the commons until Herobrine's fog shattered both Beacon Wards."
        )
    else:
        text = (
            f"Profile: {profile['title']}. You survived with {game.wards}/2 Wards, finishing #{rank} "
            f"with {wallet} Emeralds after contributing {contrib} and using {callouts} Call Outs."
        )
    return {"text": clip(text, MAX_DEBRIEF_CHARS), "source": "fallback"}


def generate_debrief(game, use_llm=True):
    """Generate a 2-sentence Game Theory debrief at end of game."""
    fb = fallback_debrief(game)
    if not use_llm:
        return fb

    profile = game.strategy_profile()
    rank = game.player_rank()
    contrib = game.total_contributed[G.PLAYER_ID]
    callouts = len(game.player_callouts)
    wallet = game.wallets[G.PLAYER_ID]
    outcome = "Survived all 5 nights" if game.wards > 0 else f"Lost to Herobrine on Night {game.night}"

    sysmsg = (
        "You are a concise game-theory commentator wrapping up a 5-night Public Goods / Free-Rider game "
        "in Oakwood. Write exactly 2 crisp sentences (max 42 words total) analyzing the player's strategy "
        'using their exact stats. Return JSON {"debrief": "..."}.'
    )
    usermsg = (
        f"Outcome: {outcome}. Wards left: {game.wards}/2. Final rank: #{rank}/6. "
        f"Final wallet: {wallet} Emeralds. Total contributed: {contrib}. Call Outs used: {callouts}. "
        f"Strategy profile: {profile['title']} ({profile['summary']})."
    )
    try:
        parsed = _call(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": usermsg}],
            SCHEMA_DEBRIEF,
            max_tokens=110,
            temperature=0.7,
            timeout=20,
        )
        valid = _valid_line(parsed.get("debrief", ""), MAX_DEBRIEF_CHARS)
        if valid:
            return {"text": valid, "source": "llm"}
    except Exception:
        pass
    return fb
