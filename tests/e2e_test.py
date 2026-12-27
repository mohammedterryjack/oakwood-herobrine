#!/usr/bin/env python3
"""End-to-end smoke test for Oakwood: Herobrine? (procedural v3 mystery).

Talks to the running server (default http://127.0.0.1:8091) through the same
touch/key API the browser and Nextion use, plays real LLM turns, checks that a
wrong accusation loses and the correct accusation wins, and saves 2x
nearest-neighbour screenshots to tests/samples/.

    python3 tests/e2e_test.py [seed]        # default seed 1

For the full mechanics sweep across several seeds use tests/v3_test.py.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v3_test as T  # noqa: E402

NPCS = T.NPCS


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    os.makedirs(T.OUT, exist_ok=True)
    T.post("/api/reset", {"seed": seed})
    time.sleep(0.4)
    st = T.state()
    assert st["mode"] == "title", st["mode"]
    assert st["llm"], "llama-server is not reachable"
    T.shot("1_title.png")
    culprit = T.culprit_for(seed)
    innocent = next(n for n in NPCS if n != culprit)
    print(f"seed {seed}: culprit={culprit}")

    T.key(" ")
    T.wait_for(lambda s: s["mode"] == "overworld", 5, "overworld")
    time.sleep(0.3)
    T.shot("2_overworld_herobrine.png")

    # Free omen inspection
    T.tap_omen("tunnel")
    assert T.state()["left"] == 8, "inspecting must be free"
    T.close_inspect()

    # Charm two villagers so the notebook has alibis
    for n in NPCS[:2]:
        T.tap_npc(n)
        T.say(0)
        T.leave()
    T.shot("4_dialogue_villager_or_golem.png")

    # Press the culprit: eyes glow white
    T.tap_npc(culprit)
    st = T.say(1)
    assert st["glow"] is True, "pressing the culprit should make the eyes glow"
    T.shot("3_dialogue_normal_steve.png")
    T.leave()

    T.notebook()
    T.shot("5_clues_accuse.png")
    print("contradictions:", T.state()["contradictions"])

    # Wrong accusation loses
    st = T.accuse(innocent)
    print("wrong accusation:", json.dumps(st["ending"]))
    assert st["ending"]["win"] is False
    T.touch(160, 222)
    T.wait_for(lambda s: s["mode"] == "overworld", 5, "play again")

    # Correct accusation wins (same seed again)
    T.new_game(seed)
    T.tap_npc(culprit)
    T.say(0)
    T.leave()
    st = T.accuse(culprit)
    print("correct accusation:", json.dumps(st["ending"]))
    assert st["ending"]["win"] is True
    time.sleep(0.2)
    T.shot("6_ending_win.png")

    with open(os.path.join(T.OUT, "transcript.json"), "w") as f:
        json.dump(T.TRANSCRIPT, f, indent=2)
    lats = [t["latency_s"] for t in T.TRANSCRIPT if t["latency_s"]]
    print("LLM latencies:", lats, "avg", round(sum(lats) / max(1, len(lats)), 2))
    print("E2E OK")


if __name__ == "__main__":
    main()
