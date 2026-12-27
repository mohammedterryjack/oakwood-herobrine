"""Local LLM dialogue for Oakwood (Tiny Town: The Herobrine Incident).

Uses llama.cpp llama-server. MODEL_PATH / the running server decides 1.5B vs 3B.
Each turn returns:
  emotion  NEUTRAL | HAPPY | SHOCKED | ANGRY
  reply    <= 115 chars, in character
  choices  3 short replies for the PLAYER, each <= 36 chars
LLM_CHOICES=1 asks the model to write the choices too (JSON schema); any choice
that is malformed, too long, repeated or from the wrong speaker is replaced by a
hand-written one from the per-character pools.
"""
import json
import os
import random
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import mystery as _M

LLAMA_URL = os.environ.get("LLAMA_URL", "http://127.0.0.1:8092")
LLM_CHOICES = os.environ.get("LLM_CHOICES", "0") == "1"
EMOTIONS = ["NEUTRAL", "HAPPY", "SHOCKED", "ANGRY"]
MAX_REPLY = 115
MAX_CHOICE = 36

NAMES = {"barnaby": "Barnaby", "steve": "Steve", "alex": "Alex", "grim": "Grim",
         "normal_steve": "Normal Steve"}

LORE = ("Oakwood is a blocky Minecraft-style village. People whisper about Herobrine, the spooky "
        "legend with glowing white eyes. Last night someone dug a strange 2x2 tunnel in the town "
        "square, moved villagers' things, and built a tiny sand pyramid. Was it Herobrine?")

PERSONA = {
    "barnaby": "You are Barnaby, the librarian villager of Oakwood: big nose, brown robe. You say 'Hrmm' a lot and talk about trades, books and emeralds.",
    "steve": "You are Steve, the blocky miner hero of Oakwood in a cyan shirt. You are jittery and nervous about Herobrine, and you love mining.",
    "alex": "You are Alex, a sharp redstone engineer from Oakwood with an orange ponytail. You are practical, clever and a bit sarcastic.",
    "grim": "You are Grim, the gentle iron golem who protects Oakwood. You speak in gentle ALL-CAPS and love flowers and villagers.",
    "normal_steve": "You are 'Normal Steve', who insists he is just a totally normal guy. You wear sunglasses and act suspiciously casual. Secret: YOU are the one pretending to be Herobrine. Never admit it; deny it in a shady, funny way.",
}
SECRETS = {
    "barnaby": "You traded a mysterious customer 64 blocks of dirt for redstone torches. The customer wore dark sunglasses.",
    "steve": "You saw white eyes in the fog last night, and the figure had sunglasses pushed up on its head.",
    "alex": "The 2x2 tunnel was dug with a wooden pickaxe, and you found wooden pickaxe splinters and sunglasses-shaped sunglasses case nearby.",
    "grim": "You saw someone sneaking around wearing glowing white eye-paint, carrying a tiny sand pyramid.",
    "normal_steve": "You own white glow-in-the-dark eye-paint, a wooden pickaxe, and you paid Barnaby in dirt.",
}
SECRETS["alex"] = "The 2x2 tunnel was dug with a wooden pickaxe; you found wooden splinters, and only a noob or a prankster uses wood on stone."

GREETINGS = {
    "barnaby": ["Hrmm. Welcome, detective. Strange times in Oakwood.",
                "Hrmm. Back again? Have you found Herobrine yet?"],
    "steve": ["Oh! You startled me! Please tell me you're not Herobrine.",
              "You're back! Good. I don't like being alone out here."],
    "alex": ["Hey. Here about the weird 2x2 tunnel? I've been inspecting it.",
             "Back for more clues? Good, I found something odd."],
    "grim": ["HELLO, LITTLE DETECTIVE. I PROTECT OAKWOOD. WANT A FLOWER?",
             "WELCOME BACK, FRIEND. HAVE YOU FOUND THE SNEAKY ONE?"],
    "normal_steve": ["Hey. I'm Normal Steve. Just a normal guy doing normal things.",
                     "Oh, you again. Still totally normal over here. Yep."],
}

OPENING_CHOICES = {
    "barnaby": ["Seen anything strange, Barnaby?", "What trades have you made?", "Hrmm yourself, librarian."],
    "steve": ["What did you see last night?", "Nice pickaxe, Steve.", "Why are you so jumpy?"],
    "alex": ["What do you make of the tunnel?", "Teach me redstone?", "Found any evidence?"],
    "grim": ["Did you see anyone sneaking?", "Can I have a flower?", "Who would prank Oakwood?"],
    "normal_steve": ["Are you Herobrine?", "Nice sunglasses.", "Why are you by that dead tree?"],
}

# pools: (topic keywords, friendly, silly, nosy)
POOLS = {
    "barnaby": [
        ("", "Thanks, Barnaby. Hrmm indeed.", "Can I trade you a potato?", "Who bought those torches?"),
        ("", "Any books about Herobrine?", "Do villagers dream of emeralds?", "Who paid you in dirt?"),
        ("trade dirt torch", "Good trade, I suppose.", "64 dirt? What a steal!", "Who was the customer?"),
        ("herobrine eyes tunnel", "We'll get to the bottom of it.", "Is Herobrine a bookworm?", "Seen anyone in sunglasses?"),
    ],
    "steve": [
        ("", "It's okay, Steve, I'm here.", "Want to hide in a chest?", "What did the eyes look like?"),
        ("", "You're brave, Steve.", "Did you bring spare diamonds?", "Why are you so jumpy?"),
        ("fog eyes night", "That sounds spooky.", "Maybe it was a fog machine?", "Did it wear sunglasses?"),
        ("herobrine tunnel", "We'll solve this together.", "Fight it with a spoon?", "Where were you last night?"),
    ],
    "alex": [
        ("", "Great detective work, Alex.", "Can redstone make toast?", "What tool dug the tunnel?"),
        ("", "Thanks for the help.", "Ever wired a doorbell?", "Any suspects in mind?"),
        ("tunnel pickaxe wood", "Wooden pickaxe, huh?", "Who brings wood to a stone fight?", "Who uses a wooden pickaxe?"),
        ("herobrine", "Let's test that theory.", "Maybe Herobrine is a myth?", "Seen anyone suspicious?"),
    ],
    "grim": [
        ("", "Thank you, Grim.", "Can I ride on your shoulders?", "Who was sneaking around?"),
        ("", "You're a good golem.", "Do golems sneeze flowers?", "What did the sneaker wear?"),
        ("sneak paint eyes pyramid", "Good eye, Grim.", "Was it a glowing raccoon?", "Glowing eye-paint, really?"),
        ("herobrine", "We'll keep Oakwood safe.", "Can you hug a creeper?", "Seen Normal Steve lately?"),
    ],
    "normal_steve": [
        ("", "Just asking, friend.", "Are you normal or Normal?", "Why the sunglasses at night?"),
        ("", "Nice to meet you.", "Do normal guys blink white?", "Where were you last night?"),
        ("sunglasses shades eyes", "Cool shades, dude.", "Can I borrow your shades?", "What's behind those shades?"),
        ("herobrine tunnel", "No worries, just chatting.", "Totally normal pyramid, huh?", "Own a wooden pickaxe?"),
    ],
}

FALLBACK = {
    "barnaby": [("NEUTRAL", "Hrmm. Someone traded me 64 dirt for redstone torches. Odd customer."),
                ("SHOCKED", "Hrmm! Herobrine? I only sell books, not spooky legends.")],
    "steve": [("SHOCKED", "I saw white eyes in the fog! I nearly dropped my pickaxe!"),
              ("NEUTRAL", "I was mining. Totally not hiding. Okay, maybe hiding.")],
    "alex": [("NEUTRAL", "The tunnel was dug with a wooden pickaxe. Who even does that?"),
             ("HAPPY", "Good question. Let me check my redstone notes.")],
    "grim": [("NEUTRAL", "I SAW SOMEONE SNEAKING. THEY WORE GLOWING WHITE EYE-PAINT."),
             ("HAPPY", "I LIKE FLOWERS. AND VILLAGERS. NOT SPOOKY TUNNELS.")],
    "normal_steve": [("NEUTRAL", "Herobrine? Never heard of him. I'm just normal. Very normal."),
                     ("SHOCKED", "What? My eyes? These are sunglasses. For... the sun.")],
}

SCHEMA_REPLY = {
    "type": "object",
    "properties": {
        "emotion": {"type": "string", "enum": EMOTIONS},
        "reply": {"type": "string"},
    },
    "required": ["emotion", "reply"],
}
SCHEMA_CHOICES = {
    "type": "object",
    "properties": {
        "friendly": {"type": "string"},
        "silly": {"type": "string"},
        "nosy": {"type": "string"},
    },
    "required": ["friendly", "silly", "nosy"],
}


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


_UNI = {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
        "\u2026": "...", "\u00a0": " "}


def clean(s):
    s = str(s)
    for k, v in _UNI.items():
        s = s.replace(k, v)
    s = s.replace("[", "(").replace("]", ")")
    s = s.encode("ascii", "ignore").decode()
    s = re.sub(r"\s+", " ", s).strip()
    return s.strip('"')


def clip(s, n):
    s = clean(s)
    if len(s) <= n:
        return s
    cut = s[:n]
    ends = [m.end() for m in re.finditer(r"[.!?)\]](\s|$)", cut)]
    if ends and ends[-1] > n * 0.45:
        return cut[:ends[-1]].strip()
    sp = cut.rfind(" ")
    return (cut[:sp] if sp > 0 else cut).rstrip(",;:") + ".."


BAD = re.compile(r"(as an ai|\bjson\b|emotion:|reply:|detective:|instruction)", re.I)


def _call(msgs, schema, max_tokens, temperature=0.8, return_meta=False):
    body = {"messages": msgs, "max_tokens": max_tokens, "temperature": temperature,
            "cache_prompt": True,
            "response_format": {"type": "json_schema", "json_schema": {"name": "r", "schema": schema}}}
    req = urllib.request.Request(LLAMA_URL + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        out = json.loads(r.read())
    txt = out["choices"][0]["message"]["content"]
    try:
        parsed = json.loads(txt)
    except Exception:
        m = re.search(r"\{.*\}", txt, re.S)
        parsed = json.loads(m.group(0)) if m else {}
    if not return_meta:
        return parsed
    timings = out.get("timings") or {}
    usage = out.get("usage") or {}
    meta = {
        "tok_s": round(float(timings["predicted_per_second"]), 1) if timings.get("predicted_per_second") else None,
        "prompt_tok_s": round(float(timings["prompt_per_second"]), 1) if timings.get("prompt_per_second") else None,
        "eval_tokens": timings.get("predicted_n") or usage.get("completion_tokens"),
        "prompt_tokens": timings.get("prompt_n") or usage.get("prompt_tokens"),
    }
    return parsed, meta


# ------------------------------------------------------------ curated choices
def _norm(c):
    return " ".join(re.findall(r"[a-z0-9]+", c.lower()))


def _pick(npc, choice, used):
    words = set(re.findall(r"[a-z0-9]+", choice.lower()))
    pool = POOLS[npc]
    scored = sorted(((len(set(r[0].split()) & words), -i, r) for i, r in enumerate(pool)),
                    key=lambda t: (t[0], t[1]), reverse=True)
    best = scored[0]
    cands = [t[2] for t in scored if t[0] == best[0]] if best[0] > 0 else [r for r in pool if r[0] == ""]
    fresh = [r for r in cands if tuple(r[1:]) not in used] or [r for r in pool if tuple(r[1:]) not in used] or cands
    row = random.choice(fresh)
    used.add(tuple(row[1:]))
    return [row[1], row[2], row[3]]


USED = {n: set() for n in POOLS}


def curated_choices(npc, choice, memory):
    asked = {_norm(pc) for pc, _ in memory} | {_norm(c) for c in OPENING_CHOICES[npc]} | {_norm(choice)}
    res = _pick(npc, choice, USED[npc])
    for _ in range(6):
        if not any(_norm(c) in asked for c in res):
            break
        res = _pick(npc, "", USED[npc])
    return [clip(c, MAX_CHOICE) for c in res]


# ------------------------------------------------------------ LLM choices
CHOICE_SHOTS = [
    ("user", "You are the detective talking to Tom the baker.\nTom just said: I was kneading dough all night."),
    ("assistant", '{"friendly":"Your bread smells amazing.","silly":"Did the dough knead you back?","nosy":"Why is flour on your shoes?"}'),
]


def llm_choices(npc, choice, reply, memory):
    name = NAMES[npc]
    sysmsg = ("You write the three dialogue menu options for the DETECTIVE (the player) in a silly "
              "Herobrine mystery game set in the Minecraft-style village of Oakwood. Each option is "
              "something the DETECTIVE says next to " + name + ", max 6 words, max 34 characters. "
              "Never write lines spoken by " + name + ". Output JSON: friendly = kind/earnest, "
              "silly = absurd joke, nosy = blunt suspicious question about Herobrine or the tunnel.")
    msgs = [{"role": "system", "content": sysmsg}]
    msgs += [{"role": a, "content": b} for a, b in CHOICE_SHOTS]
    msgs.append({"role": "user", "content": f"You are the detective talking to {name}.\n"
                                            f"Detective said: {choice}\n{name} answered: {reply}"})
    obj = _call(msgs, SCHEMA_CHOICES, 70, 0.8)
    return [obj.get("friendly", ""), obj.get("silly", ""), obj.get("nosy", "")]


def validate_choice(c, npc, asked):
    c = clean(c)
    c = re.sub(r"^\[?\d\]?[\).:\-]?\s*", "", c)
    if not c or len(c) > MAX_CHOICE:
        return None
    if BAD.search(c) or _norm(c) in asked:
        return None
    # reject lines that speak as the NPC (start with the NPC's name or a villager grunt)
    if re.match(r"^(%s)\b" % "|".join(re.escape(v) for v in NAMES.values()), c, re.I):
        return None
    if npc == "barnaby" and c.lower().startswith("hrmm"):
        return None
    if npc == "grim" and c.isupper() and len(c) > 6:
        return None
    return c


# ------------------------------------------------------------ reply
def build_messages(npc, choice, memory, clues):
    lines = [
        PERSONA[npc],
        LORE + " The player is a detective asking around.",
        "What you know: " + SECRETS[npc],
        "Answer as JSON: emotion = how you feel (NEUTRAL, HAPPY, SHOCKED, ANGRY), reply = only your "
        "spoken words, one or two short funny sentences (max 20 words). Stay in character. "
        "Answer what the detective asked, in your own words; never repeat the detective's question.",
    ]
    others = [c for c in clues if c != npc]
    if others:
        lines.append("The detective mentions clues from around Oakwood: " +
                     "; ".join(CLUE_HINT[c] for c in others) + ".")
    msgs = [{"role": "system", "content": "\n".join(lines)}]
    for pc, rep in memory[-3:]:
        msgs.append({"role": "user", "content": pc})
        msgs.append({"role": "assistant", "content": json.dumps({"emotion": "NEUTRAL", "reply": rep})})
    msgs.append({"role": "user", "content": choice})
    return msgs


CLUE_HINT = {
    "barnaby": "someone traded 64 dirt for redstone torches",
    "steve": "the white-eyed figure had sunglasses on its head",
    "alex": "the tunnel was dug with a wooden pickaxe",
    "grim": "a sneaker wore glowing white eye-paint",
    "normal_steve": "Normal Steve never takes off his sunglasses",
}


def fix_voice(npc, reply):
    if npc == "barnaby" and "hrm" not in reply.lower():
        reply = "Hrmm. " + reply
    if npc == "grim":
        reply = reply.upper()
    return reply


def npc_turn(npc, choice, memory, clues, turn):
    curated = curated_choices(npc, choice, memory)
    result = {"choices": curated, "choices_source": "curated"}

    def do_reply():
        return _call(build_messages(npc, choice, memory, clues), SCHEMA_REPLY, 80)

    try:
        if LLM_CHOICES:
            with ThreadPoolExecutor(2) as ex:
                f1 = ex.submit(do_reply)
                f2 = ex.submit(llm_choices, npc, choice, "", memory)
                obj = f1.result()
                try:
                    raw = f2.result()
                except Exception:
                    raw = ["", "", ""]
        else:
            obj = do_reply()
            raw = None
        emo = str(obj.get("emotion", "NEUTRAL")).upper().strip(" !.")
        if emo not in EMOTIONS:
            emo = "NEUTRAL"
        reply = clean(obj.get("reply", ""))
        reply = re.sub(r"^%s\s*:\s*" % re.escape(NAMES[npc]), "", reply, flags=re.I)
        if not reply or BAD.search(reply):
            raise ValueError("bad reply %r" % reply)
        source = "llm"
    except Exception as e:
        emo, reply = FALLBACK[npc][turn % len(FALLBACK[npc])]
        source = "fallback"
        result["error"] = str(e)[:200]
        raw = None
    reply = fix_voice(npc, reply)
    result.update({"emotion": emo, "reply": clip(reply, MAX_REPLY), "source": source})
    if raw is not None:
        asked = {_norm(pc) for pc, _ in memory} | {_norm(c) for c in OPENING_CHOICES[npc]} | {_norm(choice)}
        out, ok = [], 0
        for i in range(3):
            v = validate_choice(raw[i] if i < len(raw) else "", npc, asked | {_norm(o) for o in out})
            if v:
                out.append(v)
                ok += 1
            else:
                fb = next((c for c in curated if _norm(c) not in {_norm(o) for o in out}), curated[i])
                out.append(fb)
        result["choices"] = out
        result["choices_source"] = "llm" if ok == 3 else f"mixed({ok}/3)"
        result["llm_choices_raw"] = raw
    return result



# ==================================================================== v3
# Structured, ground-truth-faithful dialogue for the procedural mystery.

TRUST_LABEL = {
    "barnaby": "TRUST: Share a clue with Barnaby.",
    "steve": "TRUST: Team up & share notes, Steve.",
    "alex": "TRUST: Swap theories with Alex.",
    "grim": "TRUST: Offer a flower & share notes.",
    "normal_steve": "TRUST: Share a tip, totally normal pal.",
}
CHARM_LABEL = TRUST_LABEL
PRESS_LABEL = {
    "barnaby": "PRESS: Where were you last night?",
    "steve": "PRESS: Tell me where you were. Now!",
    "alex": "PRESS: Where were you last night, Alex?",
    "grim": "PRESS: Grim, where were you last night?",
    "normal_steve": "PRESS: Where were you last night?",
}
SILLY_LABEL = {
    "barnaby": "SILLY: Trade you a potato for gossip?",
    "steve": "SILLY: Did a chicken interview you?",
    "alex": "SILLY: Can redstone power a toaster?",
    "grim": "SILLY: Do golems dream of flowers?",
    "normal_steve": "SILLY: Blink twice if you're Herobrine!",
}
CLOSED_LINE = {
    "barnaby": "Hrmm! I will not speak to rude detectives. Go away.",
    "steve": "Nope! You yelled at me! I'm hiding in a chest now.",
    "alex": "I'm done talking to you. Go interrogate a creeper.",
    "grim": "I AM UPSET. GOLEMS NEED KINDNESS. GOODBYE.",
    "normal_steve": "Whoa, rude. Normal guys don't talk to pushy people.",
}
GREET_V3 = {
    "barnaby": ["Hrmm. A detective! Oakwood is in trouble.", "Hrmm. Back again, detective?"],
    "steve": ["Eep! Oh, it's you. Is it about Herobrine?", "You again! Please say it's good news."],
    "alex": ["Hey. Investigating the weird stuff? Ask away.", "Back again? Got new questions?"],
    "grim": ["HELLO, LITTLE DETECTIVE. HOW CAN I HELP?", "WELCOME BACK, FRIEND."],
    "normal_steve": ["Hey. I'm Normal Steve. Totally normal guy.", "Oh. You again. Still normal here."],
}
OMEN_LINES = {
    "tunnel": "You peer into the 2x2 tunnel. Strange tracks lead down... and they come from {theplace}!",
    "tree": "Carved into the dead tree: a spooky face with white eyes, and an arrow pointing to {theplace}.",
    "torch": "This redstone torch was planted as a marker. Its dust trail leads back to {theplace}.",
    "pyramid": "Under the tiny sand pyramid: a dropped note that reads 'HOME IS {place}!'",
}


def greeting(npc, again):
    return GREET_V3[npc][1 if again else 0]


def omen_lines(omen, place):
    s = OMEN_LINES[omen].format(at=_M.AT[place], place=place.upper() if omen == "pyramid" else place, theplace=("the " + place) if place != "Square" else "the Square")
    return wrap_text(s)


def wrap_text(s, width=44):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if len(cur) + len(w) + (1 if cur else 0) <= width:
            cur = (cur + " " + w).strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


MAX_REPLY_BOTH = 132


def _fact_sentence(npc, outcome):
    """The exact fact(s) the NPC must state, if any."""
    rev = outcome.get("reveal")
    if rev == "both":
        who, place = outcome["saw"]
        return f"Last night I was {_M.AT[outcome['claim']]}, and I saw {NAMES[who]} {_M.AT[place]}."
    if rev == "claim":
        return f"Last night I was {_M.AT[outcome['claim']]}."
    if rev == "seen":
        who, place = outcome["saw"]
        return f"I saw {NAMES[who]} {_M.AT[place]}."
    return ""


def _fallback_v3(npc, outcome):
    fact = _fact_sentence(npc, outcome)
    t = outcome["tactic"]
    payoff = outcome.get("payoff")
    if outcome.get("closed"):
        base = "I have had ENOUGH of your questions!"
    elif outcome.get("slip"):
        base = "Wh-what? My eyes? No, no, I was just... uh..."
    elif payoff == "mutual_trust":
        base = "I trust you too, detective!"
    elif payoff == "defected":
        base = "Hmph. I don't trust outsiders easily."
    elif payoff == "betrayed":
        base = "Oh, sure, trust me... heh."
    elif payoff == "press_firm":
        base = "Fair enough, I respect straight talk."
    elif outcome.get("screen") == "warm":
        base = "Ha! You're alright, detective!"
    elif outcome.get("screen") == "guarded":
        base = "Hmph. Not in the mood for jokes."
    elif t in ("trust", "charm"):
        base = "Aw, thanks, detective!"
    elif t == "press":
        base = "Hey, no need to shout!"
    else:
        base = "Ha! That's a weird thing to say."
    if fact:
        base = base + " " + fact
    elif not outcome.get("closed") and t == "press" and not outcome["culprit"]:
        base = "That is a hard question. I would rather talk about something else."
    return base


V3_SHOTS = [
    ("system", "You are Pip, the village baker. You are an innocent villager. You always tell the truth. "
               "The detective is being friendly. Now you reveal this fact, in your own words: "
               "\"Last night I was at the Mill.\" Include it clearly. Reply as JSON."),
    ("user", "Your bread smells amazing."),
    ("assistant", '{"emotion":"HAPPY","reply":"Thank you, friend! Last night I was at the Mill, baking moon pies."}'),
    ("system", "You are Pip, the village baker. You are an innocent villager. You always tell the truth. "
               "The detective is being friendly. Now you reveal this fact, in your own words: "
               "\"I saw Rosa at the Bridge.\" Include it clearly. Reply as JSON."),
    ("user", "You seem wise."),
    ("assistant", '{"emotion":"HAPPY","reply":"Oh, you flatter me! I saw Rosa at the Bridge, feeding the ducks."}'),
]


def build_v3_messages(npc, tactic, label, outcome, memory):
    disp = outcome.get("disposition") or ("herobrine" if outcome.get("culprit") else "coop")
    if disp == "herobrine":
        role = ("SECRET: you ARE Herobrine in disguise. You lie about where you were, and you "
                "get nervous when pressed. Never confess outright.")
    elif disp == "skeptic":
        role = ("You are an innocent villager who ALWAYS tells the truth about last night, "
                "but you are gruff, paranoid, and suspicious of outsiders trying to be chummy.")
    else:
        role = "You are a warm, cooperative innocent villager. You always tell the truth."
    persona = PERSONA[npc].split(" Secret:")[0]
    if npc == "normal_steve" and not outcome["culprit"]:
        persona = ("You are 'Normal Steve', a villager who wears sunglasses and talks like a "
                   "totally normal guy. You are innocent today.")
    lines = [persona, LORE, role]
    fact = _fact_sentence(npc, outcome)
    payoff = outcome.get("payoff")
    rev = outcome.get("reveal")
    if outcome.get("closed"):
        instr = "The detective pushed you too hard. You are ANGRY and refuse to talk any more."
    elif rev == "both":
        key = outcome["claim"]
        who, place = outcome["saw"]
        instr = (f"You happily return the detective's trust! State BOTH your alibi in first person "
                 f'AND your sighting in your own words: "{fact}" You MUST say YOU were at {key} '
                 f"AND that you saw {NAMES[who]} at {place}. Do not mention any other villager or place.")
    elif rev == "claim":
        key = outcome["claim"]
        instr = (f"State YOUR alibi clearly in first person (e.g. 'I was {_M.AT[key]}'), in your own "
                 f'words: "{fact}" You MUST say YOU were at {key} and must not mention any other place.')
    elif rev == "seen":
        who, place = outcome["saw"]
        instr = (f'Reveal this sighting clearly in your own words: "{fact}" Your reply MUST '
                 f'name "{NAMES[who]}" and "{place}", and must not mention any other villager or place.')
    elif tactic == "press":
        instr = "The detective presses you. React, but do not invent new facts about last night."
    else:
        instr = "React in character. Do not invent new facts about where anyone was last night."
    if payoff == "defected":
        instr += " You gruffly brush off their offer of trust and stall them while giving only that one grudging fact."
    elif payoff == "betrayed":
        instr += " You smile smoothly, exploit their trust, and subtly waste their time while sticking to your alibi."
    elif payoff == "press_firm":
        instr += " You respect a direct, no-nonsense detective and answer plainly."
    elif outcome.get("screen") == "warm":
        instr += " Laugh warmly so the detective can tell you are friendly and cooperative."
    elif outcome.get("screen") == "guarded":
        instr += " React stiffly and guardedly; you do not relax around jokes."
    if outcome.get("slip"):
        instr += " You get flustered and stammer nervously, denying anything is wrong with your eyes."
    if outcome.get("confront"):
        instr += " The detective confronts you with a contradiction in the stories."
    tone = {
        "trust": "The detective extends trust and shares a clue with you.",
        "charm": "The detective is being friendly.",
        "press": "The detective is being pushy and firm.",
        "silly": "The detective says something silly to test your reaction.",
    }[tactic]
    lines += [tone, instr,
              "Reply as JSON: emotion is your mood, reply = only your spoken words, one or two "
              "short funny sentences (max 24 words). Never repeat the detective's words."]
    msgs = [{"role": "system", "content": "\n".join(lines)}]
    for pc, rep in memory[-2:]:
        msgs.append({"role": "user", "content": pc})
        msgs.append({"role": "assistant", "content": json.dumps({"emotion": "NEUTRAL", "reply": rep})})
    msgs.append({"role": "user", "content": label.split(": ", 1)[-1]})
    return msgs


def _mentions_unrevealed_place(low, outcome):
    if INVENTED.search(low):
        return True
    cleaned = re.sub(r"\btown square\b", "", low)
    allowed = outcome.get("known_claim")
    for p in _M.PLACES:
        if p == allowed:
            continue
        if re.search(r"\b" + re.escape(p.lower()) + r"\b", cleaned):
            return True
    return False


def _faithful(reply, npc, outcome):
    if _confesses(reply, outcome):
        return False
    low = reply.lower()
    rev = outcome.get("reveal")
    if rev == "both":
        claim = outcome["claim"]
        who, place = outcome["saw"]
        return (claim.lower() in low and place.lower() in low
                and _mentions(low, NAMES[who])
                and not _other_place(low, {claim, place})
                and not _other_person(low, npc, who)
                and not _negated(low, NAMES[who]))
    if rev == "claim":
        return outcome["claim"].lower() in low and not _other_place(low, outcome["claim"])
    if rev == "seen":
        who, place = outcome["saw"]
        return (place.lower() in low and _mentions(low, NAMES[who])
                and not _other_place(low, place) and not _other_person(low, npc, who)
                and not _negated(low, NAMES[who]))
    return not _mentions_unrevealed_place(low, outcome)


# Softer admissions: harmless from an innocent villager ("You caught me, I was at the
# Library last night."), but a giveaway from the culprit, so only blocked there.
SOFT_CONFESS = re.compile(r"(you caught me|i did it|it was me|i'm so sorry|i am sorry)", re.I)
HARD_CONFESS = re.compile(
    r"(i am herobrine|i'm herobrine|i was herobrine|i dug|dug by me|i built the pyramid|"
    r"my eyes\b.{0,14}\bglow|eyes are glowing|i confess)",
    re.I,
)


def _confesses(reply, outcome):
    if HARD_CONFESS.search(reply):
        return True
    return bool(outcome.get("culprit")) and SOFT_CONFESS.search(reply) is not None


INVENTED = re.compile(r"\b(mill|bridge|bakery|garden|farm|mine|mines|church|market|well|river|"
                      r"forest|castle|shop|tent|tents|field|fields|cave|park|moon pies|pip|rosa)\b", re.I)


NEG = r"(?:\bno\b|\bnot\b|n't|\bnever\b|\bdidn\b|\bwasn\b|\bwithout\b)"


def _negated(low, word):
    """True if the place/person is mentioned but denied nearby (e.g. 'no Smithy here')."""
    w = re.escape(word.lower())
    if re.search(NEG + r"(?:\W+\w+){0,3}\W+" + w + r"\b", low):
        return True
    if re.search(r"\b" + w + r"\b(?:\W+\w+){0,2}\W+(?:no\b|not\b|never\b)", low):
        return True
    return False


def _other_place(low, place):
    allowed = {place} if isinstance(place, str) else set(place)
    if INVENTED.search(low):
        return True
    if any(_negated(low, p) for p in allowed):
        return True
    return any(p.lower() in low for p in _M.PLACES if p not in allowed)


def _mentions(low, name):
    name = name.lower()
    if name == "steve":
        # 'steve' inside 'normal steve' does not count as mentioning Steve
        return re.search(r"(?<!normal )\bsteve\b", low) is not None
    return re.search(r"\b" + re.escape(name) + r"\b", low) is not None


def _other_person(low, npc, who):
    return any(_mentions(low, NAMES[o]) for o in NAMES if o not in (who, npc))


def _conflicts(reply, npc, outcome):
    low = reply.lower()
    if _confesses(reply, outcome):
        return True
    rev = outcome.get("reveal")
    if rev == "both":
        claim = outcome["claim"]
        who, place = outcome["saw"]
        return (_other_place(low, {claim, place})
                or _other_person(low, npc, who)
                or _negated(low, NAMES[who]))
    if rev == "claim":
        return _other_place(low, outcome["claim"])
    if rev == "seen":
        who, place = outcome["saw"]
        return _other_place(low, place) or _other_person(low, npc, who) or _negated(low, NAMES[who])
    return _mentions_unrevealed_place(low, outcome)


def _append_fact(reply, npc, outcome):
    fact = _fact_sentence(npc, outcome)
    reply = reply.strip()
    if reply and reply[-1] not in ".!?":
        reply += "."
    if npc == "grim":
        fact = fact.upper()
    # fact FIRST so clipping can never drop the clue
    return (fact + " " + reply).strip()


# Self-location claims. A reply like "I was at the Tavern, when I saw Grim" or
# "I was home all night" can pass the place check (the right place is mentioned
# somewhere) while telling the player the speaker was somewhere else.
_SELF_AT = re.compile(
    r"\b(?:i was|i stayed|i spent (?:the|all) night|i slept|i hid|i've been|i have been)\s+"
    r"(?:still\s+|just\s+|already\s+)?(?:at|in|on)\s+(?:the\s+)?([a-z]+)", re.IGNORECASE)
_SELF_HOME = re.compile(r"\b(?:at home|was home|stayed home|went home|back home|my bed|my house|my place)", re.IGNORECASE)


def _misplaced_self(reply, outcome):
    """True if the speaker says THEY were somewhere other than their stated alibi."""
    claim = outcome.get("claim")
    if not claim:
        return False
    low = reply.lower()
    if _SELF_HOME.search(low):
        return True
    for m in _SELF_AT.finditer(low):
        word = m.group(1)
        if word == claim.lower():
            continue
        # "I was in the square" / named places / vague spots all contradict the alibi
        if word in {p.lower() for p in _M.PLACES} or word in (
                "home", "bed", "house", "woods", "forest", "mine", "farm", "cave"):
            return True
    return False


_FIRST_PERSON = re.compile(r"\b(i|i'm|i've|i'd|me|my|myself)\b", re.I)


def _clear_self_alibi(reply, tactic):
    """True if a claim reply clearly attributes the place to the speaker."""
    low = reply.lower().strip()
    if _FIRST_PERSON.search(low):
        return True
    # Direct short answers like "At the Tower, of course!" fit PRESS ("Where were you?").
    if tactic == "press" and re.match(r"^(?:hrmm\.?\s*)?(?:at|in)\s+the\s+", low):
        return True
    return False


def npc_line(npc, tactic, label, outcome, memory):
    result = {}
    meta = {}
    if outcome.get("closed"):
        # Instant refusal: skip the LLM call since the closed line is fixed.
        reply = CLOSED_LINE[npc]
        if npc == "grim":
            reply = reply.upper()
        reply = clip(fix_voice(npc, reply), MAX_REPLY)
        return {"reply": reply, "source": "scripted"}
    try:
        obj, meta = _call(build_v3_messages(npc, tactic, label, outcome, memory),
                          SCHEMA_REPLY, 80, 0.8, return_meta=True)
        reply = clean(obj.get("reply", ""))
        reply = re.sub(r"^%s\s*:\s*" % re.escape(NAMES[npc]), "", reply, flags=re.I)
        if not reply or BAD.search(reply):
            raise ValueError("bad reply %r" % reply)
        if len(reply.split()) < 3 and outcome.get("reveal"):
            reply = _append_fact("", npc, outcome)
        if _confesses(reply, outcome):
            raise ValueError("confession %r" % reply)
        if not _faithful(reply, npc, outcome):
            # The reply dodged or conflicted with the fact. If it conflicts, retry
            # once at lower temperature; otherwise prepend the exact fact.
            if _conflicts(reply, npc, outcome):
                obj2, meta2 = _call(build_v3_messages(npc, tactic, label, outcome, memory),
                                    SCHEMA_REPLY, 80, 0.4, return_meta=True)
                meta = meta2 or meta
                reply2 = clean(obj2.get("reply", ""))
                reply2 = re.sub(r"^%s\s*:\s*" % re.escape(NAMES[npc]), "", reply2, flags=re.I)
                if reply2 and not BAD.search(reply2) and _faithful(reply2, npc, outcome):
                    reply = reply2
                elif reply2 and not BAD.search(reply2) and not _conflicts(reply2, npc, outcome) and outcome.get("reveal"):
                    reply = _append_fact(reply2, npc, outcome)
                    result["repaired"] = True
                else:
                    raise ValueError("unfaithful reply %r" % reply)
            elif outcome.get("reveal"):
                reply = _append_fact(reply, npc, outcome)
                result["repaired"] = True
            else:
                raise ValueError("unfaithful non-reveal reply %r" % reply)
        source = "llm"
    except Exception as e:
        reply = _fallback_v3(npc, outcome)
        source = "fallback"
        result["error"] = str(e)[:200]
    if outcome.get("reveal") in ("claim", "both") and not _clear_self_alibi(reply, tactic):
        # Reply named the place without saying the speaker was there (e.g. "Tavern's buzzing!").
        reply = _append_fact(reply, npc, outcome)
        result["repaired"] = True
    if _misplaced_self(reply, outcome):
        # Keep the mood, but restate the alibi the notebook recorded.
        result["repaired"] = True
        reply = _fallback_v3(npc, outcome)
        if not outcome.get("reveal") and outcome.get("known_claim"):
            reply += " " + f"Last night I was {_M.AT[outcome['claim']]}."
    reply = fix_voice(npc, reply)
    limit = MAX_REPLY_BOTH if outcome.get("reveal") == "both" else MAX_REPLY
    clipped = clip(reply, limit)
    if outcome.get("reveal") and not _faithful(clipped, npc, outcome):
        # Ensure clipping never cuts off the revealed clue.
        clipped = clip(fix_voice(npc, _append_fact("", npc, outcome)), limit)
        result["repaired"] = True
    result.update({"reply": clipped, "source": source})
    if meta.get("tok_s") is not None:
        result["tok_s"] = meta["tok_s"]
    if meta.get("eval_tokens") is not None:
        result["eval_tokens"] = meta["eval_tokens"]
    return result
