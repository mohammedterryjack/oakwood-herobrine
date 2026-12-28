<div align="center">

# Oakwood: Keep the Beacon Lit

**A social deduction game about Emeralds, liars, and one very nervous village Beacon. It runs entirely on a Jetson Orin Nano Super, with Qwen2.5-3B playing the villagers on the GPU: it picks their secret Emerald bids and their Dusk bluffs.**

Pick Steve or Alex, listen to what everyone *says* they'll give, figure out who's full of it, and try to finish every night richer than the freeloaders. Win, and the next level opens, all the way up to The Warden.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![AdmiralOS · Jetson Orin Nano](https://img.shields.io/badge/AdmiralOS-Jetson%20Orin%20Nano-76B900?logo=nvidia&logoColor=white)](https://docs.admrl.co/core-concepts/jetson-orin-cuda/)
[![GHCR arm64 CUDA](https://img.shields.io/badge/GHCR-arm64%20CUDA-2496ED?logo=docker&logoColor=white)](https://github.com/mohammedterryjack/oakwood-herobrine/pkgs/container/oakwood-herobrine)
[![Holiday Pi Bake Off](https://img.shields.io/badge/Holiday%20Pi%20Bake%20Off-Admiral-6f42c1)](https://admrl.co/holiday-pi-bake-off)

<p>
  <a href="https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4">
    <img src="docs/demo.gif" alt="Oakwood gameplay preview: Steve or Alex picker with Lv 1 open and Lv 2–6 locked, the Lv 4 Dusk with Ward crystals and the Emerald fuel gauge preview, the Midnight Reveal with a Challenge win, the Ward-1 crack massacre with villagers Taken by Herobrine and the Beacon goal scaled down, the fallen villagers on the next Dusk, the 0-Ward Herobrine defeat, and the Lv 1 Ace victory that unlocks Lv 2" width="800">
  </a>
</p>

**[▶ Watch the full 69 second demo with sound (1280×720 MP4)](https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4)** · [Release v1.0.0-bakeoff](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff)

</div>

---

## The story

Midnight fog is rolling into Oakwood, and Herobrine is out there in the trees waiting for the lights to go out. The only thing keeping him back is the village Torch Beacon, and the Beacon only burns if people feed it Emeralds.

Night after night, the Beacon Council meets: 4 nights on Lv 1–2, then one more night per level up to 8 nights on Lv 6. Every Beacon always needs **3 Emeralds**, and higher levels add more Beacons to keep lit. You sit down as **Steve** or **Alex**. Everyone secretly puts in 0 to 4 Emeralds. Everyone also makes a little pledge first, and that's where the fun starts, because plenty of them are lying through their teeth.

You want two things at once, and they fight each other:

- **Keep the Beacon lit.** If the council misses the night's goal, one of the two Wards cracks. When the **first** Ward cracks, Herobrine slips in and takes **half the villagers** (at random). They're gone for the rest of the level, and the Beacon goal drops to match the smaller council. Lose both Wards and Herobrine takes Oakwood. Everybody loses, even the guy who hoarded everything.
- **Finish richest.** Survivors are ranked by Emeralds, and first place gets the title *Master of Oakwood*.

## Why it's hard to win

This is a public goods game, the kind where the group needs everyone to chip in but each person does better by holding back. If you play the hero and dump Emeralds in every night, the Beacon stays bright and the hidden Free-Riders and Bluffers stroll to Dawn with fatter pouches than yours. If you get greedy and hoard, the Wards crack and Herobrine wins. Copycats just copy whatever the group did last night, so one cheap night can drag everybody down.

The way out is the **Challenge**. It's free to call, but it's a wager. You stake what you put in against what they put in:

- You gave **strictly more** than them: you win, and they pay you the amount **you** gave, out of their own wallet.
- They gave more, **or you tied**: you lose, and you pay them the amount **they** gave.

So you can't win a Challenge by being cheap. You have to be generous *and* point at the right villager. Call out someone who was actually paying their share, or tie with them, and you hand them your Emeralds.

And here's the new twist: **villagers remember**. Catch a Free-Rider once and they don't just sit there and let you farm them. The next night they suddenly chip in a decent amount, hoping you come back for seconds and walk straight into a draw. Leave them alone for a night and they sneak right back down to nothing. Beat a loyal villager in a Challenge and they get smug about it. It turns into a proper cat and mouse game, and the pledges hint at who's sulking, who's baiting you, and who's feeling vindicated.

## How to play

1. **Listen at Dusk.** Each villager makes a short pledge in their own voice. Otto the Wandering Trader fusses over his llama, Grim the Pillager barely hides his contempt, The Warden whispers. Read the tone, then secretly **pledge 0 to 4 Emeralds**.
2. **Challenge someone, if you dare.** Think someone's freeloading? Tap **Challenge** on one villager before you submit. It's optional and free. Only you can start a Challenge.
3. **Midnight Reveal.** Every pledge flips over and any Challenge gets settled. If the council hit the Beacon goal, everyone shares a **1.5× bonus**. If not, **one of the two Wards cracks**. The first crack also brings Herobrine's massacre: half the AI villagers are taken at random, the Reveal shows who (💀 Taken by Herobrine), and the village loses Beacons proportionally (in whole 3-Emerald Beacons, so at least one Beacon shatters visibly when starting with >1 Beacon).
   The banner shows every individual Beacon between two Ward crystals, plus a segmented 3-Emerald Beacon fuel gauge underneath: at Dusk your chosen pledge previews across the clusters, and at the Reveal the council's Emeralds ignite each Beacon one by one.
4. **Dawn or disaster.** Make it through every night of the level with at least one Ward standing and you survive. To **unlock the next level you must ace it**: survive, finish **1st**, and keep **every villager alive** (no Ward cracked). Survive in 1st after a massacre and you still win the run, but the next level stays locked. Lose both Wards and Herobrine wins.

## Steve, Alex, and six levels to unlock

Pick **Steve** or **Alex** on the title screen. The game remembers your pick.

Only **Lv 1** is open when you start. **Ace a level (survive, finish 1st, and lose no villagers) to unlock the next one.** Surviving in 2nd place or lower, or finishing 1st after Herobrine took villagers, keeps the next level locked. Locked levels show a 🔒, levels you've aced get a ✓ and can be replayed, and your progress is saved in the browser.

Each level adds one new face to the council and one more night to survive. The hidden roles get shuffled across the cast every run, so you can't just memorise who's the rat, and they're revealed at the end.

| Level | Council | Players | Nights | Beacons (× 3 💎) | Who's new | Unlocked by |
|---|---|---:|---:|---:|---|---|
| **Lv 1** · Village Gate | You + Barnaby, Otto | 3 | 4 | 2 Beacons (6 💎) | **Barnaby** (Villager) and **Otto** (Wandering Trader, llama included) | Open from the start |
| **Lv 2** · Potion Watch | + Vesper | 4 | 4 | 3 Beacons (9 💎) | **Vesper** (Witch) | Ace Lv 1 |
| **Lv 3** · Raider Council | + Grim | 5 | 5 | 3 Beacons (9 💎) | **Grim** (Pillager) | Ace Lv 2 |
| **Lv 4** · Iron Bastion | + Bouldor | 6 | 6 | 3 Beacons (9 💎) | **Bouldor** (Iron Golem) | Ace Lv 3 |
| **Lv 5** · Nether Pact | + Bram | 7 | 7 | 4 Beacons (12 💎) | **Bram** (Piglin) | Ace Lv 4 |
| **Lv 6** · Deep Dark | + The Warden | 8 | 8 | 5 Beacons (15 💎) | **The Warden** | Ace Lv 5 |

## Why a local LLM makes this better

Could the villagers talk without an LLM? Sure. Write a few template lines per mood and call it done. The problem is that after two runs you'd know every line by heart, and a game about reading people turns into a lookup table.

So the villagers are voiced by **Qwen2.5-3B-Instruct (Q4_K_M)** running locally on the **Jetson Orin Nano Super** GPU through `llama.cpp`, inside one Docker container managed by **AdmiralOS**. No cloud, no API keys, no internet needed. Every night the lines come out a bit different, in each character's own voice, and they react to what just happened, including getting caught in a Challenge or winning one.

Now the model actually plays. Every Dusk, Python hands `qwen2.5-3b` the live table in one batched GPU call: each villager's secret persona, everyone's wallet, the Wards left, the Beacon goal, Night X/Y, the last few nights of contributions, and who got Challenged or caught. The model answers with strict JSON, and for each villager it returns both a secret bid `{amount, pledge}` and the line they say out loud. So the bluff comes from the same decision as the bid: a Free-Rider can promise the moon and quietly put in 0, and you have to read it.

Python stays the referee. Every bid is clamped to 0–4 and to what that villager actually has in their wallet. If `llama-server` is offline, slow, or sends junk or skips someone, that villager falls back to Python's deterministic strategy, so the game is always playable and never breaks. A late reply can't rewrite a night you already locked in. Python still settles every Ward, bonus, Challenge payout and rank.

While the model is thinking, villagers show an animated `Thinking…` badge, which beats staring at "...".

There's sound too: a spooky dusk loop that crossfades into a fog loop when a Ward cracks, plus stings for pledges, Challenges, wins, losses, the Beacon holding, Ward cracks, Herobrine, and victory. If an audio file won't play, Web Audio fallbacks cover it, and the mute button is remembered.

### Speed on the Jetson

Measured on the Jetson Orin Nano Super running `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` through AdmiralOS, over a full game:

| Stage | Result | Time on Jetson CUDA |
|---|---|---|
| `GET /health` | `ok: true, llm: true` | instant |
| All Dusk pledges (one batched call) | every night from the LLM | 2.77 to 3.39 s (avg 3.14 s) |
| Midnight Reveal reactions | every night from the LLM, no wrong numbers | 0.62 to 0.77 s (avg 0.68 s) |
| End-of-game debrief | from the LLM, stats matched | under 2 s |

## Rules in detail

1. **Money.** Everyone starts with **3 Emeralds** and gets **+3** at the start of each new night. Each night everyone secretly pledges **0 to 4**. Over a level that's 9 Emeralds of income on Lv 1, up to 24 on Lv 6, so nobody runs dry just from playing.
2. **Beacon goal.** Each level has its own goal (see the table). Hit it and the pot pays **1.5×**, split evenly. Miss it and **1 Ward cracks**. At **0 Wards** everyone loses.
3. **Hidden roles**, shuffled every run:
   - **Cooperator:** gives 2 or 3, and 4 when a Ward is down. If you beat them in a Challenge they proudly hold at 3 or more. If you somehow out-give them and win, they step up to 4.
   - **Copycat:** copies last night's group average. After losing a Challenge they bump up to at least 3 so a repeat Challenge hurts. After beating you they stay confident at 3 or more.
   - **Free-Rider:** gives 0, sometimes 1 on the first night. Lose a Challenge and the next night they jump to 2, or to 3 if you've caught them twice, to bait a repeat Challenge. Ignore them for a night and they drop back to 0. Beat you, and they stay sneaky.
   - **Bluffer:** boasts about carrying the village while giving 0 or 1. After losing a Challenge they jump to 3 for one night. After beating you they get cocky and drop back to 0 or 1.
   - **Cautious:** gives 2 or 3 when things feel safe, and holds back after someone pays nothing or a Ward cracks. After losing a Challenge they step up to 3 so they don't get singled out again.
4. **Challenge.** Free, one villager per night, and only you can call one. It's settled at the Midnight Reveal after everyone has paid into the Beacon:
   - **You gave strictly more:** you win. They pay you what **you** gave.
   - **They gave more, or it's a draw:** you lose. You pay them what **they** gave.
   - Payouts never take more than the loser has, so nobody goes below 0. A Challenge never changes what went into the Beacon.
5. **Ranking.** Survivors are ranked by Emeralds. First place is *Master of Oakwood*.

### What 100 simulated games per level say

Each strategy played 100 seeded games on every level. The smart and repeat-farmer strategies only look at public history (what everyone actually gave on earlier nights). They never see hidden roles. Each cell is the share of games that reached Dawn and the share that finished **1st**.

| Level · nights (Beacons) | Hoarder: give 0 | Passive: give 3, never Challenge | Repeat farmer: lock onto one freeloader every night, give 3 | Smart: Challenge a recent 0 or 1 giver, back off 1 night after a catch; call out final-night bait |
|---|---|---|---|---|
| **Lv 1** · 4 nights (2 × 3 = 6) | 45% survive · 0% Ace | 100% survive · 0% 1st | 100% survive · 35% 1st | **100% survive · 100% Ace** |
| **Lv 2** · 4 nights (3 × 3 = 9) | 0% survive | 100% survive · 0% 1st | 100% survive · 24% 1st | **100% survive · 100% Ace** |
| **Lv 3** · 5 nights (3 × 3 = 9) | 0% survive | 97% survive · 0% 1st | 100% survive · 16% 1st | **95% survive · 94% Ace** |
| **Lv 4** · 6 nights (3 × 3 = 9) | 0% survive | 100% survive · 0% 1st | 100% survive · 27% 1st | **100% survive · 95% Ace** |
| **Lv 5** · 7 nights (4 × 3 = 12) | 0% survive | 85% survive · 0% 1st | 100% survive · 27% 1st | **100% survive · 78% Ace** |
| **Lv 6** · 8 nights (5 × 3 = 15) | 17% survive · 0% Ace | 96% survive · 0% 1st | 100% survive · 4% 1st | **100% survive · 75% Ace** |

These simulations use the built-in deterministic villagers, not the live LLM bids. Reckless Challenges finish 1st in **0%** of games on every level. With the Ward-1 massacre, a hoarder can sometimes be carried to Dawn by the survivors (45% on Lv 1, 17% on Lv 6), but villagers died, so those runs are never aced. Smart play aces Lv 1 to 6 in 100%, 100%, 94%, 95%, 78% and 75% of games.

Hoarding almost always ends with Herobrine winning. Playing nice and never challenging usually keeps the Beacon alive, but the freeloaders finish ahead of you. From Lv 3 on, hammering the same freeloader every night walks into their trap and never takes first place. The old habit of always challenging whoever gave 0 or 1 last night does the same thing, and drops to 17 to 22% first place on Lv 3 to 6. Backing off for a night after a catch, or switching to the other freeloader, is what wins now.

One honest note on Lv 1: a repeat farmer who gives 3 still finishes first there, because the first bait is only 2 Emeralds and a pledge of 3 still beats it. The trap does land from Lv 2 on, and a repeat farmer who gives 2 gets caught by it and finishes first in 0% of games on every level. With 4 nights, Lv 2 now ends on the night the bait shows a 2, so smart play calls that bait out on the final night instead of waiting for the 0.

I also tried letting the villagers start Challenges too. It didn't make the game better. Survival stayed the same, smart play won first place less often on the later levels (69% vs 78% on Lv 6), and the Midnight Reveal filled up with extra Challenge results. So Challenges stay yours alone.

Earlier balance tweak: when the Challenge replaced the old Call Out, it stopped forcing the target to add Emeralds to the Beacon, and Lv 4 became too harsh at a goal of 11. The **Lv 4 goal is 10** now.

## Screenshots

| Title: Steve or Alex, Lv 1 open, Lv 2 to 6 locked 🔒 | Lv 1 council: Barnaby and Otto |
|---|---|
| ![Title screen with Steve and Alex picker, Lv 1 unlocked and Lv 2 to Lv 6 locked](docs/screenshots/1_title.png) | ![Lv 1 council with Barnaby the Villager and Otto the Wandering Trader](docs/screenshots/2_lv1_council.png) |

| Both Wards gone: Herobrine wins | Dawn victory: Lv 1 Aced, Lv 2 unlocked |
|---|---|
| ![Herobrine defeat banner after both Beacon Wards crack](docs/screenshots/3_herobrine_loss.png) | ![Dawn victory on Lv 1 showing Level 1 Aced, Lv 2 Unlocked and the Next: Lv 2 button](docs/screenshots/4_dawn_victory.png) |

| Lv 6 council: 8 players, The Warden included | On a phone (390×844) |
|---|---|
| ![Lv 6 council with Barnaby, Otto, Vesper, Grim, Bouldor, Bram and The Warden](docs/screenshots/5_lv6_council.png) | <img src="docs/screenshots/6_phone_view.png" alt="Phone title screen with Steve and Alex picker and locked Lv 2 to Lv 6" width="260"> |

| Challenging Barnaby at Dusk | Challenge won: 3 vs 0, +3 Emeralds |
|---|---|
| ![Lv 1 Dusk with Barnaby challenged](docs/screenshots/7_challenge_dusk.png) | ![Midnight Reveal showing Challenge WON vs Barnaby 3 vs 0 plus 3 Emeralds](docs/screenshots/8_challenge_won.png) |

| Challenge lost on a draw: 3 vs 3, −3 Emeralds | |
|---|---|
| ![Midnight Reveal showing Challenge LOST vs Otto on a 3 vs 3 draw, minus 3 Emeralds](docs/screenshots/9_challenge_draw_lost.png) | |

## How it fits together

AdmiralOS runs one `linux/arm64` Docker container on the Jetson. Inside it, a Python standard-library `ThreadingHTTPServer` runs the game, serves the voxel portraits, and asks the local `llama-server` (Qwen2.5-3B on CUDA) for the villagers' bids and lines.

<p align="center">
  <img src="docs/architecture.svg" alt="Oakwood architecture: AdmiralOS deploys the linux/arm64 container running the Python HTTP server, local llama.cpp CUDA server, and Pillow sprite renderer, serving the Beacon Council web UI" width="880">
</p>

## Run it on a Jetson with AdmiralOS

The public `linux/arm64` CUDA image already has `llama-server` (SM 8.7), Qwen2.5-3B-Instruct Q4_K_M, and the game server:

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

**3. Play:** open `http://<jetson-ip>:8091` from a phone or computer on the same network. Leave port `8092` unpublished, it's the internal `llama-server`.

**Or just use Docker on the Jetson:**

```bash
docker run -d --name oakwood-herobrine --runtime nvidia \
  -p 8091:8091 ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
```

## API

| Method | Path | Purpose |
|---|---|---|
| `GET`, `HEAD` | `/` | Game UI (works on phone and desktop) |
| `GET` | `/favicon.ico` | Returns `204 No Content` |
| `GET` | `/img/<name>.webp` | Voxel portraits, banner, and Herobrine defeat art |
| `GET` | `/audio/<name>.mp3` | Soundtrack loops and event stings |
| `GET` | `/sprite/<name>.png?scale=1..6&emotion=...` | Pixel-art fallback portraits |
| `GET` | `/api/state` | Full game state, pledges, tally, and LLM status |
| `GET` | `/health` | Health JSON: `ok`, `llm`, `model`, `uptime_s` |
| `POST` | `/api/new-game` (alias `/api/reset`) | `{"seed": 42, "start": true, "level": 1, "avatar": "steve"}` |
| `POST` | `/api/start` | Move from the title screen into Night 1 |
| `POST` | `/api/challenge` (legacy alias `/api/callout`) | `{"target": "barnaby"}` or `{"target": null}` to toggle tonight's Challenge |
| `POST` | `/api/contribute` | `{"amount": 0..4, "challenge": optional}` (legacy alias `callout`) |
| `POST` | `/api/next-night` | Move from the Midnight Reveal to the next night or Game Over |

Level unlocking is tracked per browser in `localStorage` (only aced levels count: survived, 1st place, no casualties). The JSON API itself accepts any level from 1 to 6.

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

Standard library plus Pillow. No LLM or GPU needed.

## Project structure

```
.
├── app/
│   ├── server.py          HTTP server, async LLM calls, sprite endpoint, /health
│   ├── game.py            6-level Public Goods engine, Challenge wager, adaptive villager reactions
│   ├── llm.py             Local llama-server client for Dusk bids + pledges, reactions, and the debrief
│   ├── sprites.py         Pixel-art fallback portraits and Herobrine silhouette
│   └── static/            UI (Steve/Alex picker, unlockable Lv 1 to 6, Thinking…), voxel art, soundtrack and SFX
├── docs/
│   ├── architecture.svg   Container and runtime diagram
│   ├── demo.gif           Animated gameplay preview
│   └── screenshots/       Title and unlock ladder, Lv 1 council, Herobrine defeat, Dawn unlock, Lv 6 Warden, phone
├── scripts/
│   └── entrypoint.sh      Starts llama-server and app/server.py
├── tests/
│   └── test_oakwood.py    Unit, Challenge, adaptive counter-play, LLM checks, HTTP API, UI, and 100-seed simulation tests
├── Dockerfile.jetson      Jetson Orin Nano CUDA Docker build for AdmiralOS
└── LICENSE                MIT
```

## License

MIT. See [LICENSE](LICENSE).
