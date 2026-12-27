# PS5, NBE/QNB & Internal SSD Hybrid Monitor

24/7 hybrid monitoring system combining **local laptop checks** (`run_local_check.ps1` + headless browser/AI verification), **GitHub Actions** (`.github/workflows/ps5_monitor.yml` Playwright Chromium cloud fallback), **Cloudflare Worker** (`cloudflare-worker/worker.js` Telegram webhook & remote power switch), and the standalone **PS5 Internal SSD Cash Watcher** (`ssd_watcher/`), coordinated via `state.json` and **Telegram** alerts.

## Project Layout (`ps5-qnb-hybrid-monitor/`)
- **`PS5_Searcher/`** — Everything for finding PS5 & SSD prices and running simulations:
  - `monitor.py` — Unified 26-store PS5 monitor (Slim Digital 825GB primary + Slim Disc 1TB & 2-controller bundles), NBE/QNB installment engine, Telegram alerts, and SIP/Gemini voice bridge.
  - `monitor_config.json` — Feature flags (`enable_nbe_monitoring`, `enable_qnb_monitoring`).
  - `ssd_watcher/` — Standalone PS5 M.2 NVMe Gen4 (built-in heatsink, 1TB/2TB under 10,000 EGP) cash watcher (`ssd_monitor.py`, `run_ssd_check.ps1`, `test_ssd_watcher.py`).
  - `run_local_check.ps1`, `retry_if_interrupted.ps1`, `fetch_local_snapshot.ps1`, `fetch_single_url.ps1`, `capture_screenshot.ps1`, `run_local_phase1.ps1`, `run_local_phase2.ps1` — Local checking helpers.
  - `setup_windows_tasks.ps1`, `make_tasks_silent.ps1`, `make_tasks_silent.bat` — Windows Task Scheduler setup & silent-execution configurators for all 5 `PS5_*` tasks.
  - `test_v2_suite.py` — Automated 43-case verification suite.
- **`Jarvis_System/`** — Everything for Jarvis voice calls, Telegram bot, and the ON/OFF power switch:
  - `jarvis_inbound_listener.ps1`, `jarvis_live_bridge.cs`, `send_sip_call.ps1` — Two-way voice bridge & SIP phone calling.
  - `check_power_state.ps1`, `jarvis_toggle.ps1`, `JARVIS_ON_OFF.vbs` — Remote/local ON & OFF power switch.
  - `cloudflare-worker/worker.js` — 24/7 Telegram bot command webhook, remote pause/resume switch, and GitHub Actions dispatch proxy.
- **Shared root files** — `state.json` (kept at root for zero-downtime live cloud sync), `run_silent.vbs`, `requirements.txt`, `.env` (gitignored), `logs/`.

## Monitored Stores (24 Egypt Retailers)
1. **Dubai Phone** (`dubai_phone`)
2. **Vodafone Egypt** (`vodafone_egypt`)
3. **2B Egypt** (`2b_egypt`)
4. **Dream 2000** (`dream_2000`)
5. **B.TECH** (`btech`)
6. **Raya Shop** (`raya`)
7. **Amazon Egypt** (`amazon_eg`)
8. **Noon Egypt** (`noon_eg`)
9. **Cairo Sales** (`cairo_sales`)
10. **Games 2 Egypt** (`games2egypt`)
11. **Games World Egypt** (`games_world_eg`)
12. **Elghazawy** (`elghazawy`)
13. **Raneen** (`raneen`)
14. **Miami Center** (`miami_center`)
15. **Carrefour Egypt** (`carrefour_eg`)
16. **Tradeline** (`tradeline`)
17. **Switch Plus** (`switch_plus`)
18. **2B Gaming** / **Egypt Game Store** (`egypt_game_store`)
19. **Smartech** (`smartech`)
20. **CompuMarts** (`compumarts`)
21. **Ehab Group** (`ehab_group`)
22. **XPRS** (`xprs`)
23. **Shamy Stores** (`shamy_stores`)
24. **Taha Game Shop** (`taha_game_shop`)

Plus `ssd_watcher/` scanning **El Badr Group**, **El Nekhely Technology**, **CompuMarts Egypt**, **Maximum Hardware**, and **Amazon Egypt**.

## Monitoring Criteria
- **Consoles:** Brand-new Sony PlayStation 5 Slim Digital Edition 825GB (primary) and PS5 Slim Disc Edition 1TB (plus 2-controller bundles), excluding used/refurbished/open-box/PS5 Pro.
- **Financing:** NBE (National Bank of Egypt, 50,000 EGP limit with Direction 1 Alexandria cash-split & Direction 2 full-card routing) and optional QNB Egypt Triple Zero offers, honoring Alexandria availability.
- **SSD Watcher:** Brand-new PS5-compatible Gen4 NVMe M.2 1TB/2TB SSDs with built-in heatsink under 10,000 EGP cash.

## Telegram Commands & Alerts
- `/status` or `status` — Latest stock & installment summary.
- `/full` or `full` — Full 24-store breakdown.
- `/check` or `check` — Trigger an immediate cloud/local check.
- `/power_on`, `/power_off` — Remote pause/resume toggle.

## Setup
1. **Python Environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   ```
2. **Local `.env`:** Copy `.env.example` to `.env` (gitignored) and configure your local credentials.
3. **GitHub Secrets:** Configure repository secrets in **Settings -> Secrets and variables -> Actions** for cloud fallback workflows.
4. **Windows Scheduled Tasks** (run PowerShell as Administrator):
   ```powershell
   powershell -ExecutionPolicy Bypass -File "D:\My Files\Work\JARVIS\ps5-qnb-hybrid-monitor\setup_windows_tasks.ps1"
   ```
   Or update existing tasks to silent `$PSScriptRoot` paths:
   ```powershell
   powershell -ExecutionPolicy Bypass -File "D:\My Files\Work\JARVIS\ps5-qnb-hybrid-monitor\make_tasks_silent.ps1"
   ```
