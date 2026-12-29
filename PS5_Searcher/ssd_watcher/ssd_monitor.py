"""Standalone minimal cash watcher for PS5-compatible internal M.2 NVMe SSDs in Egypt."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import html
import json
import os
from pathlib import Path
import re
import threading
from typing import Any
from urllib.parse import quote_plus, urlencode, urljoin

from bs4 import BeautifulSoup
import requests

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
STATE_FILE = BASE_DIR / "ssd_state.json"
ENV_FILE = ROOT_DIR / ".env"

CAIRO_TZ = timezone(timedelta(hours=2))
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

QUERIES = ("NM790", "SN850X", "SN850P", "990 PRO", "KC3000", "Fury Renegade", "T500")

MAX_SSD_BUDGET_EGP = 9999.0
REQUIRE_BUILT_IN_HEATSINK = True

CAPACITY_PRICE_BOUNDS: dict[str, tuple[float, float]] = {
    "1TB": (3500.0, MAX_SSD_BUDGET_EGP),
    "2TB": (5000.0, MAX_SSD_BUDGET_EGP),
}
STEAL_THRESHOLDS_EGP: dict[str, float] = {
    "1TB": 8500.0,
    "2TB": MAX_SSD_BUDGET_EGP,
}
MIN_PRICE_DROP_ALERT_EGP = 300.0

STORE_NAMES: dict[str, str] = {
    "elbadr": "El Badr Group",
    "elnekhely": "El Nekhely Technology",
    "compumarts": "CompuMarts Egypt",
    "maximum": "Maximum Hardware",
    "amazon_eg": "Amazon Egypt",
}

PS5_COMPATIBLE_MODELS_RE = re.compile(
    r"(?:"
    r"sn850p|sn850x|\bsn850\b|"
    r"990\s*pro|980\s*pro|"
    r"nm790|nm800\s*pro|play\s*2280|"
    r"kc3000|fury\s*renegade|"
    r"\bt500\b|p5\s*plus|"
    r"firecuda\s*530|"
    r"mp600\s*pro|"
    r"m480\s*(?:pro|play)|"
    r"s70\s*blade|legend\s*960|"
    r"a440\s*pro|g70\s*pro|"
    r"hiksemi\s*future|"
    r"rocket\s*4\s*plus|"
    r"cs3140|vp4300|nem-pa"
    r")",
    re.I,
)

HARD_REJECT_RE = re.compile(
    r"(?:"
    r"\bexternal\b|\bportable\b|\busb\b|\benclosure\b|\bsata\b|2\.5\"|2\.5\s*inch|"
    r"\bgen\s*3\b|\bpcie\s*3\b|\bused\b|\brefurbished\b|open\s*box|"
    r"heatsink\s*only|\bcooler\b|\bryzen\b|\bintel\b|core\s*i\d|\bmotherboard\b|"
    r"\bddr4\b|\bddr5\b|\brtx\b|\bgtx\b|\blaptop\b|\bdesktop\b|\bbundle\b|"
    r"\bplaystation\s*5\b|\bps5\s*(?:disc|digital|slim|pro)\b"
    r")",
    re.I,
)

HEATSINK_RE = re.compile(
    r"(?:heatsink|heat\s*sink|w/\s*hs|\bsn850p\b|mz-v9p[12]t0cw|lnm790x00[12]t-rn9ng|"
    r"mp600\s*pro\s*lpx|a440\s*pro|nem-pa)",
    re.I,
)
NO_HEATSINK_RE = re.compile(
    r"(?:\b(?:without|no|non)[\s-]+heat\s*sink\b|without-heatsink|no-heatsink)",
    re.I,
)

OUT_OF_STOCK_RE = re.compile(
    r"(?:out\s*of\s*stock|coming\s*soon|pre[\s-]*order|sold\s*out|unavailable|"
    r"notify\s*me|نفذت\s*الكمية|غير\s*متوفر|قريبا)",
    re.I,
)
AMAZON_USED_RE = re.compile(
    r"(?:amazon\s+(?:resale|warehouse)|condition\s*:\s*used|"
    r"\bused\s*[:\-–]\s*(?:egp|le|like\s*new|very\s*good|good|acceptable)|"
    r"\bpre-?owned\b|\brenewed\b|\brefurbished\b|مستعمل|مجدد)",
    re.I,
)


def extract_capacity(text: str) -> str | None:
    """Return '1TB' or '2TB' only when unambiguous; reject other capacities."""
    low = text.lower()
    if re.search(r"\b(?:4\s*tb|8\s*tb|500\s*gb|512\s*gb|250\s*gb|256\s*gb)\b", low):
        return None
    has_1tb = bool(re.search(r"\b(?:1\s*tb|1000\s*gb|1024\s*gb)\b", low))
    has_2tb = bool(re.search(r"\b(?:2\s*tb|2000\s*gb|2048\s*gb)\b", low))
    if has_1tb and not has_2tb:
        return "1TB"
    if has_2tb and not has_1tb:
        return "2TB"
    return None


def classify_ps5_ssd(title: str, url: str = "") -> dict[str, Any] | None:
    """Validate that a listing is a brand-new 1TB or 2TB PS5-grade Gen4 NVMe M.2 SSD."""
    combined = f"{title} {url}".strip()
    if not combined or HARD_REJECT_RE.search(combined):
        return None
    if not PS5_COMPATIBLE_MODELS_RE.search(combined):
        return None
    capacity = extract_capacity(combined)
    if capacity is None:
        return None
    has_heatsink = bool(HEATSINK_RE.search(combined)) and not bool(NO_HEATSINK_RE.search(combined))
    if REQUIRE_BUILT_IN_HEATSINK and not has_heatsink:
        return None
    return {
        "capacity": capacity,
        "has_heatsink": has_heatsink,
    }


def parse_egp_price(text: str | None) -> float | None:
    """Extract the first sensible EGP numeric price from a price snippet."""
    if not text:
        return None
    cleaned = re.sub(r"save\s*-?\d+%", " ", str(text), flags=re.I)
    m = re.search(r"(\d[\d,]{2,6}(?:\.\d{1,2})?)", cleaned)
    if not m:
        return None
    try:
        val = float(m.group(1).replace(",", ""))
        return round(val, 2) if val > 0 else None
    except ValueError:
        return None


def price_in_bounds(capacity: str, price_egp: float | None) -> bool:
    """Return True if the cash price falls within verified Egypt bounds for the capacity."""
    if price_egp is None:
        return False
    lo, hi = CAPACITY_PRICE_BOUNDS[capacity]
    return lo <= float(price_egp) <= hi


def _build_candidate(
    store_key: str,
    title: str,
    url: str,
    price_egp: float | None,
    in_stock: bool,
) -> dict[str, Any] | None:
    if not in_stock or not url:
        return None
    meta = classify_ps5_ssd(title, url)
    if meta is None:
        return None
    cap = meta["capacity"]
    if not price_in_bounds(cap, price_egp):
        return None
    return {
        "store_key": store_key,
        "store_name": STORE_NAMES[store_key],
        "title": " ".join(title.split()),
        "url": url.split("#")[0],
        "capacity": cap,
        "has_heatsink": meta["has_heatsink"],
        "price_egp": round(float(price_egp)),
        "in_stock": True,
    }


def parse_opencart_cards(html_text: str, store_key: str, base_url: str) -> list[dict[str, Any]]:
    """Parse OpenCart/Journal search result cards used by El Badr, El Nekhely, and Maximum Hardware."""
    soup = BeautifulSoup(html_text, "html.parser")
    content = soup.select_one(".main-products, #content, main") or soup
    thumbs = content.select(".product-thumb, .product-layout")
    seen_urls: set[str] = set()
    items: list[dict[str, Any]] = []

    for card in thumbs:
        name_el = card.select_one(".name a, h4 a, .product-title a")
        if not name_el or not name_el.get("href"):
            continue
        href = urljoin(base_url, name_el["href"]).split("#")[0]
        if href in seen_urls:
            continue
        seen_urls.add(href)

        title = name_el.get_text(" ", strip=True)
        pr_el = card.select_one(".price-new, .price-normal, .price")
        price_val = parse_egp_price(pr_el.get_text(" ", strip=True) if pr_el else "")

        status_parts = [
            el.get_text(" ", strip=True)
            for el in card.select(".stat-2, .stock, .product-label, .product-labels, .out-of-stock")
        ]
        status_txt = " ".join(status_parts)
        is_oos = bool(OUT_OF_STOCK_RE.search(status_txt))
        cand = _build_candidate(store_key, title, href, price_val, not is_oos)
        if cand:
            items.append(cand)
    return items


def parse_amazon_search(html_text: str, base_url: str = "https://www.amazon.eg") -> list[dict[str, Any]]:
    """Parse organic Amazon Egypt product search cards while skipping sponsored traps."""
    soup = BeautifulSoup(html_text, "html.parser")
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for card in soup.select(".s-result-item[data-asin]"):
        asin = (card.get("data-asin") or "").strip()
        if not asin:
            continue
        classes = card.get("class") or []
        if "AdHolder" in classes or "Sponsored" in card.get_text(" ", strip=True)[:80]:
            continue
        title_el = card.select_one("h2 a span, h2 span")
        link_el = card.select_one("h2 a[href], a.a-link-normal.s-no-outline[href]")
        price_el = card.select_one(".a-price .a-offscreen")
        if not title_el or not link_el or not price_el:
            continue

        href = urljoin(base_url, link_el["href"].split("/ref=")[0]).split("#")[0]
        if href in seen_urls:
            continue
        seen_urls.add(href)

        title = title_el.get_text(" ", strip=True)
        price_val = parse_egp_price(price_el.get_text(" ", strip=True))
        card_txt = card.get_text(" ", strip=True)
        if AMAZON_USED_RE.search(card_txt):
            continue
        is_oos = bool(re.search(r"currently\s*unavailable|out\s*of\s*stock", card_txt, re.I))
        cand = _build_candidate("amazon_eg", title, href, price_val, not is_oos)
        if cand:
            items.append(cand)
    return items


def parse_compumarts_json(data: dict[str, Any], base_url: str = "https://www.compumarts.com") -> list[dict[str, Any]]:
    """Parse CompuMarts Shopify search/suggest.json results."""
    products = (data.get("resources") or {}).get("results", {}).get("products") or []
    items: list[dict[str, Any]] = []
    for p in products:
        title = str(p.get("title") or "")
        raw_url = str(p.get("url") or "")
        avail = bool(p.get("available"))
        price_val = parse_egp_price(str(p.get("price") or ""))
        href = urljoin(base_url, raw_url).split("?")[0]
        cand = _build_candidate("compumarts", title, href, price_val, avail)
        if cand:
            items.append(cand)
    return items


def fetch_store_query(session: requests.Session, store_key: str, query: str) -> list[dict[str, Any]]:
    """Search one store for one SSD query and return filtered candidate entries."""
    q = quote_plus(query)
    try:
        if store_key == "elbadr":
            url = f"https://elbadrgroupeg.store/index.php?route=product/search&search={q}"
            r = session.get(url, headers=HEADERS, timeout=12)
            return parse_opencart_cards(r.text, store_key, url) if r.ok else []
        if store_key == "elnekhely":
            url = f"https://www.elnekhelytechnology.com/index.php?route=product/search&search={q}"
            r = session.get(url, headers=HEADERS, timeout=12)
            return parse_opencart_cards(r.text, store_key, url) if r.ok else []
        if store_key == "maximum":
            url = f"https://maximumhardware.store/index.php?route=product/search&search={q}"
            r = session.get(url, headers=HEADERS, timeout=12)
            return parse_opencart_cards(r.text, store_key, url) if r.ok else []
        if store_key == "compumarts":
            url = f"https://www.compumarts.com/search/suggest.json?q={q}&resources[type]=product&resources[limit]=10"
            r = session.get(url, headers=HEADERS, timeout=12)
            return parse_compumarts_json(r.json()) if r.ok else []
        if store_key == "amazon_eg":
            url = f"https://www.amazon.eg/s?k={q}+NVMe+SSD&language=en"
            r = session.get(url, headers=HEADERS, timeout=12)
            return parse_amazon_search(r.text) if r.ok else []
    except Exception:
        return []
    return []


def verify_candidate_page(session: requests.Session, cand: dict[str, Any]) -> dict[str, Any] | None:
    """Confirm live in-stock availability and exact cash price on the product page itself."""
    store_key = cand["store_key"]
    cap = cand["capacity"]
    url = cand["url"]
    try:
        if store_key == "compumarts":
            js_url = url.rstrip("/") + ".js"
            r = session.get(js_url, headers=HEADERS, timeout=10)
            if not r.ok:
                return None
            prod = r.json()
            if not prod.get("available"):
                return None
            raw_p = prod.get("price")
            if isinstance(raw_p, (int, float)):
                # Shopify product .js reports prices in piasters/cents (e.g. 790000 for 7,900.00 EGP).
                verified_price = float(raw_p) / 100.0 if raw_p >= 100000 else float(raw_p)
            else:
                verified_price = parse_egp_price(str(raw_p or ""))
            if not price_in_bounds(cap, verified_price):
                return None
            updated = dict(cand)
            updated["price_egp"] = round(float(verified_price))
            return updated

        r = session.get(url, headers=HEADERS, timeout=12)
        if not r.ok or r.status_code == 404:
            return None
        soup = BeautifulSoup(r.text, "html.parser")

        if store_key == "amazon_eg":
            has_new_box = bool(soup.select_one("#newBuyBoxPrice, #buyNewSection"))
            if soup.select_one("#usedOnlyBuybox") or (soup.select_one("#usedBuySection") and not has_new_box):
                return None
            bb_el = soup.select_one("#desktop_buybox") or soup.select_one("#buybox")
            if bb_el is not None:
                bb_copy = BeautifulSoup(str(bb_el), "html.parser")
                for sec in bb_copy.select("#olpLinkWidget_feature_div, #moreBuyingChoices_feature_div"):
                    sec.decompose()
                if AMAZON_USED_RE.search(bb_copy.get_text(" ", strip=True)):
                    return None
            buybox = soup.select_one("#desktop_buybox, #centerCol") or soup
            avail_el = buybox.select_one("#availability")
            avail_txt = avail_el.get_text(" ", strip=True) if avail_el else ""
            if OUT_OF_STOCK_RE.search(avail_txt) or re.search(r"see\s*all\s*buying\s*options", avail_txt, re.I):
                return None
            pr_el = buybox.select_one(
                "#corePriceDisplay_desktop_feature_div .a-offscreen, "
                "#corePrice_feature_div .a-offscreen"
            )
            verified_price = parse_egp_price(pr_el.get_text(" ", strip=True) if pr_el else "") or cand["price_egp"]
            if not price_in_bounds(cap, verified_price):
                return None
            updated = dict(cand)
            updated["price_egp"] = round(float(verified_price))
            return updated

        # OpenCart product page verification (elbadr, elnekhely, maximum)
        prod_area = soup.select_one("#product, .product-info, .product-details, #content") or soup
        stock_el = prod_area.select_one(".product-stats, .stock, .product-stock, ul.list-unstyled")
        stock_txt = stock_el.get_text(" ", strip=True) if stock_el else ""
        if OUT_OF_STOCK_RE.search(stock_txt):
            return None
        cart_btn = prod_area.select_one("#button-cart, .btn-cart")
        if cart_btn and (cart_btn.has_attr("disabled") or OUT_OF_STOCK_RE.search(cart_btn.get_text(" ", strip=True))):
            return None

        pr_el = prod_area.select_one(".product-price-new, .product-price, .price-new, h2")
        verified_price = parse_egp_price(pr_el.get_text(" ", strip=True) if pr_el else "") or cand["price_egp"]
        if not price_in_bounds(cap, verified_price):
            return None
        updated = dict(cand)
        updated["price_egp"] = round(float(verified_price))
        return updated
    except Exception:
        return None


def scan_all_stores(session: requests.Session | None = None) -> dict[str, list[dict[str, Any]]]:
    """Scan all 5 Egypt PC stores in parallel and return verified 1TB and 2TB cash listings."""
    thread_local = threading.local()
    created_sessions: list[requests.Session] = []
    sessions_lock = threading.Lock()

    def _get_session() -> requests.Session:
        if session is not None:
            return session
        sess = getattr(thread_local, "session", None)
        if sess is None:
            sess = requests.Session()
            thread_local.session = sess
            with sessions_lock:
                created_sessions.append(sess)
        return sess

    def _query_worker(sk: str, q: str) -> list[dict[str, Any]]:
        return fetch_store_query(_get_session(), sk, q)

    def _verify_worker(cand: dict[str, Any]) -> dict[str, Any] | None:
        return verify_candidate_page(_get_session(), cand)

    raw_by_url: dict[str, dict[str, Any]] = {}
    try:
        tasks = [(sk, q) for sk in STORE_NAMES for q in QUERIES]
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {pool.submit(_query_worker, sk, q): (sk, q) for sk, q in tasks}
            for fut in as_completed(futures):
                try:
                    for item in fut.result():
                        cur = raw_by_url.get(item["url"])
                        if cur is None or item["price_egp"] < cur["price_egp"]:
                            raw_by_url[item["url"]] = item
                except Exception:
                    continue

        by_cap_raw: dict[str, list[dict[str, Any]]] = {"1TB": [], "2TB": []}
        for item in raw_by_url.values():
            by_cap_raw[item["capacity"]].append(item)

        to_verify: list[dict[str, Any]] = []
        for cap in ("1TB", "2TB"):
            by_cap_raw[cap].sort(key=lambda x: (0 if x["has_heatsink"] else 1, x["price_egp"]))
            cheapest_any = sorted(by_cap_raw[cap], key=lambda x: x["price_egp"])[:4]
            seen_v = {x["url"] for x in cheapest_any}
            combined_cap = list(cheapest_any)
            for item in by_cap_raw[cap]:
                if item["url"] not in seen_v and len(combined_cap) < 6:
                    seen_v.add(item["url"])
                    combined_cap.append(item)
            to_verify.extend(combined_cap)

        verified: dict[str, list[dict[str, Any]]] = {"1TB": [], "2TB": []}
        with ThreadPoolExecutor(max_workers=6) as pool:
            v_futures = [pool.submit(_verify_worker, c) for c in to_verify]
            for fut in as_completed(v_futures):
                res = fut.result()
                if res:
                    verified[res["capacity"]].append(res)

        for cap in ("1TB", "2TB"):
            verified[cap].sort(key=lambda x: (x["price_egp"], 0 if x["has_heatsink"] else 1))
        return verified
    finally:
        for sess in created_sessions:
            try:
                sess.close()
            except Exception:
                pass


def evaluate_alerts(
    verified: dict[str, list[dict[str, Any]]],
    prev_state: dict[str, Any],
) -> tuple[list[str], dict[str, Any]]:
    """Determine if a significant cash drop (>=300 EGP) or steal price warrants a Telegram message."""
    prev_best = dict(prev_state.get("best_seen_egp") or {})
    alerted_keys = set(prev_state.get("alerted_keys") or [])
    alert_reasons: list[str] = []

    for cap in ("1TB", "2TB"):
        rows = verified.get(cap) or []
        if not rows:
            continue
        cheapest = rows[0]
        price_val = int(cheapest["price_egp"])
        steal_key = f"steal:{cap}:{cheapest['store_key']}:{price_val}"
        if price_val <= STEAL_THRESHOLDS_EGP[cap] and steal_key not in alerted_keys:
            alerted_keys.add(steal_key)
            alert_reasons.append(
                f"STEAL {cap}: {cheapest['store_name']} at {price_val:,} EGP"
            )
        elif prev_best.get(cap) is not None and (float(prev_best[cap]) - price_val) >= MIN_PRICE_DROP_ALERT_EGP:
            drop_amt = round(float(prev_best[cap]) - price_val)
            alert_reasons.append(
                f"PRICE DROP {cap}: down {drop_amt:,} EGP to {price_val:,} EGP at {cheapest['store_name']}"
            )
        if prev_best.get(cap) is None or price_val < float(prev_best[cap]):
            prev_best[cap] = price_val

    updated_meta = {
        "best_seen_egp": prev_best,
        "alerted_keys": sorted(alerted_keys)[-50:],
    }
    return alert_reasons, updated_meta


def format_ssd_telegram_message(
    verified: dict[str, list[dict[str, Any]]],
    alert_reasons: list[str] | None = None,
) -> str:
    """Build a concise HTML Telegram summary for verified 1TB & 2TB PS5 SSD cash prices."""
    cairo_now = datetime.now(timezone.utc).astimezone(CAIRO_TZ).strftime("%b %d, %I:%M %p Cairo")
    header = (
        "<b>PS5 Internal Storage Cash Alert</b>"
        if alert_reasons
        else "<b>PS5 Internal Storage Cash Prices (Egypt)</b>"
    )
    lines = [
        header,
        f"<b>Checked:</b> {html.escape(cairo_now)} (Cash Only — Ready-to-Install With Cooling Cover, Under 10,000 EGP)",
    ]
    if alert_reasons:
        lines.append("")
        for reason in alert_reasons:
            lines.append(f"- <b>{html.escape(reason)}</b>")

    for cap in ("1TB", "2TB"):
        lines.extend(["", f"<b>Best Verified {cap} (In Stock, Under 10,000 EGP):</b>"])
        rows = verified.get(cap) or []
        if not rows:
            lines.append(f"- None in stock under 10,000 EGP right now")
            continue
        for item in rows[:3]:
            link = f'<a href="{html.escape(item["url"], quote=True)}">{html.escape(item["store_name"])}</a>'
            lines.append(
                f"- {link}: <b>{item['price_egp']:,} EGP</b> — {html.escape(item['title'][:75])} (ready to plug &amp; play — built-in cooling cover)"
            )
    return "\n".join(lines)


def save_state(state: dict[str, Any]) -> None:
    """Persist ssd_state.json atomically via sibling .tmp + fsync + os.replace."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = STATE_FILE.with_name(f"{STATE_FILE.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    payload = json.dumps(state, indent=2, ensure_ascii=False) + "\n"
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, STATE_FILE)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _read_env_telegram() -> tuple[str, str]:
    token = ""
    chat_id = ""
    if ENV_FILE.exists():
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                token = line.split("=", 1)[1].strip().strip('"').strip("'")
            elif line.startswith("TELEGRAM_CHAT_ID="):
                chat_id = line.split("=", 1)[1].strip().strip('"').strip("'")
    return token, chat_id


def _read_env_whatsapp() -> tuple[str, str]:
    phone = os.environ.get("WHATSAPP_PHONE", "").strip()
    apikey = os.environ.get("WHATSAPP_APIKEY", "").strip()
    if (not phone or not apikey) and ENV_FILE.exists():
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if not phone and line.startswith("WHATSAPP_PHONE="):
                phone = line.split("=", 1)[1].strip().strip('"').strip("'")
            elif not apikey and line.startswith("WHATSAPP_APIKEY="):
                apikey = line.split("=", 1)[1].strip().strip('"').strip("'")
    return phone, apikey


def normalize_whatsapp_phone(phone: str) -> str:
    """Keep digits only for CallMeBot WhatsApp phone numbers (e.g. +20 100-123-4567 -> 201001234567)."""
    return re.sub(r"\D+", "", str(phone or ""))


def html_to_whatsapp_text(html_msg: str, max_len: int = 1100) -> str:
    """Convert Telegram HTML alerts into clean WhatsApp-formatted plain text."""
    text = str(html_msg or "")

    def _replace_link(match: re.Match[str]) -> str:
        url = html.unescape(match.group(1)).strip()
        label = re.sub(r"<[^>]+>", "", match.group(2) or "").strip()
        label = html.unescape(label)
        if not label or label == url or url in label:
            return url
        return f"{label} ({url})"

    text = re.sub(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', _replace_link, text, flags=re.I | re.S)
    text = re.sub(r"<\s*br\s*/?\s*>", "\n", text, flags=re.I)
    text = re.sub(r"<\s*(?:b|strong)\s*>(.*?)<\s*/\s*(?:b|strong)\s*>", r"*\1*", text, flags=re.I | re.S)
    text = re.sub(r"<\s*(?:i|em)\s*>(.*?)<\s*/\s*(?:i|em)\s*>", r"_\1_", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    suffix = "\n... (Full details on Telegram)"
    if max_len > len(suffix) and len(text) > max_len:
        text = text[: max_len - len(suffix)].rstrip() + suffix
    elif len(text) > max_len:
        text = text[:max_len].rstrip()
    return text


def build_whatsapp_callmebot_url(phone: str, apikey: str, message: str, max_len: int = 1100) -> str:
    """Build a CallMeBot free WhatsApp alert URL."""
    clean = html_to_whatsapp_text(message, max_len=max_len)
    query = urlencode(
        {
            "phone": normalize_whatsapp_phone(phone),
            "text": clean,
            "apikey": apikey.strip(),
        }
    )
    return f"https://api.callmebot.com/whatsapp.php?{query}"


def _read_env_meta_whatsapp() -> dict[str, str]:
    keys = (
        "META_WA_TOKEN",
        "META_WA_PHONE_NUMBER_ID",
        "META_WA_TO",
        "META_WA_TEMPLATE",
        "META_WA_TEMPLATE_LANG",
        "META_WA_API_VERSION",
    )
    vals = {k: os.environ.get(k, "").strip() for k in keys}
    if ENV_FILE.exists():
        for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            if k in vals and not vals[k]:
                vals[k] = v.strip().strip('"').strip("'")
    vals["META_WA_TEMPLATE"] = vals["META_WA_TEMPLATE"] or "ps5_watcher_alert"
    vals["META_WA_TEMPLATE_LANG"] = vals["META_WA_TEMPLATE_LANG"] or "en_US"
    vals["META_WA_API_VERSION"] = vals["META_WA_API_VERSION"] or "v22.0"
    return vals


def format_meta_wa_template_params(
    html_msg: str,
    max_headline: int = 120,
    max_details: int = 900,
) -> tuple[str, str]:
    """Extract sanitized single-line (headline, details) parameters for Meta WhatsApp templates."""
    plain = html_to_whatsapp_text(html_msg, max_len=1500)
    raw_lines = [line.strip() for line in plain.splitlines() if line.strip()]
    if not raw_lines:
        return "Urgent Storage Update", "Check your Telegram app for details."

    def _clean_param(val: str) -> str:
        return re.sub(r"\s+", " ", str(val or "")).strip()

    headline = _clean_param(raw_lines[0].replace("*", "").replace("_", "")) or "Urgent Storage Update"
    if len(headline) > max_headline:
        headline = headline[: max_headline - 3].rstrip() + "..."
    details = _clean_param(" | ".join(raw_lines[1:])) if len(raw_lines) > 1 else headline
    if not details:
        details = headline
    suffix = " ... (Full details on Telegram)"
    if max_details > len(suffix) and len(details) > max_details:
        details = details[: max_details - len(suffix)].rstrip() + suffix
    elif len(details) > max_details:
        details = details[:max_details].rstrip()
    return headline, details


def build_meta_whatsapp_payload(
    to_phone: str,
    message: str,
    template_name: str = "ps5_watcher_alert",
    template_lang: str = "en_US",
) -> dict[str, Any]:
    """Build an official Meta WhatsApp Cloud API template message payload."""
    headline, details = format_meta_wa_template_params(message)
    return {
        "messaging_product": "whatsapp",
        "to": normalize_whatsapp_phone(to_phone),
        "type": "template",
        "template": {
            "name": (template_name or "ps5_watcher_alert").strip() or "ps5_watcher_alert",
            "language": {"code": (template_lang or "en_US").strip() or "en_US"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": headline},
                        {"type": "text", "text": details},
                    ],
                }
            ],
        },
    }


def _log_meta_wa_alert_to_worker(wamid: str, message_html: str) -> None:
    """Best-effort log of outgoing Meta WhatsApp alert text keyed by wamid."""
    token = os.environ.get("CALL_TRIGGER_TOKEN", "").strip()
    if not token and ENV_FILE.exists():
        try:
            for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
                s = raw_line.strip()
                if s.startswith("CALL_TRIGGER_TOKEN="):
                    token = s.split("=", 1)[1].strip().strip('"').strip("'")
                    break
        except Exception:
            pass
    if not token:
        return
    base_url = os.environ.get(
        "WORKER_BASE_URL", "https://ps5-qnb-monitor-worker.alyelshaeb.workers.dev"
    ).strip().rstrip("/")
    plain_text = html_to_whatsapp_text(message_html, max_len=1000)
    if not plain_text:
        return
    try:
        requests.post(
            f"{base_url}/wa-alert-log",
            headers={"X-Jarvis-Token": token, "User-Agent": "antigravity-ssd/1.0", "Content-Type": "application/json"},
            json={"wamid": str(wamid or "").strip(), "text": plain_text},
            timeout=5,
        )
    except Exception:
        pass


def send_meta_whatsapp_alert(message: str, timeout: int = 15) -> bool:
    """Mirror an urgent SSD alert via official Meta WhatsApp Cloud API."""
    cfg = _read_env_meta_whatsapp()
    token = cfg["META_WA_TOKEN"]
    phone_id = cfg["META_WA_PHONE_NUMBER_ID"]
    to_phone = normalize_whatsapp_phone(cfg["META_WA_TO"])
    if not token or not phone_id or not to_phone or not (message or "").strip():
        return False

    endpoint = f"https://graph.facebook.com/{cfg['META_WA_API_VERSION']}/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = build_meta_whatsapp_payload(
        to_phone=to_phone,
        message=message,
        template_name=cfg["META_WA_TEMPLATE"],
        template_lang=cfg["META_WA_TEMPLATE_LANG"],
    )
    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
        msgs = resp.json().get("messages") if (resp.ok and resp.content) else None
        if msgs:
            wamid = str((msgs[0] or {}).get("id") or "") if isinstance(msgs, list) and msgs else ""
            _log_meta_wa_alert_to_worker(wamid, message)
            return True
        fb_payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "text",
            "text": {"preview_url": False, "body": html_to_whatsapp_text(message, max_len=3500)},
        }
        fb_resp = requests.post(endpoint, headers=headers, json=fb_payload, timeout=timeout)
        fb_msgs = fb_resp.json().get("messages") if (fb_resp.ok and fb_resp.content) else None
        if fb_msgs:
            wamid = str((fb_msgs[0] or {}).get("id") or "") if isinstance(fb_msgs, list) and fb_msgs else ""
            _log_meta_wa_alert_to_worker(wamid, message)
            return True
        return False
    except Exception:
        return False


def send_whatsapp_alert(message: str, timeout: int = 15) -> bool:
    """Mirror an urgent alert to WhatsApp (prefers official Meta API, falls back to CallMeBot)."""
    meta_cfg = _read_env_meta_whatsapp()
    if meta_cfg["META_WA_TOKEN"] and meta_cfg["META_WA_PHONE_NUMBER_ID"] and normalize_whatsapp_phone(meta_cfg["META_WA_TO"]):
        return send_meta_whatsapp_alert(message, timeout=timeout)
    phone, apikey = _read_env_whatsapp()
    if not phone or not apikey or not (message or "").strip():
        return False
    norm_phone = normalize_whatsapp_phone(phone)
    if not norm_phone:
        return False
    url = build_whatsapp_callmebot_url(norm_phone, apikey, message)
    try:
        resp = requests.get(url, timeout=timeout)
        body = (resp.text or "").lower()
        if not resp.ok:
            return False
        if any(err in body for err in ("apikey is invalid", "error", "not activated")):
            return False
        return True
    except Exception:
        return False


def is_whatsapp_configured() -> bool:
    """Return True when either Meta official WhatsApp or CallMeBot WhatsApp is configured."""
    meta_cfg = _read_env_meta_whatsapp()
    if meta_cfg["META_WA_TOKEN"] and meta_cfg["META_WA_PHONE_NUMBER_ID"] and normalize_whatsapp_phone(meta_cfg["META_WA_TO"]):
        return True
    phone, apikey = _read_env_whatsapp()
    return bool(normalize_whatsapp_phone(phone) and apikey)


def send_update_notification(message_html: str) -> bool:
    """Route automatic SSD updates to WhatsApp first, falling back to Telegram only on failure."""
    if is_whatsapp_configured():
        if send_whatsapp_alert(message_html):
            return True
    return send_telegram_html(message_html)


def send_telegram_html(message_html: str) -> bool:
    """Send a Telegram HTML message using the existing bot credentials in root .env."""
    token, chat_id = _read_env_telegram()
    if not token or not chat_id:
        return False
    try:
        resp = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": message_html,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
        return resp.ok
    except Exception:
        return False


def _load_mission_overrides() -> dict[str, Any]:
    """Read optional runtime calibration for SSD watcher from root shopping_list.json."""
    cfg_path = ROOT_DIR / "shopping_list.json"
    if not cfg_path.exists():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        for m in data.get("missions") or []:
            if isinstance(m, dict) and str(m.get("id") or "").lower() == "ssd":
                return {
                    "enabled": bool(m.get("enabled", True)),
                    "steal_1tb": float(m.get("target_price_egp", STEAL_THRESHOLDS_EGP["1TB"])),
                    "max_budget": float(m.get("max_price_egp", MAX_SSD_BUDGET_EGP)),
                    "min_drop": float(m.get("min_drop_egp", MIN_PRICE_DROP_ALERT_EGP)),
                }
    except Exception:
        pass
    return {}


def run_once(notify: bool = False, source: str = "laptop", send_report: bool = False) -> dict[str, Any]:
    """Run one SSD scan using mission overrides and sync snapshot into missions_hub."""
    overrides = _load_mission_overrides()
    steal_1tb = float(overrides.get("steal_1tb", STEAL_THRESHOLDS_EGP["1TB"]))
    min_drop = float(overrides.get("min_drop", MIN_PRICE_DROP_ALERT_EGP))

    prev_state: dict[str, Any] = {}
    if STATE_FILE.exists():
        try:
            prev_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            prev_state = {}

    verified = scan_all_stores()
    orig_steal = STEAL_THRESHOLDS_EGP["1TB"]
    orig_drop = globals()["MIN_PRICE_DROP_ALERT_EGP"]
    try:
        STEAL_THRESHOLDS_EGP["1TB"] = steal_1tb
        globals()["MIN_PRICE_DROP_ALERT_EGP"] = min_drop
        alert_reasons, meta = evaluate_alerts(verified, prev_state)
    finally:
        STEAL_THRESHOLDS_EGP["1TB"] = orig_steal
        globals()["MIN_PRICE_DROP_ALERT_EGP"] = orig_drop

    new_state = {
        "last_checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "best_1tb": (verified["1TB"][0] if verified["1TB"] else None),
        "best_2tb": (verified["2TB"][0] if verified["2TB"] else None),
        "all_verified_1tb": verified["1TB"][:5],
        "all_verified_2tb": verified["2TB"][:5],
        "best_seen_egp": meta["best_seen_egp"],
        "alerted_keys": meta["alerted_keys"],
    }
    save_state(new_state)

    try:
        import sys as _sys
        searcher_dir = str(BASE_DIR.parent)
        if searcher_dir not in _sys.path:
            _sys.path.insert(0, searcher_dir)
        import missions_hub  # type: ignore
        missions_hub.record_ssd_state(new_state, source=source)
    except Exception:
        pass

    if send_report or (notify and alert_reasons):
        msg_html = format_ssd_telegram_message(verified, alert_reasons=alert_reasons if notify else None)
        delivered = send_update_notification(msg_html)
        print(f"Update notification sent={delivered} reasons={alert_reasons}")
    else:
        print(f"SSD check finished cleanly: 1TB={len(verified['1TB'])} verified, 2TB={len(verified['2TB'])} verified, alerts={len(alert_reasons)}")
    return new_state


def main() -> int:
    parser = argparse.ArgumentParser(description="Standalone PS5 internal SSD cash watcher.")
    parser.add_argument("--notify", action="store_true", help="Alert Telegram only on price drop or steal.")
    parser.add_argument("--send-report", action="store_true", help="Send full verified report to Telegram.")
    parser.add_argument("--report", action="store_true", help="Print verified report to stdout.")
    parser.add_argument("--source", default="laptop", choices=("laptop", "cloud"))
    args = parser.parse_args()

    new_state = run_once(notify=args.notify, source=args.source, send_report=args.send_report)

    if args.report:
        print(json.dumps({"best_1tb": new_state["best_1tb"], "best_2tb": new_state["best_2tb"], "all_1tb": new_state["all_verified_1tb"], "all_2tb": new_state["all_verified_2tb"]}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
