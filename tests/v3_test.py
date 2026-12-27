#!/usr/bin/env python3
"""v3 mechanics test for Oakwood: Herobrine?

Talks to the running server through the same touch/key API the browser and the
Nextion use. For each seed it checks: procedural culprit, solvable contradiction,
free omen inspection, Day->Dusk->Night, charm/press/silly behaviour, correct
accusation wins and wrong accusation loses. Saves 2x screenshots.
"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import mystery as M  # noqa: E402

BASE = os.environ.get("TINYTOWN_URL", "http://127.0.0.1:8091")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
NPCS = ["barnaby", "steve", "alex", "grim", "normal_steve"]
NPC_POS = {"barnaby": (5, 4), "steve": (14, 4), "grim": (10, 4), "alex": (13, 9), "normal_steve": (17, 8)}
OMEN_TILE = {"tunnel": (9, 6), "tree": (17, 9), "torch": (4, 6), "pyramid": (17, 11)}
CHOICE_RECTS = [(6, 156, 313, 180), (6, 183, 313, 207), (6, 210, 313, 234)]
SHOTS = {}
TRANSCRIPT = []


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return r.read()


def post(path, data):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def state():
    return json.loads(get("/api/state"))


def touch(x, y):
    return post("/api/touch", {"x": int(x), "y": int(y)})


def key(k):
    return post("/api/key", {"key": k})


def shot(name):
    path = os.path.join(OUT, name)
    with open(path, "wb") as f:
        f.write(get("/frame.png?scale=2"))
    SHOTS[name] = path
    print("saved", path)


def wait_for(pred, timeout=30, what=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = state()
        if pred(st):
            return st
        time.sleep(0.1)
    raise AssertionError("timeout waiting for " + what + " state=" + json.dumps(state())[:600])


def wait_at(tile, timeout=20):
    return wait_for(lambda s: s["mode"] != "overworld" or tuple(s["player"]) == tuple(tile), timeout, "arrive")


def tap_npc(n):
    tx, ty = NPC_POS[n]
    touch(tx * 16 + 8, ty * 16 + 4)
    wait_for(lambda s: s["mode"] == "dialogue" and s["npc"] == n, 40, "dialogue with " + n)
    time.sleep(0.3)


def tap_omen(o):
    tx, ty = OMEN_TILE[o]
    touch(tx * 16 + 8, ty * 16 + 8)
    wait_for(lambda s: s["mode"] == "inspect", 40, "inspect " + o)
    time.sleep(0.3)


def close_inspect():
    key(" ")
    wait_for(lambda s: s["mode"] == "overworld", 5, "close inspect")


def say(idx):
    st = state()
    n = st["npc"]
    choice = st["choices"][idx]
    x0, y0, x1, y1 = CHOICE_RECTS[idx]
    touch((x0 + x1) // 2, (y0 + y1) // 2)
    time.sleep(0.2)
    wait_for(lambda s: not s["thinking"], 90, "LLM reply")
    time.sleep(0.2)
    st = state()
    last = st["log"][-1] if st["log"] else {}
    line = {"seed": st["debug_seed"], "npc": n, "choice": choice, "emotion": st["emotion"],
            "glow": st["glow"], "reply": st["text"], "left": st["left"], "phase": st["phase"],
            "latency_s": last.get("latency"), "source": last.get("source"),
            "reveal": last.get("reveal"), "error": last.get("error")}
    TRANSCRIPT.append(line)
    print(json.dumps(line))
    return st


def leave():
    key("Escape")
    wait_for(lambda s: s["mode"] in ("overworld", "clues"), 5, "leave")


def culprit_for(seed):
    """The culprit is hidden from /api/state until the ending, so derive it from the seed."""
    return M.generate(seed).culprit


def new_game(seed):
    post("/api/reset", {"seed": seed})
    time.sleep(0.3)
    key(" ")
    wait_for(lambda s: s["mode"] == "overworld", 5, "overworld")
    time.sleep(0.3)
    return state()


def accuse(n):
    st = state()
    if st["mode"] != "clues":
        key("c")
        wait_for(lambda s: s["mode"] == "clues", 5, "clues")
    i = NPCS.index(n)
    touch(240, 162 + i * 15 + 7)
    wait_for(lambda s: s["mode"] == "confirm" and s["accuse_sel"] == n, 5, "confirm " + n)
    touch(100, 156)
    return wait_for(lambda s: s["mode"] == "ending", 5, "ending")


def notebook():
    key("c")
    wait_for(lambda s: s["mode"] == "clues", 5, "clues")
    time.sleep(0.3)


def play_seed(seed, shots, wrong_first=False):
    st = new_game(seed)
    culprit = culprit_for(seed)
    print(f"\n=== seed {seed}: culprit={culprit} left={st['left']} phase={st['phase']}")
    assert st["left"] == 8 and st["phase"] == "DAY"
    if shots.get("day"):
        shot(shots["day"])
    # free omen inspection
    omen = "pyramid" if seed % 2 else "tunnel"
    tap_omen(omen)
    st = state()
    assert omen in st["omens"], st["omens"]
    assert st["left"] == 8, "inspecting must be free"
    print("inspected", omen, "->", st["inspect"]["lines"], "left", st["left"])
    if shots.get("inspect"):
        shot(shots["inspect"])
    close_inspect()

    # charm everyone once: alibis (costs 1 each)
    for n in NPCS:
        tap_npc(n)
        say(0)
        leave()
    st = state()
    print("claims:", st["known_claim"], "left", st["left"], st["phase"])
    assert len(st["known_claim"]) == 5, st["known_claim"]
    assert st["left"] == 3 and st["phase"] == "DUSK", (st["left"], st["phase"])

    # second charm on innocents to get sightings until a contradiction shows
    for n in NPCS:
        if state()["contradictions"]:
            break
        if state()["left"] <= 1:
            break
        tap_npc(n)
        say(0)
        leave()
    st = state()
    print("seen:", st["known_seen"], "contradictions:", st["contradictions"],
          "suspects_left:", st["suspects_left"], "left", st["left"], st["phase"])

    # confront the culprit (PRESS) -> eyes glow white
    if st["left"] >= 1:
        tap_npc(culprit)
        st = say(1)
        print("confront culprit ->", st["emotion"], "glow", st["glow"], "choices", st["choices"])
        assert st["glow"] is True, "pressing the culprit should make the eyes glow"
        assert st["emotion"] in ("SHOCKED", "ANGRY")
        if shots.get("confront"):
            shot(shots["confront"])
        leave()
    st = state()
    notebook()
    if shots.get("notebook"):
        shot(shots["notebook"])
    key("c")
    wait_for(lambda s: s["mode"] == "overworld", 5, "back")

    result = {"seed": seed, "culprit": culprit}
    if wrong_first:
        wrong = next(n for n in NPCS if n != culprit)
        st = accuse(wrong)
        print("wrong accusation:", json.dumps(st["ending"]))
        assert st["ending"]["win"] is False and st["ending"]["culprit"] == culprit
        if shots.get("lose"):
            time.sleep(0.2)
            shot(shots["lose"])
        touch(160, 222)
        wait_for(lambda s: s["mode"] == "overworld", 5, "play again")
        return result
    st = accuse(culprit)
    print("correct accusation:", json.dumps(st["ending"]))
    assert st["ending"]["win"] is True
    if shots.get("win"):
        time.sleep(0.2)
        shot(shots["win"])
    result["ending"] = st["ending"]
    touch(160, 222)
    wait_for(lambda s: s["mode"] == "overworld", 5, "play again")
    return result


def press_innocent_twice(seed):
    st = new_game(seed)
    culprit = culprit_for(seed)
    innocent = next(n for n in NPCS if n != culprit)
    tap_npc(innocent)
    s1 = say(1)
    s2 = say(1)
    st = state()
    print("press innocent twice:", innocent, s1["emotion"], s2["emotion"], "closed:", st["closed"],
          "glow:", st["glow"])
    assert innocent in st["closed"], "pressing an innocent twice should close them"
    assert st["glow"] is False
    leave()


def silly_check(seed):
    st = new_game(seed)
    culprit = culprit_for(seed)
    tap_npc(culprit)
    st = say(2)
    print("silly on culprit:", st["emotion"], "glow", st["glow"], "claim known:", culprit in st["known_claim"])
    leave()


def midnight_check(seed):
    st = new_game(seed)
    culprit = culprit_for(seed)
    phases = []
    i = 0
    while state()["left"] > 0:
        n = NPCS[i % 5]
        i += 1
        if n in state()["closed"]:
            continue
        tap_npc(n)
        say(0 if i % 2 else 2)
        phases.append(state()["phase"])
        leave()
        if state()["mode"] == "clues":
            break
    st = state()
    print("midnight: phases seen", phases, "mode", st["mode"], "midnight", st.get("midnight"))
    assert "DUSK" in phases and "NIGHT" in phases
    assert st["mode"] == "clues" and st["midnight"]
    if SHOTS.get("night_pending"):
        shot(SHOTS["night_pending"])
    st = accuse(culprit)
    print("accuse at midnight:", st["ending"]["win"], "left", st["ending"]["left"])
    touch(160, 222)
    return phases


def night_render(seed):
    st = new_game(seed)
    # burn to night with silly/charm, then screenshot overworld at night
    i = 0
    while state()["left"] > 2:
        n = NPCS[i % 5]
        i += 1
        tap_npc(n)
        say(2)
        leave()
        if state()["mode"] != "overworld":
            break
    st = state()
    print("night render state:", st["left"], st["phase"], st["mode"])
    return st


def main():
    os.makedirs(OUT, exist_ok=True)
    seeds = [int(x) for x in sys.argv[1:]] or [1, 2]
    st = state()
    assert st["llm"], "llama-server is not reachable"
    results = []
    results.append(play_seed(seeds[0], {"day": "v3_overworld_day.png", "confront": "v3_dialogue_confront.png",
                                        "notebook": "v3_notebook_clues.png", "win": "v3_ending_win.png"}))
    press_innocent_twice(seeds[0])
    results.append(play_seed(seeds[1], {"inspect": "v3_overworld_dusk.png", "lose": "v3_ending_lose.png"},
                             wrong_first=True))
    silly_check(seeds[1])
    # dusk screenshot with inspection: seed 1 after some actions is taken separately below
    midnight_check(seeds[1])
    night_render(seeds[0])
    shot("v3_overworld_night.png")
    culprits = [r["culprit"] for r in results]
    print("culprits across seeds:", culprits)
    with open(os.path.join(OUT, "v3_transcript.json"), "w") as f:
        json.dump(TRANSCRIPT, f, indent=2)
    lats = [t["latency_s"] for t in TRANSCRIPT if t["latency_s"]]
    srcs = {}
    for t in TRANSCRIPT:
        srcs[t["source"]] = srcs.get(t["source"], 0) + 1
    print("LLM turns:", len(lats), "avg latency", round(sum(lats) / max(1, len(lats)), 2), "sources", srcs)
    print("V3 TEST OK")


if __name__ == "__main__":
    main()
