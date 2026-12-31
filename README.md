<div align="center">

# Keep the Beacon Lit... you Lazy Git!

**Bluff. Pledge. Keep the Beacons burning. Don't let Herobrine in.**

An offline AI game of greed and trust. It runs entirely on a **Jetson Orin Nano Super**, and a tiny local model, **Qwen2.5-3B-Instruct (Q4_K_M)**, plays the villagers on the GPU. One Docker container on **AdmiralOS**. No cloud.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![AdmiralOS · Jetson Orin Nano](https://img.shields.io/badge/AdmiralOS-Jetson%20Orin%20Nano-76B900?logo=nvidia&logoColor=white)](https://docs.admrl.co/core-concepts/jetson-orin-cuda/)
[![GHCR arm64 CUDA](https://img.shields.io/badge/GHCR-arm64%20CUDA-2496ED?logo=docker&logoColor=white)](https://github.com/mohammedterryjack/oakwood-herobrine/pkgs/container/oakwood-herobrine)

<p>
  <a href="https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4">
    <img src="docs/demo.gif" alt="Highlight reel: title screen and premise, campfire Dusk with villager dialogue and the pledge trade-off, the instant night-end Reveal, the dark-Beacon warning, Lv 7 Boss: The Brink, and the lives-on-your-hands Pareto graph" width="800">
  </a>
</p>

**[▶ Watch the 62 second highlight reel with sound (1280×720 MP4)](https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4)** · [Release v1.0.0](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff) · [📝 Read the story on Medium](https://medium.com/@b.terryjack/a-game-of-bluffing-ai-villagers-6bfd9f7a0e31)

</div>

---

## About the game

**Keep the Beacon Lit** is a single-player pixel-art strategy game set in the village of Oakwood. You and the villagers secretly pledge Emeralds to light the Beacons and keep Herobrine out. Everyone also wants to finish with the most Emeralds, so listen to what the villagers say, decide whom to trust, and know when to call a bluff. Play in a browser on a phone or desktop across seven levels, ending in a one-on-one boss fight.

[How to play](#how-to-play) · [Run on Jetson with AdmiralOS](#run-it-on-a-jetson-with-admiralos) · [Run on a CPU](#run-it-on-a-cpu-with-docker) · [Screenshots](#screenshots)

## How to play

1. Open the game in your browser, choose **Steve** or **Alex**, and start **Level 1**. Only Level 1 is unlocked at first; your unlocked levels are saved in the browser.
2. **Dusk:** Wait for the villagers to speak. Use **−**, **+**, or **All** to choose how many Emeralds to pledge. On Levels 1–6, you start with 3 Emeralds and receive 2 more each new night.
3. **Optional Challenge:** Select **Challenge** on one villager if you want to wager against them. If you pledged strictly more than that villager, they pay you; if you pledged less or tied, you pay them. See [The Challenge](#the-challenge) for details.
4. Press **Submit** once the villagers finish talking to see the **Midnight Reveal**: everyone's pledges, which Beacons are lit, and what happened to the village. Then press **Next Night**.
5. Survive every night to win the level. To earn an **Ace** and unlock the next level, survive, finish richest, and lose no villagers. After a game, open **Game Theory** to see how you could have played differently.

Use **? Rules** in the game for a quick reminder, **Levels** to return to level or avatar selection, and **Sound** to toggle the music. See [Rules, short](#rules-short) for the full scoring and level rules.

## The loop

<p align="center">
  <img src="docs/game-loop.svg" alt="One night: Dusk, where you secretly pledge any amount from 0 up to your wallet in Emeralds and may Challenge one villager; Midnight, where every 3 Emeralds lights 1 Beacon and a missed goal leaves a Beacon dark; Dawn, survive the level or Ace it with 1st place and 0 casualties to unlock the next level" width="920">
</p>

Here's the trap. A freeloader ends up richest. But if too many freeload, everyone fails.

Keep the lights on, and finish richest. Every 3 Emeralds lights one Beacon. Each unlit Beacon lets Herobrine take that share of the villagers. The first dark night is a warning and takes nobody, unless every Beacon goes dark. If every villager falls, Herobrine wins.

## Read the HUD

<p align="center">
  <img src="docs/hud-callout.png" alt="Annotated Lv 6 Dusk: the Beacons, the campfire semicircle of villagers around the Beacon fire, 3-Emerald cluster fuel gauge, the AI council, the secret pledge, and the Challenge wager" width="920">
</p>

## Seven levels. Ace to climb.

<p align="center">
  <img src="docs/level-ladder.svg" alt="Level ladder from Lv 1 to Lv 7: Lv 1–6 have 2, 2, 2, 3, 4, 5 Beacons, each needing 3 Emeralds, and 6, 10, 5, 7, 8, 7 nights. Each level adds one villager, up to Mabel the Shepherd on Lv 6. Lv 7 Boss: The Brink is a 3-night 1v1 Game of Chicken against The Warden, with 1 Beacon costing 3, then 4, then 5 Emeralds and no Challenges" width="920">
</p>

**Lv 7 · Boss: The Brink.** The ultimate freeloader face-off.

The Warden wants *you* to pay for the light while he keeps his 💎. He's smart, though. He pays up when he has to. It's a 1v1 **Game of Chicken**: neither of you wants to give in, but if neither does, you both lose. One Beacon. Three nights. The price climbs: **3, then 4, then 5 💎**. No Challenges. Finish with strictly more 💎 than him.

You both start with **4 💎** and get **+2** each new night. Every Dusk, the local LLM plays The Warden. He remembers every night so far: both pledges, what he said, and what the Beacon cost. His tell is honest 75% of the time.

**Lv 6 · Mabel the Shepherd.** Practical and dry, Mabel just wants to bring her whole flock home. She takes the last seat in the Deep Dark council, and her hidden role is shuffled from the same Lv 6 pool as everyone else's. Save The Warden for the boss fight.

Pick **Steve** or **Alex**. Only Lv 1 starts open. Each level adds a villager. To climb, you need an **Ace**: survive, finish 1st, and lose nobody. Hidden roles reshuffle every run.

## Screenshots

| Title: Steve or Alex, Lv 1 open, Lv 7 locked | Lv 1 Dusk: campfire semicircle, 2 Beacons |
|---|---|
| ![Title screen with Steve and Alex picker, Lv 1 unlocked and Lv 2 to Lv 7 locked](docs/screenshots/1_title.png) | ![Lv 1 Dusk with Barnaby and Otto seated around the campfire semicircle, Steve at the front, two Beacons, and a pledge of 2 previewed on the 3-Emerald fuel clusters](docs/screenshots/2_lv1_dusk.png) |

| Lv 6 Dusk: campfire semicircle, the full council | Challenge in play: Barnaby is marked |
|---|---|
| ![Lv 6 Dusk with the full council seated around the campfire semicircle, five Beacons, 3-Emerald fuel clusters, and Barnaby, Otto, Vesper, Grim, Bouldor, Bram and Mabel](docs/screenshots/3_lv6_dusk.png) | ![Lv 1 Dusk with Barnaby challenged and a pledge of 3](docs/screenshots/4_challenge_dusk.png) |

| Challenge won: 3 vs 0, +3 Emeralds | Instant night-end Reveal |
|---|---|
| ![Midnight Reveal showing Challenge WON vs Barnaby 3 vs 1 plus 2 Emeralds, with Otto speaking beside the campfire](docs/screenshots/5_challenge_won.png) | ![Instant night-end Reveal with Beacon Held, each player's pledge shown at once, and no villager reaction bubble](docs/screenshots/6_reveal.png) |

| Dark Beacons: villagers taken by Herobrine | Next Dusk: fallen villagers marked with skulls |
|---|---|
| ![Dark Beacon reveal with unlit Beacons and villagers taken by Herobrine](docs/screenshots/7_massacre.png) | ![Dusk after the massacre, with Vesper and Bouldor greyed out and marked with skulls on the campfire semicircle, and Mabel the Shepherd still at the council](docs/screenshots/8_fallen_dusk.png) |

| Ace: Lv 1 Aced, Lv 2 unlocked | Every villager fallen: Herobrine wins |
|---|---|
| ![Game Over summary on Lv 1 showing Level 1 Aced, Lv 2 Unlocked, the Summary and Game Theory tabs, and the Next Lv 2 button](docs/screenshots/9_ace_victory.png) | ![Herobrine Wins banner after the Beacons go dark and every villager falls](docs/screenshots/10_herobrine_defeat.png) |

| 1-on-1 Duel Lock: Barnaby challenged you | Everyone against the optimal frontier |
|---|---|
| ![Lv 4 Midnight Reveal with a 1-on-1 Duel Lock: Barnaby challenged you and you held, 4 vs 3, plus 3 Emeralds](docs/screenshots/13_duel_lock.png) | ![Game Over Game Theory tab: every player's lives on their hands against Emeralds kept, with the optimal frontier, dotted gaps to it and Team optimum; below, How you could have won with night-by-night pledges](docs/screenshots/12_game_theory.png) |

| Lv 7 · Boss: The Brink: 1v1 face-off and Dusk tell | Phone: Lv 7 face-off |
|---|---|
| ![Lv 7 Boss The Brink Dusk, a 1v1 face-off between Steve and The Warden around the Beacon fire, with The Warden's Dusk tell and tonight's rising price](docs/screenshots/14_lv7_brink.png) | ![Phone view at 390px: Lv 7 Boss The Brink 1v1 face-off against The Warden and his Dusk tell](docs/screenshots/19_phone_lv7.png) |

| Lv 7 Reveal: both pledges keep the Beacon lit | Lv 7 Game Theory: the three-night stand-off |
|---|---|
| ![Lv 7 Midnight Reveal: Steve gave 3 and The Warden gave 1 to keep the 4-Emerald Beacon lit](docs/screenshots/16_lv7_reveal.png) | ![Lv 7 Game-Theory Analysis tab with the Chicken Pareto graph and a chart of each night's pledges against the price](docs/screenshots/18_lv7_theory.png) |

<p align="center">
  <img src="docs/screenshots/11_phone_dusk.png" alt="Phone view at 390px: Lv 1 Dusk with the campfire semicircle, two Beacons, the 3-Emerald fuel clusters, villager cards and the pledge picker" width="280">
</p>

<p align="center"><sub>Phone, 390px wide. Same game, stacked for a thumb.</sub></p>

## The Challenge

Freeloaders, beware. A Challenge is free to call, and there's one a night (**1-on-1 Duel Lock**). Skip yours, and one villager may Challenge you.

| You gave… | Result |
|---|---|
| **Strictly more** than them | You win. They pay you what **you** gave. |
| Less, **or a tie** | You lose. You pay them what **they** gave. |

For the Challenge only, each pledge counts as **at most 4 💎**: a pledge of 7 counts as 4, so 7 vs 4 is a tie (you lose) and 6 vs 3 wins but pays 4. Everything you pledge still goes into the Beacons.

Being cheap never wins a Challenge. And villagers remember.

- **Free-Riders sting.** If you Challenged one recently, Challenged a low giver last night, or you're carrying at least 7 💎, a Free-Rider has a **35%** chance to hit back with a big pledge when you Challenge them.
- **Bluffers set bait.** A Bluffer who gave little last night has a **30%** chance to give little again and sound even poorer. Take the bait, and they pay up to beat your Challenge.

The trap kicks in only with at least 3 💎 in their wallet: **3 💎** on Lv 1–3, **4 💎** on Lv 4–6. Listen for the warning, but don't trust it completely. Most traps give a cue. Some cues are fake.

## The villagers are a local LLM

The villagers are played by **Qwen2.5-3B-Instruct (Q4_K_M)**, running on the Jetson GPU through `llama.cpp`. No cloud. No API keys. It uses Flash Attention, a q8_0 KV cache, a 2048-token context, and prompt caching (`cache_prompt: true`).

At Dusk, the villagers talk. One batched call gives every villager's secret bid **and** the line they say out loud, so the bluff comes from the same decision as the bid. On Lv 7, The Warden sees the whole stand-off and returns one compact pledge and tell. Python is the referee. Bids stay inside each villager's wallet, and The Warden's move goes through a safety net so he doesn't throw away the Beacon or his Emeralds. If the model is slow, offline, or unreadable, the game falls back to a fixed strategy.

### Speed on the Jetson

Measured on the Jetson Orin Nano Super, `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` via AdmiralOS:

| Stage | Time on Jetson CUDA |
|---|---|
| All Dusk pledges (one batched call) | avg **3.14 s** |
| Midnight Reveal | instant (v25: no LLM reaction) |
| End-of-game debrief | under 2 s |

## Rules, short

- Start with **3 Emeralds**. **+2** each new night. On **Lv 7**, both players start with **4 Emeralds**. Pledge **any amount from 0 up to your wallet** into the Beacons.
- ⚔️ Challenge: each side's pledge counts as **at most 4 💎** when comparing and paying out.
- Every Beacon wants **3 Emeralds** on Lv 1–6. Hit the goal and the pot pays **1.5×**, split evenly.
- Miss it: each **unlit Beacon** lets Herobrine take **unlit / B** of the living villagers (B is that level's Beacon count). You are never taken.
- The **first** night any Beacon goes dark is a **warning** and takes nobody, unless every Beacon is dark. Later dark nights take lives. **Lv 2 has no warning night.**
- If **every Beacon is dark**, every villager falls. If every villager is gone, **Herobrine wins**. Otherwise you win by surviving every night.
- Beacons per level: **2, 2, 2, 3, 4, 5**. Nights: **6, 10, 5, 7, 8, 7**. Lv 7: 1 Beacon for 3 nights, costing **3, 4, then 5 💎**. An unlit Beacon crashes both. Win only with strictly more 💎 than The Warden.
- Hidden roles: Cooperator, Copycat, Free-Rider, Bluffer, Cautious.
- Survivors rank by Emeralds. First place takes the crown.

<details>
<summary>Historical balance notes from v26: 100 simulated games per level</summary>

These are **v26 figures**, recorded before the v31 Challenge counterplay and the new Lv 7. v31 uses hand-picked settings and was not re-simulated. These runs use the built-in villagers, not live LLM bids. Smart play means Challenge a recent 0 or 1 giver, then back off a night. It aces Lv 1–6 in **100%, 100%, 94%, 95%, 78%, 75%**. Hoarding almost always ends with Herobrine. Playing nice and never challenging keeps the lights on, but the freeloaders finish ahead. Hammer the same freeloader every night, and you walk into their bait.

</details>

**How you could have won (v29, Lv 1–6).** Game over? Open Game Theory. The game replays your seed with the rule-based villagers, so copycats still follow, and tries about 1,200 other ways you could have pledged. The Pareto graph shows every player by lives on their hands against Emeralds kept, against the optimal frontier, with dotted lines marking the gap to it. 👑 marks whoever finished 1st. One line tells you what to give instead. Lv 7 shows you and The Warden, plus a chart of all three nights against the rising price.

## How it fits together

One `linux/arm64` Docker container on the Jetson, run by AdmiralOS. Python serves the game and the voxel art. It asks the local `llama-server`, running Qwen2.5-3B-Instruct (Q4_K_M) on the GPU, for the villagers' bids and lines.

<p align="center">
  <img src="docs/architecture.svg" alt="Architecture: AdmiralOS deploys the linux/arm64 container running the Python HTTP server, local llama.cpp CUDA server, and Pillow sprite renderer, serving the Beacon Council web UI" width="880">
</p>

## Run it on a Jetson with AdmiralOS

```
ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
```

**1. Create the workload in AdmiralOS:**

| Field | Value | Why |
|---|---|---|
| Image | `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` | Public `linux/arm64` CUDA image |
| Desired state | `RUNNING` | Start the game after rollout |
| Device isolation (`isolateDevices`) | `false` | Lets AdmiralOS pass the Jetson CUDA driver into the container |
| Published ports | `8091` / `tcp` | Game UI and JSON API |
| Command | empty | `scripts/entrypoint.sh` starts `llama-server` and `app/server.py` |

**2. Check it's up:**

```bash
curl http://<jetson-ip>:8091/health
# {"ok": true, "llm": true, ...}
```

**3. Play:** open `http://<jetson-ip>:8091`. Leave port `8092` unpublished; that's the internal `llama-server`.

**Or Docker on the Jetson:**

```bash
docker run -d --name oakwood-herobrine --runtime nvidia \
  -p 8091:8091 ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
```

## Run it on a CPU with Docker

On a Raspberry Pi 5 (linux/arm64) or an x86-64 (linux/amd64) computer, you can build the CPU version, which uses Qwen2.5-1.5B-Instruct (Q4_K_M):

```bash
git clone https://github.com/mohammedterryjack/oakwood-herobrine.git
cd oakwood-herobrine
docker build -t oakwood-herobrine-cpu .
docker run --rm -p 8090:8090 oakwood-herobrine-cpu
```

The build needs an internet connection to download the model. Afterwards, open `http://localhost:8090`, or use the host's IP address instead of `localhost` from another device on the same network. Wait until `/health` reports `"llm": true` to play with the local model.

To try the game without a language model, with the villagers using their built-in fallback strategies:

```bash
python3 -m pip install -r requirements.txt
LLAMA_URL=http://127.0.0.1:1 python3 app/server.py
```

The game server starts on port **8091**: open `http://localhost:8091`.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET`, `HEAD` | `/` | Game UI |
| `GET` | `/api/state` | Full game state |
| `GET` | `/health` | `ok`, `llm`, `model`, `uptime_s` |
| `POST` | `/api/new-game` | `{"seed": 42, "start": true, "level": 1, "avatar": "steve"}` |
| `POST` | `/api/start` | Title screen → Night 1 |
| `POST` | `/api/challenge` | `{"target": "barnaby"}` or `{"target": null}` |
| `POST` | `/api/contribute` | `{"amount": 0..wallet, "challenge": optional}` |
| `POST` | `/api/next-night` | Reveal → next night or game over |

Unlocks live in the browser (`localStorage`). The API accepts any level from 1 to 7.

## Tests

Earlier verification results are recorded in [docs/verification.md](docs/verification.md).

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Three historical balance simulations are skipped because their win-rate thresholds predate the v31 counterplay.

## Project structure

```
.
├── app/                   Game server, LLM client, sprites, UI, soundtrack
├── docs/
│   ├── demo.gif           Gameplay preview
│   ├── game-loop.svg      Dusk → Midnight → Dawn
│   ├── level-ladder.svg   Lv 1–7 escalation, including Lv 7 Boss: The Brink
│   ├── hud-callout.png    Annotated Dusk HUD
│   ├── architecture.svg   Container and runtime diagram
│   └── screenshots/       Campfire Dusk, Duel Lock, massacre, Game-Theory Analysis, Lv 7 The Brink, phone
├── scripts/entrypoint.sh  Starts llama-server and app/server.py
├── tests/test_oakwood.py
├── Dockerfile.jetson      Jetson Orin Nano CUDA Docker build for AdmiralOS
└── LICENSE                MIT
```

Music generated locally with ACE-Step 1.5 ([credits](docs/music-credits.txt)).

## License

MIT. See [LICENSE](LICENSE).

## Changelog

- **v32** — **Lives on your hands.** On Lv 1–6, the all-players Pareto graph now plots **Lives on your hands** (💀) against **Emeralds kept**. On each dark night that took villagers, that night's deaths are shared among the players in proportion to how far each pledge fell below the fair share. If nobody fell short, the deaths are split equally. A warning night, or any night with no deaths, adds nothing. The frontier is the best trade-off: fewer lives and more Emeralds kept. Avatars, 💀 for the fallen, 👑 for 1st place, ★ Team optimum at a fair share with 0 lives, and the dotted gap to the frontier stay. The Fair share line is gone from this graph, because fair share is no longer an axis. The compact "How you could have won" stays below. Lv 7 is unchanged.

- **v31** — **See where everyone finished.** On Lv 1–6, the Game Theory tab opens again with every player on one Pareto graph: Emeralds Given against Emeralds Kept. A clear frontier joins the players nobody beat on both counts, and faint dotted lines show how far everyone else is from it. 👑 goes to 1st place, 💀 marks the fallen, and the Fair share line and ★ Team optimum are back too. Below it, a compact "How you could have won" still gives you the better pledge line, night by night. The same version carries the "...you Lazy Git!" tagline onto the title screen.

  **Challenges are a read now.** Free-Riders who sense trouble sting back 35% of the time. Bluffers set bait 30% of the time. **Mabel the Shepherd** joins the council on Lv 6, and The Warden now waits only at the end, on Lv 7. That final **Brink** is a three-night stand-off: one Beacon costing 3, 4, then 5 💎. Lock 0 is gone. The Warden uses the local LLM and remembers every night, with a rule-based safety net underneath.

  **A new 80s soundtrack.** A calm synthwave loop plays on the title and level-select screens, and a faster darksynth loop takes over in the game, with a one-second crossfade between them. The old spooky sounds stay as short stings, and the Sound toggle still controls everything.

- **v29** — **Wait for the villagers. Then see how you could have won.** Submit stays locked, with a quiet "Villagers speaking…", until every villager has finished talking. Mash buttons? The server says no (409) while a Dusk is still being written, so the LLM never gets a pile of requests. After Game Over on Lv 1–6, the Game Theory tab replays your seed and tries about 1,200 other pledge lines in the background. Faint dots for every outcome. A frontier from "Best for village" to "Best for you". Your avatar where you finished. 👑 where you would have come 1st. A ghost "You (best)", one line telling you what to give instead, and a night strip with the costliest night marked. Lv 7 keeps its Chicken graph, and its ★ now reads "★ Team optimum". `/debug` shows how long the replay took.

- **Complete Dusk lines** — Dusk grammar requires 6–10 words and terminal punctuation, with a distinct voice hint for each villager. Incomplete or mangled lines fall back for that villager only, and /debug reports parse, repair and fallback counters.

- **Startup and speed knobs** — The game server starts immediately, so port 8091 can answer `/health` while llama-server is still loading. A failed app start logs an `ERROR` line. Dusk replies use a compact positional array, with `json-repair` as a fallback parser, and each Dusk logs prompt and generation token counts and speed. llama-server knobs are env-overridable: `LLAMA_KV_TYPE` (`q8_0` or `f16`), `LLAMA_UBATCH`, `LLAMA_THREADS`, and `LLAMA_PARALLEL`.
- **v26** — **Unified Beacons replace Wards.** Ward crystals and the Ward-1 crack massacre are gone. Each night, every 3 💎 lights one Beacon, filled in order. Each unlit Beacon takes that fraction of the living AI villagers, with random victims; the player is never taken. The first partial dark night is a warning and takes nobody, unless every Beacon is dark. If every Beacon is dark, every villager falls. The village is lost only when every AI villager has fallen. Lv 2 has no warning night. Level tuning makes fair-share survival fall as the level rises: nights 6, 10, 5, 7, 8, 7 and Beacons 2, 2, 2, 3, 4, 5, with each level's hidden archetype pool retuned. Named villagers, income 2, starting 3 💎, Challenges, Ace and unlocks are unchanged. Lv 7 stays pure Chicken.
- **v25** — **Instant Reveal, Pareto graph**: the night-end Reveal no longer asks the LLM to make a villager speak, and the reaction bubble is gone, so results show instantly (the Game Over debrief is still generated when the game ends). The **Game Theory** tab is now a single Pareto graph: every player (avatar + name, 💀 if fallen) is plotted by **Emeralds Given** (total put into the Beacon) against **Emeralds Kept** (final wallet), with the non-dominated frontier, a dashed **Fair share** line and a **★ Optimal** marker at the fair-share cooperative point (Lv 7: the even split of the 3 💎 Beacon). Labels avoid overlaps, on desktop and phone.
- **v24** — **Back to Qwen2.5-3B, plus word streaming**: the Jetson image again runs **Qwen2.5-3B-Instruct (Q4_K_M)**, keeping Flash Attention, the q8_0 KV cache, the 2048-token context, prompt caching (`cache_prompt: true`), and the stable pledge system prompt. Villager lines are a touch tighter: Dusk pledges aim for at most 10 words, Reveal reactions 5–9 words, and the debrief at most 12 words, with modestly smaller reaction/debrief token caps (48 and 76) and the generous Dusk JSON headroom kept. The UI now reveals Dusk pledges, Reveal reactions, and the Game Over debrief **word by word** (28–45 ms per word), lighting up each villager around the campfire while they speak; streaming never blocks clicks and its timers are cleared on phase or level changes.
- **v23** — **Qwen2.5-1.5B on the Jetson**: swapped the Jetson GPU model from Qwen2.5-3B-Instruct to **Qwen2.5-1.5B-Instruct (Q4_K_M)**, while keeping Flash Attention, the q8_0 KV cache, the 2048-token context, and prompt caching (`cache_prompt: true`), for ~2× faster generation and a ~1.4 GB smaller container image. Pi/CPU defaults are unchanged.
- **v22** — **Faster on-device LLM on the Jetson**: every llama-server request now asks for prompt caching (`cache_prompt: true`), and the pledge system prompt no longer carries the nightly Beacon goal, so the shared prefix stays identical across nights and the KV cache hits. The Jetson image turns on Flash Attention (`-fa on`) with a q8_0 KV cache (`-ctk q8_0 -ctv q8_0`), uses a 2048-token context (down from 4096; 1024 is too small because the Lv 6 Dusk prompt alone reaches about 970 tokens). Pi/CPU builds are unchanged unless these env vars are set. Also three Lv 7 fixes: the Lock 0 button reads **🔥 Warden Locked 0** when The Warden locks 0, the top banner during Lv 7 play reads **The Brink · 1v1 Chicken — survive with more 💎**, and a Lv 7 crash shows **💥 Both Crashed** instead of a rank.
- **v21** — **Lv 7 · Boss: The Brink (1v1 Game of Chicken vs The Warden)**: unlocked by Acing Lv 6. 1 Ward, so one missed 3 💎 Beacon crashes both. 5 nights, no Challenges, and a strict `>` for 1st place (a tie is no win). The Warden reads whether you hold (0–1) or swerve (2–3), shifts between six moods, and shows a 75%-honest Dusk tell or burns his 1-use Lock 0 from Night 3. You get a 1-use **🔥 Lock 0** button. The campfire banner becomes a 1v1 face-off, and the Game-Theory tab adds hold/swerve counts, Lock 0 nights and a night-by-night Chicken matrix. His secret pledge never appears before the Reveal. 100-seed balance: Smart Adaptive 90% survive / 77% Ace, Always Swerve 2% Ace, Always Hold crashes 99%.
- **v20** — **1-on-1 Duel Lock**: at most one Challenge a night. Your Challenge locks the night. If you don't Challenge, one villager may Challenge you when your average pledge so far is low (≤ 1.5) and you still hold at least 2 💎. If several want to, the highest pledge takes the duel. Same standard stake as your own Challenge. AIs never Challenge each other.
- **v17 / AdmiralOS v20** — **Campfire semicircle banner**: the hero banner now seats everyone around the Beacon fire in a 2.5D curved semicircle (villagers on two curved flanks, you at the front), for Lv 1–6 (3–8 players) on desktop and phone. Ward crystals, the multi-Beacon pillars, the live Emerald fuel gauge and dynamic lighting stay in place; whoever is speaking (the Reveal reaction, or the last villager heard on later nights) gets a golden rim and a pulsing speech badge, and villagers taken when Ward 1 cracks sit greyed out with a 💀. **Game-Theory Analysis on the results screen**: a **Summary | Game Theory** toggle. Summary keeps the leaderboard and debrief and adds quick KPIs (nights lit, Wards lost, cooperation %, public-goods efficiency %). Game Theory shows who carried and who took (given, fair-share %, bonuses, net extraction, role tag), a compact **Contributed vs Bonuses Extracted** bar per player, and a **Night-by-Night** matrix with each pledge, Total / Goal, Ward-crack marks (💠) and Challenge results (⚔ W/L), plus detected bluffs (promised big, gave ≤ 1). The stats come from a new `game_theory_stats` block that the server only sends once the game is over, so hidden roles never leak during play.
- **v16 / AdmiralOS v19 (`923b5f8` · Dec 28, 2026)** — **Tighter Emerald economy**: nightly income drops from **+3** to **+2** Emeralds each new night, while everyone still starts with **3 Emeralds**. Wallets no longer snowball (Smart play ends around 24 💎 on average instead of 28), and pure Hoarding stops paying off: a Hoarder falls from **10.3%** to **0.8%** of 1st places across Lv 1–6 (Lv 1: 45% → 0%). Smart play still takes 1st in **90.5%** of runs. Starting with 4 Emeralds was tested and rejected because it brought the Hoarder back to 10.3%.
- **v15 / AdmiralOS v18 (`163dd4e` · Dec 28, 2026)** — **Uncapped Beacon pledges**: you and the villagers may pledge any amount from `0` up to your wallet into the Beacons (villagers only go above 4 when pushed: Ward-1 emergencies, high Copycat group averages, or retaliation after a Challenge above 4). A **Challenge compares and pays out at most 4 💎 per side**, so a big wallet can clutch-save the Beacons but cannot buy a guaranteed Challenge win. The quick `0–4` buttons stay one tap; once your wallet is above 4 a `−` / value / `+` stepper and an `All (N)` button appear, with a `Challenge counts max 4 💎` note whenever you dial above 4, and the Reveal shows the real pledges plus what each side counted as.
- **v14 / AdmiralOS v17 (`cfdd906`, `43d1501` · Dec 28, 2026)** — Constant **3 Emeralds per Beacon** across Lv 1–6 (`2, 3, 3, 3, 4, 5` Beacons; `4–8` nights), multi-Beacon hero canvas with grouped 3-Emerald cluster fuel gauge, whole-Beacon Ward-1 massacre scaling, mid-Reveal **Next Night** animation fix, and full README visual overhaul (`game-loop.svg`, `level-ladder.svg`, annotated HUD callout, refreshed desktop/mobile screenshots, and 70s HD demo).
- **v13 / AdmiralOS v16 (`94d9576`, `a2b8e52` · Dec 28, 2026)** — Visible Ward crystals (`2/2 → 1/2 → 0/2`) with creeping fog and dynamic lighting, live segmented Emerald fuel gauge, **Ward-1 Crack Massacre** (Herobrine takes half the AI council; Ace-to-unlock requires 1st place with zero casualties), dedicated massacre/fuel/somber SFX, Lv 6 goal tuned to `15+`, and hardened LLM JSON parsing.
- **v12 (`55f8bca`, `1455465` · Dec 28, 2026)** — Local `Qwen2.5-3B` now proposes both each villager's secret Emerald bid and Dusk bluff in a single batched JSON call (clamped to wallet bounds with per-villager fallback), mini portrait icons on night-end reveal, scaling nights, and portrait cache-busting.
- **v11 (`5272900` → `e62630c` · Dec 28, 2026)** — 6-level progression ladder (Barnaby & Otto up to The Warden), Steve/Alex avatar picker, progressive unlocks (1st place required), replaced Call Out with the free **Challenge** wager (strictly more wins; draw loses), adaptive post-Challenge counter-play, and `"Thinking…"` LLM indicator.
- **v9–v10 (`866aec1`, `93028cc` · Dec 27, 2026)** — Dark-fantasy voxel character art pack, 0-Ward Herobrine defeat banner, spooky soundtrack and full SFX coverage, and minimalist UI pass.
- **v8 (`01f7549`, `919d316`, `49ddb38` · Dec 27, 2026)** — Redesigned around the Public Goods / Free-Rider Beacon Council game-theory engine with hidden shuffled archetypes, strict LLM validators, and single-container Jetson Orin Nano CUDA deployment on AdmiralOS.
