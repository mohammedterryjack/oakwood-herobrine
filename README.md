<div align="center">

# Oakwood: Keep the Beacon Lit

**A 5-night Public Goods & Free-Rider game-theory puzzle on a Jetson Orin Nano Super, with live villager Dusk Pledges, Midnight Reactions, and Strategy Debriefs voiced by local Qwen2.5-3B on CUDA.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![AdmiralOS · Jetson Orin Nano](https://img.shields.io/badge/AdmiralOS-Jetson%20Orin%20Nano-76B900?logo=nvidia&logoColor=white)](https://docs.admrl.co/core-concepts/jetson-orin-cuda/)
[![GHCR arm64 CUDA](https://img.shields.io/badge/GHCR-arm64%20CUDA-2496ED?logo=docker&logoColor=white)](https://github.com/mohammedterryjack/oakwood-herobrine/pkgs/container/oakwood-herobrine)
[![Holiday Pi Bake Off](https://img.shields.io/badge/Holiday%20Pi%20Bake%20Off-Admiral-6f42c1)](https://admrl.co/holiday-pi-bake-off)

</div>

---

## What it is

Herobrine's fog closes in on Oakwood every midnight. To keep the village safe, you and **5 villagers** (**Barnaby, Steve, Alex, Grim, and Normal Steve**) must fund **Oakwood's Torch Beacon** across **5 nights**.

Under the hood is a 100% deterministic **Public Goods / Free-Rider** game-theory engine in Python, paired with an **airtight local LLM layer** (**Qwen2.5-3B-Instruct Q4_K_M** on Jetson CUDA via `llama.cpp`):

- **Zero mechanical coupling:** Python computes every Emerald, contribution, signal tag, Ward crack, and rank deterministically. The LLM can never break the math or hallucinate game state.
- **#1 Controlled Signal Generator (Dusk Pledges):** Before each night's secret vote, Python assigns each villager a strict signal tag from their hidden archetype + last night's tally, and one fast batched LLM call voices all 5 in-character pledges. You read their tone and compare their words against their past-night tally.
- **#3 Live Midnight Reactions & Strategy Debrief:** When the secret contributions flip open, the LLM voices a sharp 1-line reaction to the exact numbers, and writes a 2-sentence game-theory debrief at the end of the run. Every call has strict JSON schema validation and instant deterministic fallbacks.

Built for the [Holiday Pi Bake Off](https://admrl.co/holiday-pi-bake-off) and deployed on **AdmiralOS**.

---

## Rules & Game Theory

1. **Income & Secret Contributions:** Everyone starts Night 1 with **3 Emeralds** and receives **+3 Emeralds** each subsequent night. Each night, all 6 players secretly contribute **0–4 Emeralds** to the Beacon.
2. **Threshold = 11 Emeralds:**
   - **Total >= 11:** The Beacon stays bright, Herobrine's fog retreats, and the pot pays a **1.5× public-goods return** split evenly across all 6 players (`floor(total * 1.5 / 6) = total // 4`).
   - **Total < 11:** No bonus payout, and **1 of 2 Beacon Wards cracks** (darkening town and bringing Herobrine's glowing white eyes closer). At **0 Wards**, Herobrine claims Oakwood and **everyone loses immediately**.
3. **5 Hidden Villager Archetypes** (shuffled 1-to-1 each game, revealed at the end):
   - **Cooperator:** Loyal to the Beacon; reliably gives 2–3 Emeralds (4 in a crisis).
   - **Conditional Cooperator (Copycat):** Starts hopeful, then mirrors last night's group average.
   - **Free-Rider:** Pays 0–1 unless Called Out tonight or shamed last night.
   - **Bluffer:** Boasts loudly (`empty_boast`) while paying 0–1.
   - **Cautious:** Pays 2–3 when Oakwood feels safe, but hoards if anyone paid 0 last night or a Ward cracked.
4. **Call Out (-1 Emerald, Altruistic Punishment):** Before locking in your contribution, you may optionally spend **1 Emerald** to **Call Out** one villager, forcing them to pay **+2 Emeralds** tonight (capped at 4 and their wallet). **Call Out (-1 💎): forces +2 tonight; caught freeloaders forfeit tonight's bonus!** A caught freeloader is a Called Out villager whose own planned contribution was 0 or 1. Calling Out an honest contributor (planned 2+) only costs you the 1 Emerald.
5. **Win Condition:** Survive all 5 nights with at least 1 Ward intact and rank against the 5 villagers by final Emeralds (**1st = Master of Oakwood**, **2nd–3rd = Beacon Keeper**, **4th–6th = Survivor**).

### 1,000-Seed Public-Info Strategy Simulation

Verified in `tests/test_oakwood.py` across 1,000 deterministic seeds. The smart policy reads **only public history** (past contributions, wards, wallets, and night). It never reads hidden signal tags or archetypes.

| Player Strategy | Survival Rate | 1st Place (Gold) | Top 3 (Gold/Silver) | Avg Final Emeralds |
|---|---:|---:|---:|---:|
| **Always Free-Ride (0)** | 0.0% (0/1000) | 0.0% | 0.0% | 6.00 |
| **Parasitic Free-Rider (2 on N1, then 0)** | 0.0% (0/1000) | 0.0% | 0.0% | 9.32 |
| **Late Betrayer (2 on N1–N3, then 0)** | 0.0% (0/1000) | 0.0% | 0.0% | 7.07 |
| **Always Martyr (3–4)** | 100.0% (1000/1000) | 0.0% | 0.0% | 9.42 |
| **Call-Out Spammer (random target + pay 1)** | 31.9% (319/1000) | 3.7% | 30.7% | 9.68 |
| **Smart Public-Info Cooperator + Targeted Call Out** | **100.0% (1000/1000)** | **70.6%** | **89.4%** | **16.95** |

Pure free-riding collapses the Beacon. Martyrdom saves Oakwood but finishes near the bottom. Blind Call Out spam is mediocre. Watching who paid 0 or 1, then Calling Out the richest of those villagers, both saves the Beacon and can finish 1st. The smart line pays 2 on nights 1–2, then 1 on nights 3–5, raises to 3 if a Ward is already cracked, and skips the costly Call Out on night 5.


---

## Architecture

AdmiralOS runs one `linux/arm64` container. Inside it, Python's stdlib `ThreadingHTTPServer` owns the Public Goods engine, renders pixel-art villager portraits from `app/sprites.py` with Pillow, and calls the local `llama-server` (Qwen2.5-3B-Instruct on CUDA) for read-only voice lines.

<p align="center">
  <img src="docs/architecture.svg" alt="Oakwood architecture: AdmiralOS deploys the linux/arm64 container running the Python HTTP server, local llama.cpp CUDA server, and Pillow sprite renderer, serving the Beacon Council web UI" width="880">
</p>

---

## Deploy on AdmiralOS

The public `linux/arm64` CUDA image already contains `llama-server` (SM 8.7), Qwen2.5-3B-Instruct Q4_K_M, and the game server:

```
ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
```

| Field | Value | Why |
|---|---|---|
| Image | `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` | Public `linux/arm64` CUDA image |
| Desired state | `RUNNING` | Start the game after rollout |
| Device isolation (`isolateDevices`) | `false` | Required so AdmiralOS injects the Jetson CUDA driver |
| Published ports | `8091` / `tcp` | Beacon Council UI and JSON API |
| Command | empty | Uses `scripts/entrypoint.sh` to start `llama-server` + `app/server.py` |

Open `http://<jetson-ip>:8091` from any phone or computer on the same network. Do not publish port `8092` (internal `llama-server`).

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET`, `HEAD` | `/` | Beacon Council web UI (phone & desktop friendly) |
| `GET` | `/sprite/<name>.png?scale=1..6&emotion=...` | Crisp pixel-art villager & Herobrine portraits |
| `GET` | `/api/state` | Full game state, pledges, tally, and LLM status |
| `GET` | `/health` | Health JSON: `ok`, `llm`, `model`, `uptime_s` |
| `POST` | `/api/new-game` (alias `/api/reset`) | `{"seed": 42, "start": true}` |
| `POST` | `/api/start` | Transition from title screen into Night 1 Dusk |
| `POST` | `/api/callout` | `{"target": "barnaby" | null}` |
| `POST` | `/api/contribute` | `{"amount": 0..4, "callout": optional}` |
| `POST` | `/api/next-night` | Advance from Midnight Reveal to next night or Game Over |

---

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Uses only Python's standard library plus Pillow (no running LLM or GPU required).

## Project structure

```
.
├── app/
│   ├── server.py          Stdlib HTTP server, async LLM upgrade, sprite endpoint, /health
│   ├── game.py            Deterministic Public Goods / Free-Rider engine & strategy profiles
│   ├── llm.py             Airtight local llama-server client (#1 signals, #3 reactions/debrief)
│   ├── sprites.py         Hand-crafted pixel-art villager portraits & Herobrine silhouette
│   └── static/index.html  Beacon Council UI + animated pixel-art Torch Beacon/Fog canvas
├── docs/
│   └── architecture.svg   Container & runtime architecture diagram
├── scripts/
│   └── entrypoint.sh      Starts llama-server and app/server.py
├── tests/
│   └── test_oakwood.py    Unit, LLM validator, HTTP API, and 1,000-seed public-info simulation tests
├── Dockerfile             Multi-arch CPU build (Pi 5 / amd64)
├── Dockerfile.jetson      Jetson Orin Nano CUDA build for AdmiralOS
└── LICENSE                MIT
```

## License

MIT. See [LICENSE](LICENSE).
