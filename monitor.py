"""Cloud fallback monitor for PS5 Slim Disc 1TB & QNB Egypt Triple Zero offers."""

from __future__ import annotations

import argparse
import copy
import html
import io
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from pypdf import PdfReader

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

REPO_ROOT = Path(__file__).resolve().parent
STATE_FILE = REPO_ROOT / "state.json"
HEARTBEAT_MAX_AGE = timedelta(minutes=70)
HEALTH_GAP_MAX = timedelta(hours=4)
MAX_MONTHLY_EGP = 3000.0
EARLY_STOCK_MAX_EGP = 54000.0
PRICE_DROP_THRESHOLD_EGP = 2000.0
CAIRO_TZ = timezone(timedelta(hours=2))

ALEXANDRIA_BRANCH_KEYWORDS = (
    "alexandria",
    "smouha",
    "semouha",
    "san stefano",
    "sanstefano",
    "city centre alexandria",
    "city center alexandria",
    "gleem",
    "louran",
    "stanley",
    "sidi gaber",
    "miami",
    "roushdy",
    "kafr abdo",
    "mandara",
    "agamy",
    "الإسكندرية",
    "الاسكندرية",
    "سموحة",
    "سان ستيفانو",
    "سيدي جابر",
    "ميامي",
    "رشدي",
    "لوران",
    "جليم",
)

QNB_PAGE_URL = "https://www.qnb.com.eg/sites/qnb/qnbegypt/page/en/enfreeinstall.html"
QNB_SUMMARY_PDF_URL = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enfreeinstallment"

QNB_MERCHANTS = {
    "vodafone_egypt": {
        "name": "Vodafone Egypt",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/envodaf",
    },
    "dubai_phone": {
        "name": "Dubai Phone",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endubaiphone",
    },
    "dream_2000": {
        "name": "Dream 2000",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endream2000",
    },
    "2b_egypt": {
        "name": "2B Egypt",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/en2B",
    },
    "raya": {
        "name": "Raya Shop",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enraya",
    },
    "btech": {
        "name": "B.TECH",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enbtech",
    },
    "amazon_eg": {
        "name": "Amazon Egypt",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enAmazon",
    },
    "cairo_sales": {
        "name": "Cairo Sales",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/encairosales",
    },
    "switch_plus": {
        "name": "Switch Plus",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enSwitchPlus",
    },
}

TARGET_STORES = {
    "dubai_phone": {
        "name": "Dubai Phone",
        "direct_url": "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)",
        "search_url": "https://www.dubaiphone.net/en/shop?search=playstation+5",
        "slow_site": False,
    },
    "vodafone_egypt": {
        "name": "Vodafone Egypt E-Shop",
        "direct_url": "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty",
        "search_url": "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming",
        "slow_site": True,
    },
    "2b_egypt": {
        "name": "2B Egypt",
        "direct_url": "https://2b.com.eg/en/sony-playstation-5-standard-slim.html",
        "search_url": "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim",
        "slow_site": False,
    },
    "dream_2000": {
        "name": "Dream 2000",
        "direct_url": "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version",
        "search_url": "https://dream2000.com/en/search?q=playstation+5",
        "slow_site": False,
    },
    "btech": {
        "name": "B.TECH",
        "direct_url": "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
        "search_url": "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB",
        "slow_site": False,
    },
    "raya": {
        "name": "Raya Shop",
        "direct_url": None,
        "search_url": "https://www.rayashop.com/en/game-consoles",
        "slow_site": False,
    },
    "amazon_eg": {
        "name": "Amazon Egypt",
        "direct_url": "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ",
        "search_url": "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en",
        "slow_site": False,
    },
    "noon_eg": {
        "name": "Noon Egypt",
        "direct_url": "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab",
        "search_url": "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB",
        "slow_site": False,
    },
    "cairo_sales": {
        "name": "Cairo Sales",
        "direct_url": None,
        "search_url": "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc",
        "slow_site": False,
    },
    "games2egypt": {
        "name": "Games2Egypt",
        "direct_url": "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty",
        "search_url": "https://www.games2egypt.com/playstation-5",
        "slow_site": False,
    },
    "games_world_eg": {
        "name": "Games World Egypt",
        "direct_url": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty",
        "search_url": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console",
        "slow_site": False,
    },
    "elghazawy": {
        "name": "Elghazawy",
        "direct_url": "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01",
        "search_url": "https://elghazawy.com/en/search?keyword=PlayStation+5+Slim",
        "slow_site": False,
    },
}

STORE_DEFAULT_URLS = {
    "btech": "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
    "amazon_eg": "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ",
    "noon_eg": "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab",
    "dubai_phone": "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)",
    "vodafone_egypt": "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty",
    "2b_egypt": "https://2b.com.eg/en/sony-playstation-5-standard-slim.html",
    "dream_2000": "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version",
    "raya": "https://www.rayashop.com/en/game-consoles",
    "cairo_sales": "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc",
    "games2egypt": "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty",
    "games_world_eg": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty",
    "elghazawy": "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01",
}

STORE_QNB_OFFER_PAGES = {
    "2b_egypt": {
        "name": "2B Egypt",
        "url": "https://2b.com.eg/en/bank-installment",
    },
    "dubai_phone": {
        "name": "Dubai Phone",
        "url": "https://www.dubaiphone.net/en/qnb",
    },
    "dream_2000": {
        "name": "Dream 2000",
        "url": "https://dream2000.com/en/pages/new-installment-design",
    },
    "raya": {
        "name": "Raya Shop",
        "url": "https://www.rayashop.com/en/installment-with-qnb-triple-zero",
    },
    "btech": {
        "name": "B.TECH",
        "url": "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
    },
}

STORE_DISPLAY_ORDER = [
    ("btech", "B.TECH"),
    ("amazon_eg", "Amazon Egypt"),
    ("noon_eg", "Noon Egypt"),
    ("dubai_phone", "Dubai Phone"),
    ("vodafone_egypt", "Vodafone Egypt"),
    ("2b_egypt", "2B Egypt"),
    ("dream_2000", "Dream 2000"),
    ("raya", "Raya Shop"),
    ("cairo_sales", "Cairo Sales"),
    ("games2egypt", "Games2Egypt"),
    ("games_world_eg", "Games World Egypt"),
    ("elghazawy", "Elghazawy"),
]

QNB_DISPLAY_ORDER = [
    ("dubai_phone", "Dubai Phone"),
    ("vodafone_egypt", "Vodafone Egypt"),
    ("2b_egypt", "2B Egypt"),
    ("dream_2000", "Dream 2000"),
    ("btech", "B.TECH"),
    ("amazon_eg", "Amazon Egypt"),
    ("noon_eg", "Noon Egypt"),
    ("raya", "Raya Shop"),
    ("cairo_sales", "Cairo Sales"),
    ("games2egypt", "Games2Egypt"),
    ("games_world_eg", "Games World Egypt"),
    ("elghazawy", "Elghazawy"),
    ("switch_plus", "Switch Plus"),
]

TELEGRAM_INLINE_BUTTONS = {
    "inline_keyboard": [
        [
            {"text": "Status", "callback_data": "cmd_status"},
            {"text": "Full Report", "callback_data": "cmd_full"},
            {"text": "Check Now", "callback_data": "cmd_check"},
        ]
    ]
}

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

BROWSER_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


class BrowserFetcher:
    """Lazy headless Chromium helper used when plain HTTP requests are blocked or JS-rendered."""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._context = None
        self._unavailable = False

    def _ensure_context(self):
        if self._unavailable:
            return None
        if self._context is not None:
            return self._context
        if sync_playwright is None:
            self._unavailable = True
            return None
        try:
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-http2",
                ],
            )
            self._context = self._browser.new_context(
                user_agent=BROWSER_UA,
                viewport={"width": 1366, "height": 900},
                locale="en-US",
                timezone_id="Africa/Cairo",
            )
            return self._context
        except Exception as exc:
            print(f"[WARN] Playwright browser unavailable: {exc}")
            self._unavailable = True
            return None

    def fetch_html(self, url: str, slow_site: bool = False) -> str | None:
        """Render a web page in headless Chromium and return HTML content."""
        ctx = self._ensure_context()
        if ctx is None:
            return None
        page = ctx.new_page()
        timeout_ms = 45000 if slow_site else 30000
        settle_ms = 5000 if slow_site else 3000
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(settle_ms)
            content = page.content()
            lower = content.lower()
            if "verify you are human" in lower or "cf-turnstile" in lower:
                print(f"[WARN] Bot challenge detected on {url}; skipping.")
                return None
            return content
        except Exception as exc:
            print(f"[WARN] Browser HTML fetch failed for {url}: {exc}")
            return None
        finally:
            page.close()

    def fetch_bytes(self, url: str) -> tuple[bytes, str] | None:
        """Fetch raw bytes (e.g., PDF documents) via Playwright's browser request context."""
        ctx = self._ensure_context()
        if ctx is None:
            return None
        try:
            resp = ctx.request.get(url, timeout=30000)
            if not resp.ok:
                print(f"[WARN] Browser request failed for {url}: HTTP {resp.status}")
                return None
            ctype = resp.headers.get("content-type", "")
            return resp.body(), ctype
        except Exception as exc:
            print(f"[WARN] Browser bytes fetch failed for {url}: {exc}")
            return None

    def close(self) -> None:
        """Shut down Playwright browser resources cleanly."""
        for obj in (self._context, self._browser, self._pw):
            if obj is not None:
                try:
                    obj.close() if obj is not self._pw else obj.stop()
                except Exception:
                    pass
        self._context = None
        self._browser = None
        self._pw = None


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def format_utc(dt: datetime) -> str:
    """Format a UTC datetime as ISO-8601 ending with Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str | None) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp string safely."""
    if not value:
        return None
    try:
        normalized = value.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def load_state() -> dict[str, Any]:
    """Load state.json or return an empty default structure."""
    if not STATE_FILE.exists():
        return {
            "last_laptop_heartbeat": None,
            "last_run_source": "github",
            "last_run_timestamp": None,
            "previous_check_timestamp": None,
            "last_changes": [],
            "has_changes_from_previous": False,
            "last_daily_ping_date": None,
            "consecutive_degraded_runs": 0,
            "last_health_alert_date": None,
            "telegram_last_update_id": 0,
            "pending_github_alert": False,
            "last_github_alert_summary": None,
            "seen_offers": {
                "qnb_dec_2026_18_24m": [],
                "qnb_nov_2026_18_24m": [],
                "qnb_dec_2026_non_qualifying": [],
                "qnb_news_alerts": [],
            },
            "seen_stock": {},
        }
    with STATE_FILE.open("r", encoding="utf-8-sig") as fh:
        data = json.load(fh)
    data.setdefault("previous_check_timestamp", None)
    data.setdefault("last_changes", [])
    data.setdefault("has_changes_from_previous", False)
    data.setdefault("last_daily_ping_date", None)
    data.setdefault("consecutive_degraded_runs", 0)
    data.setdefault("last_health_alert_date", None)
    data.setdefault("telegram_last_update_id", 0)
    data.setdefault("seen_offers", {})
    data["seen_offers"].setdefault("qnb_dec_2026_18_24m", [])
    data["seen_offers"].setdefault("qnb_nov_2026_18_24m", [])
    data["seen_offers"].setdefault("qnb_dec_2026_non_qualifying", [])
    data["seen_offers"].setdefault("qnb_news_alerts", [])
    data.setdefault("seen_stock", {})
    return data


def save_state(state: dict[str, Any]) -> None:
    """Persist state.json with consistent formatting."""
    with STATE_FILE.open("w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def build_session() -> requests.Session:
    """Create a requests session configured with realistic browser headers."""
    session = requests.Session()
    session.headers.update(BROWSER_HEADERS)
    return session


def extract_pdf_text(content: bytes) -> str:
    """Extract text from PDF bytes."""
    reader = PdfReader(io.BytesIO(content))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages)


def fetch_document(
    session: requests.Session,
    browser: BrowserFetcher,
    url: str,
    prefer_browser_if_html_empty: bool = True,
    slow_site: bool = False,
) -> tuple[str, BeautifulSoup | None]:
    """Fetch HTML or PDF via requests first, falling back to Playwright Chromium if blocked or empty."""
    timeout_sec = 30 if slow_site else 20
    try:
        resp = session.get(url, timeout=timeout_sec, allow_redirects=True)
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "").lower()
        if "pdf" in ctype or resp.content[:4] == b"%PDF":
            return extract_pdf_text(resp.content), None
        soup = BeautifulSoup(resp.text, "html.parser")
        text = soup.get_text(" ", strip=True)
        if not prefer_browser_if_html_empty or len(text) >= 800:
            return text, soup
        print(f"[INFO] Short response ({len(text)} chars) for {url}; retrying in headless browser.")
    except Exception as exc:
        print(f"[INFO] HTTP fetch failed for {url} ({exc}); trying headless browser.")

    if "/document/" in url.lower() or url.lower().endswith(".pdf"):
        fetched = browser.fetch_bytes(url)
        if fetched is None:
            return "", None
        raw, ctype = fetched
        if "pdf" in ctype.lower() or raw[:4] == b"%PDF":
            try:
                return extract_pdf_text(raw), None
            except Exception as exc:
                print(f"[WARN] Browser PDF parse failed for {url}: {exc}")
                return "", None
        soup = BeautifulSoup(raw.decode("utf-8", errors="ignore"), "html.parser")
        return soup.get_text(" ", strip=True), soup

    html_doc = browser.fetch_html(url, slow_site=slow_site)
    if not html_doc:
        return "", None
    soup = BeautifulSoup(html_doc, "html.parser")
    return soup.get_text(" ", strip=True), soup


def send_telegram_message(text: str, with_buttons: bool = True) -> bool:
    """Send an HTML-formatted message via the Telegram Bot API."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[WARN] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing; alert not sent.")
        return False

    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if with_buttons:
        payload["reply_markup"] = TELEGRAM_INLINE_BUTTONS
    try:
        resp = requests.post(endpoint, json=payload, timeout=15)
        resp.raise_for_status()
        return True
    except requests.RequestException as exc:
        print(f"[WARN] Telegram delivery failed: {exc}")
        return False


def format_cairo_ts(iso_utc: str | None, include_cairo_word: bool = False) -> str:
    """Format an ISO UTC timestamp as e.g. 'Nov 30, 1:10 AM' in Cairo local time."""
    dt_utc = parse_utc(iso_utc)
    if dt_utc is None:
        return "Unknown"
    dt_cairo = dt_utc.astimezone(CAIRO_TZ)
    hour12 = dt_cairo.hour % 12 or 12
    ampm = "PM" if dt_cairo.hour >= 12 else "AM"
    suffix = " Cairo" if include_cairo_word else ""
    return f"{dt_cairo.strftime('%b')} {dt_cairo.day}, {hour12}:{dt_cairo.minute:02d} {ampm}{suffix}"


def format_expiry_short(expiry: str) -> str:
    """Format YYYY-MM-DD as 'Nov 30' or return 'Active' for unknown expiry."""
    if not expiry or expiry == "unknown":
        return "Active"
    try:
        dt = datetime.strptime(expiry, "%Y-%m-%d")
        return f"{dt.strftime('%b')} {dt.day}"
    except ValueError:
        return expiry


def parse_offer_entries(entries: list[str] | None, today_cairo: str) -> dict[str, dict[str, Any]]:
    """Parse 'store_key:YYYY-MM-DD:18,24' entries, keeping only unexpired offers."""
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(entries, list):
        return result
    for raw in entries:
        parts = str(raw or "").split(":")
        if len(parts) < 3:
            continue
        store_key = parts[0].strip()
        expiry = parts[1].strip()
        tenures = sorted(
            {int(x.strip()) for x in parts[2].split(",") if x.strip().isdigit() and int(x.strip()) > 0}
        )
        if not store_key or not tenures:
            continue
        if expiry != "unknown" and expiry < today_cairo:
            continue
        existing = result.get(store_key)
        if not existing or (
            expiry != "unknown" and (existing["expiry"] == "unknown" or expiry > existing["expiry"])
        ):
            result[store_key] = {"store_key": store_key, "expiry": expiry, "tenures": tenures}
    return result


def prune_expired_offer_strings(entries: list[str] | None, today_cairo: str) -> list[str]:
    """Keep only offer strings whose expiry date is today (Cairo) or later."""
    if not isinstance(entries, list):
        return []
    kept: list[str] = []
    for raw in entries:
        parts = str(raw or "").split(":")
        if len(parts) < 3:
            continue
        expiry = parts[1].strip()
        if expiry == "unknown" or expiry >= today_cairo:
            kept.append(str(raw))
    return kept


def get_active_qnb_maps(
    state: dict[str, Any], today_cairo: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return (qualifying_18_24m_map, non_qualifying_map) active for today_cairo."""
    seen_offers = state.get("seen_offers", {})
    nov_map = parse_offer_entries(seen_offers.get("qnb_nov_2026_18_24m"), today_cairo)
    dec_map = parse_offer_entries(seen_offers.get("qnb_dec_2026_18_24m"), today_cairo)
    qualifying = dict(nov_map)
    for k, v in dec_map.items():
        cur = qualifying.get(k)
        if not cur or (v["expiry"] != "unknown" and (cur["expiry"] == "unknown" or v["expiry"] >= cur["expiry"])):
            qualifying[k] = v
    non_qualifying = parse_offer_entries(seen_offers.get("qnb_dec_2026_non_qualifying"), today_cairo)
    return qualifying, non_qualifying


def compute_state_changes(
    prev_state: dict[str, Any], curr_state: dict[str, Any], today_cairo: str
) -> list[str]:
    """Compare previous and current stock/prices/QNB offers into plain-English change bullets."""
    changes: list[str] = []
    prev_stock = prev_state.get("seen_stock", {}) if isinstance(prev_state, dict) else {}
    curr_stock = curr_state.get("seen_stock", {}) if isinstance(curr_state, dict) else {}

    for store_key, label in STORE_DISPLAY_ORDER:
        old_entry = prev_stock.get(store_key) or {}
        new_entry = curr_stock.get(store_key) or {}
        if not old_entry and not new_entry:
            continue
        old_in = bool(old_entry.get("in_stock"))
        new_in = bool(new_entry.get("in_stock"))
        old_price = old_entry.get("price_egp")
        new_price = new_entry.get("price_egp")

        if old_entry and old_in != new_in:
            if new_in:
                price_part = f" — {float(new_price):,.0f} EGP" if new_price is not None else ""
                changes.append(f"{label}: back IN STOCK{price_part}")
            else:
                price_part = f" ({float(new_price):,.0f} EGP)" if new_price is not None else ""
                changes.append(f"{label}: changed from IN STOCK to Out of stock{price_part}")
        elif (
            old_price is not None
            and new_price is not None
            and abs(float(old_price) - float(new_price)) >= 1.0
        ):
            changes.append(
                f"{label}: price changed from {float(old_price):,.0f} EGP to {float(new_price):,.0f} EGP"
            )

    prev_qual, _ = get_active_qnb_maps(prev_state, today_cairo)
    curr_qual, _ = get_active_qnb_maps(curr_state, today_cairo)
    for store_key, label in QNB_DISPLAY_ORDER:
        old_q = prev_qual.get(store_key)
        new_q = curr_qual.get(store_key)
        if new_q and (not old_q or new_q["expiry"] != old_q["expiry"] or new_q["tenures"] != old_q["tenures"]):
            t_str = "/".join(map(str, new_q["tenures"]))
            exp_str = format_expiry_short(new_q["expiry"])
            until_part = "active" if exp_str == "Active" else f"until {exp_str}"
            changes.append(f"QNB {t_str}M offer active at {label} ({until_part})")
        elif old_q and not new_q:
            changes.append(f"QNB 18/24M offer ended at {label}")

    return changes


def format_status_message(
    state: dict[str, Any], force_full: bool = False, now: datetime | None = None
) -> str:
    """Build the V2 Telegram status message (or compact no-change summary when identical)."""
    ts_str = format_cairo_ts(state.get("last_run_timestamp"), include_cairo_word=False)
    source = "Laptop" if state.get("last_run_source") == "laptop" else "Online Backup"

    if not force_full and state.get("has_changes_from_previous") is False and state.get("previous_check_timestamp"):
        return "\n".join(
            [
                "<b>Current PS5 &amp; QNB Status</b>",
                f"<b>Last Checked:</b> {html.escape(ts_str)} ({html.escape(source)})",
                "No changes happened from the last update",
            ]
        )

    ref_now = now or utc_now()
    today_cairo = ref_now.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    qualifying, non_qualifying = get_active_qnb_maps(state, today_cairo)

    lines = [
        "<b>Current PS5 &amp; QNB Status</b>",
        f"<b>Last Checked:</b> {html.escape(ts_str)} ({html.escape(source)})",
        "",
        "<b>Active QNB 18/24M Offers Today:</b>",
    ]

    active_count = 0
    for store_key, label in QNB_DISPLAY_ORDER:
        offer = qualifying.get(store_key)
        if not offer:
            continue
        active_count += 1
        t_str = "/".join(map(str, offer["tenures"]))
        exp_str = format_expiry_short(offer["expiry"])
        until_part = "active" if exp_str == "Active" else f"until {exp_str}"
        lines.append(f"{html.escape(label)} ({t_str}M {html.escape(until_part)})")
    if active_count == 0:
        lines.append("None today")

    lines.extend(["", "<b>Hourly Check:</b>"])

    stock = state.get("seen_stock", {})
    matches: list[str] = []
    for store_key, label in STORE_DISPLAY_ORDER:
        st = stock.get(store_key)
        in_stock = bool(st.get("in_stock")) if st else False
        price = st.get("price_egp") if st else None
        status_txt = ("IN STOCK" if in_stock else "Out of stock") if st else "Not checked yet"
        price_txt = f" — {float(price):,.0f} EGP" if price is not None else ""
        store_url = (st.get("url") if st else None) or STORE_DEFAULT_URLS.get(store_key, "")
        if in_stock and store_url:
            store_head = f'<a href="{html.escape(store_url, quote=True)}">{html.escape(label)}</a>'
        else:
            store_head = html.escape(label)
        lines.append(f"- <b>{store_head}:</b> {status_txt}{html.escape(price_txt)}")

        q_offer = qualifying.get(store_key)
        nq_offer = non_qualifying.get(store_key)
        if q_offer:
            t_str = "/".join(map(str, q_offer["tenures"]))
            exp_str = format_expiry_short(q_offer["expiry"])
            qnb_note = f"{t_str}M active" if exp_str == "Active" else f"{t_str}M active until {exp_str}"
            lines.append(f"<i>(QNB: {html.escape(qnb_note)})</i>")
        elif nq_offer:
            t_str = "/".join(map(str, nq_offer["tenures"]))
            lines.append(f"<i>(QNB: {t_str}M only)</i>")
        else:
            lines.append("<i>(QNB: No offer)</i>")

        if in_stock and price is not None and float(price) >= 30000 and q_offer:
            hit = choose_qualifying_tenure(float(price), q_offer["tenures"])
            if hit is not None:
                tenure, monthly = hit
                match_text = f"{html.escape(label)} — {round(monthly):,} EGP/mo ({tenure}M)"
                if store_url:
                    matches.append(f'<a href="{html.escape(store_url, quote=True)}">{match_text}</a> ✅')
                else:
                    matches.append(f"{match_text} ✅")

    lines.extend(["", "<b>Changes Since Previous Check</b>"])
    if state.get("previous_check_timestamp"):
        prev_str = format_cairo_ts(state.get("previous_check_timestamp"), include_cairo_word=True)
        lines.append(f"<b>({html.escape(prev_str)}):</b>")

    changes = state.get("last_changes") or []
    if changes:
        for ch in changes:
            lines.append(f"- {html.escape(str(ch))}")
    else:
        lines.append("- No changes happened from the last update")

    lines.extend(["", "<b>Full Deal Match:</b>"])
    if matches:
        for m in matches:
            lines.append(m)
    else:
        lines.append("Not yet❌")

    return "\n".join(lines)


def process_telegram_commands(
    state: dict[str, Any],
    now: datetime,
    min_age_seconds: int = 0,
    defer_check_reply: bool = False,
) -> tuple[bool, bool]:
    """Handle Telegram commands; returns (state_changed, check_requested)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False, False

    offset = int(state.get("telegram_last_update_id") or 0) + 1
    try:
        resp = requests.get(
            f"https://api.telegram.org/bot{token}/getUpdates",
            params={"offset": offset, "timeout": 0},
            timeout=10,
        )
        resp.raise_for_status()
        updates = resp.json().get("result", [])
    except Exception as exc:
        print(f"[WARN] Telegram getUpdates failed: {exc}")
        return False, False

    max_id = int(state.get("telegram_last_update_id") or 0)
    prev_max_id = max_id
    now_ts = now.timestamp()
    check_requested = False

    for upd in updates:
        uid = int(upd.get("update_id", 0))
        msg = upd.get("message") or {}
        msg_date = float(msg.get("date") or 0)
        if min_age_seconds > 0 and msg_date > 0 and (now_ts - msg_date) < min_age_seconds:
            # Leave very recent messages for the laptop listener to answer first.
            break

        if str(msg.get("chat", {}).get("id", "")) != chat_id:
            if uid > max_id:
                max_id = uid
            continue

        cmd = (msg.get("text") or "").strip().lower()
        if cmd in ("check", "/check") and defer_check_reply:
            check_requested = True
            break

        if uid > max_id:
            max_id = uid

        if cmd in ("status", "/status"):
            send_telegram_message(format_status_message(state, "Current PS5 & QNB Status (Online Backup)"))
        elif cmd in ("check", "/check"):
            send_telegram_message(format_status_message(state, "Fresh Check Finished (Online Backup)"))
        elif cmd in ("help", "/help", "/start"):
            send_telegram_message(
                "<b>PS5 &amp; QNB Watcher Commands</b>\n"
                "- Send <b>status</b> for the latest store prices and stock.\n"
                "- Send <b>check</b> to run a fresh check right now.\n"
                "- Send <b>help</b> to see this list."
            )

    state["telegram_last_update_id"] = max_id
    return (max_id != prev_max_id), check_requested


def has_tenure_mention(lower_text: str, months: int) -> bool:
    """Detect installment tenures in formats like '18 months', '18 or 24 months', or 'up to 24'."""
    return bool(
        re.search(
            rf"\b{months}\b(?:\s*(?:or|and|,|/|&|-|to)\s*\d+\b)*\s*(?:months?|mos?|m)\b|up to {months}\b",
            lower_text,
        )
    )


def parse_qnb_offer_text(text: str, merchant_key: str, merchant_name: str, url: str) -> dict[str, Any]:
    """Evaluate QNB merchant offer text against strict Triple Zero & tenure rules."""
    lower = re.sub(r"\s+", " ", text.lower())

    tenures = [t for t in (18, 24) if has_tenure_mention(lower, t)]
    all_tenures = list(tenures) + [t for t in (6, 12) if has_tenure_mention(lower, t)]

    has_zero_interest = bool(re.search(r"0%\s*(?:interest|profit)", lower))
    has_zero_admin = bool(
        re.search(r"0%\s*admin(?:istrative)?\s*fees?", lower)
        or "without admin fees" in lower
        or "no admin fees" in lower
    )
    has_non_zero_fee = bool(
        re.search(r"(?:[1-9]\d*(?:\.\d+)?%)\s*admin(?:istrative)?\s*fees?", lower)
    )
    has_zero_down = (
        "0% down payment" in lower
        or "without down payment" in lower
        or "no down payment" in lower
        or "0% downpayment" in lower
    )
    visa_platinum_ok = (
        "platinum" in lower
        or "all qnb" in lower
        or "individual credit cards" in lower
    )

    is_dec_2026 = bool(
        re.search(
            r"(?:december|dec)\s*(?:31\s*,?\s*)?2026|"
            r"31[/\-.]12[/\-.]2026|"
            r"dec(?:ember)?\s*2026",
            lower,
        )
    )
    is_nov_2026 = bool(
        re.search(r"(?:november|nov)\s*(?:30\s*,?\s*)?2026|30[/\-.]11[/\-.]2026", lower)
    )

    expiry = "2026-12-31" if is_dec_2026 else ("2026-11-30" if is_nov_2026 else "unknown")
    activation = "SMS to 1177" if "1177" in lower else "POS / Online checkout"

    strict_triple_zero = (
        has_zero_interest
        and has_zero_admin
        and not has_non_zero_fee
        and (has_zero_down or "free installment" in lower)
        and visa_platinum_ok
    )

    return {
        "merchant_key": merchant_key,
        "merchant_name": merchant_name,
        "url": url,
        "tenures": sorted(set(tenures)),
        "all_tenures": sorted(set(all_tenures)),
        "strict_triple_zero": strict_triple_zero,
        "is_dec_2026": is_dec_2026,
        "is_nov_2026": is_nov_2026,
        "expiry": expiry,
        "activation": activation,
        "qualifies_18_24": bool(tenures) and strict_triple_zero,
    }


def check_qnb_offers(session: requests.Session, browser: BrowserFetcher, now: datetime) -> dict[str, Any]:
    """Check QNB Free Installment pages & PDFs for today's active and December 2026 offers."""
    nov_qualifying: list[dict[str, Any]] = []
    dec_qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []
    active_by_store: dict[str, dict[str, Any]] = {}
    fetched_merchants: set[str] = set()

    checked_urls: set[str] = set()
    candidates = dict(QNB_MERCHANTS)

    _, soup = fetch_document(session, browser, QNB_PAGE_URL)
    qnb_fetched_any = soup is not None
    if soup is not None:
        for anchor in soup.find_all("a", href=True):
            href = urljoin(QNB_PAGE_URL, anchor["href"])
            label = anchor.get_text(" ", strip=True)
            lower_href = href.lower()
            if "/document/en/" in lower_href and any(
                kw in (label + " " + lower_href).lower()
                for kw in (
                    "vodaf",
                    "dubai",
                    "dream",
                    "2b",
                    "raya",
                    "btech",
                    "switch",
                    "mobilaty",
                    "tradeline",
                    "etisal",
                    "cairo",
                    "araby",
                    "amazon",
                    "noon",
                    "elghazawy",
                    "games2egypt",
                    "gamesworld",
                )
            ):
                slug = re.sub(r"[^a-z0-9]+", "_", lower_href.rsplit("/", 1)[-1]).strip("_")
                if slug not in candidates and href not in {
                    v["pdf_url"] for v in candidates.values()
                }:
                    candidates[slug] = {"name": label or slug, "pdf_url": href}

    summary_text, _ = fetch_document(session, browser, QNB_SUMMARY_PDF_URL)
    if summary_text:
        qnb_fetched_any = True
        print(f"[INFO] Fetched QNB summary document ({len(summary_text)} chars).")

    today_date = now.astimezone(CAIRO_TZ).date()
    for key, info in candidates.items():
        url = info["pdf_url"]
        if url in checked_urls:
            continue
        checked_urls.add(url)
        text, _ = fetch_document(session, browser, url, prefer_browser_if_html_empty=False)
        if not text:
            continue
        qnb_fetched_any = True
        fetched_merchants.add(key)
        parsed = parse_qnb_offer_text(text, key, info["name"], url)

        expiry_date = None
        if parsed["expiry"] != "unknown":
            expiry_date = datetime.strptime(parsed["expiry"], "%Y-%m-%d").date()

        is_currently_valid = expiry_date is None or expiry_date >= today_date
        if not is_currently_valid:
            continue
        if parsed["qualifies_18_24"]:
            active_by_store[key] = parsed
            if parsed["is_dec_2026"]:
                dec_qualifying.append(parsed)
            else:
                nov_qualifying.append(parsed)
        elif parsed["all_tenures"]:
            non_qualifying.append(parsed)

    return {
        "nov_2026_qualifying": nov_qualifying,
        "dec_2026_qualifying": dec_qualifying,
        "non_qualifying": non_qualifying,
        "active_by_store": active_by_store,
        "fetched_merchants": fetched_merchants,
        "qnb_fetched_any": qnb_fetched_any,
    }


def extract_qnb_context(page_text: str, window_chars: int = 450) -> str:
    """Return text snippets +/- window_chars around each 'QNB' mention so other banks don't leak in."""
    if not page_text:
        return ""
    lower = page_text.lower()
    snippets: list[str] = []
    idx = lower.find("qnb")
    last_end = -1
    while idx != -1:
        start = max(0, idx - window_chars)
        end = min(len(page_text), idx + window_chars)
        if start <= last_end and snippets:
            snippets[-1] = snippets[-1] + page_text[last_end:end]
        else:
            snippets.append(page_text[start:end])
        last_end = end
        idx = lower.find("qnb", idx + 3)
    return " ... ".join(snippets)


def check_store_qnb_pages(session: requests.Session, browser: BrowserFetcher, now: datetime) -> dict[str, Any]:
    """Check retailers' own bank-installment pages when QNB's site blocks overseas cloud IPs."""
    nov_qualifying: list[dict[str, Any]] = []
    dec_qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []
    active_by_store: dict[str, dict[str, Any]] = {}
    today_date = now.astimezone(CAIRO_TZ).date()

    for store_key, cfg in STORE_QNB_OFFER_PAGES.items():
        url = cfg["url"]
        text, _ = fetch_document(session, browser, url)
        if not text:
            continue
        qnb_snippet = extract_qnb_context(text)
        if not qnb_snippet:
            continue
        parsed = parse_qnb_offer_text(qnb_snippet, store_key, cfg["name"], url)
        expiry_date = None
        if parsed["expiry"] != "unknown":
            expiry_date = datetime.strptime(parsed["expiry"], "%Y-%m-%d").date()
        if expiry_date is not None and expiry_date < today_date:
            continue
        if parsed["qualifies_18_24"]:
            active_by_store[store_key] = parsed
            if parsed["is_dec_2026"]:
                dec_qualifying.append(parsed)
            else:
                nov_qualifying.append(parsed)
        elif parsed["all_tenures"]:
            non_qualifying.append(parsed)

    return {
        "nov_2026_qualifying": nov_qualifying,
        "dec_2026_qualifying": dec_qualifying,
        "non_qualifying": non_qualifying,
        "active_by_store": active_by_store,
    }


def check_qnb_news_announcements(session: requests.Session) -> list[dict[str, str]]:
    """Watch Google News RSS feeds for early QNB Egypt December 2026 installment announcements."""
    feeds = (
        "https://news.google.com/rss/search?q=QNB+Egypt+installment+December+2026+OR+0%25&hl=en-EG&gl=EG&ceid=EG:en",
        "https://news.google.com/rss/search?q=%D8%AA%D9%82%D8%B3%D9%8A%D8%B7+QNB+%D8%AF%D9%8A%D8%B3%D9%85%D8%A8%D8%B1+2026&hl=ar&gl=EG&ceid=EG:ar",
    )
    findings: list[dict[str, str]] = []
    seen_links: set[str] = set()
    installment_terms = ("installment", "تقسيط", "بدون فوائد", "triple zero", "free installment")
    zero_or_tenure_terms = ("0%", "zero", "بدون فوائد", "بدون مصاريف", "18", "24")
    store_terms = (
        "vodafone",
        "dubai phone",
        "2b",
        "dream 2000",
        "raya",
        "b.tech",
        "btech",
        "amazon",
        "noon",
        "cairo sales",
        "switch plus",
        "elghazawy",
        "games2egypt",
        "games world",
    )

    for feed_url in feeds:
        try:
            resp = session.get(feed_url, timeout=15)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
        except Exception as exc:
            print(f"[INFO] News RSS fetch skipped for {feed_url}: {exc}")
            continue

        for item in root.findall(".//item")[:15]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            lower = title.lower()
            has_qnb = "qnb" in lower
            has_installment = any(t in lower for t in installment_terms)
            has_dec = any(t in lower for t in ("december", "dec", "ديسمبر")) or (
                "2026" in lower and has_installment
            )
            has_zero_or_store = any(t in lower for t in zero_or_tenure_terms) or any(
                t in lower for t in store_terms
            )
            if has_qnb and has_dec and has_installment and has_zero_or_store and link and link not in seen_links:
                seen_links.add(link)
                findings.append({"title": title, "link": link, "pub_date": pub_date})
    return findings


def is_valid_ps5_slim_disc_1tb(title_and_specs: str, is_verified_direct: bool = False) -> bool:
    """Enforce brand-new PS5 Slim Disc (CD) Edition 1TB (standalone or brand-new 1TB Disc bundle)."""
    lower = title_and_specs.lower()
    has_ps5 = "playstation 5" in lower or "ps5" in lower
    has_slim = "slim" in lower or "cfi-2" in lower or "cfi2" in lower
    has_1tb = bool(re.search(r"\b1\s*(?:tb|terabyte)\b", lower))
    has_disc = any(word in lower for word in ("disc", "disk", "cd", "standard", "cfi-2000a", "cfi-2016a", "cfi-2116"))

    rejected_terms = (
        "digital edition",
        "825gb",
        "825 gb",
        "refurbished",
        "pre-owned",
        "used",
        "open box",
        "ps5 pro",
        "playstation 5 pro",
        "portable ssd",
        "external ssd",
        "sandisk",
        "headset",
        "charging station",
        "charging dock only",
        "faceplate",
        "console cover",
        "carrying bag",
        "controller for playstation",
        "wireless controller for",
        "gift card",
        "voucher only",
    )
    has_rejected = any(term in lower for term in rejected_terms) or ("ps4" in lower and not has_ps5)
    if is_verified_direct:
        return has_ps5 and not has_rejected
    return has_ps5 and has_slim and has_1tb and has_disc and not has_rejected


def extract_json_ld_products(soup: BeautifulSoup) -> list[dict[str, Any]]:
    """Extract schema.org Product entries from JSON-LD script blocks."""
    products: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "Product":
                products.append(item)
            elif isinstance(item.get("@graph"), list):
                products.extend(
                    node for node in item["@graph"]
                    if isinstance(node, dict) and node.get("@type") == "Product"
                )
    return products


def extract_price_egp(soup: BeautifulSoup, page_text: str, products: list[dict[str, Any]]) -> float | None:
    """Extract realistic EGP price for a PS5 console from JSON-LD, meta tags, or text."""
    for prod in products:
        offers = prod.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        for offer in offer_list:
            price = offer.get("price")
            if price is not None:
                try:
                    val = float(str(price).replace(",", ""))
                    if 20000 <= val <= 120000:
                        return val
                except ValueError:
                    pass

    for meta_prop in ("product:price:amount", "og:price:amount"):
        tag = soup.find("meta", attrs={"property": meta_prop}) or soup.find("meta", attrs={"name": meta_prop})
        if tag and tag.get("content"):
            try:
                val = float(str(tag["content"]).replace(",", ""))
                if 20000 <= val <= 120000:
                    return val
            except ValueError:
                pass

    matches = re.findall(
        r"(?:egp|le)\s*([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)|([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)\s*(?:egp|le)",
        page_text,
        flags=re.IGNORECASE,
    )
    for m1, m2 in matches:
        raw = m1 or m2
        try:
            val = float(raw.replace(",", ""))
            if 25000 <= val <= 90000:
                return val
        except ValueError:
            pass
    return None


def detect_in_stock(store_key: str, soup: BeautifulSoup, page_text: str, products: list[dict[str, Any]]) -> bool:
    """Determine if a product page indicates live online or Alexandria stock."""
    lower = page_text.lower()
    strict_oos_phrases = (
        "quantity not available",
        "this device is out of stock",
        "currently unavailable",
        "no stores available",
    )
    if any(phrase in lower for phrase in strict_oos_phrases):
        if store_key == "2b_egypt" and "alexandria" in lower and "portsaid" not in lower:
            return True
        return False

    for prod in products:
        offers = prod.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        for offer in offer_list:
            avail = str(offer.get("availability", "")).lower()
            if "outofstock" in avail or "soldout" in avail:
                return False
            if "instock" in avail:
                return True

    fallback_oos_phrases = (
        "out of stock",
        "sold out",
        "notify when available",
        "notify me",
    )
    if any(phrase in lower for phrase in fallback_oos_phrases):
        if store_key == "2b_egypt" and "alexandria" in lower and "portsaid" not in lower:
            return True
        return False

    add_to_cart = soup.find(
        string=re.compile(r"\badd to cart\b|\bbuy now\b", re.IGNORECASE)
    )
    return bool(add_to_cart)


def detect_alexandria_branch_pickup(page_text: str) -> bool:
    """Detect whether text indicates an Alexandria store branch has pickup stock."""
    lower = re.sub(r"\s+", " ", page_text.lower())
    negations = (
        "no stores available",
        "not available in alexandria",
        "out of stock in alexandria",
        "store pickup unavailable",
        "pickup is not available",
        "unavailable for store pickup",
    )
    for kw in ALEXANDRIA_BRANCH_KEYWORDS:
        idx = lower.find(kw)
        while idx != -1:
            window = lower[max(0, idx - 100):min(len(lower), idx + 140)]
            if (
                any(pos in window for pos in ("in stock", "available", "pickup", "pick up", "branch", "store", "reserve", "متاح", "استلام"))
                and not any(neg in window for neg in negations)
            ):
                return True
            idx = lower.find(kw, idx + len(kw))
    return False


def inspect_product_url(
    session: requests.Session,
    browser: BrowserFetcher,
    store_key: str,
    store_name: str,
    url: str,
    slow_site: bool = False,
    is_verified_direct: bool = False,
) -> dict[str, Any]:
    """Inspect a single product URL for valid PS5 Slim Disc 1TB model, price, and stock."""
    page_text, soup = fetch_document(session, browser, url, slow_site=slow_site)
    if soup is None or not page_text:
        return {
            "store_name": store_name,
            "url": url,
            "reachable": False,
            "valid_model": False,
            "in_stock": False,
            "stock_channel": "Out of stock",
            "price_egp": None,
        }

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1 = soup.find("h1")
    h1_text = h1.get_text(" ", strip=True) if h1 else ""
    model_label = h1_text or title or store_name

    products = extract_json_ld_products(soup)
    price_egp = extract_price_egp(soup, page_text, products)
    if price_egp is None:
        html_doc = browser.fetch_html(url, slow_site=slow_site)
        if html_doc:
            soup = BeautifulSoup(html_doc, "html.parser")
            page_text = soup.get_text(" ", strip=True)
            title = soup.title.get_text(" ", strip=True) if soup.title else title
            h1 = soup.find("h1")
            h1_text = h1.get_text(" ", strip=True) if h1 else h1_text
            model_label = h1_text or title or store_name
            products = extract_json_ld_products(soup)
            price_egp = extract_price_egp(soup, page_text, products)

    ld_names = " ".join(str(p.get("name", "")) for p in products)
    identity_blob = f"{title} {h1_text} {ld_names}".strip() or page_text[:1500]
    valid_model = is_valid_ps5_slim_disc_1tb(identity_blob, is_verified_direct=is_verified_direct)
    if price_egp is not None and price_egp < 30000:
        valid_model = False

    online_in_stock = detect_in_stock(store_key, soup, page_text, products) if valid_model else False
    branch_pickup = detect_alexandria_branch_pickup(page_text) if (valid_model and not online_in_stock) else False
    in_stock = online_in_stock or branch_pickup
    stock_channel = (
        "Online / Alexandria Delivery"
        if online_in_stock
        else ("Alexandria Branch Pickup" if branch_pickup else "Out of stock")
    )

    return {
        "store_name": store_name,
        "url": url,
        "reachable": True,
        "model": model_label,
        "valid_model": valid_model,
        "in_stock": in_stock,
        "stock_channel": stock_channel,
        "price_egp": price_egp,
    }


def discover_search_candidates(
    session: requests.Session,
    browser: BrowserFetcher,
    search_url: str,
    exclude_urls: set[str],
    slow_site: bool = False,
) -> tuple[bool, list[str]]:
    """Fetch a store search/catalog page and return candidate PS5 Slim Disc 1TB product URLs."""
    page_text, soup = fetch_document(session, browser, search_url, slow_site=slow_site)
    if soup is None or not page_text:
        return False, []

    candidates: list[str] = []
    seen: set[str] = set(exclude_urls)
    for anchor in soup.find_all("a", href=True):
        href = urljoin(search_url, anchor["href"]).split("#")[0]
        if not href.startswith("http") or href in seen:
            continue
        link_text = anchor.get_text(" ", strip=True)
        parent_text = anchor.parent.get_text(" ", strip=True) if anchor.parent else ""
        combined = f"{link_text} {parent_text[:250]}"
        if is_valid_ps5_slim_disc_1tb(combined) or (
            ("playstation" in link_text.lower() or "ps5" in link_text.lower())
            and "slim" in link_text.lower()
            and not any(bad in link_text.lower() for bad in ("digital", "825", "controller for", "ssd", "pro"))
        ):
            seen.add(href)
            candidates.append(href)
            if len(candidates) >= 3:
                break
    return True, candidates


def check_stores(session: requests.Session, browser: BrowserFetcher) -> dict[str, dict[str, Any]]:
    """Inspect every target store via BOTH direct product URL and live store search page."""
    results: dict[str, dict[str, Any]] = {}
    for store_key, cfg in TARGET_STORES.items():
        slow_site = bool(cfg.get("slow_site"))
        direct_url = cfg.get("direct_url")
        search_url = cfg.get("search_url")

        inspected: list[dict[str, Any]] = []
        exclude: set[str] = set()
        if direct_url:
            exclude.add(direct_url)
            inspected.append(
                inspect_product_url(
                    session,
                    browser,
                    store_key,
                    cfg["name"],
                    direct_url,
                    slow_site=slow_site,
                    is_verified_direct=True,
                )
            )

        search_reachable = False
        if search_url:
            search_reachable, extra_urls = discover_search_candidates(
                session, browser, search_url, exclude_urls=exclude, slow_site=slow_site
            )
            for candidate_url in extra_urls:
                inspected.append(
                    inspect_product_url(session, browser, store_key, cfg["name"], candidate_url, slow_site=slow_site)
                )

        valid_in_stock = [
            item for item in inspected
            if item.get("valid_model") and item.get("in_stock")
        ]
        if valid_in_stock:
            best = min(
                valid_in_stock,
                key=lambda x: x["price_egp"] if x["price_egp"] is not None else 999999.0,
            )
            results[store_key] = best
            continue

        valid_any = [item for item in inspected if item.get("valid_model")]
        if valid_any:
            results[store_key] = valid_any[0]
            continue

        reachable_any = [item for item in inspected if item.get("reachable")]
        if reachable_any:
            results[store_key] = reachable_any[0]
        else:
            results[store_key] = {
                "store_name": cfg["name"],
                "url": direct_url or search_url or "",
                "reachable": search_reachable,
                "model": "No PS5 Slim Disc 1TB listed" if search_reachable else None,
                "valid_model": False,
                "in_stock": False,
                "price_egp": None,
            }
    return results


def choose_qualifying_tenure(price_egp: float | None, tenures: list[int]) -> tuple[int, float] | None:
    """Pick the longest qualifying tenure (24 then 18) strictly under 3,000 EGP/month."""
    if price_egp is None:
        return None
    for tenure in sorted(tenures, reverse=True):
        if tenure in (18, 24):
            monthly = price_egp / tenure
            if monthly < MAX_MONTHLY_EGP:
                return tenure, round(monthly, 2)
    return None


def build_daily_checkin_message(state: dict[str, Any], now: datetime) -> str:
    """Build the 9:00 AM Cairo morning check-in using the full V2 status layout."""
    return "<b>Good Morning — Daily 9:00 AM Check-In</b>\n\n" + format_status_message(
        state, force_full=True, now=now
    )


def maybe_send_daily_checkin(
    state: dict[str, Any],
    now: datetime,
    alerts_sent_today: bool,
) -> None:
    """Send one daily morning check-in in V2 format on Telegram after 9:00 AM Cairo time."""
    cairo_now = now.astimezone(CAIRO_TZ)
    cairo_today = cairo_now.strftime("%Y-%m-%d")
    if state.get("last_daily_ping_date") == cairo_today or cairo_now.hour < 9:
        return

    if alerts_sent_today:
        state["last_daily_ping_date"] = cairo_today
        return

    msg = build_daily_checkin_message(state, now)
    if send_telegram_message(msg):
        state["last_daily_ping_date"] = cairo_today
        print("[INFO] Sent daily 9:00 AM Cairo check-in message (V2).")


def merge_stock_entry(
    prev_entry: dict[str, Any],
    st: dict[str, Any],
    new_lowest: float | None,
    last_drop_alerted: Any,
    last_alerted_key: Any,
    early_alerted_key: Any,
) -> dict[str, Any]:
    """Preserve prior valid PS5 model/price/url when a non-PS5 or fallback page is fetched."""
    if st.get("valid_model"):
        current_price = st.get("price_egp")
        return {
            "model": st.get("model") or prev_entry.get("model"),
            "price_egp": current_price if current_price is not None else prev_entry.get("price_egp"),
            "url": st.get("url") or prev_entry.get("url"),
            "lowest_seen_price_egp": new_lowest,
            "last_price_drop_alerted_egp": last_drop_alerted,
            "in_stock": bool(st.get("in_stock")),
            "last_alerted_key": last_alerted_key,
            "early_stock_alerted_key": early_alerted_key,
        }
    return {
        "model": prev_entry.get("model") or st.get("model"),
        "price_egp": prev_entry.get("price_egp"),
        "url": prev_entry.get("url"),
        "lowest_seen_price_egp": prev_entry.get("lowest_seen_price_egp"),
        "last_price_drop_alerted_egp": last_drop_alerted,
        "in_stock": False if st.get("reachable") else bool(prev_entry.get("in_stock")),
        "last_alerted_key": last_alerted_key,
        "early_stock_alerted_key": early_alerted_key,
    }


def run_health_watchdog(state: dict[str, Any], stores: dict[str, dict[str, Any]], now: datetime) -> None:
    """Alert the user on Telegram if checks missed >4 hours or stores repeatedly fail to load."""
    cairo_today = now.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    prev_run = parse_utc(state.get("last_run_timestamp"))
    reachable_count = sum(1 for st in stores.values() if st.get("reachable"))
    half_stores = max(1, len(stores) // 2)

    if reachable_count < half_stores:
        state["consecutive_degraded_runs"] = int(state.get("consecutive_degraded_runs") or 0) + 1
    else:
        state["consecutive_degraded_runs"] = 0

    warnings: list[str] = []
    if prev_run is not None and (now - prev_run) > HEALTH_GAP_MAX:
        hours_gap = (now - prev_run).total_seconds() / 3600.0
        warnings.append(
            f"No check ran for {hours_gap:.1f} hours before this run (both laptop and online backup missed earlier slots)."
        )
    if int(state.get("consecutive_degraded_runs") or 0) >= 3:
        warnings.append(
            f"Only {reachable_count} of {len(stores)} stores loaded cleanly on the last {state['consecutive_degraded_runs']} checks."
        )

    if warnings and state.get("last_health_alert_date") != cairo_today:
        msg = "<b>PS5 Watcher Health Heads-Up</b>\n" + "\n".join(warnings)
        if send_telegram_message(msg):
            state["last_health_alert_date"] = cairo_today
            print("[WARN] Sent health watchdog alert to Telegram.")


def main() -> int:
    """Run the cloud fallback check unless the laptop heartbeat is recent."""
    load_dotenv(REPO_ROOT / ".env")

    parser = argparse.ArgumentParser(description="PS5 Slim & QNB Hybrid Monitor")
    parser.add_argument("--force", action="store_true", help="Ignore 70-minute laptop heartbeat skip")
    parser.add_argument("--notify-status", action="store_true", help="Send a fresh status summary to Telegram after checking")
    parser.add_argument("--test-telegram", action="store_true", help="Send a Telegram connection test ping")
    args = parser.parse_args()

    if args.test_telegram:
        ok = send_telegram_message("<b>PS5 Monitor Connected!</b>\nYour Telegram alert channel is ready.")
        return 0 if ok else 1

    now = utc_now()
    today_cairo = now.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    state = load_state()

    last_hb = parse_utc(state.get("last_laptop_heartbeat"))
    if not args.force and last_hb is not None and (now - last_hb) < HEARTBEAT_MAX_AGE:
        print("Laptop is active, skipping cloud check")
        return 0

    prev_state = copy.deepcopy(state)

    session = build_session()
    browser = BrowserFetcher()
    try:
        qnb = check_qnb_offers(session, browser, now)
        store_qnb = check_store_qnb_pages(session, browser, now)
        qnb_news = check_qnb_news_announcements(session)
        stores = check_stores(session, browser)
    finally:
        browser.close()

    for m_key, s_offer in store_qnb["active_by_store"].items():
        if m_key not in qnb["active_by_store"]:
            qnb["active_by_store"][m_key] = s_offer
            if s_offer["is_dec_2026"]:
                qnb["dec_2026_qualifying"].append(s_offer)
            else:
                qnb["nov_2026_qualifying"].append(s_offer)
    for nq_offer in store_qnb["non_qualifying"]:
        if nq_offer["merchant_key"] not in qnb["active_by_store"] and all(
            x["merchant_key"] != nq_offer["merchant_key"] for x in qnb["non_qualifying"]
        ):
            qnb["non_qualifying"].append(nq_offer)

    alerts_to_send: list[str] = []
    alert_summaries: list[str] = []
    real_deal_alerted = False

    seen_news = set(state["seen_offers"].get("qnb_news_alerts", []))
    for article in qnb_news:
        news_key = article["link"] or article["title"].lower()
        if news_key not in seen_news:
            seen_news.add(news_key)
            alerts_to_send.append(
                "\n".join(
                    [
                        "<b>QNB DECEMBER OFFER NEWS HEADS-UP</b>",
                        f"<b>Headline:</b> {html.escape(article['title'])}",
                        f"<b>Published:</b> {html.escape(article['pub_date'] or 'Recent')}",
                        f"<b>Link:</b> {article['link']}",
                    ]
                )
            )
            alert_summaries.append(f"QNB news: {article['title'][:80]}")
    state["seen_offers"]["qnb_news_alerts"] = sorted(seen_news)

    prev_dec = set(prune_expired_offer_strings(state["seen_offers"].get("qnb_dec_2026_18_24m"), today_cairo))
    prev_nov = set(prune_expired_offer_strings(state["seen_offers"].get("qnb_nov_2026_18_24m"), today_cairo))
    prev_nq = set(prune_expired_offer_strings(state["seen_offers"].get("qnb_dec_2026_non_qualifying"), today_cairo))

    fetched_merchants = qnb.get("fetched_merchants", set())
    if qnb.get("qnb_fetched_any"):
        kept_dec = {k for k in prev_dec if k.split(":")[0] not in fetched_merchants}
        kept_nov = {k for k in prev_nov if k.split(":")[0] not in fetched_merchants}
        kept_nq = {k for k in prev_nq if k.split(":")[0] not in fetched_merchants}
    else:
        kept_dec = set(prev_dec)
        kept_nov = set(prev_nov)
        kept_nq = set(prev_nq)

    for offer in qnb["nov_2026_qualifying"]:
        offer_key = f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, offer['tenures']))}"
        kept_nov.add(offer_key)

    for offer in qnb["dec_2026_qualifying"]:
        offer_key = f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, offer['tenures']))}"
        kept_dec.add(offer_key)
        if offer_key not in prev_dec:
            tenures_str = "/".join(f"{t}M" for t in offer["tenures"])
            alerts_to_send.append(
                "\n".join(
                    [
                        "<b>NEW QNB DEC 2026 TRIPLE ZERO OFFER</b>",
                        f"<b>Store:</b> {html.escape(offer['merchant_name'])}",
                        f"<b>Tenure:</b> {tenures_str} (0% Interest, 0% Admin Fee, 0% Down)",
                        f"<b>Expiry:</b> {offer['expiry']}",
                        f"<b>Activation:</b> {html.escape(offer['activation'])}",
                        f"<b>Offer URL:</b> {offer['url']}",
                    ]
                )
            )
            alert_summaries.append(f"New Dec 2026 QNB offer at {offer['merchant_name']} ({tenures_str})")
            real_deal_alerted = True

    for offer in qnb["non_qualifying"]:
        nq_tenures = [t for t in offer["all_tenures"] if t not in (18, 24)]
        if nq_tenures:
            kept_nq.add(f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, nq_tenures))}")

    state["seen_offers"]["qnb_dec_2026_18_24m"] = sorted(kept_dec)
    state["seen_offers"]["qnb_nov_2026_18_24m"] = sorted(kept_nov)
    state["seen_offers"]["qnb_dec_2026_non_qualifying"] = sorted(kept_nq)

    active_by_store = dict(qnb["active_by_store"])
    saved_qualifying, _ = get_active_qnb_maps(state, today_cairo)
    for m_key, saved_offer in saved_qualifying.items():
        if m_key not in active_by_store:
            merchant_cfg = QNB_MERCHANTS.get(m_key, {})
            active_by_store[m_key] = {
                "merchant_key": m_key,
                "merchant_name": merchant_cfg.get("name", m_key),
                "url": merchant_cfg.get("pdf_url", QNB_PAGE_URL),
                "tenures": saved_offer["tenures"],
                "expiry": saved_offer["expiry"],
                "activation": "QNB verified offer",
            }
    for store_key, st in stores.items():
        prev_entry = state["seen_stock"].get(store_key, {})
        last_alerted_key = prev_entry.get("last_alerted_key")
        early_alerted_key = prev_entry.get("early_stock_alerted_key")
        prev_lowest = prev_entry.get("lowest_seen_price_egp")
        last_drop_alerted = prev_entry.get("last_price_drop_alerted_egp")
        channel = st.get("stock_channel") or "Online / Alexandria Delivery"

        offer = active_by_store.get(store_key)
        qualifying = None
        if st["valid_model"] and st["in_stock"] and offer:
            qualifying = choose_qualifying_tenure(st["price_egp"], offer["tenures"])

        if qualifying is not None:
            tenure, monthly = qualifying
            alert_key = f"{store_key}:{int(st['price_egp'])}:{tenure}"
            if alert_key != last_alerted_key:
                last_alerted_key = alert_key
                alerts_to_send.append(
                    "\n".join(
                        [
                            "<b>PS5 SLIM DISC 1TB IN STOCK + QNB TRIPLE ZERO</b>",
                            f"<b>Store:</b> {html.escape(st['store_name'])}",
                            f"<b>Availability:</b> {html.escape(channel)}",
                            f"<b>Model:</b> {html.escape(st['model'])}",
                            f"<b>Price:</b> {st['price_egp']:,.0f} EGP",
                            f"<b>QNB Tenure:</b> {tenure} months (0% Interest, 0% Admin Fee, 0% Down)",
                            f"<b>Monthly Payment:</b> {monthly:,.2f} EGP/month",
                            f"<b>Offer Expiry:</b> {offer['expiry']} ({html.escape(offer['activation'])})",
                            f"<b>Product URL:</b> {st['url']}",
                            f"<b>QNB Offer URL:</b> {offer['url']}",
                            "",
                            "<b>Quick Buy Checklist:</b>",
                            "1. Confirm the box says brand-new PS5 Slim Disc (CD) 1TB (not Digital or 825GB).",
                            "2. Pay with your QNB Visa Platinum (QNB First) credit card.",
                            "3. Confirm 0% interest &amp; 0% admin fee at checkout (or send the SMS code to 1177 if required).",
                        ]
                    )
                )
                alert_summaries.append(
                    f"{st['store_name']} in stock at {st['price_egp']:,.0f} EGP ({monthly:,.2f} EGP/mo x {tenure}M)"
                )
                real_deal_alerted = True
        elif (
            st["valid_model"]
            and st["in_stock"]
            and st["price_egp"] is not None
            and st["price_egp"] < EARLY_STOCK_MAX_EGP
        ):
            early_key = f"{store_key}:{int(st['price_egp'])}"
            if early_key != early_alerted_key:
                early_alerted_key = early_key
                est_18 = st["price_egp"] / 18.0
                est_24 = st["price_egp"] / 24.0
                alerts_to_send.append(
                    "\n".join(
                        [
                            "<b>EARLY STOCK HEADS-UP (Pending QNB 18/24M Offer)</b>",
                            f"<b>Store:</b> {html.escape(st['store_name'])}",
                            f"<b>Availability:</b> {html.escape(channel)}",
                            f"<b>Model:</b> {html.escape(st['model'])}",
                            f"<b>Price:</b> {st['price_egp']:,.0f} EGP (under 54,000 EGP)",
                            f"<b>If QNB adds 18M/24M:</b> {est_18:,.0f} EGP/mo (18M) or {est_24:,.0f} EGP/mo (24M)",
                            f"<b>Product URL:</b> {st['url']}",
                        ]
                    )
                )
                alert_summaries.append(
                    f"Early stock at {st['store_name']} ({st['price_egp']:,.0f} EGP, waiting for QNB 18/24M)"
                )

        current_price = st["price_egp"]
        if (
            st["valid_model"]
            and st["in_stock"]
            and current_price is not None
            and current_price >= 30000
        ):
            if (
                prev_lowest is not None
                and (float(prev_lowest) - float(current_price)) >= PRICE_DROP_THRESHOLD_EGP
                and last_drop_alerted != int(current_price)
            ):
                savings = float(prev_lowest) - float(current_price)
                last_drop_alerted = int(current_price)
                alerts_to_send.append(
                    "\n".join(
                        [
                            f"<b>BIG PRICE DROP ALERT (-{savings:,.0f} EGP)</b>",
                            f"<b>Store:</b> {html.escape(st['store_name'])}",
                            f"<b>Availability:</b> {html.escape(channel)}",
                            f"<b>Model:</b> {html.escape(st['model'])}",
                            f"<b>Previous Lowest:</b> {float(prev_lowest):,.0f} EGP",
                            f"<b>New Price:</b> {current_price:,.0f} EGP",
                            f"<b>Product URL:</b> {st['url']}",
                        ]
                    )
                )
                alert_summaries.append(
                    f"Price drop at {st['store_name']}: {current_price:,.0f} EGP (-{savings:,.0f} EGP)"
                )
            new_lowest = min(float(prev_lowest), float(current_price)) if prev_lowest is not None else float(current_price)
        else:
            new_lowest = prev_lowest

        state["seen_stock"][store_key] = merge_stock_entry(
            prev_entry=prev_entry,
            st=st,
            new_lowest=new_lowest,
            last_drop_alerted=last_drop_alerted,
            last_alerted_key=last_alerted_key,
            early_alerted_key=early_alerted_key,
        )

    if alerts_to_send:
        combined = "\n\n---\n\n".join(alerts_to_send)
        sent = send_telegram_message(combined)
        if real_deal_alerted:
            state["pending_github_alert"] = True
            state["last_github_alert_summary"] = "; ".join(alert_summaries)
        print(f"[ALERT] Triggered {len(alerts_to_send)} alert(s) (telegram_sent={sent}).")
    else:
        print("[INFO] No new qualifying PS5 Slim Disc 1TB stock or December QNB Triple Zero offers found.")

    run_health_watchdog(state, stores, now)

    changes = compute_state_changes(prev_state, state, today_cairo)
    state["previous_check_timestamp"] = prev_state.get("last_run_timestamp")
    state["last_changes"] = changes
    state["has_changes_from_previous"] = bool(changes)
    state["last_run_source"] = "github"
    state["last_run_timestamp"] = format_utc(now)
    maybe_send_daily_checkin(state, now, alerts_sent_today=bool(alerts_to_send))
    save_state(state)
    if args.notify_status:
        send_telegram_message(format_status_message(state, force_full=False, now=now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
