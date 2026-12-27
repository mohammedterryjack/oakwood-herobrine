# Holiday Pi Bake Off — Submission Checklist

**Deadline:** Sunday **17 January 2027**, 11:59 pm AEDT (**12:59 pm UTC / GMT**)
**Entry Email:** `bakeoff@admrl.co`
**Required GitHub Topic:** `holiday-pi-bake-off`

Official rules: https://admrl.co/holiday-pi-bake-off

---

## 1. Eligibility and entry requirements

- [x] Runs on Admiral: Oakwood v2 is deployed live on AdmiralOS on the NVIDIA Jetson Orin Nano Super (`isolateDevices: false`, CUDA driver injected).
- [x] Public GitHub repository with a Dockerfile and a README: https://github.com/mohammedterryjack/oakwood-herobrine
- [x] Repository topic `holiday-pi-bake-off`.
- [x] README explains how to reproduce the project on Admiral (see "Deploy on AdmiralOS").
- [x] 60–120 second demo published publicly: 77 s video on [GitHub Release v1.0.0-bakeoff](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff). A 16 s animated preview is embedded at the top of the README from [`docs/demo.gif`](docs/demo.gif).
- [x] Entry emailed to `bakeoff@admrl.co` (27 Dec 2026). Updates can be emailed again until entries close.
- [x] MIT `LICENSE` included.

## 2. Local code and verification

- [x] Game logic, faithfulness guard, Nextion fallback, server health/telemetry, and responsive web UI.
- [x] Automated test suite: `python3 -m unittest discover -s tests -p 'test_*.py'`.
- [x] Live AdmiralOS playthrough: 4/4 turns from Qwen2.5-3B on CUDA, ~22.5 tok/s, 1.49 s average turn, no HTTP 500s.
- [x] Original Raspberry Pi 5 `Dockerfile` kept for CPU / Pi reproduction.

## 3. Optional follow-ups

- [ ] Replace the demo video on the release if an upgraded AdmiralOS capture is recorded (keep it 60–120 s).
- [ ] If a replacement Nextion 2.4" screen arrives, wire it to J12 pins 2/4 (5V), 6 (GND), 8 (TXD to RX), 10 (RXD from TX) and set `NEXTION_PORT=/dev/ttyTHS1`.
