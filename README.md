# PS5 Slim & QNB December 2026 Hybrid Monitor

24/7 hybrid monitoring system combining **Google Antigravity** (live AI browser check when your laptop is on) and **GitHub Actions** (hourly Playwright Chromium cloud fallback when your laptop is asleep/off), coordinated via `state.json` and **Telegram** alerts.

## Monitored Stores (Both Direct Pages & Live Store Search)
1. **Dubai Phone**
2. **Vodafone Egypt Online Store**
3. **2B Egypt**
4. **Dream 2000**
5. **B.TECH**
6. **Raya Shop**
7. **Amazon Egypt**
8. **Noon Egypt**
9. **Cairo Sales**
10. **QNB Egypt Free Installments + Early News Watcher** (tracks official pages/PDFs plus early December 2026 news announcements)

## Monitoring Criteria (Strict)
- **Product:** Brand-new Sony PlayStation 5 Slim Disc (CD) Edition 1TB ONLY (standalone consoles and brand-new 1TB Disc bundles with extra controller or free games; no Digital, 825GB, used, refurbished, or accessories).
- **Card:** QNB Egypt Visa Platinum Credit Card (QNB First).
- **Financing:** Strictly Triple Zero (0% interest, 0% admin fees, 0% down payment) on 18 or 24 months.
- **Budget Cap:** Monthly payment strictly under 3,000 EGP/month (`Total Price / Tenure < 3,000`).
- **Location:** Delivery to Alexandria, Egypt or **in-store pickup at any Alexandria branch**.

## Telegram Commands & Extra Alerts
- Message your bot **`status`** anytime for the latest stock & prices across all 9 stores.
- Message **`check`** to run a fresh live check right away.
- Message **`help`** to see available commands.
- **Big Price Drop Alerts:** Instant Telegram alert if any in-stock store drops its price by **2,000 EGP or more**.
- **Daily Check-In & Health Watchdog:** One short check-in every morning around 9:00 AM Cairo time, plus automatic health alerts if checks stall or fail repeatedly.

## Setup
1. **Install Antigravity CLI (`agy`)**:
   ```powershell
   irm https://antigravity.google/cli/install.ps1 | iex
   ```
2. **Local `.env`:** Copy `.env.example` to `.env` (gitignored) and set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
3. **GitHub Secrets:** In your public GitHub repository, go to **Settings -> Secrets and variables -> Actions** and add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
4. **Windows Scheduled Tasks** (run PowerShell as Administrator):
   ```powershell
   powershell -ExecutionPolicy Bypass -File "C:\Users\cavo center\.gemini\antigravity\scratch\ps5-qnb-hybrid-monitor\setup_windows_tasks.ps1"
   ```
