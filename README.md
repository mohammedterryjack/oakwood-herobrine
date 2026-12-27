# Oakwood: Herobrine?

**A procedural retro RPG murder-mystery driven by an on-device local LLM — built for the [Holiday Pi Bake Off](https://admrl.co/holiday-pi-bake-off) on AdmiralOS.**

Someone dug a 2×2 tunnel in Oakwood's town square, planted redstone torches, and built a tiny sand pyramid. Villagers whisper about **Herobrine**. Every playthrough generates a brand-new, solver-verified mystery: **one random villager is Herobrine in disguise** and tells a single lie about where they were last night.

**Demo video (78 s):** [GitHub Release v1.0.0-bakeoff](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff) · [direct MP4](https://github.com/mohammedterryjack/oakwood-herobrine/releases/download/v1.0.0-bakeoff/oakwood-herobrine-demo.mp4)

Talk to five blocky villagers on a 320×240 pixel-art framebuffer (mirrored pixel-for-pixel to any browser and optionally driven live over UART to a **Nextion 2.4" 320×240 touchscreen** with zero `.tft` editor needed). A local **Qwen2.5-3B-Instruct** model running on **NVIDIA Jetson Orin Nano CUDA** via `llama.cpp` writes every villager's in-character replies in about 1.5 seconds on AdmiralOS, while a ground-truth faithfulness guard guarantees the LLM never breaks the logic puzzle or confesses.

---

## Gameplay

- **5 villagers, 5 locations** (`Library`, `Tower`, `Smithy`, `Tavern`, `Square`). Innocents tell the truth; Herobrine tells **one lie** about where they were.
- **8 actions before midnight** (`DAY` → `DUSK` → `NIGHT` → `MIDNIGHT`). Talking costs 1 turn; inspecting the 4 map omens (2×2 tunnel, dead tree, redstone torch, sand pyramid) is **free** and reveals where Herobrine actually was.
- **Omori-style emotional leverage** on every turn:
  - **CHARM** — warms the villager up to reveal their alibi, then who they saw.
  - **PRESS** — rattles the suspect. Press the real culprit and their **eyes flicker Herobrine white**; press an innocent twice and they refuse to talk.
  - **SILLY** — wildcard joke that can make the culprit slip up or win an innocent over.
  - **CONFRONT** — unlocks automatically when your notebook spots a contradiction.
- **Solve & Accuse** — open the Detective Notebook (`C` or `CLUES`), check contradictions, and accuse Herobrine before midnight. Every generated seed is brute-force checked so exactly one culprit fits the full evidence.

### The Cast
| Villager | Role | Voice |
|---|---|---|
| **Barnaby** | Librarian villager, brown robe | Says *"Hrmm"*, obsessed with books & emeralds |
| **Steve** | Jittery miner in a cyan shirt | Nervous about Herobrine, loves mining |
| **Alex** | Sharp redstone engineer | Practical, clever, sarcastic |
| **Grim** | Gentle iron golem | Speaks in ALL-CAPS, loves flowers |
| **Normal Steve** | Suspiciously normal guy in sunglasses | Insists he is totally normal (even when innocent!) |

---

## Architecture

```mermaid
flowchart LR
  subgraph Display["Display & Input (320x240)"]
    Browser["Browser Mirror (:8091)<br/>1x/2x/3x/Auto + Web Audio"]
    Nextion["Optional Nextion 2.4&quot; Touch<br/>UART (/dev/ttyTHS1 or ttyUSB0)<br/>2D rect merge + dirty diff"]
  end

  subgraph App["Python Game Server (app/server.py)"]
    Engine["Game State Machine (app/game.py)<br/>Procedural Solver (app/mystery.py)"]
    Render["320x240 Pixel Renderer<br/>(app/renderer.py + sprites.py)"]
    Guard["LLM Client & Faithfulness Guard<br/>(app/llm.py)"]
  end

  subgraph Inference["Local LLM (llama-server :8092)"]
    LLM["Qwen2.5-3B-Instruct Q4_K_M<br/>llama.cpp b13584 · CUDA SM 8.7 (-ngl 99)"]
  end

  Browser <-->|PNG frames + JSON touch/key| App
  Nextion <-->|RGB565 fill rects + 0x67 touch| App
  Engine --> Render
  Engine <--> Guard
  Guard <-->|/v1/chat/completions + JSON schema| LLM
```

---

## Screenshots

| Title | Oakwood at day | Confronting the culprit |
|---|---|---|
| ![Title screen](docs/screenshots/1_title.png) | ![Overworld](docs/screenshots/2_overworld.png) | ![Dialogue with white-eye glow](docs/screenshots/3_dialogue_confront.png) |

| Detective notebook | Case solved |
|---|---|
| ![Detective notebook](docs/screenshots/4_notebook.png) | ![Win screen](docs/screenshots/5_ending_win.png) |

---

## Measured Performance

**Live on AdmiralOS (current deployment).** Oakwood v2 runs on an **NVIDIA Jetson Orin Nano Super** under **AdmiralOS**, deployed from `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` with device isolation disabled so AdmiralOS injects the host CUDA driver (`libcuda.so.1`). A live playthrough served 4/4 dialogue turns from Qwen2.5-3B-Instruct on CUDA with no server errors:

| Metric | AdmiralOS live value |
|---|---|
| Token generation speed | **~22.5 tok/s** (about 22–25 tok/s across turns) |
| End-to-end dialogue turn latency | **1.49 s avg** |
| Dialogue turns served by the local LLM | **4/4** (0 fallbacks, 0 HTTP 500s) |
| Container health check (`GET /health`) | **passing** |

**Earlier JetPack baseline.** Before the AdmiralOS deployment, the same CUDA image was measured on JetPack 6.2.1 / L4T R36.4.4 (CUDA 12.6, SM 8.7, `-ngl 99`) across 3 full playthroughs (17 dialogue turns):

| Metric | JetPack baseline |
|---|---|
| Token generation speed | 27.0 tok/s avg (min 24.3, max 28.9 tok/s) |
| End-to-end dialogue turn latency | 1.37 s avg (min 0.86 s, max 2.54 s) |
| Model cold-load time | ~3.3 s |
| Peak GPU utilization (`tegrastats GR3D_FREQ`) | 99% |
| System unified RAM under load | ~3.4 GB / 7.6 GB |
| GPU temperature / peak board power | 62.6 °C / 15.5 W (`VDD_IN`) |

The browser mirror shows the latest turn's tok/s and latency in the **Speed** pill.

---

## Deploy on AdmiralOS (Jetson Orin Nano CUDA)

`Dockerfile.jetson` follows the [AdmiralOS Jetson Orin CUDA guide](https://docs.admrl.co/core-concepts/jetson-orin-cuda/):
- `linux/arm64` glibc userspace (`nvcr.io/nvidia/l4t-jetpack:r36.4.0`)
- Bundles `llama-server` built with `GGML_CUDA=ON` (`CMAKE_CUDA_ARCHITECTURES=87`), CUDA runtime libraries (`libcudart`, `libcublas`), and the `Qwen2.5-3B-Instruct-Q4_K_M` GGUF model
- **Does not** bundle conflicting host NVIDIA driver packages — `libcuda.so.1` is injected automatically by AdmiralOS (or `--runtime nvidia` on JetPack)
- Includes `HEALTHCHECK` against `http://127.0.0.1:8091/health`

### Admiral Portal Settings
1. Enrol an NVIDIA Jetson Orin Nano (or another AdmiralOS device with aarch64 + NVIDIA GPU) in [Admiral](https://admrl.co/).
2. Create an app from the prebuilt public `linux/arm64` image `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson` (or build it from `Dockerfile.jetson` in [`mohammedterryjack/oakwood-herobrine`](https://github.com/mohammedterryjack/oakwood-herobrine)).
3. Deploy it with **device isolation disabled** so the CUDA driver is injected into the container:
   - `isolateDevices: false` (required for Jetson CUDA)
   - Expose port `8091` (web mirror). Port `8092` (`llama-server`) is optional and only needed for debugging.
   - Optional env vars: `NEXTION_PORT=/dev/ttyTHS1` (auto-falls back to browser-only if no panel answers), `NEXTION_BAUD=115200`
4. Wait for the rollout health check (`GET /health` on port 8091) to pass, then open `http://<device-ip>:8091`.
5. Check the LLM is on the GPU: the HUD pill reads `LLM: Qwen2.5 3B Q4`, and after the first reply the **Speed** pill shows tok/s.

The image is rebuilt automatically by GitHub Actions on every push to `main` that changes the app, scripts, or `Dockerfile.jetson`.

![Oakwood running live on AdmiralOS (Jetson Orin Nano Super)](docs/screenshots/6_admiral_running.png)

---

## Run on JetPack Docker (NVIDIA Jetson Orin Nano)

```bash
# Pull prebuilt linux/arm64 CUDA image from GHCR (or build locally with Dockerfile.jetson):
docker pull ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
# docker build -f Dockerfile.jetson -t ghcr.io/mohammedterryjack/oakwood-herobrine:jetson .

# Browser-only or with Nextion wired to Jetson 40-pin header UART1 (/dev/ttyTHS1):
docker run -d --name tiny-town-test --restart unless-stopped \
  --runtime nvidia \
  --device /dev/ttyTHS1 -e NEXTION_PORT=/dev/ttyTHS1 \
  -p 8091:8091 -p 8092:8092 \
  ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
```

Open `http://<jetson-ip>:8091` in any desktop or mobile browser.

---

## Run on Raspberry Pi 5 / CPU (Original Dockerfile)

The original multi-arch CPU `Dockerfile` (`linux/arm64` + `linux/amd64`, Qwen2.5-1.5B-Instruct) is preserved untouched:

```bash
docker build -t tiny-town .
docker run --rm -p 8090:8090 tiny-town

# With a Nextion NX3224K024 USB-serial touchscreen:
docker run --rm -p 8090:8090 --device /dev/ttyUSB0 -e NEXTION_BAUD=921600 tiny-town
```

---

## Optional Nextion 2.4" Wiring (Jetson Orin Nano J12 40-Pin Header)

If connecting a Nextion 2.4" Enhanced (`NX3224K024`) directly to Jetson UART1 (`/dev/ttyTHS1`):

| Jetson J12 Pin | Signal | Nextion Wire |
|---|---|---|
| **Pin 2 or 4** | `5V` | Red (`+5V`) |
| **Pin 6** | `GND` | Black (`GND`) |
| **Pin 8** | `UART1_TXD` (3.3V) | Yellow (`RX`) |
| **Pin 10** | `UART1_RXD` (3.3V) | Blue (`TX`) |

> **Note:** Jetson J12 UART pins are **3.3V logic** (Nextion TX is typically 3.3V-compatible, but verify your module or use a voltage divider/level shifter if needed). When no Nextion responds on `/dev/ttyTHS1`, `app/nextion.py` automatically falls back to browser-only mode without interrupting the web mirror.

---

## Controls & API

- **Walk:** `WASD` / Arrow keys, tap any tile on the map, or use the on-screen D-pad
- **Talk / Inspect Omen:** `Space` / `Enter` or tap an NPC / omen
- **Dialogue Replies:** `1` / `2` / `3` or tap a choice
- **Detective Notebook:** `C` or `CLUES` (`1`–`5` to accuse, `Enter` to confirm, `Esc` to go back)
- **Web Mirror Toolbar:** `Auto` / `1× Nextion (320×240)` / `2×` / `3×` scale toggles, Sound toggle, mobile Gamepad toggle, New Case reset, and live `tok/s` inference telemetry

### HTTP Endpoints
- `GET /` — responsive pixel-accurate web mirror
- `GET /frame.png?scale=1..4` — live 320×240 RGB framebuffer PNG
- `GET /api/state` — full game state + live LLM inference telemetry
- `GET /health` — container healthcheck JSON (`ok`, `llm`, `model`, `nextion`, `uptime_s`)
- `POST /api/touch` `{"x": 0..319, "y": 0..239}`
- `POST /api/key` `{"key": "ArrowUp"}`
- `POST /api/reset` `{"seed": 42}` (optional integer seed)

---

## Running Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

The suite uses only the standard library plus Pillow/numpy and needs no running LLM or hardware.

Live end-to-end checks against a running server (real LLM turns):

```bash
python3 tests/e2e_test.py        # smoke playthrough, saves screenshots
python3 tests/v3_test.py 1 2     # full mechanics sweep across seeds
```

## Project Layout

```
app/
  server.py        HTTP server, cached LLM monitor, graceful SIGTERM shutdown
  game.py          Game state machine, BFS pathfinding, mystery loop, telemetry
  mystery.py       Procedural case generator + brute-force uniqueness solver
  llm.py           llama-server client, JSON schema, faithfulness guard, voice rules
  renderer.py      320x240 pixel-art renderer (Day/Dusk/Night, portraits, notebook)
  sprites.py       Pixel art sprites, tiles, landmarks, 4-emotion portraits
  font.py          5x7 bitmap font
  nextion.py       Nextion UART/USB driver (2D rect merge, dirty diff, 0x67 touch)
  static/index.html Responsive browser mirror + Web Audio chiptune synth
scripts/
  entrypoint.sh    Starts llama-server + game server with clean signal forwarding
  test_nextion.py  Standalone Nextion hardware probe
tests/
  test_oakwood.py  Automated unit + HTTP API + Nextion + solver test suite
docs/screenshots/  Current in-game screenshots used above
Dockerfile         Original Raspberry Pi 5 / CPU multi-arch image
Dockerfile.jetson  NVIDIA Jetson Orin Nano CUDA image (JetPack + AdmiralOS)
LICENSE            MIT License
```

## License

MIT. See [LICENSE](LICENSE).
