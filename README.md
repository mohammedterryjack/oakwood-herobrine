<div align="center">

# Oakwood: Keep the Beacon Lit

**A 6-level, 5-night Public Goods & Free-Rider game-theory puzzle that runs entirely on a Jetson Orin Nano Super.**
**Play as Steve or Alex, read live villager pledges voiced by local Qwen2.5-3B on CUDA, catch the free-riders, and unlock your way from a 3-player council up to The Warden.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![AdmiralOS · Jetson Orin Nano](https://img.shields.io/badge/AdmiralOS-Jetson%20Orin%20Nano-76B900?logo=nvidia&logoColor=white)](https://docs.admrl.co/core-concepts/jetson-orin-cuda/)
[![GHCR arm64 CUDA](https://img.shields.io/badge/GHCR-arm64%20CUDA-2496ED?logo=docker&logoColor=white)](https://github.com/mohammedterryjack/oakwood-herobrine/pkgs/container/oakwood-herobrine)
[![Holiday Pi Bake Off](https://img.shields.io/badge/Holiday%20Pi%20Bake%20Off-Admiral-6f42c1)](https://admrl.co/holiday-pi-bake-off)

<p>
  <a href="https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4">
    <img src="docs/demo.gif" alt="Oakwood gameplay preview: Steve or Alex picker with Lv 1 open and Lv 2–6 locked, a 0-Ward Herobrine defeat, a Challenge win and a draw loss, the Dawn victory that unlocks Lv 2, and the Lv 6 Warden council" width="800">
  </a>
</p>

**[▶ Watch the full 92 s HD gameplay demo (1280×720 MP4 with sound)](https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4)** · [Release v1.0.0-bakeoff](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff)

</div>

---

## Story & Objective

**Story.** Midnight fog is closing in on the blocky frontier village of **Oakwood**, and **Herobrine** is watching from the treeline. Only the village **Torch Beacon** keeps the fog — and Herobrine — away. You play as **Steve** or **Alex** at the **Beacon Council**. For **5 nights**, everyone secretly pitches in Emeralds to keep the fire burning. Every villager *says* they'll do their part, but some are free-riding, bluffing, or waiting to see who blinks first.

**Objective.**

| | Goal |
|---|---|
| 🔥 | **Keep the Beacon lit** for all 5 nights. If both Beacon Wards crack, Herobrine wins and everyone loses. |
| 💎 | **Finish #1** with the most Emeralds to earn the title *Master of Oakwood*. |
| ⚔️ | **Challenge free-riders** with a free wager — but only when you gave strictly more than them. |
| 🔓 | **Climb the ladder**: beat a level to unlock the next, from Lv 1 up to Lv 6. |

---

## The Core Dilemma

- 🕯️ **Save the Beacon together.** This is a **Public Goods / Free-Rider** game: if the council's combined pledge misses the Beacon goal, a Ward cracks — and at **0 Wards, Herobrine claims Oakwood and everyone loses**.
- 🪙 **But generosity gets exploited.** Dump all your Emeralds every night and the hidden **Free-Riders** and **Bluffers** coast to Dawn with fuller pockets than you, while **Copycats** mirror whoever drags the group down.
- ⚖️ **The Challenge is a wager, and it cuts both ways.** Challenging is **free**, but it stakes your Emeralds against theirs. If you gave **strictly more** than the villager you challenged, they pay you the amount **you** gave. If they gave more **or you tied**, you pay them the amount **they** gave. So a Challenge only pays off when you were generous *and* read the freeloader right.
- 🏆 **Winning means juggling three things:** keep the Beacon alive, read each villager's pledges against what they actually paid, and still finish with the most Emeralds by Dawn.

---

## How to Play

1. **Dusk pledges.** Each night the villagers make a short first-person pledge. Read their tone, then secretly **pledge 0–4 💎**.
2. **Challenge (free, optional).** Suspect a freeloader? Tap **⚔️ Challenge** on one villager before you submit. Only you can start a Challenge; villagers never challenge anyone.
3. **Midnight Reveal.** Every pledge is flipped open, and any Challenge is settled (see Rules in Detail). If the council reached the Beacon goal, everyone shares a **1.5× bonus**. If not, **1 of 2 Wards cracks**.
4. **Dawn or defeat.** Survive all 5 nights with at least 1 Ward → **Dawn victory**, and the next level unlocks. Lose both Wards → **0-Ward defeat**, and Herobrine claims Oakwood.

---

## Choose Steve or Alex & Climb the Unlockable Ladder

- **Avatar:** pick **Steve** or **Alex** on the title screen. Your choice is remembered between runs.
- **Unlocking:** only **Lv 1** is open at first. **Beating Lv N unlocks Lv N+1.** Locked levels show a 🔒 and can't be started; beaten levels get a ✓ and can be replayed. Progress is saved in your browser.
- **Difficulty:** each level adds one new AI character, and no character type repeats. Hidden roles are shuffled across the cast every run and revealed at the end.

| Level | Council | Players | Beacon goal | New challenger | Unlocked by |
|---|---|---:|---:|---|---|
| **Lv 1** · Village Gate | You + Barnaby, Otto | 3 | 5+ | **Barnaby** (Villager) & **Otto** (Wandering Trader with llama) | Open from the start |
| **Lv 2** · Potion Watch | + Vesper | 4 | 8+ | **Vesper** (Witch) | Beat Lv 1 |
| **Lv 3** · Raider Council | + Grim | 5 | 9+ | **Grim** (Pillager) | Beat Lv 2 |
| **Lv 4** · Iron Bastion | + Bouldor | 6 | 10+ | **Bouldor** (Iron Golem) | Beat Lv 3 |
| **Lv 5** · Nether Pact | + Bram | 7 | 14+ | **Bram** (Piglin) | Beat Lv 4 |
| **Lv 6** · Deep Dark | + The Warden | 8 | 17+ | **The Warden** | Beat Lv 5 |

---

## Why It's Interesting: Local Edge AI on the Jetson

Everything runs **100% locally** on the **Jetson Orin Nano Super** GPU. There is no cloud API: **Qwen2.5-3B-Instruct Q4_K_M** runs on CUDA through `llama.cpp` inside one Docker container managed by **AdmiralOS**.

- **Airtight split between game and LLM.** A deterministic Python engine owns every Emerald, contribution, Ward, and rank. The LLM only *voices* the villagers, so it can never change or hallucinate the game math.
- **Controlled Dusk pledges.** Python picks a signal tag for each villager from its hidden role and last night's tally. **One batched LLM call** then voices every villager's pledge.
- **Midnight reactions & strategy debrief.** The LLM reacts in one line to the revealed numbers and writes a short end-of-game debrief. Every reply is checked against a strict JSON schema and the real numbers, with instant hand-written fallbacks.
- **Animated Thinking… indicator.** While the local model is responding, waiting villagers show an animated `Thinking…` badge.
- **Full sound.** A spooky dusk loop crossfades to a fog loop when a Ward cracks. Event stings and SFX cover pledges, Challenges, Challenge wins and losses, the Beacon holding, Ward cracks, the Herobrine defeat, and victory. If an audio file can't play, Web Audio fallbacks kick in, and the mute toggle is remembered.
- **Game theory you can see.** A 1,000-seed simulation shows that pure free-riding always loses, always paying the most never wins, and reading public history to Challenge free-riders while giving more than them wins most often (tables below).

### Live Jetson Orin Nano CUDA Benchmarks

Measured on the Jetson Orin Nano Super running `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` through AdmiralOS, over a full 5-night playthrough on the 6-player council:

| Stage | Live result | Latency (Jetson CUDA) |
|---|---|---|
| `GET /health` | `ok: true, llm: true` | instant |
| Batched Dusk Pledges | 5/5 nights `source=llm` | 2.77–3.39 s (avg 3.14 s) |
| Midnight Reveal reactions | 5/5 nights `source=llm`, 0 wrong numbers | 0.62–0.77 s (avg 0.68 s) |
| End-of-game Strategy Debrief | `source=llm`, all stats matched | < 2 s |

---

## Rules in Detail

1. **Income:** everyone starts with **3 💎** and gets **+3 💎** each new night. Each night every player secretly pledges **0–4 💎**.
2. **Beacon goal:** the goal depends on the level (see the ladder). If the total meets it, the pot pays a **1.5×** bonus split evenly. If not, **1 Ward cracks**; at **0 Wards** everyone loses.
3. **Hidden roles** (shuffled every run):
   - **Cooperator:** reliably gives 2–3 (4 in a crisis).
   - **Copycat:** mirrors last night's group average.
   - **Free-Rider:** pays 0–1, and chips in 1 the night after losing a Challenge.
   - **Bluffer:** boasts loudly while paying 0–1.
   - **Cautious:** pays 2–3 when safe, hoards after a 0 or a cracked Ward.
4. **Challenge:** free to declare, and only you can declare one (at most one villager per night). It is settled at the Midnight Reveal, after everyone has paid their pledge into the Beacon:
   - **You gave strictly more:** you **win**. They pay you the amount **you** gave, from their wallet.
   - **They gave more, or it is a draw:** you **lose**. You pay them the amount **they** gave, from your wallet.
   - Payouts are capped at the loser's remaining wallet, so nobody goes below 0 💎. A Challenge never changes what anyone put into the Beacon.
5. **Ranking:** survivors are ranked by final Emeralds. **1st = Master of Oakwood.**

### 100-Seed Strategy Simulation per Level (player-only Challenge)

Each strategy plays 100 seeded games on every level. The smart policy reads **only public history** (last night's contributions) and never sees hidden roles. Each cell shows the share of games that reached Dawn and the share that finished **1st**.

| Level (Beacon goal) | Hoarder: give 0 | Passive: give 3, no Challenge | Reckless: Challenge last night's top giver, give 2 | Smart: Challenge last night's 0–1 giver, give 3 |
|---|---|---|---|---|
| **Lv 1** (5+) | 0% survive · 100% Herobrine | 100% survive · 0% 1st · always #2 | 100% survive · 0% 1st · always #3 | **100% survive · 100% 1st** |
| **Lv 2** (8+) | 0% survive · 100% Herobrine | 100% survive · 0% 1st · always #2 | 100% survive · 0% 1st · always #4 | **100% survive · 100% 1st** |
| **Lv 3** (9+) | 0% survive · 100% Herobrine | 100% survive · 0% 1st · #3–4 | 0% survive · 100% Herobrine | **100% survive · 100% 1st** |
| **Lv 4** (10+) | 0% survive · 100% Herobrine | 78% survive · 0% 1st · #5–6 | 2% survive · 0% 1st | **100% survive · 87% 1st** |
| **Lv 5** (14+) | 0% survive · 100% Herobrine | 64% survive · 0% 1st · always #4 | 0% survive · 100% Herobrine | **91% survive · 74% 1st** |
| **Lv 6** (17+) | 0% survive · 100% Herobrine | 100% survive · 0% 1st · always #4 | 82% survive · 0% 1st · mostly #8 | **100% survive · 87% 1st** |

Hoarding always lets Herobrine win. Passive giving usually keeps the Beacon lit, but the Free-Rider (and on later levels the Bluffer) coasts ahead of you. Challenging carelessly, or tying, drains your wallet. Reading the pledges and past contributions, then challenging a freeloader while giving strictly more, is what wins.

**Balance tweak:** because a Challenge no longer adds a forced +2 to the Beacon, the **Lv 4 goal moved from 11 to 10**. At 11, passive giving never survived and smart play survived only 22% of games. The other goals are unchanged.

---

## Screenshots

| Title — Steve or Alex · Lv 1 open, Lv 2–6 locked 🔒 | Lv 1 Council — Barnaby & Otto |
|---|---|
| ![Title screen with Steve and Alex picker, Lv 1 unlocked and Lv 2 to Lv 6 locked](docs/screenshots/1_title.png) | ![Lv 1 council with Barnaby the Villager and Otto the Wandering Trader](docs/screenshots/2_lv1_council.png) |

| 0-Ward Defeat — Herobrine Wins | Dawn Victory — Lv 2 Unlocked! · Next: Lv 2 → |
|---|---|
| ![Herobrine defeat banner after both Beacon Wards crack](docs/screenshots/3_herobrine_loss.png) | ![Dawn victory on Lv 1 showing Lv 2 Unlocked and the Next: Lv 2 button](docs/screenshots/4_dawn_victory.png) |

| Lv 6 Council — 8 players, including The Warden | Phone View (390×844) |
|---|---|
| ![Lv 6 council with Barnaby, Otto, Vesper, Grim, Bouldor, Bram and The Warden](docs/screenshots/5_lv6_council.png) | <img src="docs/screenshots/6_phone_view.png" alt="Phone title screen with Steve and Alex picker and locked Lv 2 to Lv 6" width="260"> |

| Challenge at Dusk — free to declare | Challenge WON — 3 vs 0 · +3 💎 |
|---|---|
| ![Lv 1 Dusk with Barnaby challenged](docs/screenshots/7_challenge_dusk.png) | ![Midnight Reveal showing Challenge WON vs Barnaby 3 vs 0 plus 3 Emeralds](docs/screenshots/8_challenge_won.png) |

| Challenge LOST on a draw — 3 vs 3 · −3 💎 | |
|---|---|
| ![Midnight Reveal showing Challenge LOST vs Otto on a 3 vs 3 draw, minus 3 Emeralds](docs/screenshots/9_challenge_draw_lost.png) | |

---

## Architecture

AdmiralOS runs one `linux/arm64` Docker container on the Jetson Orin Nano. Inside it, Python's stdlib `ThreadingHTTPServer` owns the Public Goods engine, serves the voxel portraits, and calls the local `llama-server` (Qwen2.5-3B-Instruct on CUDA) for read-only voice lines.

<p align="center">
  <img src="docs/architecture.svg" alt="Oakwood architecture: AdmiralOS deploys the linux/arm64 container running the Python HTTP server, local llama.cpp CUDA server, and Pillow sprite renderer, serving the Beacon Council web UI" width="880">
</p>

---

## Replicate on Jetson with AdmiralOS (Docker)

The public `linux/arm64` CUDA image already contains `llama-server` (SM 8.7), Qwen2.5-3B-Instruct Q4_K_M, and the game server:

`~
ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
`~

**1. Create the workload in AdmiralOS** with these settings:

| Field | Value | Why |
|---|---|---|
| Image | `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` | Public `linux/arm64` CUDA image |
| Desired state | `RUNNING` | Start the game after rollout |
| Device isolation (`isolateDevices`) | `false` | Lets AdmiralOS inject the Jetson CUDA driver |
| Published ports | `8091` / `tcp` | Beacon Council UI and JSON API |
| Command | empty | `scripts/entrypoint.sh` starts `llama-server` + `app/server.py` |

**2. Check health:**

`~bash
curl http://<jetson-ip>:8091/health
# {"ok": true, "llm": true, ...}
`~

**3. Play:** open `http://<jetson-ip>:8091` from any phone or computer on the same network. Do not publish port `8092` (internal `llama-server`).

**Or run it with Docker directly on the Jetson:**

`~bash
docker run -d --name oakwood-herobrine --runtime nvidia \
  -p 8091:8091 ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
`~

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET`, `HEAD` | `/` | Beacon Council web UI (phone & desktop friendly) |
| `GET` | `/favicon.ico` | Returns `204 No Content` |
| `GET` | `/img/<name>.webp` | Voxel portraits, banner, and Herobrine defeat art |
| `GET` | `/audio/<name>.mp3` | Soundtrack loops and event stings |
| `GET` | `/sprite/<name>.png?scale=1..6&emotion=...` | Pixel-art fallback portraits |
| `GET` | `/api/state` | Full game state, pledges, tally, and LLM status |
| `GET` | `/health` | Health JSON: `ok`, `llm`, `model`, `uptime_s` |
| `POST` | `/api/new-game` (alias `/api/reset`) | `{"seed": 42, "start": true, "level": 1, "avatar": "steve"}` |
| `POST` | `/api/config` | Set `level` (1–6) and/or `avatar` (`steve` or `alex`) on the title screen |
| `POST` | `/api/start` | Move from the title screen into Night 1 Dusk |
| `POST` | `/api/challenge` (legacy alias `/api/callout`) | `{"target": "barnaby"}` or `{"target": null}` to toggle tonight's Challenge |
| `POST` | `/api/contribute` | `{"amount": 0..4, "challenge": optional}` (legacy alias `callout`; strict JSON int validation) |
| `POST` | `/api/next-night` | Move from the Midnight Reveal to the next night or Game Over |

Level unlocking is tracked per browser in `localStorage`; the JSON API itself accepts any level from 1 to 6.

---

## Tests

`~bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
`~

Uses only Python's standard library plus Pillow (no running LLM or GPU required).

## Project structure

`~
.
├── app/
│   ├── server.py          Stdlib HTTP server, async LLM upgrade, sprite endpoint, /health
│   ├── game.py            Deterministic 6-level Public Goods / Free-Rider engine & strategy profiles
│   ├── llm.py             Airtight local llama-server client (signals, reactions, debrief)
│   ├── sprites.py         Pixel-art fallback portraits & Herobrine silhouette
│   └── static/            Minimalist UI (Steve/Alex picker, unlockable Lv 1–6 ladder, Thinking…), voxel art, soundtrack & SFX
├── docs/
│   ├── architecture.svg   Container & runtime architecture diagram
│   ├── demo.gif           Animated gameplay preview
│   └── screenshots/       Title & unlock ladder, Lv 1 council, Herobrine defeat, Dawn unlock, Lv 6 Warden, phone
├── scripts/
│   └── entrypoint.sh      Starts llama-server and app/server.py
├── tests/
│   └── test_oakwood.py    Unit, Challenge wager, LLM validator, HTTP API, UI, and 100-seed per-level simulation tests
├── Dockerfile.jetson      Jetson Orin Nano CUDA Docker build for AdmiralOS
└── LICENSE                MIT
`~

## License

MIT. See [LICENSE](LICENSE).
