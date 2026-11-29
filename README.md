# PS5 Slim & QNB December 2026 Hybrid Monitor

24/7 hybrid monitoring system combining **Google Antigravity** (live AI browser check when your laptop is on) and **GitHub Actions** (hourly Playwright Chromium cloud fallback when your laptop is asleep/off), coordinated via `state.json` and **Telegram** alerts.

## Monitored Stores (6 Direct + QNB Installments)
1. **Dubai Phone**
2. **Vodafone Egypt Online Store**
3. **2B Egypt**
4. **Dream 2000**
5. **B.TECH**
6. **Raya Shop**
7. **QNB Egypt Free Installments** (main page, summary PDF, and individual merchant PDFs, automatically picking up any new December 2026 18/24-month electronics partner)

## Monitoring Criteria (Strict)
- **Product:** Brand-new Sony PlayStation 5 Slim Disc (CD) Edition 1TB ONLY (no Digital, 825GB, used, or refurbished).
- **Card:** QNB Egypt Visa Platinum Credit Card (QNB First).
- **Financing:** Strictly Triple Zero (0% interest, 0% admin fees, 0% down payment) on 18 or 24 months.
- **Budget Cap:** Monthly payment strictly under 3,000 EGP/month (`Total Price / Tenure < 3,000`).
- **Location:** Delivery to Alexandria, Egypt or in-store pickup in Alexandria.
- **Extras:** Early "Back in Stock" heads-up when a brand-new PS5 Slim Disc 1TB is in stock under 54,000 EGP while waiting for QNB's December update, plus one short daily 9:00 AM (Cairo) check-in ping on Telegram.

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
