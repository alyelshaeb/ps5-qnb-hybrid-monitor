"""Standalone mini watcher for trusted Egypt PS5 GTA 6 digital account prices (Primary < 2,000 EGP)."""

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
from urllib.parse import urlencode

from bs4 import BeautifulSoup
import requests

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
STATE_FILE = BASE_DIR / "gta6_state.json"
ENV_FILE = ROOT_DIR / ".env"

CAIRO_TZ = timezone(timedelta(hours=2))
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

ULTIMATE_PRIMARY_TARGET_EGP = 2499.0  # Strictly less than 2,500 EGP
PRIMARY_TARGET_EGP = 1999.0  # Standard Primary strictly less than 2,000 EGP
MIN_PRIMARY_DROP_EGP = 150.0
HOME_DOWNLOAD_COST_EGP = 470

BLOCKED_DOMAINS: tuple[str, ...] = ("pigamer.com", "s7sstore.com")

PRICE_BOUNDS_EGP: dict[str, tuple[float, float]] = {
    "primary": (500.0, 5500.0),
    "full": (1500.0, 8000.0),
}

STORE_META: dict[str, dict[str, Any]] = {
    "c4storeeg": {
        "name": "C4 Store",
        "trust": "100% / 338 reviews, 2-yr warranty (online only)",
        "has_alex_branch": False,
        "alex_area": "",
        "platform": "wc_hybrid",
        "base": "https://c4storeeg.com",
        "url": "https://c4storeeg.com/product/playstation/playstation-games/grand-theft-auto-vi-gta-6-ps/",
    },
    "shikogamestore": {
        "name": "Shiko Game Store",
        "trust": "Trusted List, 98% / 521 reviews, anti-ban warranty",
        "has_alex_branch": False,
        "alex_area": "",
        "platform": "wc_html",
        "product_title": "Grand Theft Auto VI (GTA 6) PS5",
        "url": "https://shikogamestore.com/grand-theft-auto-vi-gta-6/",
        "ultimate_url": "https://shikogamestore.com/grand-theft-auto-vi-ultimate-edition/",
    },
    "playpack": {
        "name": "Play Pack Store",
        "trust": "Trusted List, 98% / 330 reviews, Tax ID",
        "has_alex_branch": False,
        "alex_area": "",
        "platform": "shopify_js",
        "url": "https://playpack.store/products/grand-theft-auto-vi-ps5-digital-account",
    },
    "breakers": {
        "name": "Breakers' Store",
        "trust": "Blue-check, 100% / 1,578 reviews, Tax ID (online only)",
        "has_alex_branch": False,
        "alex_area": "",
        "platform": "breakers_html",
        "url": "https://breakers-store.site/games/grand-theft-auto-vi",
    },
}

GTA6_MATCH_RE = re.compile(
    r"(?:gta\s*(?:6|vi)\b|grand\s*theft\s*auto\s*(?:6|vi)\b|جاتا\s*6)",
    re.I,
)

HARD_REJECT_RE = re.compile(
    r"(?:"
    r"\bxbox\b|\bpc\b|\bsteam\b|epic\s*games|rockstar\s*launcher|"
    r"shark\s*card|gta\s*\+|3d\s*print|\bclock\b|\bposter\b|\bmerch\b|"
    r"controller|\brent(?:al)?\b|إيجار|"
    r"\bgta\s*5\b|\bgta\s*v\b(?!i)|grand\s*theft\s*auto\s*v\b(?!i)"
    r")",
    re.I,
)

PS4_ONLY_RE = re.compile(r"(?:primary\s*ps?4|ps4\s*primary|\bps4\s*only\b)", re.I)
PS5_HINT_RE = re.compile(r"(?:ps\s*5|primary\s*5|\bprimary\s*ps5\b)", re.I)
ULTIMATE_RE = re.compile(r"(?:ultimate|deluxe)", re.I)
PRIMARY_RE = re.compile(r"(?:primary|برايمري)", re.I)
SECONDARY_RE = re.compile(r"(?:second(?:a)?ry|سكندري)", re.I)
FULL_RE = re.compile(r"(?:\bfull\b|كامل)", re.I)


def is_blocked_url(url: str) -> bool:
    """Return True if URL belongs to a flagged/scam-warned domain."""
    low = (url or "").lower()
    return any(dom in low for dom in BLOCKED_DOMAINS)


def classify_gta6_variant(
    product_title: str,
    variant_title: str,
    url: str = "",
) -> dict[str, str] | None:
    """Validate and classify a GTA 6 PS5 digital account variant."""
    if is_blocked_url(url):
        return None
    combined = f"{product_title} {variant_title} {url}".strip()
    if not combined or HARD_REJECT_RE.search(combined):
        return None
    if not GTA6_MATCH_RE.search(combined):
        return None

    vt = str(variant_title or "").strip()
    if PS4_ONLY_RE.search(vt) and not PS5_HINT_RE.search(vt):
        return None

    if SECONDARY_RE.search(vt):
        return None
    if PRIMARY_RE.search(vt):
        account_type = "primary"
    elif FULL_RE.search(vt):
        account_type = "full"
    else:
        return None

    edition = "ultimate" if ULTIMATE_RE.search(f"{product_title} {vt}") else "standard"
    return {
        "edition": edition,
        "account_type": account_type,
    }


def price_in_bounds(account_type: str, price_egp: float | None) -> bool:
    """Verify price falls within realistic Egypt EGP bounds for the account tier."""
    if price_egp is None or account_type not in PRICE_BOUNDS_EGP:
        return False
    lo, hi = PRICE_BOUNDS_EGP[account_type]
    return lo <= float(price_egp) <= hi


def _build_listing(
    store_key: str,
    product_title: str,
    variant_title: str,
    price_egp: float | None,
    in_stock: bool,
    url: str,
) -> dict[str, Any] | None:
    meta = classify_gta6_variant(product_title, variant_title, url)
    if meta is None:
        return None
    if not price_in_bounds(meta["account_type"], price_egp):
        return None
    sm = STORE_META[store_key]
    return {
        "store_key": store_key,
        "store_name": sm["name"],
        "trust": sm["trust"],
        "has_alex_branch": bool(sm.get("has_alex_branch")),
        "alex_area": str(sm.get("alex_area") or ""),
        "edition": meta["edition"],
        "account_type": meta["account_type"],
        "variant_title": " ".join(str(variant_title).split()),
        "price_egp": round(float(price_egp)),
        "in_stock": bool(in_stock),
        "url": url.split("#")[0],
    }


def parse_shopify_product_js(
    data: dict[str, Any],
    store_key: str,
    product_url: str,
) -> list[dict[str, Any]]:
    """Parse a Shopify /products/<handle>.js JSON response into GTA 6 account listings."""
    if is_blocked_url(product_url):
        return []
    product_title = str(data.get("title") or "")
    items: list[dict[str, Any]] = []
    for var in (data.get("variants") or []):
        vt = str(var.get("title") or "")
        raw_price = var.get("price")
        if isinstance(raw_price, (int, float)):
            # Shopify .js returns piasters/cents (e.g. 215000 for 2,150.00 EGP).
            price_val: float | None = float(raw_price) / 100.0 if raw_price >= 10000 else float(raw_price)
        else:
            try:
                price_val = float(str(raw_price or "").replace(",", "").strip())
            except ValueError:
                price_val = None
        in_stock = bool(var.get("available"))
        row = _build_listing(store_key, product_title, vt, price_val, in_stock, product_url)
        if row:
            items.append(row)
    return items


def parse_wc_html_variations(
    html_text: str,
    store_key: str,
    product_title: str,
    product_url: str,
) -> list[dict[str, Any]]:
    """Parse WooCommerce data-product_variations JSON embedded in a product page."""
    if is_blocked_url(product_url):
        return []
    m = re.search(r'data-product_variations="([^"]+)"', html_text or "")
    if not m:
        return []
    try:
        variations = json.loads(html.unescape(m.group(1)))
    except Exception:
        return []
    if not isinstance(variations, list):
        return []

    items: list[dict[str, Any]] = []
    for var in variations:
        attrs = var.get("attributes") or {}
        if isinstance(attrs, dict):
            vt = " / ".join(str(v) for v in attrs.values() if v)
        else:
            vt = ""
        raw_p = var.get("display_price")
        try:
            price_val: float | None = float(raw_p) if raw_p is not None else None
        except (TypeError, ValueError):
            price_val = None
        in_stock = bool(var.get("is_in_stock"))
        row = _build_listing(store_key, product_title, vt, price_val, in_stock, product_url)
        if row:
            items.append(row)
    return items


def parse_wc_store_api_product(
    product_obj: dict[str, Any],
    variation_details: list[dict[str, Any]],
    store_key: str,
) -> list[dict[str, Any]]:
    """Parse a WooCommerce Store API product + fetched variation detail payloads."""
    product_title = str(product_obj.get("name") or "")
    product_url = str(product_obj.get("permalink") or STORE_META[store_key]["url"])
    if is_blocked_url(product_url):
        return []
    pr = product_obj.get("prices") or {}
    default_minor = int(pr.get("currency_minor_unit") if pr.get("currency_minor_unit") is not None else 2)

    by_id = {v.get("id"): v for v in (variation_details or []) if isinstance(v, dict)}
    items: list[dict[str, Any]] = []
    for var in (product_obj.get("variations") or []):
        vid = var.get("id")
        vt = " / ".join(str(a.get("value")) for a in (var.get("attributes") or []) if a.get("value"))
        vd = by_id.get(vid) or {}
        vpr = vd.get("prices") or {}
        minor = int(vpr.get("currency_minor_unit") if vpr.get("currency_minor_unit") is not None else default_minor)
        raw_p = vpr.get("price")
        try:
            price_val: float | None = int(raw_p) / (10 ** minor) if raw_p is not None else None
        except (TypeError, ValueError):
            price_val = None
        in_stock = bool(vd.get("is_in_stock"))
        row = _build_listing(store_key, product_title, vt, price_val, in_stock, product_url)
        if row:
            items.append(row)
    return items


def parse_breakers_html(
    html_text: str,
    store_key: str,
    product_url: str,
) -> list[dict[str, Any]]:
    """Parse Breakers' Store GTA 6 PS5 card markup, picking sale prices and skipping crossed-out & Secondary rows."""
    if is_blocked_url(product_url):
        return []
    soup = BeautifulSoup(html_text or "", "html.parser")
    label_re = re.compile(r"^(Primary|Full)\s*-\s*(Standard|Ultimate)$", re.I)
    items: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    for p_el in soup.find_all("p"):
        label_txt = " ".join(p_el.get_text(" ", strip=True).split())
        m = label_re.match(label_txt)
        if not m:
            continue
        card = p_el
        price_val: float | None = None
        card_txt = ""
        for _ in range(6):
            card = card.parent
            if card is None:
                break
            c_txt = card.get_text(" ", strip=True)
            if "E£" not in c_txt:
                continue
            p_tags = card.find_all("p")
            active_prices: list[float] = []
            for cand_p in p_tags:
                classes = " ".join(cand_p.get("class") or []).lower()
                if "line-through" in classes:
                    continue
                ptxt = cand_p.get_text("", strip=True)
                if "E£" not in ptxt:
                    continue
                pm = re.search(r"E£\s*([\d,]+(?:\.\d{1,2})?)", ptxt)
                if pm:
                    try:
                        active_prices.append(float(pm.group(1).replace(",", "")))
                    except ValueError:
                        pass
            if active_prices:
                price_val = active_prices[-1]
                card_txt = c_txt
                break
        if price_val is None:
            continue
        in_stock = not bool(re.search(r"out\s*of\s*stock|sold\s*out|unavailable", card_txt, re.I))
        row = _build_listing(store_key, "Grand Theft Auto VI (GTA 6) PS5", label_txt, price_val, in_stock, product_url)
        if row:
            dedup_k = (row["edition"], row["account_type"])
            if dedup_k not in seen_keys:
                seen_keys.add(dedup_k)
                items.append(row)
    return items


def fetch_store(session: requests.Session, store_key: str) -> list[dict[str, Any]]:
    """Fetch and parse live GTA 6 PS5 variants for one trusted store."""
    sm = STORE_META[store_key]
    url = sm["url"]
    if is_blocked_url(url):
        return []
    try:
        platform = sm["platform"]
        if platform == "shopify_js":
            r = session.get(url.rstrip("/") + ".js", headers=HEADERS, timeout=15)
            return parse_shopify_product_js(r.json(), store_key, url) if r.ok else []

        if platform == "breakers_html":
            r = session.get(url, headers=HEADERS, timeout=15)
            return parse_breakers_html(r.text, store_key, url) if r.ok else []

        if platform == "wc_html":
            rows: list[dict[str, Any]] = []
            r = session.get(url, headers=HEADERS, timeout=15)
            if r.ok:
                rows.extend(
                    parse_wc_html_variations(r.text, store_key, sm.get("product_title", "Grand Theft Auto VI PS5"), url)
                )
            ult_url = sm.get("ultimate_url")
            if ult_url:
                ru = session.get(ult_url, headers=HEADERS, timeout=15)
                if ru.ok:
                    rows.extend(
                        parse_wc_html_variations(ru.text, store_key, "Grand Theft Auto VI: Ultimate Edition PS5", ult_url)
                    )
            return rows

        if platform == "wc_hybrid":
            r = session.get(url, headers=HEADERS, timeout=15)
            if r.ok:
                html_rows = parse_wc_html_variations(r.text, store_key, "Grand Theft Auto VI (GTA 6) PS5", url)
                if html_rows:
                    return html_rows
            base = sm["base"]
            ra = session.get(
                f"{base}/wp-json/wc/store/v1/products?search=Grand+Theft+Auto+VI&per_page=8",
                headers=HEADERS,
                timeout=15,
            )
            if not ra.ok:
                return []
            arr = ra.json()
            for prod in arr if isinstance(arr, list) else []:
                pname = str(prod.get("name") or "")
                if not GTA6_MATCH_RE.search(pname) or re.search(r"\bxbox\b|\bpc\b", pname, re.I):
                    continue
                var_details: list[dict[str, Any]] = []
                for v in (prod.get("variations") or []):
                    vid = v.get("id")
                    if not vid:
                        continue
                    rv = session.get(f"{base}/wp-json/wc/store/v1/products/{vid}", headers=HEADERS, timeout=10)
                    if rv.ok:
                        var_details.append(rv.json())
                rows = parse_wc_store_api_product(prod, var_details, store_key)
                if rows:
                    return rows
    except Exception:
        return []
    return []


def sort_primary_listings(listings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Prioritize physical walk-in Alexandria stores first, then lowest price."""
    return sorted(
        listings,
        key=lambda x: (0 if x.get("has_alex_branch") else 1, x["price_egp"], x["store_name"]),
    )


def scan_all_stores() -> dict[str, Any]:
    """Scan all trusted GTA 6 digital store websites in parallel."""
    thread_local = threading.local()
    created: list[requests.Session] = []
    lock = threading.Lock()

    def _get_session() -> requests.Session:
        sess = getattr(thread_local, "session", None)
        if sess is None:
            sess = requests.Session()
            thread_local.session = sess
            with lock:
                created.append(sess)
        return sess

    all_listings: list[dict[str, Any]] = []
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = {pool.submit(fetch_store, _get_session(), sk): sk for sk in STORE_META}
            for fut in as_completed(futs):
                try:
                    all_listings.extend(fut.result())
                except Exception:
                    continue
    finally:
        for sess in created:
            try:
                sess.close()
            except Exception:
                pass

    ultimate_primary = sort_primary_listings(
        [x for x in all_listings if x["edition"] == "ultimate" and x["account_type"] == "primary" and x["in_stock"]]
    )
    primary_std = sort_primary_listings(
        [x for x in all_listings if x["edition"] == "standard" and x["account_type"] == "primary" and x["in_stock"]]
    )
    alex_primary = [x for x in (ultimate_primary + primary_std) if x.get("has_alex_branch")]
    full_std = sorted(
        [x for x in all_listings if x["edition"] == "standard" and x["account_type"] == "full" and x["in_stock"]],
        key=lambda x: (0 if x.get("has_alex_branch") else 1, x["price_egp"], x["store_name"]),
    )
    return {
        "ultimate_primary": ultimate_primary,
        "primary": primary_std,
        "alex_primary": alex_primary,
        "full": full_std,
        "all_listings": all_listings,
        "stores_checked": len(STORE_META),
    }


def evaluate_alerts(
    scan: dict[str, Any],
    prev_state: dict[str, Any],
) -> tuple[list[str], dict[str, Any]]:
    """Alert on Ultimate Primary (<2.5K / >=150 drop) first, then Standard Primary (<2K / >=150 drop)."""
    best_ult_by_store: dict[str, int] = {
        str(k): int(v) for k, v in (prev_state.get("best_ultimate_by_store") or {}).items() if v is not None
    }
    best_by_store: dict[str, int] = {
        str(k): int(v) for k, v in (prev_state.get("best_primary_by_store") or {}).items() if v is not None
    }
    alerted_keys = set(prev_state.get("alerted_keys") or [])
    alert_reasons: list[str] = []

    overall_best_ult = prev_state.get("overall_best_ultimate_egp")
    for item in (scan.get("ultimate_primary") or []):
        sk = item["store_key"]
        price_val = int(item["price_egp"])
        prev_store_best = best_ult_by_store.get(sk)
        prefix = "[ALEX BRANCH] " if item.get("has_alex_branch") else ""

        target_key = f"target:ultimate_primary:{sk}:{price_val}"
        drop_key = f"drop:ultimate_primary:{sk}:{price_val}"

        if price_val <= ULTIMATE_PRIMARY_TARGET_EGP:
            if target_key not in alerted_keys:
                alerted_keys.add(target_key)
                alert_reasons.append(
                    f"{prefix}TARGET HIT (<2.5K ULTIMATE PRIMARY): {item['store_name']} at {price_val:,} EGP!"
                )
        elif prev_store_best is not None and (prev_store_best - price_val) >= MIN_PRIMARY_DROP_EGP:
            if drop_key not in alerted_keys:
                alerted_keys.add(drop_key)
                drop_amt = prev_store_best - price_val
                alert_reasons.append(
                    f"{prefix}ULTIMATE PRIMARY DROP: {item['store_name']} down {drop_amt:,} EGP to {price_val:,} EGP"
                )

        if prev_store_best is None or price_val < prev_store_best:
            best_ult_by_store[sk] = price_val
        if overall_best_ult is None or price_val < int(overall_best_ult):
            overall_best_ult = price_val

    overall_best = prev_state.get("overall_best_primary_egp")
    for item in (scan.get("primary") or []):
        sk = item["store_key"]
        price_val = int(item["price_egp"])
        prev_store_best = best_by_store.get(sk)

        target_key = f"target:primary:{sk}:{price_val}"
        drop_key = f"drop:primary:{sk}:{price_val}"
        prefix = "[ALEX BRANCH] " if item.get("has_alex_branch") else ""

        if price_val <= PRIMARY_TARGET_EGP:
            if target_key not in alerted_keys:
                alerted_keys.add(target_key)
                alert_reasons.append(
                    f"{prefix}TARGET HIT (<2K PRIMARY): {item['store_name']} at {price_val:,} EGP!"
                )
        elif prev_store_best is not None and (prev_store_best - price_val) >= MIN_PRIMARY_DROP_EGP:
            if drop_key not in alerted_keys:
                alerted_keys.add(drop_key)
                drop_amt = prev_store_best - price_val
                alert_reasons.append(
                    f"{prefix}PRIMARY PRICE DROP: {item['store_name']} down {drop_amt:,} EGP to {price_val:,} EGP"
                )

        if prev_store_best is None or price_val < prev_store_best:
            best_by_store[sk] = price_val
        if overall_best is None or price_val < int(overall_best):
            overall_best = price_val

    updated_meta = {
        "best_ultimate_by_store": best_ult_by_store,
        "overall_best_ultimate_egp": int(overall_best_ult) if overall_best_ult is not None else None,
        "best_primary_by_store": best_by_store,
        "overall_best_primary_egp": int(overall_best) if overall_best is not None else None,
        "alerted_keys": sorted(alerted_keys)[-100:],
    }
    return alert_reasons, updated_meta


def format_gta6_message(
    scan: dict[str, Any],
    alert_reasons: list[str] | None = None,
) -> str:
    """Build a concise HTML alert/report prioritizing GTA 6 Ultimate Edition Primary PS5."""
    cairo_now = datetime.now(timezone.utc).astimezone(CAIRO_TZ).strftime("%b %d, %I:%M %p Cairo")
    header = (
        "<b>GTA 6 (PS5) Ultimate Primary Price Alert!</b>"
        if alert_reasons
        else "<b>GTA 6 (PS5) Ultimate Primary Prices</b>"
    )
    lines = [
        header,
        f"<b>Checked:</b> {html.escape(cairo_now)} (Priority: Ultimate Primary &lt; 2,500 EGP | Backup: Standard Primary &lt; 2,000 EGP)",
    ]
    if alert_reasons:
        lines.append("")
        for reason in alert_reasons:
            lines.append(f"- <b>{html.escape(reason)}</b>")

    def _append_tier(title: str, rows: list[dict[str, Any]]) -> None:
        lines.extend(["", f"<b>{title}</b>"])
        sorted_rows = sort_primary_listings(list(rows or []))
        if not sorted_rows:
            lines.append("- None in stock right now")
            return
        for row in sorted_rows[:4]:
            link = f'<a href="{html.escape(row["url"], quote=True)}">{html.escape(row["store_name"])}</a>'
            if row.get("has_alex_branch"):
                area_note = f" — {html.escape(row['alex_area'])}" if row.get("alex_area") else ""
                lines.append(f"- [ALEX BRANCH] {link}{area_note}: <b>{row['price_egp']:,} EGP</b> ({html.escape(row['trust'])})")
            else:
                true_total = int(row["price_egp"]) + HOME_DOWNLOAD_COST_EGP
                lines.append(
                    f"- {link}: <b>{row['price_egp']:,} EGP</b> (+{HOME_DOWNLOAD_COST_EGP} internet = <b>{true_total:,} EGP</b>)"
                )

    _append_tier("Priority 1 — GTA 6 Ultimate Edition Primary PS5:", scan.get("ultimate_primary") or [])
    _append_tier("Backup — GTA 6 Standard Edition Primary PS5:", scan.get("primary") or [])

    lines.extend([
        "",
        "<i>Top Facebook Ultimate Primary benchmarks: GameHost 2,700 EGP (+470 = 3,170, 2-yr warranty) | GOAT Store 2,900 EGP (+470 = 3,370).</i>",
    ])
    return "\n".join(lines)


def save_state(state: dict[str, Any]) -> None:
    """Persist gta6_state.json atomically via sibling .tmp + fsync + os.replace."""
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


def _read_env_map(keys: tuple[str, ...]) -> dict[str, str]:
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
    return vals


def normalize_whatsapp_phone(phone: str) -> str:
    return re.sub(r"\D+", "", str(phone or ""))


def html_to_whatsapp_text(html_msg: str, max_len: int = 1100) -> str:
    text = str(html_msg or "")

    def _replace_link(match: re.Match[str]) -> str:
        url = html.unescape(match.group(1)).strip()
        label = html.unescape(re.sub(r"<[^>]+>", "", match.group(2) or "")).strip()
        if not label or label == url or url in label:
            return url
        return f"{label} ({url})"

    text = re.sub(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', _replace_link, text, flags=re.I | re.S)
    text = re.sub(r"<\s*br\s*/?\s*>", "\n", text, flags=re.I)
    text = re.sub(r"<\s*(?:b|strong)\s*>(.*?)<\s*/\s*(?:b|strong)\s*>", r"*\1*", text, flags=re.I | re.S)
    text = re.sub(r"<\s*(?:i|em)\s*>(.*?)<\s*/\s*(?:i|em)\s*>", r"_\1_", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    suffix = "\n... (Full details on Telegram)"
    if max_len > len(suffix) and len(text) > max_len:
        text = text[: max_len - len(suffix)].rstrip() + suffix
    elif len(text) > max_len:
        text = text[:max_len].rstrip()
    return text


def format_meta_wa_template_params(
    html_msg: str,
    max_headline: int = 120,
    max_details: int = 900,
) -> tuple[str, str]:
    plain = html_to_whatsapp_text(html_msg, max_len=1500)
    raw_lines = [line.strip() for line in plain.splitlines() if line.strip()]
    if not raw_lines:
        return "GTA 6 Price Update", "Check your Telegram app for details."

    def _clean(val: str) -> str:
        # Meta Error 132018 forbids \n, \r, \t, or >4 consecutive spaces in template variables.
        return re.sub(r"\s+", " ", str(val or "")).strip()

    headline = _clean(raw_lines[0].replace("*", "").replace("_", "")) or "GTA 6 Price Update"
    if len(headline) > max_headline:
        headline = headline[: max_headline - 3].rstrip() + "..."
    details = _clean(" | ".join(raw_lines[1:])) if len(raw_lines) > 1 else headline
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


def _read_env_meta_whatsapp() -> dict[str, str]:
    vals = _read_env_map((
        "META_WA_TOKEN",
        "META_WA_PHONE_NUMBER_ID",
        "META_WA_TO",
        "META_WA_TEMPLATE",
        "META_WA_TEMPLATE_LANG",
        "META_WA_API_VERSION",
    ))
    vals["META_WA_TEMPLATE"] = vals["META_WA_TEMPLATE"] or "ps5_watcher_alert"
    vals["META_WA_TEMPLATE_LANG"] = vals["META_WA_TEMPLATE_LANG"] or "en_US"
    vals["META_WA_API_VERSION"] = vals["META_WA_API_VERSION"] or "v22.0"
    return vals


def _read_env_callmebot_wa() -> tuple[str, str]:
    vals = _read_env_map(("WHATSAPP_PHONE", "WHATSAPP_APIKEY"))
    return vals["WHATSAPP_PHONE"], vals["WHATSAPP_APIKEY"]


def _read_env_telegram() -> tuple[str, str]:
    vals = _read_env_map(("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"))
    return vals["TELEGRAM_BOT_TOKEN"], vals["TELEGRAM_CHAT_ID"]


def is_whatsapp_configured() -> bool:
    meta = _read_env_meta_whatsapp()
    if meta["META_WA_TOKEN"] and meta["META_WA_PHONE_NUMBER_ID"] and normalize_whatsapp_phone(meta["META_WA_TO"]):
        return True
    phone, apikey = _read_env_callmebot_wa()
    return bool(normalize_whatsapp_phone(phone) and apikey)


def _log_meta_wa_alert_to_worker(wamid: str, message_html: str) -> None:
    """Best-effort log of outgoing Meta WhatsApp alert text keyed by wamid."""
    token = _read_env_map(("CALL_TRIGGER_TOKEN",))["CALL_TRIGGER_TOKEN"]
    if not token:
        return
    base_url = (
        _read_env_map(("WORKER_BASE_URL",))["WORKER_BASE_URL"]
        or "https://ps5-qnb-monitor-worker.alyelshaeb.workers.dev"
    ).rstrip("/")
    plain_text = html_to_whatsapp_text(message_html, max_len=1000)
    if not plain_text:
        return
    try:
        requests.post(
            f"{base_url}/wa-alert-log",
            headers={"X-Jarvis-Token": token, "User-Agent": "antigravity-gta6/1.0", "Content-Type": "application/json"},
            json={"wamid": str(wamid or "").strip(), "text": plain_text},
            timeout=5,
        )
    except Exception:
        pass


def send_whatsapp_alert(message: str, timeout: int = 15) -> bool:
    meta = _read_env_meta_whatsapp()
    token = meta["META_WA_TOKEN"]
    phone_id = meta["META_WA_PHONE_NUMBER_ID"]
    to_phone = normalize_whatsapp_phone(meta["META_WA_TO"])
    if token and phone_id and to_phone:
        endpoint = f"https://graph.facebook.com/{meta['META_WA_API_VERSION']}/{phone_id}/messages"
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        payload = build_meta_whatsapp_payload(
            to_phone=to_phone,
            message=message,
            template_name=meta["META_WA_TEMPLATE"],
            template_lang=meta["META_WA_TEMPLATE_LANG"],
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
            fb = requests.post(endpoint, headers=headers, json=fb_payload, timeout=timeout)
            fb_msgs = fb.json().get("messages") if (fb.ok and fb.content) else None
            if fb_msgs:
                wamid = str((fb_msgs[0] or {}).get("id") or "") if isinstance(fb_msgs, list) and fb_msgs else ""
                _log_meta_wa_alert_to_worker(wamid, message)
                return True
            return False
        except Exception:
            return False

    phone, apikey = _read_env_callmebot_wa()
    norm_phone = normalize_whatsapp_phone(phone)
    if not norm_phone or not apikey or not (message or "").strip():
        return False
    query = urlencode({"phone": norm_phone, "text": html_to_whatsapp_text(message), "apikey": apikey})
    try:
        r = requests.get(f"https://api.callmebot.com/whatsapp.php?{query}", timeout=timeout)
        body = (r.text or "").lower()
        return bool(r.ok and not any(err in body for err in ("apikey is invalid", "error", "not activated")))
    except Exception:
        return False


def send_telegram_html(message_html: str) -> bool:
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


def send_update_notification(message_html: str) -> bool:
    """Send GTA 6 alerts to WhatsApp first, falling back to Telegram only if WhatsApp fails."""
    if is_whatsapp_configured():
        if send_whatsapp_alert(message_html):
            return True
    return send_telegram_html(message_html)


def _load_mission_overrides() -> dict[str, Any]:
    """Read optional runtime calibration for GTA 6 from root shopping_list.json."""
    cfg_path = ROOT_DIR / "shopping_list.json"
    if not cfg_path.exists():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        for m in data.get("missions") or []:
            if isinstance(m, dict) and str(m.get("id") or "").lower() == "gta6":
                return {
                    "enabled": bool(m.get("enabled", True)),
                    "ultimate_target": float(m.get("target_price_egp", ULTIMATE_PRIMARY_TARGET_EGP)),
                    "std_target": float(m.get("secondary_target_egp", PRIMARY_TARGET_EGP)),
                    "min_drop": float(m.get("min_drop_egp", MIN_PRIMARY_DROP_EGP)),
                    "blocked_domains": tuple(str(d).lower().strip() for d in (m.get("blocked_domains") or ()) if str(d).strip()),
                }
    except Exception:
        pass
    return {}


def run_once(notify: bool = False, source: str = "laptop", send_report: bool = False) -> dict[str, Any]:
    """Run one GTA 6 scan using mission overrides and sync snapshot into missions_hub."""
    overrides = _load_mission_overrides()
    ult_target = float(overrides.get("ultimate_target", ULTIMATE_PRIMARY_TARGET_EGP))
    std_target = float(overrides.get("std_target", PRIMARY_TARGET_EGP))
    min_drop = float(overrides.get("min_drop", MIN_PRIMARY_DROP_EGP))

    prev_state: dict[str, Any] = {}
    if STATE_FILE.exists():
        try:
            prev_state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            prev_state = {}

    scan = scan_all_stores()
    # Apply dynamic overrides cleanly without mutating module constants
    orig_ult, orig_std, orig_drop = globals()["ULTIMATE_PRIMARY_TARGET_EGP"], globals()["PRIMARY_TARGET_EGP"], globals()["MIN_PRIMARY_DROP_EGP"]
    try:
        globals()["ULTIMATE_PRIMARY_TARGET_EGP"] = ult_target
        globals()["PRIMARY_TARGET_EGP"] = std_target
        globals()["MIN_PRIMARY_DROP_EGP"] = min_drop
        alert_reasons, meta = evaluate_alerts(scan, prev_state)
    finally:
        globals()["ULTIMATE_PRIMARY_TARGET_EGP"] = orig_ult
        globals()["PRIMARY_TARGET_EGP"] = orig_std
        globals()["MIN_PRIMARY_DROP_EGP"] = orig_drop

    new_state = {
        "last_checked_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_ultimate_primary_max_egp": int(ult_target),
        "target_primary_max_egp": int(std_target),
        "best_ultimate_primary": (scan["ultimate_primary"][0] if scan["ultimate_primary"] else None),
        "best_primary": (scan["primary"][0] if scan["primary"] else None),
        "best_alex_primary": (scan["alex_primary"][0] if scan.get("alex_primary") else None),
        "ultimate_primary_listings": scan["ultimate_primary"],
        "primary_listings": scan["primary"],
        "full_listings": scan["full"],
        "best_ultimate_by_store": meta["best_ultimate_by_store"],
        "overall_best_ultimate_egp": meta["overall_best_ultimate_egp"],
        "best_primary_by_store": meta["best_primary_by_store"],
        "overall_best_primary_egp": meta["overall_best_primary_egp"],
        "alerted_keys": meta["alerted_keys"],
    }
    save_state(new_state)

    try:
        import sys as _sys
        searcher_dir = str(BASE_DIR.parent)
        if searcher_dir not in _sys.path:
            _sys.path.insert(0, searcher_dir)
        import missions_hub  # type: ignore
        missions_hub.record_gta6_state(new_state, source=source)
    except Exception:
        pass

    if send_report or (notify and alert_reasons):
        msg_html = format_gta6_message(scan, alert_reasons=alert_reasons if notify else None)
        delivered = send_update_notification(msg_html)
        print(f"GTA 6 notification sent={delivered} reasons={alert_reasons}")
    else:
        print(
            f"GTA 6 check finished cleanly: stores={scan['stores_checked']} "
            f"ultimate_primary={len(scan['ultimate_primary'])} standard_primary={len(scan['primary'])} alerts={len(alert_reasons)}"
        )
    return new_state


def main() -> int:
    parser = argparse.ArgumentParser(description="Standalone GTA 6 PS5 trusted-store watcher (Primary < 2,000 EGP).")
    parser.add_argument("--notify", action="store_true", help="Alert WhatsApp (Telegram fallback) on <2K Primary or >=150 EGP drop.")
    parser.add_argument("--send-report", action="store_true", help="Send full verified GTA 6 report.")
    parser.add_argument("--report", action="store_true", help="Print verified report JSON to stdout.")
    parser.add_argument("--source", default="laptop", choices=("laptop", "cloud"))
    args = parser.parse_args()

    new_state = run_once(notify=args.notify, source=args.source, send_report=args.send_report)

    if args.report:
        print(json.dumps({
            "best_ultimate_primary": new_state["best_ultimate_primary"],
            "best_primary": new_state["best_primary"],
            "best_alex_primary": new_state["best_alex_primary"],
            "ultimate_primary_listings": new_state["ultimate_primary_listings"],
            "primary_listings": new_state["primary_listings"],
            "full_listings": new_state["full_listings"],
        }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
