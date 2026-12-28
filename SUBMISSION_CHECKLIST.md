# Holiday Pi Bake Off — Submission Checklist

**Deadline:** Sunday **17 January 2027**, 11:59 pm AEDT (**12:59 pm UTC / GMT**)
**Entry Email:** `bakeoff@admrl.co`
**Required GitHub Topic:** `holiday-pi-bake-off`

Official rules: https://admrl.co/holiday-pi-bake-off

---

## 1. Eligibility and entry requirements

- [x] Runs on Admiral: **Oakwood: Keep the Beacon Lit** (v11 with progressive level unlocking) is deployed live in Docker on **AdmiralOS** on the NVIDIA Jetson Orin Nano Super (`isolateDevices: false`, CUDA driver injected).
- [x] Public GitHub repository with a Dockerfile and a README: https://github.com/mohammedterryjack/oakwood-herobrine
- [x] Repository topic `holiday-pi-bake-off`.
- [x] README explains how to reproduce the project on Admiral (see "Replicate on Jetson with AdmiralOS (Docker)").
- [x] 60–120 second demo published publicly: **86 s HD video** (1280×720 H.264 + AAC audio) on [GitHub Release `v1.0.0-bakeoff`](https://github.com/mohammedterryjack/oakwood-herobrine/releases/tag/v1.0.0-bakeoff). A **26 s animated preview** is embedded at the top of the README from [`docs/demo.gif`](docs/demo.gif).
- [x] Entry emailed to `bakeoff@admrl.co` (27 Dec 2026). Updates can be emailed again until entries close.
- [x] MIT `LICENSE` included.

## 2. Local code and live Jetson CUDA verification

- [x] Deterministic Public Goods / Free-Rider engine with the free, player-only Challenge wager (strictly more wins; a draw or less loses; payouts capped at the loser's wallet), verified with a 100-seed simulation on each of Lv 1–6.
- [x] Automated test suite: `python3 -m unittest discover -s tests -p 'test_*.py'` (18/18 passing).
- [x] Live AdmiralOS CUDA playthrough on v8: **5/5** batched Dusk Pledges `source=llm` (avg 3.14 s), **5/5** Midnight Reactions `source=llm` (avg 0.68 s), live End-of-Game Strategy Debrief `source=llm` with 0 hallucinated numbers, `/favicon.ico` 204, strict integer validation returning 400 on `"2"` / booleans.
