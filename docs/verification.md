# Project Verification

Historical record of the project's initial release and live testing on the Jetson.

---

## 1. Packaging, deployment and demo

- [x] Runs on Admiral: **Oakwood: Keep the Beacon Lit** (v11 with progressive level unlocking) is deployed live in Docker on **AdmiralOS** on the NVIDIA Jetson Orin Nano Super (`isolateDevices: false`, CUDA driver injected).
- [x] Public GitHub repository with a Dockerfile and a README: https://github.com/mohammedterryjack/oakwood-herobrine
- [x] README explains how to reproduce the project on Admiral (see [Run it on a Jetson with AdmiralOS](../README.md#run-it-on-a-jetson-with-admiralos)).
- [x] Initial release demo: **86 s HD video** (1280×720 H.264 + AAC audio), available from [GitHub Releases](https://github.com/mohammedterryjack/oakwood-herobrine/releases). An animated preview is embedded at the top of the README from [`docs/demo.gif`](demo.gif).
- [x] MIT [LICENSE](../LICENSE) included.

## 2. Local code and live Jetson CUDA verification

- [x] Deterministic Public Goods / Free-Rider engine with the free, player-only Challenge wager (strictly more wins; a draw or less loses; payouts capped at the loser's wallet), verified with a 100-seed simulation on each of Lv 1–6.
- [x] Automated test suite: `python3 -m unittest discover -s tests -p 'test_*.py'` (18/18 passing).
- [x] Live AdmiralOS CUDA playthrough on v8: **5/5** batched Dusk Pledges `source=llm` (avg 3.14 s), **5/5** Midnight Reactions `source=llm` (avg 0.68 s), live End-of-Game Strategy Debrief `source=llm` with 0 hallucinated numbers, `/favicon.ico` 204, strict integer validation returning 400 on `"2"` / booleans.
