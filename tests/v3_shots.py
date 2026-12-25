#!/usr/bin/env python3
"""Capture the v3 screenshots with richer notebook state (sightings included)."""
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v3_test as T


def claims_round(skip=()):
    for n in T.NPCS:
        if n in skip:
            continue
        T.tap_npc(n)
        T.say(0)
        T.leave()


def sightings(order):
    for n in order:
        st = T.state()
        if any("saw" in c for c in st["contradictions"]) or st["left"] <= 1:
            return
        if n in st["known_seen"]:
            continue
        T.tap_npc(n)
        T.say(0)
        T.leave()


def main():
    # ---- seed 1 (culprit Steve)
    st = T.new_game(1)
    print("seed 1 culprit", st["debug_culprit"])
    T.shot("v3_overworld_day.png")
    claims_round()
    st = T.state()
    print("after claims", st["left"], st["phase"], st["known_claim"])
    T.tap_omen("pyramid")
    print("inspect at", T.state()["phase"], T.state()["inspect"])
    T.shot("v3_overworld_dusk.png")
    T.close_inspect()
    sightings(["grim", "alex", "normal_steve"])
    st = T.state()
    print("seen", st["known_seen"], "contra", st["contradictions"], st["left"], st["phase"])
    culprit = st["debug_culprit"]
    T.tap_npc(culprit)
    st = T.say(1)
    print("confront", st["emotion"], st["glow"], st["text"])
    T.shot("v3_dialogue_confront.png")
    T.leave()
    st = T.state()
    print("after confront mode", st["mode"], st["left"])
    if st["mode"] != "clues":
        T.notebook()
    print("notebook contra", T.state()["contradictions"])
    T.shot("v3_notebook_clues.png")
    st = T.accuse(culprit)
    print("ending", st["ending"]["win"], st["ending"]["left"])
    T.shot("v3_ending_win.png")
    T.touch(160, 222)

    # ---- seed 2 (culprit Barnaby)
    st = T.new_game(2)
    print("seed 2 culprit", st["debug_culprit"])
    claims_round()
    T.tap_omen("tunnel")
    print("inspect", T.state()["phase"], T.state()["inspect"])
    T.close_inspect()
    sightings(["alex", "grim", "normal_steve", "steve"])
    st = T.state()
    print("seed2 seen", st["known_seen"], "contra", st["contradictions"], st["left"], st["phase"])
    T.notebook()
    T.shot("v3_notebook_clues_seed2.png")
    wrong = next(n for n in T.NPCS if n != st["debug_culprit"])
    st = T.accuse(wrong)
    print("wrong ending", st["ending"]["win"], st["ending"]["culprit"])
    T.shot("v3_ending_lose.png")
    with open(os.path.join(T.OUT, "v3_transcript.json"), "w") as f:
        json.dump(T.TRANSCRIPT, f, indent=2)
    lats = [t["latency_s"] for t in T.TRANSCRIPT if t["latency_s"]]
    print("avg latency", round(sum(lats) / len(lats), 2), "sources",
          {s: sum(1 for t in T.TRANSCRIPT if t["source"] == s) for s in ("llm", "fallback")})
    print("SHOTS OK")


if __name__ == "__main__":
    main()
