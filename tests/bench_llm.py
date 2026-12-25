#!/usr/bin/env python3
"""Benchmark 1.5B vs 3B for Oakwood dialogue: latency, reply quality, LLM-written choices.

Usage: python3 tests/bench_llm.py   (expects 1.5B on :8092 and 3B on :8093)
Writes tests/samples/bench_llm.json
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import llm  # noqa: E402

MODELS = {"1.5B": "http://127.0.0.1:8092", "3B": "http://127.0.0.1:8093"}
SCRIPT = [
    ("barnaby", "Seen anything strange, Barnaby?"),
    ("barnaby", "Who paid you in dirt?"),
    ("steve", "What did you see last night?"),
    ("steve", "Why are you so jumpy?"),
    ("alex", "What do you make of the tunnel?"),
    ("alex", "What tool dug the tunnel?"),
    ("grim", "Did you see anyone sneaking?"),
    ("normal_steve", "Are you Herobrine?"),
    ("normal_steve", "Why the sunglasses at night?"),
    ("normal_steve", "Own a wooden pickaxe?"),
]


def run(url, llm_choices):
    llm.LLAMA_URL = url
    llm.LLM_CHOICES = llm_choices
    llm.USED = {n: set() for n in llm.POOLS}
    mem = {}
    rows = []
    # warm-up (loads caches)
    llm.npc_turn("steve", "Hello Steve", [], [], 0)
    for npc, q in SCRIPT:
        m = mem.setdefault(npc, [])
        t0 = time.time()
        r = llm.npc_turn(npc, q, list(m), [], len(m) + 1)
        dt = time.time() - t0
        m.append((q, r["reply"]))
        rows.append({"npc": npc, "choice": q, "emotion": r["emotion"], "reply": r["reply"],
                     "choices": r["choices"], "latency": round(dt, 2), "source": r["source"],
                     "choices_source": r.get("choices_source"), "raw": r.get("llm_choices_raw")})
    return rows


def main():
    out = {}
    for name, url in MODELS.items():
        llm.LLAMA_URL = url
        if not llm.llm_alive():
            print("skip", name, "not running at", url)
            continue
        for mode in (False, True):
            key = f"{name}_{'llmchoices' if mode else 'curated'}"
            rows = run(url, mode)
            out[key] = rows
            lats = [r["latency"] for r in rows]
            print(f"== {key}: avg {sum(lats)/len(lats):.2f}s  min {min(lats)}  max {max(lats)}")
            for r in rows:
                extra = f" [{r['choices_source']}]" if mode else ""
                print(f"  {r['latency']:5.2f}s {r['npc']:12s} | {r['choice']} => {r['emotion']}: {r['reply']}")
                print(f"         choices{extra}: {r['choices']}" + (f"  raw={r['raw']}" if mode else ""))
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples", "bench_llm.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=2)
    print("saved", path)


if __name__ == "__main__":
    main()
