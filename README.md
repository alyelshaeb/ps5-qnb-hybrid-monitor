# PS5 Slim & QNB December 2026 Hybrid Monitor

24/7 hybrid monitoring system combining **Google Antigravity** (live AI browser check when your laptop is on) and **GitHub Actions** (hourly cloud fallback when your laptop is asleep/off), coordinated via `state.json` and **Telegram** alerts.

## Monitoring Criteria (Strict)
- **Product:** Brand-new Sony PlayStation 5 Slim Disc (CD) Edition 1TB ONLY (no Digital, 825GB, used, or refurbished).
- **Card:** QNB Egypt Visa Platinum Credit Card (QNB First).
- **Financing:** Strictly Triple Zero (0% interest, 0% admin fees, 0% down payment) on 18 or 24 months.
- **Budget Cap:** Monthly payment strictly under 3,000 EGP/month (`Total Price / Tenure < 3,000`).
- **Location:** Delivery to Alexandria, Egypt or in-store pickup in Alexandria.

## How the Hybrid Heartbeat Works
1. **Laptop Active (`run_local_check.ps1`):** Runs hourly and immediately (with a 15-second network delay) on workstation unlock or system wake. Syncs `state.json`, runs Antigravity (`agy -p`) against `local_check_prompt.txt`, and pushes a fresh `last_laptop_heartbeat` timestamp to GitHub.
2. **Laptop Asleep/Off (`.github/workflows/ps5_monitor.yml`):** Runs every hour via GitHub Actions cron (`0 * * * *`). If `last_laptop_heartbeat` is younger than 70 minutes, it prints `Laptop is active, skipping cloud check` and exits. Otherwise, `monitor.py` inspects the stores and QNB pages, sends Telegram alerts if anything qualifies, and commits `state.json`.
3. **Wake-Up Verification:** Whenever your laptop wakes or unlocks, `run_local_check.ps1` always executes a full Antigravity live verification immediately—even if GitHub Actions alerted minutes earlier.

## Setup
1. **Install Antigravity CLI (`agy`)** (if not yet installed):
   ```powershell
   irm https://antigravity.google/cli/install.ps1 | iex
   ```
2. **Local `.env`:** Copy `.env.example` to `.env` (gitignored) and set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
3. **GitHub Secrets:** In your public GitHub repository, go to **Settings -> Secrets and variables -> Actions** and add:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
4. **Windows Scheduled Tasks** (run PowerShell as Administrator):
   ```powershell
   powershell -ExecutionPolicy Bypass -File "C:\Users\cavo center\.gemini\antigravity\scratch\ps5-qnb-hybrid-monitor\setup_windows_tasks.ps1"
   ```
