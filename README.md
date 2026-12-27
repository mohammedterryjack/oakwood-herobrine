<div align="center">

# Oakwood: Herobrine?

**A procedural 320×240 pixel-art mystery on a Jetson Orin Nano Super, with every villager voiced by a local Qwen2.5-3B running on CUDA.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![AdmiralOS · Jetson Orin Nano](https://img.shields.io/badge/AdmiralOS-Jetson%20Orin%20Nano-76B900?logo=nvidia&logoColor=white)](https://docs.admrl.co/core-concepts/jetson-orin-cuda/)
[![GHCR arm64 CUDA](https://img.shields.io/badge/GHCR-arm64%20CUDA-2496ED?logo=docker&logoColor=white)](https://github.com/mohammedterryjack/oakwood-herobrine/pkgs/container/oakwood-herobrine)
[![Holiday Pi Bake Off](https://img.shields.io/badge/Holiday%20Pi%20Bake%20Off-Admiral-6f42c1)](https://admrl.co/holiday-pi-bake-off)

<a href="https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff">
  <img src="docs/demo.gif" alt="Oakwood: Herobrine? highlight reel: title screen, AdmiralOS fleet portal, live CUDA dialogue, glowing-eyes clue, and CASE SOLVED" width="800">
</a>

**[▶ Watch the full 77-second HD demo](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff)** · [Direct MP4](https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4)

<sub>The GIF is a 16-second highlight reel. Click it for the full demo on the GitHub Release.</sub>

</div>

---

## What it is

Someone dug a 2×2 tunnel in Oakwood's town square, planted redstone torches, and built a tiny sand pyramid. The villagers whisper about **Herobrine**.

Every playthrough generates a new mystery, and a brute-force solver checks that exactly one culprit fits the evidence. **One of the five villagers is Herobrine in disguise** and tells a single lie about where they were last night. You have **8 actions before midnight** to work out who.

The game draws a 320×240 pixel-art framebuffer, mirrored pixel-for-pixel in any browser and optionally driven over UART to a **Nextion 2.4" 320×240 touchscreen**. Villager replies are written on the device by **Qwen2.5-3B-Instruct** (Q4_K_M) through `llama.cpp` on the Jetson's CUDA GPU. A faithfulness guard checks each reply against the case, so the model cannot break the logic puzzle or confess.

Built for the [Holiday Pi Bake Off](https://admrl.co/holiday-pi-bake-off) and deployed on **AdmiralOS**.

## Gameplay loop

1. **Explore.** Walk Oakwood and inspect the four map omens (2×2 tunnel, dead tree, redstone torch, sand pyramid). Inspecting an omen is **free** and shows where Herobrine actually was.
2. **Question.** Talk to the five villagers at the Library, Tower, Smithy, Tavern, and Square. Each conversation costs 1 of your 8 actions. Innocent villagers tell the truth; Herobrine tells **one lie**.
3. **Lean on them.** Each turn offers an emotional approach:
   - **CHARM** warms a villager up, so they share their alibi and then who they saw.
   - **PRESS** asks where they were and rattles a suspect. Press the real culprit and their **eyes flicker Herobrine white**. An innocent answers the first press truthfully, but a second press makes them stop talking.
   - **SILLY** is a wildcard joke that can make the culprit slip or win an innocent over.
   - **CONFRONT** unlocks when the notebook finds a contradiction.
4. **Accuse.** Open the Detective Notebook (`C` or `NOTES`), compare statements, and accuse Herobrine before midnight.

### The cast

| Villager | Role | Voice |
|---|---|---|
| **Barnaby** | Librarian villager, brown robe | Says *"Hrmm"*, obsessed with books and emeralds |
| **Steve** | Jittery miner in a cyan shirt | Nervous about Herobrine, loves mining |
| **Alex** | Sharp redstone engineer | Practical, clever, sarcastic |
| **Grim** | Gentle iron golem | Speaks in ALL-CAPS, loves flowers |
| **Normal Steve** | Suspiciously normal guy in sunglasses | Insists he is totally normal, even when innocent |

---

## Architecture

AdmiralOS runs one `linux/arm64` container. Inside it, the Python game server owns the mystery, asks the local llama.cpp server for dialogue, draws the 320×240 frame with Pillow, and optionally paints that frame onto a Nextion panel.

```mermaid
flowchart LR
  Admiral["AdmiralOS<br/>Jetson Orin Nano Super"]

  subgraph Container["Container · oakwood-herobrine:jetson"]
    Server["Python HTTP game server<br/>app/server.py<br/>mystery + faithfulness guard"]
    LLM["llama.cpp CUDA server<br/>Qwen2.5-3B-Instruct Q4_K_M<br/>:8092"]
    Render["Pillow 320×240 renderer<br/>app/renderer.py"]
    NX["Nextion UART driver<br/>app/nextion.py"]
    Server <-->|"/v1/chat/completions"| LLM
    Server --> Render
    Server <--> NX
  end

  Web["Web UI<br/>browser mirror :8091"]
  Touch["Nextion 2.4&quot; touchscreen<br/>optional"]

  Admiral -->|deploys| Container
  Render -->|PNG frames| Web
  Web -->|touch and keys| Server
  NX <-->|RGB565 rects + touch| Touch
```

The game server is Python's standard-library `ThreadingHTTPServer`. It has no web-framework dependency.

---

## Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/1_title.png" alt="Title screen" width="420"><br>
      <sub><b>Title screen</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/2_overworld.png" alt="Oakwood at day" width="420"><br>
      <sub><b>Oakwood at day</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/3_dialogue_confront.png" alt="Confronting a suspect whose eyes glowed white" width="420"><br>
      <sub><b>Confronting a suspect</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/4_notebook.png" alt="Detective notebook with a contradiction" width="420"><br>
      <sub><b>Detective notebook</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/5_ending_win.png" alt="CASE SOLVED ending" width="420"><br>
      <sub><b>Case solved</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/6_admiral_running.png" alt="Oakwood running on AdmiralOS" width="420"><br>
      <sub><b>Running on AdmiralOS</b></sub>
    </td>
  </tr>
</table>

---

## Hardware and performance

Measured on this project. Nothing below is an estimate from a spec sheet.

| | |
|---|---|
| Device | NVIDIA Jetson Orin Nano Super, 8 GB |
| OS | AdmiralOS, deployed from `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` with device isolation disabled so the host CUDA driver is injected |
| Model | Qwen2.5-3B-Instruct Q4_K_M, llama.cpp `b13584`, CUDA SM 8.7, all layers on the GPU (`-ngl 99`) |
| Display | 320×240 pixel art, browser mirror and optional Nextion |

**Live on AdmiralOS.** One playthrough served 4/4 dialogue turns from the local model, with no HTTP 500s:

| Metric | AdmiralOS live |
|---|---|
| Token generation | **~22.5 tok/s** (about 22–25 tok/s across turns) |
| End-to-end dialogue turn | **1.49 s average** |
| Turns served by the local LLM | **4/4** (0 fallbacks) |
| `GET /health` | **passing** |

The recorded demo shows later turns at **23.2**, **23.8**, and **27.7 tok/s**, with turn latencies of **1.29 s**, **1.31 s**, and **1.98 s**.

The browser mirror shows the latest turn's tok/s and latency in the **Speed** pill.

---

## Deploy on AdmiralOS

Anyone can replicate the live setup from the public image. No local build is required.

### What you need

- An NVIDIA Jetson Orin Nano (this project uses the Orin Nano Super, 8 GB) running **AdmiralOS**, enrolled in your organisation at [Admiral](https://admrl.co/).
- A computer or phone on the **same local network** as the Jetson, to open the game in a browser.
- An Admiral account that can create a configuration and roll it out to a fleet.
- Optional: a Nextion 2.4" touchscreen on the Jetson UART (see below). The browser mirror works without it.

The image is public, so the device does not need registry credentials:

```
ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
```

It is `linux/arm64` and already contains `llama-server` (CUDA), the Qwen2.5-3B-Instruct Q4_K_M model, and the game server. AdmiralOS injects the NVIDIA driver. Leave the configuration **Command** empty so the image entrypoint starts both servers.

### Admiral configuration

1. In Admiral, open **Configs > New Configuration**.
2. Set the image to `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson`.
3. Set these fields:

| Field | Value | Why |
|---|---|---|
| Image | `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` | Public `linux/arm64` CUDA image |
| Desired state | `RUNNING` | Start the game after rollout |
| Device isolation (`isolateDevices`) | `false` | Required so AdmiralOS injects the Jetson CUDA driver |
| Published ports | `8091` / `tcp` | Browser mirror and game API |
| Host network | off (default bridge) | Port publishing is enough |
| Command | empty | Use the image entrypoint |
| Environment (optional) | `NEXTION_PORT=/dev/ttyTHS1` and `NEXTION_BAUD=115200` | Only if a Nextion is wired. If no panel answers, the game stays in browser-only mode |

Do not publish `8092`. That port is the internal llama.cpp server.

4. Assign the configuration to the fleet that contains the Jetson, then start a rollout.
5. Wait until the rollout reports healthy. The image health check calls `GET http://127.0.0.1:8091/health` (start period 120 s, so the first model load can finish). A healthy response looks like `{"ok": true, "llm": true, ...}`.
6. Find the Jetson's local IP on its Admiral device page, then open:

```
http://<device-ip>:8091
```

7. Confirm the model is on the GPU: the HUD pill reads `LLM: Qwen2.5 3B Q4`, and after the first villager reply the **Speed** pill shows tok/s.

Tap the title screen, or press any key, to start.

`Dockerfile.jetson` is the recipe for that image: `linux/arm64` glibc userspace (`nvcr.io/nvidia/l4t-jetpack:r36.4.0`), `llama-server` built with `GGML_CUDA=ON` for SM 8.7, CUDA runtime libraries, and the 3B GGUF. It does not bundle NVIDIA driver packages.

GitHub Actions rebuilds the image on pushes to `main` that change the app, scripts, or `Dockerfile.jetson`. Documentation-only changes do not rebuild it.

![Oakwood running live on AdmiralOS on a Jetson Orin Nano Super](docs/screenshots/6_admiral_running.png)

## Nextion 2.4" UART

Optional. Wire a Nextion 2.4" Enhanced (`NX3224K024`) to Jetson UART1 (`/dev/ttyTHS1`) on the J12 40-pin header:

| Jetson J12 pin | Signal | Nextion wire |
|---|---|---|
| **Pin 2 or 4** | `5V` | Red (`+5V`) |
| **Pin 6** | `GND` | Black (`GND`) |
| **Pin 8** | `UART1_TXD` (3.3 V) | Yellow (`RX`) |
| **Pin 10** | `UART1_RXD` (3.3 V) | Blue (`TX`) |

Jetson J12 UART pins are **3.3 V logic**. Nextion TX is typically 3.3 V compatible, but check your module, and use a level shifter if it is not. If no Nextion answers on `/dev/ttyTHS1`, `app/nextion.py` falls back to browser-only mode and the web mirror keeps running. The driver sends RGB565 fill rectangles with a dirty-region diff, so no Nextion Editor `.tft` file is required.

---

## Controls and API

- **Walk:** `WASD`, arrow keys, tap a tile, or the on-screen D-pad
- **Talk / inspect an omen:** `Space`, `Enter`, or tap the NPC or omen
- **Dialogue replies:** `1` / `2` / `3`, or tap a choice
- **Detective notebook:** `C` or `NOTES` (`1`–`5` to accuse, `Enter` to confirm, `Esc` to go back)
- **Web toolbar:** `Auto` / `1×` / `2×` / `3×` scale, sound, mobile gamepad, new case, and live tok/s

| Method | Path | Purpose |
|---|---|---|
| `GET`, `HEAD` | `/` | Pixel-accurate browser mirror |
| `GET` | `/frame.png?scale=1..4` | Current 320×240 framebuffer as PNG |
| `GET` | `/api/state` | Game state and LLM telemetry |
| `GET` | `/health` | Health JSON: `ok`, `llm`, `model`, `nextion`, `uptime_s` |
| `POST` | `/api/touch` | `{"x": 0..319, "y": 0..239}` |
| `POST` | `/api/key` | `{"key": "ArrowUp"}` |
| `POST` | `/api/reset` | `{"seed": 42}` with an optional integer seed |

---

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

The suite uses the standard library plus Pillow and numpy. It does not need a running LLM or any hardware.

Live checks against a running server, with real LLM turns:

```bash
python3 tests/e2e_test.py        # smoke playthrough, saves screenshots
python3 tests/v3_test.py 1 2     # mechanics sweep across seeds
```

## Project structure

```
.
├── app/
│   ├── server.py          HTTP server, cached LLM monitor, SIGTERM shutdown
│   ├── game.py            Game state, pathfinding, mystery loop, telemetry
│   ├── mystery.py         Procedural case generator and uniqueness solver
│   ├── llm.py             llama-server client, JSON schema, faithfulness guard
│   ├── renderer.py        320×240 pixel-art renderer
│   ├── sprites.py         Sprites, tiles, landmarks, portraits
│   ├── font.py            5×7 bitmap font
│   ├── nextion.py         Nextion UART/USB driver
│   └── static/index.html  Browser mirror and Web Audio chiptune
├── docs/
│   ├── demo.gif           Highlight reel embedded above
│   └── screenshots/       Screenshots used in this README
├── scripts/
│   ├── entrypoint.sh      Starts llama-server and the game server
│   └── test_nextion.py    Standalone Nextion probe
├── tests/                 Unit tests, live checks, and sample captures
├── Dockerfile.jetson      Jetson Orin Nano CUDA image for AdmiralOS
├── SUBMISSION_CHECKLIST.md
└── LICENSE                MIT
```

## License

MIT. See [LICENSE](LICENSE).
