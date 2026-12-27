<div align="center">

# Oakwood: Keep the Beacon Lit

**A 5-night Public Goods & Free-Rider game-theory puzzle on a Jetson Orin Nano Super, with live villager Dusk Pledges, Midnight Reactions, and Strategy Debriefs voiced by local Qwen2.5-3B on CUDA.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![AdmiralOS · Jetson Orin Nano](https://img.shields.io/badge/AdmiralOS-Jetson%20Orin%20Nano-76B900?logo=nvidia&logoColor=white)](https://docs.admrl.co/core-concepts/jetson-orin-cuda/)
[![GHCR arm64 CUDA](https://img.shields.io/badge/GHCR-arm64%20CUDA-2496ED?logo=docker&logoColor=white)](https://github.com/mohammedterryjack/oakwood-herobrine/pkgs/container/oakwood-herobrine)
[![Holiday Pi Bake Off](https://img.shields.io/badge/Holiday%20Pi%20Bake%20Off-Admiral-6f42c1)](https://admrl.co/holiday-pi-bake-off)

<p>
  <a href="https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4">
    <img src="docs/demo.gif" alt="Oakwood: Keep the Beacon Lit — animated gameplay preview showing Title, Dusk Pledges & Call Out, Midnight Reveal, and Master of Oakwood victory" width="800">
  </a>
</p>

**[▶ Watch the full 66 s HD gameplay demo (1280×720 MP4)](https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4)** · [Release `v1.0.0-bakeoff`](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff)

</div>

## Story & Objective

**The Story.** Midnight fog is closing in on the blocky frontier village of **Oakwood**, and the legend of **Herobrine** is watching from the treeline. Only the village's central **Torch Beacon** keeps the fog—and Herobrine—at bay. Each dusk for **5 nights**, you and 5 villagers (**Barnaby, Steve, Alex, Grim, and Normal Steve**) meet at the **Beacon Council** to secretly pitch in Emeralds to keep the fire burning. Every villager claims they'll do their part—but behind closed doors, some are free-riding, bluffing, or waiting to see who blinks first.

**The Objective.**

1. **Keep the Beacon lit:** Survive all **5 nights** without letting both **Beacon Wards** crack. If 0 Wards remain, the Beacon goes out and **Herobrine claims Oakwood**—everyone loses.
2. **Finish #1:** Outplay the council to end with the **most Emeralds** and earn the title ***Master of Oakwood***.
3. **Catch the free-riders:** Use a costly **Call Out (-1 💎)** to force a villager to pay **+2** tonight; if they were planning 0 or 1, they are a caught freeloader and lose their share of tonight's Beacon bonus. But don't go broke playing the town's martyr—paying the most doesn't win if someone else banks more.

---

## What it is

Herobrine's fog closes in on Oakwood every midnight. To keep the village safe, you and **5 villagers** (**Barnaby, Steve, Alex, Grim, and Normal Steve**) must fund **Oakwood's Torch Beacon** across **5 nights**.

Under the hood is a 100% deterministic **Public Goods / Free-Rider** game-theory engine in Python, paired with an **airtight local LLM layer** (**Qwen2.5-3B-Instruct Q4_K_M** on Jetson CUDA via `llama.cpp`):

- **Zero mechanical coupling:** Python computes every Emerald, contribution, signal tag, Ward crack, and rank deterministically. The LLM can never break the math or hallucinate game state.
- **Controlled Signal Generator (Dusk Pledges):** Before each night's secret vote, Python assigns each villager a strict signal tag from their hidden archetype + last night's tally, and one fast batched LLM call voices all 5 first-person pledges. You read their tone and compare their words against their past-night tally.
- **Live Midnight Reactions & Strategy Debrief:** When the secret contributions flip open, the LLM voices a sharp 1-line reaction to the exact numbers, and writes a grounded game-theory debrief at the end of the run. Every call has strict JSON schema + number validation and instant deterministic fallbacks.
- **Custom Dark-Fantasy Voxel Art & Dynamic Spooky Soundtrack:** Hand-tuned WebP voxel portraits for all 5 villagers, a Torch Beacon hero banner, and a Herobrine 0-Ward defeat reveal—paired with custom crossfading ambient loops (`dusk_loop` → `fog_loop` when a Ward cracks), event stings, zero-latency Web Audio micro-SFX, and a persistent HUD mute toggle.

Built for the [Holiday Pi Bake Off](https://admrl.co/holiday-pi-bake-off) and deployed as a Docker container on **NVIDIA Jetson Orin Nano Super** with **AdmiralOS**.

---

## Live Jetson Orin Nano CUDA Benchmarks (v8)

Verified live on the Jetson Orin Nano Super running `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` (`qwen2.5-3b-instruct-q4_k_m.gguf` on CUDA via AdmiralOS) across a full 5-night playthrough:

| Endpoint / Stage | Live Result | Latency (Jetson CUDA) |
|---|---|---|
| `GET /health` | `ok: true, llm: true` | instant |
| Batched Dusk Pledges (5 villagers / night) | **5/5 nights `source=llm`** (25/25 crisp first-person lines) | **2.77–3.39 s** (avg **3.14 s**) |
| Midnight Reveal Reactions | **5/5 nights `source=llm`** (0 hallucinated numbers) | **0.62–0.77 s** (avg **0.68 s**) |
| End-of-Game Strategy Debrief | **`source=llm`** (all 6 game stats matched exactly) | **< 2 s** |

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
4. **Call Out (-1 Emerald, Fehr–Gächter Punishment):** Before locking in your contribution, you may optionally spend **1 Emerald** to **Call Out** one villager, forcing them to pay **+2 Emeralds** tonight (capped at 4 and their wallet). If their own planned share was **0 or 1** (a caught freeloader), they **forfeit tonight's Beacon bonus**. Calling Out an honest contributor (planned 2+) only costs you the 1 Emerald.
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

Pure free-riding collapses the Beacon. Martyrdom saves Oakwood but finishes near the bottom. Blind Call Out spam is mediocre. Watching who paid 0 or 1, then Calling Out the richest of those villagers, both saves the Beacon and finishes 1st.

---

## Screenshots

| Title Screen — The Beacon Council | Night 2 Dusk — Spotting & Calling Out a Freeloader |
|---|---|
| ![Title Screen](docs/screenshots/1_title.png) | ![Dusk Council](docs/screenshots/2_dusk_council.png) |

| Night 2 Midnight Reveal — Forced +2 & Bonus Forfeited | End-of-Game — Master of Oakwood & Archetype Reveal |
|---|---|
| ![Midnight Reveal](docs/screenshots/3_midnight_reveal.png) | ![Ending Win](docs/screenshots/4_ending_win.png) |

| Mobile Phone View (390×844) | Live Deployment on AdmiralOS (Jetson Orin Nano) |
|---|---|
| <img src="docs/screenshots/5_phone_view.png" alt="Mobile view" width="260"> | ![AdmiralOS Running](docs/screenshots/6_admiral_running.png) |

---

## Architecture

AdmiralOS runs one `linux/arm64` Docker container on the Jetson Orin Nano. Inside it, Python's stdlib `ThreadingHTTPServer` owns the Public Goods engine, renders pixel-art villager portraits from `app/sprites.py` with Pillow, and calls the local `llama-server` (Qwen2.5-3B-Instruct on CUDA) for read-only voice lines.

<p align="center">
  <img src="docs/architecture.svg" alt="Oakwood architecture: AdmiralOS deploys the linux/arm64 container running the Python HTTP server, local llama.cpp CUDA server, and Pillow sprite renderer, serving the Beacon Council web UI" width="880">
</p>

---

## Deploy on AdmiralOS (Docker on Jetson)

The public `linux/arm64` CUDA Docker image already contains `llama-server` (SM 8.7), Qwen2.5-3B-Instruct Q4_K_M, and the game server:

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
| `GET` | `/favicon.ico` | Returns `204 No Content` |
| `GET` | `/sprite/<name>.png?scale=1..6&emotion=...` | Crisp pixel-art villager & Herobrine portraits |
| `GET` | `/api/state` | Full game state, pledges, tally, and LLM status |
| `GET` | `/health` | Health JSON: `ok`, `llm`, `model`, `uptime_s` |
| `POST` | `/api/new-game` (alias `/api/reset`) | `{"seed": 42, "start": true}` |
| `POST` | `/api/start` | Transition from title screen into Night 1 Dusk |
| `POST` | `/api/callout` | `{"target": "barnaby" | null}` |
| `POST` | `/api/contribute` | `{"amount": 0..4, "callout": optional}` (strict JSON int validation) |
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
│   ├── llm.py             Airtight local llama-server client (signals, reactions, debrief)
│   ├── sprites.py         Hand-crafted pixel-art villager portraits & Herobrine silhouette
│   └── static/index.html  Beacon Council UI + animated pixel-art Torch Beacon/Fog canvas
├── docs/
│   ├── architecture.svg   Container & runtime architecture diagram
│   ├── demo.gif           16 s animated gameplay preview
│   └── screenshots/       Title, Dusk Council, Midnight Reveal, Victory, Mobile, AdmiralOS
├── scripts/
│   └── entrypoint.sh      Starts llama-server and app/server.py
├── tests/
│   └── test_oakwood.py    Unit, LLM validator, HTTP API, and 1,000-seed public-info simulation tests
├── Dockerfile.jetson      Jetson Orin Nano CUDA Docker build for AdmiralOS
└── LICENSE                MIT
```

## License

MIT. See [LICENSE](LICENSE).
