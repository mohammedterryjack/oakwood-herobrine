# Holiday Pi Bake Off — Submission Checklist

**Deadline:** Sunday **17 January 2027**, 11:59 pm AEDT (**12:59 pm UTC / GMT**)
**Entry Email:** `bakeoff@admrl.co`
**Required GitHub Topic:** `holiday-pi-bake-off`

---

## 1. Local Code & Verification (Done)
- [x] Game logic, faithfulness guard, Nextion fallback, server health/telemetry, and responsive Web UI polished in `/workspace/tiny-town`
- [x] Automated test suite (`tests/test_oakwood.py`) passing **15/15** on box and inside Jetson arm64 container
- [x] Live Jetson Orin Nano CUDA container (`tiny-town:jetson`) verified at **27.0 tok/s avg**, **99% peak GPU**, **1.37s avg turn latency**, 0 tracebacks
- [x] Original Raspberry Pi 5 `Dockerfile` kept untouched

---

## 2. Remaining Manual Steps for Mohammed

### A. Flash AdmiralOS on a Spare microSD (Jetson Orin Nano)
- [ ] Use a **spare microSD card** (keep your working JetPack 6.2.1 SD card intact as backup).
- [ ] Create a free [Admiral](https://admrl.co/) account (free up to 5 devices, no credit card).
- [ ] Flash AdmiralOS for Jetson Orin Nano onto the spare microSD and enroll the Jetson in your Admiral dashboard.

### B. Push Container Image & Deploy on Admiral
- [x] Push `linux/arm64` CUDA image to public GitHub Container Registry: `ghcr.io/mohammedterryjack/oakwood-herobrine:jetson`
- [ ] In the Admiral portal, deploy the image with:
  - `isolateDevices: false` (required for Jetson CUDA driver injection)
  - Port `8091` exposed
- [ ] Verify inside the Admiral userspace:
  ```bash
  cat /run/admrl/nvidia/manifest.json
  curl -fsS http://127.0.0.1:8091/health
  ```
- [ ] *(Optional)* Once your replacement Nextion 2.4" screen arrives, wire it to J12 Pins 2/4 (5V), 6 (GND), 8 (TXD→RX), 10 (RXD←TX) and set `NEXTION_PORT=/dev/ttyTHS1`.

### C. Publish Public GitHub Repository
- [x] Initialize git in `tiny-town/` with clean `.gitignore` (excluding `models/`, `vendor/`, `logs/`, `bin/`, `demo/`, secrets) and self-contained `Dockerfile.jetson`.
- [x] Push to public GitHub repository: https://github.com/mohammedterryjack/oakwood-herobrine
- [x] Add required repository topic: **`holiday-pi-bake-off`**

### D. Record 60–120 Second Demo Video
Upload publicly (YouTube, X/Twitter, Loom, etc.). Suggested shot list (~90 seconds):
1. **0:00–0:15 — Hook & Hardware:** Show the Jetson Orin Nano running AdmiralOS (plus optional Nextion screen / phone + laptop browser mirror side-by-side).
2. **0:15–0:35 — Explore & Omens:** Start a fresh case, walk around Oakwood, inspect a free map omen (2×2 tunnel / sand pyramid), show the pixel-art 1× Nextion vs 2×/3× view.
3. **0:35–1:05 — Live Local LLM Interrogation:** Talk to Barnaby, Grim (ALL-CAPS!), and press the culprit to trigger the **Herobrine white-eye glow** — highlight the live `~27 tok/s` CUDA telemetry pill in the HUD!
4. **1:05–1:25 — Deduction & Ending:** Open the Detective Notebook, show the contradiction, accuse Herobrine, trigger `CASE SOLVED! Patch Notes: Removed Herobrine.`
5. **1:25–1:35 — AdmiralOS Wrap-Up:** Quick flash of the Admiral dashboard / container healthcheck & repo link.

### E. Send Submission Email (Review Before Sending)
- **To:** `bakeoff@admrl.co`
- **Subject:** `Holiday Pi Bake Off Entry: Oakwood: Herobrine? (Jetson Orin Nano + Local LLM RPG)`
- **Body (fill in links before sending):**

```text
Hi Admiral team,

Here is my entry for the Holiday Pi Bake Off: "Oakwood: Herobrine?" — a procedural retro 320x240 RPG mystery running on an NVIDIA Jetson Orin Nano under AdmiralOS, powered by an on-device Qwen2.5-3B-Instruct LLM via llama.cpp CUDA (~27 tok/s, 99% GPU) with a pixel-accurate browser mirror and live UART Nextion 2.4" touchscreen driver.

- GitHub Repository (tagged holiday-pi-bake-off): https://github.com/mohammedterryjack/oakwood-herobrine
- Prebuilt Jetson ARM64 Container Image (GHCR): ghcr.io/mohammedterryjack/oakwood-herobrine:jetson
- Demo Video (60-120s): <PASTE_DEMO_VIDEO_URL>
- Hardware: NVIDIA Jetson Orin Nano Super (also includes multi-arch Raspberry Pi 5 CPU Dockerfile)

Thanks for running such a fun challenge!

Best,
Mohammed
```
