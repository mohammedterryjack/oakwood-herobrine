#!/usr/bin/env python3
"""End-to-end test for Oakwood: Tiny Town - The Herobrine Incident.

Talks to the running server (default http://127.0.0.1:8091) through the same
touch/key API the browser and Nextion use, plays with real LLM turns, and saves
2x nearest-neighbour screenshots to tests/samples/.
"""
import json
import os
import time
import urllib.request

BASE = os.environ.get("TINYTOWN_URL", "http://127.0.0.1:8091")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")
NPC_POS = {"barnaby": (5, 4), "steve": (14, 4), "grim": (10, 4), "alex": (13, 9), "normal_steve": (17, 8)}
CHOICE_RECTS = [(6, 156, 313, 180), (6, 183, 313, 207), (6, 210, 313, 234)]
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
    print("saved", path)


def wait_for(pred, timeout=30, what=""):
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = state()
        if pred(st):
            return st
        time.sleep(0.1)
    raise AssertionError("timeout waiting for " + what + " state=" + json.dumps(state())[:400])


def tap_npc(n):
    tx, ty = NPC_POS[n]
    touch(tx * 16 + 8, ty * 16 + 4)
    wait_for(lambda s: s["mode"] == "dialogue" and s["npc"] == n, 30, "dialogue with " + n)
    time.sleep(0.3)


def say(n, idx):
    choice = state()["choices"][idx]
    x0, y0, x1, y1 = CHOICE_RECTS[idx]
    touch((x0 + x1) // 2, (y0 + y1) // 2)
    time.sleep(0.2)
    wait_for(lambda s: not s["thinking"], 90, "LLM reply")
    time.sleep(0.2)
    st = state()
    last = st["log"][-1] if st["log"] else {}
    line = {"npc": n, "choice": choice, "emotion": st["emotion"], "reply": st["text"],
            "next_choices": st["choices"], "latency_s": round(st["latencies"][-1], 2) if st["latencies"] else None,
            "source": last.get("source"), "choices_source": last.get("choices_source")}
    TRANSCRIPT.append(line)
    print(json.dumps(line))
    return st


def leave():
    key("Escape")
    wait_for(lambda s: s["mode"] == "overworld", 5, "leave")


def main():
    os.makedirs(OUT, exist_ok=True)
    post("/api/reset", {})
    time.sleep(0.4)
    st = state()
    assert st["mode"] == "title", st["mode"]
    assert st["llm"], "llama-server is not reachable"
    shot("1_title.png")
    key(" ")
    wait_for(lambda s: s["mode"] == "overworld", 5, "overworld")
    time.sleep(0.3)
    shot("2_overworld_herobrine.png")

    # Barnaby (villager)
    tap_npc("barnaby")
    say("barnaby", 0)
    say("barnaby", 2)
    shot("4_dialogue_villager_or_golem.png")
    leave()

    # Grim (iron golem)
    tap_npc("grim")
    say("grim", 0)
    say("grim", 2)
    leave()

    # Normal Steve: press him until his eyes glow (SHOCKED / ANGRY)
    tap_npc("normal_steve")
    say("normal_steve", 0)
    st = say("normal_steve", 1)
    tries = 0
    while st["emotion"] not in ("SHOCKED", "ANGRY") and tries < 3:
        st = say("normal_steve", 2)
        tries += 1
    assert st["emotion"] in ("SHOCKED", "ANGRY"), st["emotion"]
    shot("3_dialogue_normal_steve.png")
    leave()

    key("c")
    wait_for(lambda s: s["mode"] == "clues", 5, "clues")
    time.sleep(0.3)
    shot("5_clues_accuse.png")
    print("clues:", state()["clues"])

    # wrong accusation: Alex (row 2)
    touch(100, 148 + 2 * 18 + 8)
    wait_for(lambda s: s["mode"] == "confirm" and s["accuse_sel"] == "alex", 5, "confirm alex")
    touch(100, 156)
    st = wait_for(lambda s: s["mode"] == "ending", 5, "ending")
    print("accusation 1:", st["ending"])
    assert st["ending"]["win"] is False
    touch(160, 218)
    wait_for(lambda s: s["mode"] == "overworld", 5, "play again")

    # correct accusation: Normal Steve (row 4). Replay a bit so clues > 0 first.
    tap_npc("steve")
    say("steve", 0)
    say("steve", 1)
    leave()
    key("c")
    wait_for(lambda s: s["mode"] == "clues", 5, "clues")
    touch(100, 148 + 4 * 18 + 8)
    wait_for(lambda s: s["mode"] == "confirm" and s["accuse_sel"] == "normal_steve", 5, "confirm normal steve")
    touch(100, 156)
    st = wait_for(lambda s: s["mode"] == "ending", 5, "ending")
    print("accusation 2:", st["ending"])
    assert st["ending"]["win"] is True
    time.sleep(0.2)
    shot("6_ending_win.png")

    with open(os.path.join(OUT, "transcript.json"), "w") as f:
        json.dump(TRANSCRIPT, f, indent=2)
    lats = [t["latency_s"] for t in TRANSCRIPT if t["latency_s"]]
    print("LLM latencies:", lats, "avg", round(sum(lats) / len(lats), 2))
    print("E2E OK")


if __name__ == "__main__":
    main()
