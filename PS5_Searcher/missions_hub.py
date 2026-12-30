"""Unified Shopping Missions hub, priority scheduler, 3-way sync, and generic multi-store watcher."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import html
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any
from urllib.parse import quote_plus, urlencode, urljoin, urlparse

from bs4 import BeautifulSoup
import requests

SEARCHER_DIR = Path(__file__).resolve().parent
ROOT_DIR = SEARCHER_DIR.parent
SHOPPING_LIST_FILE = ROOT_DIR / "shopping_list.json"
MISSIONS_STATE_FILE = ROOT_DIR / "missions_state.json"
PRICE_HISTORY_FILE = ROOT_DIR / "price_history.json"
PS5_STATE_FILE = ROOT_DIR / "state.json"
GTA6_STATE_FILE = SEARCHER_DIR / "gta6_watcher" / "gta6_state.json"
SSD_STATE_FILE = SEARCHER_DIR / "ssd_watcher" / "ssd_state.json"
ENV_FILE = ROOT_DIR / ".env"

WORKER_BASE_URL = "https://ps5-qnb-monitor-worker.alyelshaeb.workers.dev"
MAX_MISSIONS = 15

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

PRIORITY_META: dict[str, dict[str, Any]] = {
    "high": {"label": "High", "emoji": "🔴", "interval_minutes": 60, "allow_voice_call": True, "rank": 1},
    "medium": {"label": "Medium", "emoji": "🟡", "interval_minutes": 240, "allow_voice_call": False, "rank": 2},
    "low": {"label": "Low", "emoji": "🟢", "interval_minutes": 720, "allow_voice_call": False, "rank": 3},
}

DEFAULT_PRIORITY = "medium"

STORE_CATALOG: dict[str, dict[str, str]] = {
    "compumarts": {"name": "CompuMarts Egypt", "adapter": "shopify", "base_url": "https://www.compumarts.com"},
    "xprs": {"name": "XPRS", "adapter": "shopify", "base_url": "https://myxprs.com"},
    "shamy_stores": {"name": "Shamy Stores", "adapter": "shopify", "base_url": "https://shamystores.com"},
    "kimo_store": {"name": "Kimo Store", "adapter": "shopify", "base_url": "https://kimostore.net"},
    "elbadr": {"name": "El Badr Group", "adapter": "opencart", "base_url": "https://elbadrgroupeg.store"},
    "elnekhely": {"name": "El Nekhely Technology", "adapter": "opencart", "base_url": "https://www.elnekhelytechnology.com"},
    "maximum": {"name": "Maximum Hardware", "adapter": "opencart", "base_url": "https://maximumhardware.store"},
    "ehab_center": {"name": "Ehab Center", "adapter": "wc", "base_url": "https://ehabcenter.com"},
    "miami_center": {"name": "Miami Center", "adapter": "wc", "base_url": "https://miamicenters.com"},
    "taha_game_shop": {"name": "Taha Game Shop", "adapter": "wc", "base_url": "https://tahagame.com"},
    "2b_egypt": {"name": "2B Egypt", "adapter": "magento", "base_url": "https://2b.com.eg"},
    "raneen": {"name": "Raneen", "adapter": "magento", "base_url": "https://www.raneen.com"},
    "dubai_phone": {"name": "Dubai Phone", "adapter": "dubaiphone", "base_url": "https://www.dubaiphone.net"},
    "amazon_eg": {"name": "Amazon Egypt", "adapter": "amazon", "base_url": "https://www.amazon.eg"},
}

STORE_DISPLAY_NAMES: dict[str, str] = {
    **{k: v["name"] for k, v in STORE_CATALOG.items()},
    "btech": "B.TECH",
    "noon_eg": "Noon Egypt",
    "vodafone_egypt": "Vodafone Egypt",
    "dream_2000": "Dream 2000",
    "raya": "Raya Shop",
    "cairo_sales": "Cairo Sales",
    "games2egypt": "Games2Egypt",
    "games_world_eg": "Games World Egypt",
    "elghazawy": "Elghazawy",
    "carrefour_eg": "Carrefour Egypt",
    "el_hoda_tel": "El-Hoda Tel",
    "rizkalla": "Rizkalla",
    "sharaf_dg": "Sharaf DG Egypt",
    "al_sheikh": "Al Sheikh Stores",
    "elaraby": "El Araby Group",
    "cairo_cart": "Cairo Cart",
    "c4storeeg": "C4 Store",
    "breakers": "Breakers' Store",
    "shikogamestore": "Shiko Game Store",
    "playpack": "Play Pack Store",
}

CATEGORY_META: dict[str, dict[str, Any]] = {
    "digital_games": {
        "label": "Digital Games",
        "stores": ["c4storeeg", "breakers", "shikogamestore", "playpack"],
        "keywords": [
            "gta", "fc 26", "fc 27", "fifa", "primary account", "digital game", "psn",
            "call of duty", "spider-man", "god of war", "elden ring", "red dead",
            "جاتا", "برايمري",
        ],
    },
    "laptops_pc": {
        "label": "Laptops & PC",
        "stores": ["compumarts", "elbadr", "elnekhely", "maximum", "2b_egypt", "xprs", "amazon_eg"],
        "keywords": [
            "laptop", "macbook", "notebook", "legion", "ideapad", "thinkpad", "victus",
            "tuf", "rog", "pavilion", "zenbook", "vivobook", "inspiron", "xps", "latitude",
            "acer", "msi", "gpu", "rtx", "rx ", "cpu", "ryzen", "intel", "monitor", "ssd",
            "nvme", "ram", "motherboard", "pc", "لابتوب", "لاب توب", "كمبيوتر", "شاشة كمبيوتر",
        ],
    },
    "phones_tablets": {
        "label": "Phones & Tablets",
        "stores": ["xprs", "2b_egypt", "ehab_center", "miami_center", "kimo_store", "amazon_eg"],
        "keywords": [
            "iphone", "samsung", "galaxy", "s24", "s25", "s26", "xiaomi", "redmi", "poco",
            "oppo", "realme", "pixel", "ipad", "tablet", "apple watch", "smart watch",
            "phone", "mobile", "موبايل", "تليفون", "ايفون", "تابلت",
        ],
    },
    "gaming_consoles": {
        "label": "Gaming & Consoles",
        "stores": ["xprs", "shamy_stores", "taha_game_shop", "kimo_store", "miami_center", "2b_egypt"],
        "keywords": [
            "ps5", "ps4", "playstation", "xbox", "nintendo", "switch", "dualsense",
            "controller", "steam deck", "rog ally", "psvr", "بلايستيشن", "دراع",
        ],
    },
    "tv_appliances": {
        "label": "TVs & Home Appliances",
        "stores": ["ehab_center", "2b_egypt", "xprs", "miami_center", "amazon_eg"],
        "keywords": [
            "tv", "oled", "qled", "smart tv", "fridge", "refrigerator", "freezer",
            "washing machine", "washer", "dryer", "air conditioner", "ac ", "microwave",
            "oven", "vacuum", "air fryer", "coffee", "espresso", "تلفزيون", "شاشة",
            "ثلاجة", "غسالة", "تكييف", "مكنسة",
        ],
    },
    "audio_accessories": {
        "label": "Audio & Accessories",
        "stores": ["xprs", "2b_egypt", "compumarts", "elbadr", "ehab_center", "kimo_store", "amazon_eg"],
        "keywords": [
            "airpods", "headphones", "earbuds", "sony wh", "bose", "jbl", "speaker",
            "soundbar", "powerbank", "charger", "router", "camera", "gopro",
            "سماعة", "سماعات", "سبيكر",
        ],
    },
    "general": {
        "label": "General Electronics",
        "stores": ["xprs", "2b_egypt", "ehab_center", "compumarts", "miami_center", "amazon_eg"],
        "keywords": [],
    },
}

CATEGORY_CHECK_ORDER: tuple[str, ...] = (
    "digital_games",
    "audio_accessories",
    "laptops_pc",
    "phones_tablets",
    "gaming_consoles",
    "tv_appliances",
)


def classify_mission_category(
    name: str,
    notes: str = "",
    queries: list[str] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Smartly classify an item (English or Arabic) into the best Egyptian store category."""
    q_text = " ".join(str(q or "") for q in (queries or []))
    hay = f" {name} {q_text} {notes} ".lower()
    for cat_key in CATEGORY_CHECK_ORDER:
        meta = CATEGORY_META[cat_key]
        for kw in meta["keywords"]:
            kw_low = kw.lower()
            if len(kw_low) <= 3 and kw_low.isascii():
                if re.search(rf"(?<![a-z0-9]){re.escape(kw_low.strip())}(?![a-z0-9])", hay):
                    return cat_key, meta
            elif kw_low in hay:
                return cat_key, meta
    return "general", CATEGORY_META["general"]


def store_display_name(store_key: str) -> str:
    return STORE_DISPLAY_NAMES.get(store_key, store_key.replace("_", " ").title())


def _today_cairo_str(now_utc: datetime | None = None) -> str:
    dt = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (dt.astimezone(timezone.utc) + timedelta(hours=2)).strftime("%Y-%m-%d")


def load_price_history(path: Path | None = None) -> dict[str, Any]:
    target = path or PRICE_HISTORY_FILE
    data = _read_json_safe(target)
    if not isinstance(data.get("missions"), dict):
        return {"updated_at": utc_now_iso(), "missions": {}}
    return data


def save_price_history(data: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    target = path or PRICE_HISTORY_FILE
    out = {
        "updated_at": data.get("updated_at") or utc_now_iso(),
        "missions": data.get("missions") if isinstance(data.get("missions"), dict) else {},
    }
    _atomic_write_json(target, out)
    return out


def _recompute_mission_history_stats(entry: dict[str, Any]) -> dict[str, Any]:
    daily_raw = entry.get("daily") if isinstance(entry.get("daily"), list) else []
    by_date: dict[str, dict[str, Any]] = {}
    for row in daily_raw:
        if not isinstance(row, dict) or not row.get("date") or row.get("best_egp") is None:
            continue
        d = str(row["date"])
        try:
            p = round(float(row["best_egp"]))
        except Exception:
            continue
        if p <= 0:
            continue
        prev = by_date.get(d)
        if prev is None or p < prev["best_egp"]:
            by_date[d] = {
                "date": d,
                "best_egp": p,
                "store": str(row.get("store") or (prev or {}).get("store") or ""),
                "median_egp": round(float(row["median_egp"])) if row.get("median_egp") is not None else p,
                "store_count": int(row.get("store_count") or 1),
            }
    daily = [by_date[d] for d in sorted(by_date.keys())][-730:]
    out = {
        "daily": daily,
        "by_store": entry.get("by_store") if isinstance(entry.get("by_store"), dict) else {},
    }
    if daily:
        first = daily[0]
        low_row = min(daily, key=lambda r: r["best_egp"])
        high_row = max(daily, key=lambda r: r["best_egp"])
        out.update({
            "started_date": first["date"],
            "started_price_egp": first["best_egp"],
            "started_store": first.get("store", ""),
            "lowest_ever_egp": low_row["best_egp"],
            "lowest_ever_date": low_row["date"],
            "lowest_ever_store": low_row.get("store", ""),
            "highest_ever_egp": high_row["best_egp"],
            "highest_ever_date": high_row["date"],
            "highest_ever_store": high_row.get("store", ""),
        })
    return out


def merge_price_history_dicts(local_h: dict[str, Any], remote_h: dict[str, Any]) -> dict[str, Any]:
    l_map = local_h.get("missions") if isinstance(local_h.get("missions"), dict) else {}
    r_map = remote_h.get("missions") if isinstance(remote_h.get("missions"), dict) else {}
    merged: dict[str, Any] = {}
    for mid in set(l_map.keys()) | set(r_map.keys()):
        le = l_map.get(mid) if isinstance(l_map.get(mid), dict) else {}
        re_ = r_map.get(mid) if isinstance(r_map.get(mid), dict) else {}
        daily = list(le.get("daily") or []) + list(re_.get("daily") or [])
        by_store: dict[str, Any] = {}
        lb = le.get("by_store") if isinstance(le.get("by_store"), dict) else {}
        rb = re_.get("by_store") if isinstance(re_.get("by_store"), dict) else {}
        for sk in set(lb.keys()) | set(rb.keys()):
            ls = lb.get(sk) if isinstance(lb.get(sk), dict) else {}
            rs = rb.get(sk) if isinstance(rb.get(sk), dict) else {}
            if ls and not rs:
                by_store[sk] = ls
            elif rs and not ls:
                by_store[sk] = rs
            else:
                first_src = ls if str(ls.get("first_date", "9999")) <= str(rs.get("first_date", "9999")) else rs
                last_src = ls if str(ls.get("last_date", "")) >= str(rs.get("last_date", "")) else rs
                mins = [int(x) for x in (ls.get("min_egp"), rs.get("min_egp")) if x is not None]
                maxs = [int(x) for x in (ls.get("max_egp"), rs.get("max_egp")) if x is not None]
                by_store[sk] = {
                    "name": ls.get("name") or rs.get("name") or store_display_name(sk),
                    "first_date": first_src.get("first_date", ""),
                    "first_egp": first_src.get("first_egp"),
                    "last_date": last_src.get("last_date", ""),
                    "last_egp": last_src.get("last_egp"),
                    "min_egp": min(mins) if mins else None,
                    "max_egp": max(maxs) if maxs else None,
                }
        merged[mid] = _recompute_mission_history_stats({"daily": daily, "by_store": by_store})
    return {"updated_at": utc_now_iso(), "missions": merged}


def sync_price_history(path: Path | None = None, base_url: str = WORKER_BASE_URL, timeout: int = 10) -> dict[str, Any]:
    local = load_price_history(path)
    tok = _read_env_value("CALL_TRIGGER_TOKEN")
    if not tok:
        return local
    headers = _worker_headers()
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/price-history", headers=headers, timeout=timeout)
        remote = resp.json() if resp.ok else {}
    except Exception:
        return local
    merged = merge_price_history_dicts(local, remote if isinstance(remote, dict) else {})
    save_price_history(merged, path=path)
    try:
        requests.post(
            f"{base_url.rstrip('/')}/price-history",
            headers={**headers, "Content-Type": "application/json"},
            json=merged,
            timeout=timeout,
        )
    except Exception:
        pass
    return merged


def _update_store_history_entry(by_store: dict[str, Any], store_key: str, date_str: str, price_egp: int, store_name: str = "") -> None:
    if price_egp <= 0 or not store_key or not date_str:
        return
    cur = by_store.get(store_key)
    disp = store_name or store_display_name(store_key)
    if not isinstance(cur, dict):
        by_store[store_key] = {
            "name": disp,
            "first_date": date_str,
            "first_egp": price_egp,
            "last_date": date_str,
            "last_egp": price_egp,
            "min_egp": price_egp,
            "max_egp": price_egp,
        }
        return
    if not cur.get("first_date") or date_str < str(cur["first_date"]):
        cur["first_date"] = date_str
        cur["first_egp"] = price_egp
    if not cur.get("last_date") or date_str >= str(cur["last_date"]):
        cur["last_date"] = date_str
        cur["last_egp"] = price_egp
    cur["min_egp"] = min(int(cur.get("min_egp") or price_egp), price_egp)
    cur["max_egp"] = max(int(cur.get("max_egp") or price_egp), price_egp)
    cur["name"] = disp


def record_price_point(
    mission_id: str,
    best_price_egp: float | int | None,
    best_store: str | None = "",
    date_str: str | None = None,
    store_prices: dict[str, tuple[str, float | int]] | None = None,
    path: Path | None = None,
    push_remote: bool = True,
    base_url: str = WORKER_BASE_URL,
) -> dict[str, Any]:
    """Record a daily verified price point and per-store trend for any mission."""
    hist = load_price_history(path)
    m_map = hist.setdefault("missions", {})
    entry = m_map.get(mission_id) if isinstance(m_map.get(mission_id), dict) else {"daily": [], "by_store": {}}
    day = date_str or _today_cairo_str()
    by_store = entry.setdefault("by_store", {})
    daily = list(entry.get("daily") or [])

    prices_list: list[int] = []
    if store_prices:
        for sk, (sname, raw_p) in store_prices.items():
            try:
                p_int = round(float(raw_p))
            except Exception:
                continue
            if p_int > 0:
                _update_store_history_entry(by_store, sk, day, p_int, store_name=sname)
                prices_list.append(p_int)

    if best_price_egp is not None and float(best_price_egp) > 0:
        bp = round(float(best_price_egp))
        sorted_p = sorted(prices_list) if prices_list else [bp]
        mid = sorted_p[len(sorted_p) // 2]
        daily.append({
            "date": day,
            "best_egp": bp,
            "store": str(best_store or ""),
            "median_egp": mid,
            "store_count": len(sorted_p),
        })

    recomputed = _recompute_mission_history_stats({"daily": daily, "by_store": by_store})
    m_map[mission_id] = recomputed
    hist["updated_at"] = utc_now_iso()
    save_price_history(hist, path=path)

    if push_remote:
        tok = _read_env_value("CALL_TRIGGER_TOKEN")
        if tok:
            try:
                requests.post(
                    f"{base_url.rstrip('/')}/price-history",
                    headers={**_worker_headers(), "Content-Type": "application/json"},
                    json={"updated_at": hist["updated_at"], "missions": {mission_id: recomputed}},
                    timeout=10,
                )
            except Exception:
                pass
    return recomputed


def seed_price_history_from_existing_states(path: Path | None = None, push_remote: bool = True) -> dict[str, Any]:
    """Backfill real PS5 history from state.json (to Dec 2, 2026) plus current GTA 6 and SSD snapshots."""
    hist = load_price_history(path)
    m_map = hist.setdefault("missions", {})
    ineligible_ps5 = {"el_hoda_tel"}

    ps5_state = _read_json_safe(PS5_STATE_FILE)
    raw_ph = ps5_state.get("price_history") if isinstance(ps5_state.get("price_history"), dict) else {}
    if raw_ph:
        by_date: dict[str, list[tuple[str, str, int]]] = {}
        by_store: dict[str, Any] = {}
        for sk, rows in raw_ph.items():
            if not isinstance(rows, list):
                continue
            sname = store_display_name(sk)
            for row in rows:
                if not isinstance(row, dict) or not row.get("date") or row.get("price_egp") is None:
                    continue
                d = str(row["date"])
                try:
                    p = round(float(row["price_egp"]))
                except Exception:
                    continue
                if p < 30000:
                    continue
                if sk in ineligible_ps5:
                    continue
                _update_store_history_entry(by_store, sk, d, p, store_name=sname)
                by_date.setdefault(d, []).append((sk, sname, p))
        daily: list[dict[str, Any]] = []
        for d in sorted(by_date.keys()):
            items = by_date[d]
            items.sort(key=lambda x: x[2])
            prices = [x[2] for x in items]
            daily.append({
                "date": d,
                "best_egp": items[0][2],
                "store": items[0][1],
                "median_egp": prices[len(prices) // 2],
                "store_count": len(items),
            })
        m_map["ps5"] = _recompute_mission_history_stats({"daily": daily, "by_store": by_store})
        save_price_history({"updated_at": utc_now_iso(), "missions": m_map}, path=path)

    gta_state = _read_json_safe(GTA6_STATE_FILE)
    if gta_state:
        best_u = gta_state.get("best_ultimate_primary") if isinstance(gta_state.get("best_ultimate_primary"), dict) else None
        sp: dict[str, tuple[str, float | int]] = {}
        for item in gta_state.get("ultimate_primary_listings") or []:
            if isinstance(item, dict) and item.get("store_key") and item.get("price_egp") is not None:
                sp[str(item["store_key"])] = (str(item.get("store_name") or ""), item["price_egp"])
        day_g = (str(gta_state.get("last_checked_utc") or "")[:10]) or _today_cairo_str()
        if best_u and best_u.get("price_egp") is not None:
            record_price_point("gta6", best_u["price_egp"], best_u.get("store_name", ""), date_str=day_g, store_prices=sp, path=path, push_remote=False)
            m_map = load_price_history(path)["missions"]

    ssd_state = _read_json_safe(SSD_STATE_FILE)
    if ssd_state:
        b1 = ssd_state.get("best_1tb") if isinstance(ssd_state.get("best_1tb"), dict) else None
        sp_s: dict[str, tuple[str, float | int]] = {}
        for item in ssd_state.get("all_verified_1tb") or []:
            if isinstance(item, dict) and item.get("store_key") and item.get("price_egp") is not None:
                sp_s[str(item["store_key"])] = (str(item.get("store_name") or ""), item["price_egp"])
        day_s = (str(ssd_state.get("last_checked_utc") or "")[:10]) or _today_cairo_str()
        if b1 and b1.get("price_egp") is not None:
            record_price_point("ssd", b1["price_egp"], b1.get("store_name", ""), date_str=day_s, store_prices=sp_s, path=path, push_remote=False)
            m_map = load_price_history(path)["missions"]

    final_hist = save_price_history({"updated_at": utc_now_iso(), "missions": m_map}, path=path)
    if push_remote:
        tok = _read_env_value("CALL_TRIGGER_TOKEN")
        if tok:
            try:
                r_post = requests.post(
                    f"{WORKER_BASE_URL.rstrip('/')}/price-history",
                    headers={**_worker_headers(), "Content-Type": "application/json"},
                    json=final_hist,
                    timeout=12,
                )
                print(f"Price history remote push status={r_post.status_code}")
            except Exception as exc:
                print(f"Price history remote push warning: {exc}")
    return final_hist


def summarize_price_trend(mission_id: str, history_dict: dict[str, Any] | None = None) -> dict[str, Any]:
    hist = history_dict if history_dict is not None else load_price_history()
    entry = (hist.get("missions") or {}).get(mission_id)
    if not isinstance(entry, dict) or not entry.get("daily"):
        return {"has_history": False, "mission_id": mission_id}
    daily = entry["daily"]
    first = daily[0]
    latest = daily[-1]
    delta = int(latest["best_egp"]) - int(first["best_egp"])
    pct = round((delta / int(first["best_egp"])) * 100.0, 1) if int(first["best_egp"]) > 0 else 0.0

    store_deltas: list[dict[str, Any]] = []
    for sk, s in (entry.get("by_store") or {}).items():
        if not isinstance(s, dict) or s.get("first_egp") is None or s.get("last_egp") is None:
            continue
        if s.get("first_date") == s.get("last_date"):
            continue
        diff = int(s["last_egp"]) - int(s["first_egp"])
        store_deltas.append({
            "store_key": sk,
            "store_name": s.get("name") or store_display_name(sk),
            "first_date": s.get("first_date", ""),
            "first_egp": int(s["first_egp"]),
            "last_date": s.get("last_date", ""),
            "last_egp": int(s["last_egp"]),
            "delta_egp": diff,
        })
    store_deltas.sort(key=lambda x: abs(x["delta_egp"]), reverse=True)
    return {
        "has_history": True,
        "mission_id": mission_id,
        "days_tracked": len(daily),
        "started_date": first["date"],
        "started_price_egp": int(first["best_egp"]),
        "started_store": first.get("store", ""),
        "latest_date": latest["date"],
        "latest_price_egp": int(latest["best_egp"]),
        "latest_store": latest.get("store", ""),
        "delta_egp": delta,
        "delta_pct": pct,
        "lowest_ever_egp": entry.get("lowest_ever_egp"),
        "lowest_ever_date": entry.get("lowest_ever_date"),
        "lowest_ever_store": entry.get("lowest_ever_store"),
        "highest_ever_egp": entry.get("highest_ever_egp"),
        "highest_ever_date": entry.get("highest_ever_date"),
        "highest_ever_store": entry.get("highest_ever_store"),
        "store_deltas": store_deltas[:6],
    }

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
PRICE_EGP_RE = re.compile(r"([0-9][0-9,\.]{1,10})\s*(?:egp|le|l\.e\.|جنيه|ج\.م)?", re.I)


def utc_now_iso(now_utc: datetime | None = None) -> str:
    dt = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            try:
                os.remove(tmp_name)
            except OSError:
                pass


def _read_json_safe(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        raw = path.read_text(encoding="utf-8-sig")
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _read_env_value(key: str) -> str:
    env_val = os.environ.get(key, "").strip()
    if env_val:
        return env_val
    if not ENV_FILE.exists():
        return ""
    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    except Exception:
        pass
    return ""


def _default_shopping_list() -> dict[str, Any]:
    return {
        "version": 1,
        "updated_at": utc_now_iso(),
        "updated_by": "default",
        "priority_rules": PRIORITY_META,
        "missions": [],
    }


def _default_missions_state() -> dict[str, Any]:
    return {
        "updated_at": utc_now_iso(),
        "missions": {},
    }


def load_shopping_list(path: Path | None = None) -> dict[str, Any]:
    target = path or SHOPPING_LIST_FILE
    data = _read_json_safe(target)
    if not isinstance(data.get("missions"), list):
        return _default_shopping_list()
    data.setdefault("version", 1)
    data.setdefault("priority_rules", PRIORITY_META)
    return data


def save_shopping_list(data: dict[str, Any], path: Path | None = None, updated_by: str = "laptop", bump_ts: bool = True) -> dict[str, Any]:
    target = path or SHOPPING_LIST_FILE
    out = dict(data)
    out.setdefault("version", 1)
    out.setdefault("priority_rules", PRIORITY_META)
    if bump_ts:
        out["updated_at"] = utc_now_iso()
        out["updated_by"] = updated_by
    _atomic_write_json(target, out)
    return out


def load_missions_state(path: Path | None = None) -> dict[str, Any]:
    target = path or MISSIONS_STATE_FILE
    data = _read_json_safe(target)
    if not isinstance(data.get("missions"), dict):
        return _default_missions_state()
    return data


def save_missions_state(data: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    target = path or MISSIONS_STATE_FILE
    out = {
        "updated_at": data.get("updated_at") or utc_now_iso(),
        "missions": data.get("missions") if isinstance(data.get("missions"), dict) else {},
    }
    _atomic_write_json(target, out)
    return out


def normalize_priority(priority: str | None) -> str:
    p = str(priority or "").strip().lower()
    if p in ("high", "h", "urgent", "top", "1"):
        return "high"
    if p in ("low", "l", "calm", "quiet", "3"):
        return "low"
    if p in ("medium", "med", "m", "normal", "2"):
        return "medium"
    raise ValueError(f"Invalid priority {priority!r}; expected high, medium, or low.")


def priority_info(priority: str | None) -> dict[str, Any]:
    p = str(priority or DEFAULT_PRIORITY).strip().lower()
    return PRIORITY_META.get(p, PRIORITY_META[DEFAULT_PRIORITY])


def slugify_mission_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")
    slug = slug[:32].strip("_")
    return slug or "item"


def sort_missions(missions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        missions,
        key=lambda m: (
            0 if bool(m.get("enabled", True)) else 1,
            priority_info(m.get("priority"))["rank"],
            str(m.get("name") or m.get("id") or "").lower(),
        ),
    )


def get_mission(mission_id: str, shopping_list: dict[str, Any] | None = None) -> dict[str, Any] | None:
    cfg = shopping_list if shopping_list is not None else load_shopping_list()
    missions = cfg.get("missions") or []
    needle = str(mission_id or "").strip().lower()
    if not needle:
        return None
    for m in missions:
        if str(m.get("id") or "").strip().lower() == needle:
            return m
    for m in missions:
        m_id = str(m.get("id") or "").strip().lower()
        m_name = str(m.get("name") or "").strip().lower()
        if needle in m_id or needle in m_name:
            return m
    return None


def is_mission_due(
    mission: dict[str, Any],
    missions_state: dict[str, Any] | None,
    now_utc: datetime | None = None,
    force: bool = False,
) -> bool:
    if not mission or not bool(mission.get("enabled", True)):
        return False
    if force:
        return True
    m_id = str(mission.get("id") or "")
    snap = ((missions_state or {}).get("missions") or {}).get(m_id)
    if not isinstance(snap, dict):
        return True
    last_dt = parse_iso_utc(snap.get("last_checked_utc"))
    if last_dt is None:
        return True
    now_dt = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    interval = int(priority_info(mission.get("priority"))["interval_minutes"])
    return (now_dt.astimezone(timezone.utc) - last_dt) >= timedelta(minutes=interval)


def merge_missions_state_dicts(local_state: dict[str, Any], remote_state: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Merge per-mission snapshots keeping whichever last_checked_utc is strictly newer."""
    merged_missions: dict[str, Any] = {}
    local_map = local_state.get("missions") if isinstance(local_state.get("missions"), dict) else {}
    remote_map = remote_state.get("missions") if isinstance(remote_state.get("missions"), dict) else {}
    local_has_newer = False

    for mid in set(local_map.keys()) | set(remote_map.keys()):
        l_snap = local_map.get(mid)
        r_snap = remote_map.get(mid)
        if isinstance(l_snap, dict) and not isinstance(r_snap, dict):
            merged_missions[mid] = l_snap
            local_has_newer = True
        elif isinstance(r_snap, dict) and not isinstance(l_snap, dict):
            merged_missions[mid] = r_snap
        elif isinstance(l_snap, dict) and isinstance(r_snap, dict):
            l_dt = parse_iso_utc(l_snap.get("last_checked_utc"))
            r_dt = parse_iso_utc(r_snap.get("last_checked_utc"))
            if r_dt is not None and (l_dt is None or r_dt > l_dt):
                merged_missions[mid] = r_snap
            else:
                merged_missions[mid] = l_snap
                if l_dt is not None and (r_dt is None or l_dt > r_dt):
                    local_has_newer = True

    merged = {
        "updated_at": utc_now_iso(),
        "missions": merged_missions,
    }
    return merged, local_has_newer


def _worker_headers() -> dict[str, str]:
    tok = _read_env_value("CALL_TRIGGER_TOKEN")
    headers = {
        "User-Agent": "antigravity-missions-hub/1.0",
        "Accept": "application/json",
        "Cache-Control": "no-cache",
    }
    if tok:
        headers["X-Jarvis-Token"] = tok
    return headers


def sync_shopping_list(path: Path | None = None, base_url: str = WORKER_BASE_URL, timeout: int = 10) -> dict[str, Any]:
    """Reconcile shopping_list.json with Cloudflare KV (strictly newer updated_at wins)."""
    local = load_shopping_list(path)
    tok = _read_env_value("CALL_TRIGGER_TOKEN")
    if not tok:
        return local

    headers = _worker_headers()
    remote: dict[str, Any] | None = None
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/missions", headers=headers, timeout=timeout)
        if resp.ok:
            data = resp.json()
            if isinstance(data, dict) and isinstance(data.get("missions"), list):
                remote = data
    except Exception:
        return local

    l_dt = parse_iso_utc(local.get("updated_at"))
    r_dt = parse_iso_utc(remote.get("updated_at")) if remote else None

    if remote and remote.get("missions") and r_dt is not None and (l_dt is None or r_dt > l_dt):
        return save_shopping_list(remote, path=path, bump_ts=False)

    if local.get("missions") and (remote is None or not remote.get("missions") or (l_dt is not None and (r_dt is None or l_dt > r_dt))):
        try:
            requests.post(
                f"{base_url.rstrip('/')}/missions",
                headers={**headers, "Content-Type": "application/json"},
                json=local,
                timeout=timeout,
            )
        except Exception:
            pass
    return local


def push_shopping_list_to_worker(data: dict[str, Any], base_url: str = WORKER_BASE_URL, timeout: int = 10, force: bool = False) -> bool:
    tok = _read_env_value("CALL_TRIGGER_TOKEN")
    if not tok:
        return False
    url = f"{base_url.rstrip('/')}/missions"
    if force:
        url += "?force=1"
    try:
        resp = requests.post(
            url,
            headers={**_worker_headers(), "Content-Type": "application/json"},
            json=data,
            timeout=timeout,
        )
        return bool(resp.ok)
    except Exception:
        return False


def sync_missions_state(path: Path | None = None, base_url: str = WORKER_BASE_URL, timeout: int = 10) -> dict[str, Any]:
    local = load_missions_state(path)
    tok = _read_env_value("CALL_TRIGGER_TOKEN")
    if not tok:
        return local

    headers = _worker_headers()
    remote: dict[str, Any] = {}
    try:
        resp = requests.get(f"{base_url.rstrip('/')}/missions-state", headers=headers, timeout=timeout)
        if resp.ok:
            obj = resp.json()
            if isinstance(obj, dict) and isinstance(obj.get("missions"), dict):
                remote = obj
    except Exception:
        return local

    merged, local_has_newer = merge_missions_state_dicts(local, remote)
    save_missions_state(merged, path=path)
    if local_has_newer:
        try:
            requests.post(
                f"{base_url.rstrip('/')}/missions-state",
                headers={**headers, "Content-Type": "application/json"},
                json=merged,
                timeout=timeout,
            )
        except Exception:
            pass
    return merged


def push_mission_snapshot(
    mission_id: str,
    snapshot: dict[str, Any],
    path: Path | None = None,
    base_url: str = WORKER_BASE_URL,
    timeout: int = 10,
) -> dict[str, Any]:
    state = load_missions_state(path)
    missions_map = state.setdefault("missions", {})
    snap = dict(snapshot)
    snap.setdefault("last_checked_utc", utc_now_iso())
    missions_map[mission_id] = snap
    state["updated_at"] = utc_now_iso()
    save_missions_state(state, path=path)

    tok = _read_env_value("CALL_TRIGGER_TOKEN")
    if tok:
        try:
            requests.post(
                f"{base_url.rstrip('/')}/missions-state",
                headers={**_worker_headers(), "Content-Type": "application/json"},
                json={"updated_at": state["updated_at"], "missions": {mission_id: snap}},
                timeout=timeout,
            )
        except Exception:
            pass
    return state


def add_mission(
    name: str,
    target_price_egp: float,
    priority: str = DEFAULT_PRIORITY,
    notes: str = "",
    queries: list[str] | None = None,
    must_include: list[str] | None = None,
    reject_words: list[str] | None = None,
    custom_urls: list[str] | None = None,
    blocked_domains: list[str] | None = None,
    min_price_egp: float | None = None,
    max_price_egp: float | None = None,
    min_drop_egp: float | None = None,
    mission_id: str | None = None,
    category: str | None = None,
    stores: list[str] | None = None,
    path: Path | None = None,
    sync_remote: bool = True,
) -> dict[str, Any]:
    cfg = load_shopping_list(path)
    missions = cfg.setdefault("missions", [])
    if len(missions) >= MAX_MISSIONS:
        raise ValueError(f"Shopping list already has the maximum of {MAX_MISSIONS} items.")
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError("Item name is required.")
    target = float(target_price_egp)
    if target <= 0:
        raise ValueError("Target price must be greater than 0.")
    prio = normalize_priority(priority)

    base_slug = slugify_mission_id(mission_id or clean_name)
    existing_ids = {str(m.get("id") or "").lower() for m in missions}
    final_id = base_slug
    idx = 2
    while final_id in existing_ids:
        final_id = f"{base_slug}_{idx}"
        idx += 1

    q_list = [q.strip() for q in (queries or [clean_name]) if q and q.strip()]
    mi_list = [w.strip().lower() for w in (must_include or []) if w and w.strip()]
    rw_list = [w.strip().lower() for w in (reject_words or ["used", "refurbished", "open box", "broken", "case", "cover"]) if w and w.strip()]
    auto_cat_key, auto_cat_meta = classify_mission_category(clean_name, notes=notes, queries=q_list)
    cat_key = category if (category and category in CATEGORY_META) else auto_cat_key
    cat_meta = CATEGORY_META[cat_key]
    resolved_stores = [s.strip() for s in (stores or cat_meta["stores"]) if s and s.strip()]

    mission = {
        "id": final_id,
        "name": clean_name,
        "engine": "generic",
        "category": cat_key,
        "category_label": cat_meta["label"],
        "stores": resolved_stores,
        "enabled": True,
        "priority": prio,
        "target_price_egp": round(target),
        "min_price_egp": round(float(min_price_egp)) if min_price_egp is not None else max(50, round(target * 0.25)),
        "max_price_egp": round(float(max_price_egp)) if max_price_egp is not None else round(target * 2.2),
        "min_drop_egp": round(float(min_drop_egp)) if min_drop_egp is not None else max(100, round(target * 0.05)),
        "payment_mode": "cash",
        "city": "Alexandria",
        "must_include": mi_list,
        "reject_words": rw_list,
        "queries": q_list,
        "custom_urls": [u.strip() for u in (custom_urls or []) if u and u.strip()],
        "blocked_domains": [d.strip().lower() for d in (blocked_domains or []) if d and d.strip()],
        "notes": str(notes or "").strip(),
    }
    missions.append(mission)
    saved = save_shopping_list(cfg, path=path, updated_by="laptop")
    if sync_remote:
        push_shopping_list_to_worker(saved, force=True)
    return mission


def set_mission_priority(mission_id: str, priority: str, path: Path | None = None, sync_remote: bool = True) -> dict[str, Any]:
    prio = normalize_priority(priority)
    cfg = load_shopping_list(path)
    mission = get_mission(mission_id, cfg)
    if not mission:
        raise ValueError(f"Mission not found: {mission_id}")
    mission["priority"] = prio
    saved = save_shopping_list(cfg, path=path, updated_by="laptop")
    if sync_remote:
        push_shopping_list_to_worker(saved, force=True)
    return mission


def set_mission_enabled(mission_id: str, enabled: bool, path: Path | None = None, sync_remote: bool = True) -> dict[str, Any]:
    cfg = load_shopping_list(path)
    mission = get_mission(mission_id, cfg)
    if not mission:
        raise ValueError(f"Mission not found: {mission_id}")
    mission["enabled"] = bool(enabled)
    saved = save_shopping_list(cfg, path=path, updated_by="laptop")
    if sync_remote:
        push_shopping_list_to_worker(saved, force=True)
    return mission


def set_mission_target(
    mission_id: str,
    target_price_egp: float,
    secondary_target_egp: float | None = None,
    path: Path | None = None,
    sync_remote: bool = True,
) -> dict[str, Any]:
    target = float(target_price_egp)
    if target <= 0:
        raise ValueError("Target price must be greater than 0.")
    cfg = load_shopping_list(path)
    mission = get_mission(mission_id, cfg)
    if not mission:
        raise ValueError(f"Mission not found: {mission_id}")
    mission["target_price_egp"] = round(target)
    if secondary_target_egp is not None:
        sec = float(secondary_target_egp)
        if sec <= 0:
            raise ValueError("Secondary target price must be greater than 0.")
        mission["secondary_target_egp"] = round(sec)
    saved = save_shopping_list(cfg, path=path, updated_by="laptop")
    if sync_remote:
        push_shopping_list_to_worker(saved, force=True)
    return mission


def set_mission_stores(mission_id: str, stores: list[str], path: Path | None = None, sync_remote: bool = True) -> dict[str, Any]:
    cfg = load_shopping_list(path)
    mission = get_mission(mission_id, cfg)
    if not mission:
        raise ValueError(f"Mission not found: {mission_id}")
    clean_stores = [str(s).strip() for s in stores if str(s).strip()]
    if not clean_stores:
        raise ValueError("Provide at least one store key.")
    mission["stores"] = clean_stores
    saved = save_shopping_list(cfg, path=path, updated_by="laptop")
    if sync_remote:
        push_shopping_list_to_worker(saved, force=True)
    return mission


def remove_mission(mission_id: str, path: Path | None = None, sync_remote: bool = True) -> dict[str, Any]:
    cfg = load_shopping_list(path)
    mission = get_mission(mission_id, cfg)
    if not mission:
        raise ValueError(f"Mission not found: {mission_id}")
    cfg["missions"] = [m for m in cfg["missions"] if m.get("id") != mission.get("id")]
    saved = save_shopping_list(cfg, path=path, updated_by="laptop")
    if sync_remote:
        push_shopping_list_to_worker(saved, force=True)
    return mission


def build_ps5_snapshot_from_state(state_dict: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    seen_stock = state_dict.get("seen_stock") if isinstance(state_dict.get("seen_stock"), dict) else {}
    cfg_data = _read_json_safe(SEARCHER_DIR / "monitor_config.json")
    digital_only = bool(cfg_data.get("digital_only_focus", False))
    digital_eds = ("slim_digital_825gb", "slim_digital_825gb_2c")
    ineligible = {"el_hoda_tel"}
    listings: list[dict[str, Any]] = []
    for store_key, entry in seen_stock.items():
        if store_key in ineligible or not isinstance(entry, dict) or not entry.get("in_stock"):
            continue
        chosen_price: Any = None
        chosen_ed = str(entry.get("edition") or "")
        chosen_url = str(entry.get("url") or "")
        if digital_only:
            models_map = entry.get("models") if isinstance(entry.get("models"), dict) else {}
            if chosen_ed in digital_eds and entry.get("price_egp") is not None:
                chosen_price = entry.get("price_egp")
            else:
                for dk in digital_eds:
                    cand = models_map.get(dk)
                    if isinstance(cand, dict) and cand.get("in_stock") and cand.get("price_egp") is not None:
                        chosen_price = cand.get("price_egp")
                        chosen_ed = dk
                        chosen_url = str(cand.get("url") or chosen_url)
                        break
            if chosen_price is None:
                continue
        else:
            chosen_price = entry.get("price_egp")
            if chosen_price is None:
                continue
        try:
            price = round(float(chosen_price))
        except Exception:
            continue
        if price < 30000:
            continue
        listings.append({
            "store_key": store_key,
            "store_name": store_display_name(store_key),
            "title": chosen_ed or "PS5 Slim Digital 825GB",
            "price_egp": price,
            "url": chosen_url,
        })
    listings.sort(key=lambda x: x["price_egp"])
    best = listings[0] if listings else None

    nbe_offers = (state_dict.get("seen_offers") or {}).get("nbe_dec_2026_18_24m") or []
    active_nbe_count = len(nbe_offers) if isinstance(nbe_offers, list) else 0
    label_prefix = "Best Digital 825GB in stock" if digital_only else "Best in stock"
    summary = (
        f"{label_prefix}: {best['store_name']} — {best['price_egp']:,} EGP"
        if best
        else ("No verified PS5 Slim Digital 825GB in stock right now" if digital_only else "No verified PS5 Slim in stock right now")
    )
    if active_nbe_count > 0:
        summary += f" ({active_nbe_count} NBE offer(s) active)"

    return {
        "last_checked_utc": state_dict.get("last_run_timestamp") or utc_now_iso(),
        "source": source,
        "best_price_egp": best["price_egp"] if best else None,
        "best_store": best["store_name"] if best else None,
        "best_url": best["url"] if best else "",
        "in_stock_count": len(listings),
        "active_nbe_offers": active_nbe_count,
        "summary": summary,
        "top_listings": listings[:5],
    }


def build_gta6_snapshot_from_state(gta_state: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    best_ult = gta_state.get("best_ultimate_primary") if isinstance(gta_state.get("best_ultimate_primary"), dict) else None
    best_std = gta_state.get("best_primary") if isinstance(gta_state.get("best_primary"), dict) else None
    best = best_ult or best_std
    parts = []
    if best_ult and best_ult.get("price_egp") is not None:
        parts.append(f"Ultimate: {best_ult.get('store_name', 'Store')} {int(best_ult['price_egp']):,} EGP")
    if best_std and best_std.get("price_egp") is not None:
        parts.append(f"Standard: {best_std.get('store_name', 'Store')} {int(best_std['price_egp']):,} EGP")
    summary = " | ".join(parts) if parts else "No verified GTA 6 Primary listings right now"

    top: list[dict[str, Any]] = []
    for item in (gta_state.get("ultimate_primary_listings") or [])[:3]:
        if isinstance(item, dict) and item.get("price_egp") is not None:
            top.append({
                "store_name": item.get("store_name", ""),
                "title": item.get("variant_title", "Ultimate Primary"),
                "price_egp": int(item["price_egp"]),
                "url": item.get("url", ""),
            })
    for item in (gta_state.get("primary_listings") or [])[:2]:
        if isinstance(item, dict) and item.get("price_egp") is not None:
            top.append({
                "store_name": item.get("store_name", ""),
                "title": item.get("variant_title", "Standard Primary"),
                "price_egp": int(item["price_egp"]),
                "url": item.get("url", ""),
            })

    return {
        "last_checked_utc": gta_state.get("last_checked_utc") or utc_now_iso(),
        "source": source,
        "best_price_egp": int(best["price_egp"]) if best and best.get("price_egp") is not None else None,
        "best_store": best.get("store_name") if best else None,
        "best_url": best.get("url", "") if best else "",
        "in_stock_count": len(gta_state.get("ultimate_primary_listings") or []) + len(gta_state.get("primary_listings") or []),
        "summary": summary,
        "top_listings": top[:5],
    }


def build_ssd_snapshot_from_state(ssd_state: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    best_1tb = ssd_state.get("best_1tb") if isinstance(ssd_state.get("best_1tb"), dict) else None
    best_2tb = ssd_state.get("best_2tb") if isinstance(ssd_state.get("best_2tb"), dict) else None
    best = best_1tb or best_2tb
    parts = []
    if best_1tb and best_1tb.get("price_egp") is not None:
        parts.append(f"1TB: {best_1tb.get('store_name', 'Store')} {int(best_1tb['price_egp']):,} EGP")
    if best_2tb and best_2tb.get("price_egp") is not None:
        parts.append(f"2TB: {best_2tb.get('store_name', 'Store')} {int(best_2tb['price_egp']):,} EGP")
    summary = " | ".join(parts) if parts else "No heatsink Gen4 SSD under 10,000 EGP right now"

    top: list[dict[str, Any]] = []
    for item in (ssd_state.get("all_verified_1tb") or [])[:3] + (ssd_state.get("all_verified_2tb") or [])[:2]:
        if isinstance(item, dict) and item.get("price_egp") is not None:
            top.append({
                "store_name": item.get("store_name", ""),
                "title": item.get("title", ""),
                "price_egp": int(item["price_egp"]),
                "url": item.get("url", ""),
            })

    return {
        "last_checked_utc": ssd_state.get("last_checked_utc") or utc_now_iso(),
        "source": source,
        "best_price_egp": int(best["price_egp"]) if best and best.get("price_egp") is not None else None,
        "best_store": best.get("store_name") if best else None,
        "best_url": best.get("url", "") if best else "",
        "in_stock_count": len(ssd_state.get("all_verified_1tb") or []) + len(ssd_state.get("all_verified_2tb") or []),
        "summary": summary,
        "top_listings": top[:5],
    }


def record_ps5_state(state_dict: dict[str, Any] | None = None, source: str = "laptop") -> dict[str, Any]:
    data = state_dict if isinstance(state_dict, dict) else _read_json_safe(PS5_STATE_FILE)
    if not data:
        return {}
    snap = build_ps5_snapshot_from_state(data, source=source)
    sp = {str(x["store_key"]): (store_display_name(str(x["store_key"])), x["price_egp"]) for x in (snap.get("top_listings") or []) if x.get("store_key") and x.get("price_egp")}
    for sk, entry in (data.get("seen_stock") or {}).items():
        if sk != "el_hoda_tel" and isinstance(entry, dict) and entry.get("in_stock") and entry.get("price_egp") is not None:
            try:
                p_val = float(entry["price_egp"])
                if p_val >= 30000:
                    sp[sk] = (store_display_name(sk), p_val)
            except Exception:
                pass
    try:
        record_price_point("ps5", snap.get("best_price_egp"), snap.get("best_store") or "", store_prices=sp)
    except Exception:
        pass
    return push_mission_snapshot("ps5", snap)


def record_gta6_state(gta_state: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    snap = build_gta6_snapshot_from_state(gta_state, source=source)
    sp = {}
    for item in gta_state.get("ultimate_primary_listings") or []:
        if isinstance(item, dict) and item.get("store_key") and item.get("price_egp") is not None:
            sp[str(item["store_key"])] = (str(item.get("store_name") or ""), item["price_egp"])
    try:
        record_price_point("gta6", snap.get("best_price_egp"), snap.get("best_store") or "", store_prices=sp)
    except Exception:
        pass
    return push_mission_snapshot("gta6", snap)


def record_ssd_state(ssd_state: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    snap = build_ssd_snapshot_from_state(ssd_state, source=source)
    sp = {}
    for item in ssd_state.get("all_verified_1tb") or []:
        if isinstance(item, dict) and item.get("store_key") and item.get("price_egp") is not None:
            sp[str(item["store_key"])] = (str(item.get("store_name") or ""), item["price_egp"])
    try:
        record_price_point("ssd", snap.get("best_price_egp"), snap.get("best_store") or "", store_prices=sp)
    except Exception:
        pass
    return push_mission_snapshot("ssd", snap)


def _domain_matches(url: str, blocked_domains: list[str]) -> bool:
    if not blocked_domains or not url:
        return False
    host = (urlparse(url).netloc or "").lower()
    return any(b and (host == b or host.endswith(f".{b}")) for b in blocked_domains)


def matches_generic_mission(
    title: str,
    url: str,
    price_egp: float | None,
    in_stock: bool,
    mission: dict[str, Any],
) -> bool:
    """Validate a generic candidate product against a mission's filters and bounds."""
    if not in_stock or price_egp is None:
        return False
    try:
        price = float(price_egp)
    except Exception:
        return False
    min_p = float(mission.get("min_price_egp") or 1)
    max_p = float(mission.get("max_price_egp") or 10_000_000)
    if not (min_p <= price <= max_p):
        return False

    blocked = [str(d).lower().strip() for d in (mission.get("blocked_domains") or []) if str(d).strip()]
    if _domain_matches(url, blocked):
        return False

    text_low = f"{title} {url}".lower()
    for bad in (mission.get("reject_words") or []):
        bw = str(bad or "").strip().lower()
        if bw and bw in text_low:
            return False

    must_words = [str(w).strip().lower() for w in (mission.get("must_include") or []) if str(w).strip()]
    if must_words:
        if not all(w in text_low for w in must_words):
            return False
    else:
        queries = mission.get("queries") or [mission.get("name") or ""]
        tokens = [t for t in re.split(r"[^a-z0-9\u0600-\u06ff]+", str(queries[0]).lower()) if len(t) >= 2]
        if tokens:
            hits = sum(1 for t in tokens if t in text_low)
            needed = len(tokens) if len(tokens) <= 2 else max(2, len(tokens) - 1)
            if hits < needed:
                return False
    return True


def _parse_price_number(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw) if float(raw) > 0 else None
    text = str(raw).replace("\xa0", " ").strip()
    m = PRICE_EGP_RE.search(text)
    if not m:
        return None
    num = m.group(1).replace(",", "")
    try:
        val = float(num)
        return val if val > 0 else None
    except Exception:
        return None


def _search_shopify_store(store_key: str, store_name: str, base_url: str, query: str) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/search/suggest.json?q={quote_plus(query)}&resources[type]=product&resources[limit]=10"
    results: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        if not resp.ok:
            return results
        products = ((resp.json() or {}).get("resources") or {}).get("results", {}).get("products") or []
        for p in products:
            if not isinstance(p, dict):
                continue
            raw_price = p.get("price")
            price = _parse_price_number(raw_price)
            p_url = urljoin(base_url, str(p.get("url") or "").split("?")[0])
            results.append({
                "store_key": store_key,
                "store_name": store_name,
                "title": str(p.get("title") or "").strip(),
                "price_egp": price,
                "in_stock": bool(p.get("available", True)),
                "url": p_url,
            })
    except Exception:
        pass
    return results


def _search_wc_store(store_key: str, store_name: str, base_url: str, query: str) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/wp-json/wc/store/v1/products?{urlencode({'search': query, 'per_page': 10})}"
    results: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        if not resp.ok:
            return results
        items = resp.json()
        if not isinstance(items, list):
            return results
        for item in items:
            if not isinstance(item, dict):
                continue
            prices = item.get("prices") if isinstance(item.get("prices"), dict) else {}
            minor = int(prices.get("currency_minor_unit") or 0)
            raw_p = prices.get("price")
            price = None
            if raw_p is not None and str(raw_p).isdigit():
                price = float(int(raw_p)) / (10 ** minor)
            results.append({
                "store_key": store_key,
                "store_name": store_name,
                "title": html.unescape(str(item.get("name") or "")).strip(),
                "price_egp": price,
                "in_stock": bool(item.get("is_in_stock", False)),
                "url": str(item.get("permalink") or ""),
            })
    except Exception:
        pass
    return results


def _search_opencart_store(store_key: str, store_name: str, base_url: str, query: str) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/index.php?route=product/search&search={quote_plus(query)}"
    results: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        if not resp.ok:
            return results
        soup = BeautifulSoup(resp.text, "html.parser")
        for card in soup.select(".product-layout, .product-thumb"):
            a = card.select_one(".caption h4 a, .name a, h4 a")
            if not a or not a.get("href"):
                continue
            title = a.get_text(" ", strip=True)
            href = urljoin(base_url, a["href"])
            card_text = card.get_text(" ", strip=True)
            in_stock = not bool(OUT_OF_STOCK_RE.search(card_text))
            price_el = card.select_one(".price-new, .price")
            price = _parse_price_number(price_el.get_text(" ", strip=True) if price_el else card_text)
            results.append({
                "store_key": store_key,
                "store_name": store_name,
                "title": title,
                "price_egp": price,
                "in_stock": in_stock,
                "url": href,
            })
    except Exception:
        pass
    return results


def _fetch_custom_url(url: str) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        if not resp.ok:
            return results
        soup = BeautifulSoup(resp.text, "html.parser")
        host = urlparse(url).netloc.replace("www.", "")
        if "amazon." in host.lower():
            has_new_box = bool(soup.select_one("#newBuyBoxPrice, #buyNewSection"))
            if soup.select_one("#usedOnlyBuybox") or (soup.select_one("#usedBuySection") and not has_new_box):
                return results
            bb_el = soup.select_one("#desktop_buybox, #buybox")
            if bb_el is not None:
                bb_copy = BeautifulSoup(str(bb_el), "html.parser")
                for sec in bb_copy.select("#olpLinkWidget_feature_div, #moreBuyingChoices_feature_div"):
                    sec.decompose()
                if AMAZON_USED_RE.search(bb_copy.get_text(" ", strip=True)[:800]):
                    return results
            elif AMAZON_USED_RE.search(soup.get_text(" ", strip=True)[:800]):
                return results
        title = ""
        price: float | None = None
        in_stock = not bool(OUT_OF_STOCK_RE.search(soup.get_text(" ", strip=True)[:4000]))

        for tag in soup.find_all("script", attrs={"type": "application/ld+json"}):
            try:
                blob = json.loads(tag.string or "")
            except Exception:
                continue
            nodes = blob if isinstance(blob, list) else [blob]
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                if node.get("@type") == "Product":
                    title = str(node.get("name") or title).strip()
                    offers = node.get("offers")
                    offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
                    if offer:
                        price = _parse_price_number(offer.get("price") or offer.get("lowPrice"))
                        avail = str(offer.get("availability") or "").lower()
                        if "outofstock" in avail:
                            in_stock = False
                        elif "instock" in avail:
                            in_stock = True
        if not title:
            og_t = soup.find("meta", attrs={"property": "og:title"})
            title = (og_t.get("content") if og_t else None) or (soup.title.string if soup.title else host)
        if price is None:
            meta_p = soup.find("meta", attrs={"property": "product:price:amount"})
            if meta_p:
                price = _parse_price_number(meta_p.get("content"))
        if price is not None:
            results.append({
                "store_key": host,
                "store_name": host,
                "title": str(title).strip(),
                "price_egp": price,
                "in_stock": in_stock,
                "url": url,
            })
    except Exception:
        pass
    return results


def _send_notification(message_html: str) -> bool:
    try:
        if str(SEARCHER_DIR) not in sys.path:
            sys.path.insert(0, str(SEARCHER_DIR))
        import monitor  # type: ignore
        return bool(monitor.send_update_notification(message_html))
    except Exception:
        return False


def parse_magento_cards(html_text: str, store_key: str, store_name: str, base_url: str) -> list[dict[str, Any]]:
    """Parse Magento search cards used by 2B Egypt and Raneen."""
    soup = BeautifulSoup(html_text, "html.parser")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for card in soup.select(".product-item-info, li.product-item"):
        link_el = card.select_one("a.product-item-link, .product-item-name a")
        if not link_el or not link_el.get("href"):
            continue
        href = urljoin(base_url, link_el["href"]).split("#")[0]
        if href in seen:
            continue
        seen.add(href)
        title = link_el.get_text(" ", strip=True)
        card_text = card.get_text(" ", strip=True)
        in_stock = not bool(OUT_OF_STOCK_RE.search(card_text))
        price: float | None = None
        dp = card.select_one("[data-price-amount]")
        if dp and dp.get("data-price-amount"):
            price = _parse_price_number(dp.get("data-price-amount"))
        if price is None:
            pr_el = card.select_one(".price-wrapper .price, .price")
            price = _parse_price_number(pr_el.get_text(" ", strip=True) if pr_el else "")
        if title and price is not None:
            results.append({
                "store_key": store_key,
                "store_name": store_name,
                "title": title,
                "price_egp": price,
                "in_stock": in_stock,
                "url": href,
            })
    return results


def _search_magento_store(store_key: str, store_name: str, base_url: str, query: str) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/en/catalogsearch/result/?q={quote_plus(query)}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        return parse_magento_cards(resp.text, store_key, store_name, base_url) if resp.ok else []
    except Exception:
        return []


def parse_dubaiphone_cards(html_text: str, base_url: str = "https://www.dubaiphone.net") -> list[dict[str, Any]]:
    """Parse Dubai Phone search result HTML cards."""
    soup = BeautifulSoup(html_text, "html.parser")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for card in soup.select(".product, .product-card, .product-item, .card, article"):
        link_el = card.select_one("a[href*='/shop/'], a[href*='/product']")
        if not link_el or not link_el.get("href"):
            continue
        href = urljoin(base_url, link_el["href"]).split("#")[0]
        if href in seen:
            continue
        seen.add(href)
        title_el = card.select_one("h2, h3, h4, .product-title, .title, .name")
        title = (title_el.get_text(" ", strip=True) if title_el else link_el.get_text(" ", strip=True)).strip()
        card_text = card.get_text(" ", strip=True)
        in_stock = not bool(OUT_OF_STOCK_RE.search(card_text))
        pr_el = card.select_one(".price, .amount, [class*='price']")
        price = _parse_price_number(pr_el.get_text(" ", strip=True) if pr_el else card_text)
        if title and price is not None:
            results.append({
                "store_key": "dubai_phone",
                "store_name": "Dubai Phone",
                "title": title,
                "price_egp": price,
                "in_stock": in_stock,
                "url": href,
            })
    return results


def _search_dubaiphone_store(query: str) -> list[dict[str, Any]]:
    url = f"https://www.dubaiphone.net/en/search?q={quote_plus(query)}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        return parse_dubaiphone_cards(resp.text) if resp.ok else []
    except Exception:
        return []


def _search_amazon_eg(query: str) -> list[dict[str, Any]]:
    url = f"https://www.amazon.eg/s?k={quote_plus(query)}&language=en"
    results: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers=HEADERS, timeout=(8, 25))
        if not resp.ok:
            return results
        soup = BeautifulSoup(resp.text, "html.parser")
        for card in soup.select(".s-result-item[data-asin]"):
            asin = (card.get("data-asin") or "").strip()
            if not asin:
                continue
            classes = card.get("class") or []
            card_txt = card.get_text(" ", strip=True)
            if "AdHolder" in classes or "Sponsored" in card_txt[:80]:
                continue
            if AMAZON_USED_RE.search(card_txt):
                continue
            title_el = card.select_one("h2 a span, h2 span")
            link_el = card.select_one("h2 a[href], a.a-link-normal.s-no-outline[href]")
            price_el = card.select_one(".a-price .a-offscreen")
            if not title_el or not link_el or not price_el:
                continue
            href = urljoin("https://www.amazon.eg", link_el["href"].split("/ref=")[0]).split("#")[0]
            price = _parse_price_number(price_el.get_text(" ", strip=True))
            is_oos = bool(re.search(r"currently\s*unavailable|out\s*of\s*stock", card_txt, re.I))
            if price is not None:
                results.append({
                    "store_key": "amazon_eg",
                    "store_name": "Amazon Egypt",
                    "title": title_el.get_text(" ", strip=True),
                    "price_egp": price,
                    "in_stock": not is_oos,
                    "url": href,
                })
    except Exception:
        pass
    return results


def _search_catalog_store(store_key: str, query: str) -> list[dict[str, Any]]:
    spec = STORE_CATALOG.get(store_key)
    if not spec:
        return []
    adapter = spec["adapter"]
    name = spec["name"]
    base = spec["base_url"]
    if adapter == "shopify":
        return _search_shopify_store(store_key, name, base, query)
    if adapter == "wc":
        return _search_wc_store(store_key, name, base, query)
    if adapter == "opencart":
        return _search_opencart_store(store_key, name, base, query)
    if adapter == "magento":
        return _search_magento_store(store_key, name, base, query)
    if adapter == "dubaiphone":
        return _search_dubaiphone_store(query)
    if adapter == "amazon":
        return _search_amazon_eg(query)
    return []


def run_generic_mission(
    mission: dict[str, Any],
    prev_snapshot: dict[str, Any] | None = None,
    notify: bool = False,
    source: str = "laptop",
) -> tuple[dict[str, Any], list[str]]:
    """Scan category-appropriate Egypt stores + custom URLs for any generic shopping mission."""
    queries = [str(q).strip() for q in (mission.get("queries") or [mission.get("name") or ""]) if str(q).strip()]
    custom_urls = [str(u).strip() for u in (mission.get("custom_urls") or []) if str(u).strip()]
    cat_key = str(mission.get("category") or "")
    if cat_key not in CATEGORY_META:
        cat_key, _ = classify_mission_category(str(mission.get("name") or ""), str(mission.get("notes") or ""), queries)
    target_stores = [s for s in (mission.get("stores") or CATEGORY_META[cat_key]["stores"]) if s in STORE_CATALOG]
    if not target_stores:
        target_stores = [s for s in CATEGORY_META["general"]["stores"] if s in STORE_CATALOG]

    candidates: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = []
        for q in queries[:3]:
            for sk in target_stores:
                futs.append(pool.submit(_search_catalog_store, sk, q))
        for cu in custom_urls[:10]:
            futs.append(pool.submit(_fetch_custom_url, cu))
        for fut in as_completed(futs):
            try:
                candidates.extend(fut.result() or [])
            except Exception:
                pass

    seen_urls: set[str] = set()
    verified: list[dict[str, Any]] = []
    for item in candidates:
        u = str(item.get("url") or "")
        if u and u in seen_urls:
            continue
        if matches_generic_mission(
            title=str(item.get("title") or ""),
            url=u,
            price_egp=item.get("price_egp"),
            in_stock=bool(item.get("in_stock")),
            mission=mission,
        ):
            if u:
                seen_urls.add(u)
            verified.append({
                "store_key": item.get("store_key", ""),
                "store_name": item.get("store_name", ""),
                "title": str(item.get("title") or "")[:140],
                "price_egp": round(float(item["price_egp"])),
                "url": u,
            })

    verified.sort(key=lambda x: x["price_egp"])
    best = verified[0] if verified else None
    target = float(mission.get("target_price_egp") or 0)
    min_drop = float(mission.get("min_drop_egp") or 100)
    prev_best = (prev_snapshot or {}).get("best_price_egp")
    alerted_keys = list((prev_snapshot or {}).get("alerted_keys") or [])
    alert_reasons: list[str] = []

    if best:
        bp = float(best["price_egp"])
        if target > 0 and bp <= target:
            key = f"target:{best['store_key']}:{int(bp)}"
            if key not in alerted_keys:
                alert_reasons.append(f"Target hit! {best['store_name']} at {int(bp):,} EGP (target {int(target):,} EGP)")
                alerted_keys.append(key)
        if prev_best is not None and (float(prev_best) - bp) >= min_drop:
            drop_val = int(round(float(prev_best) - bp))
            key = f"drop:{best['store_key']}:{int(bp)}"
            if key not in alerted_keys:
                alert_reasons.append(f"Price dropped {drop_val:,} EGP (now {int(bp):,} EGP at {best['store_name']})")
                alerted_keys.append(key)

    pinfo = priority_info(mission.get("priority"))
    summary = (
        f"Best: {best['store_name']} — {int(best['price_egp']):,} EGP"
        if best
        else "No matching in-stock listings found yet"
    )
    snap = {
        "last_checked_utc": utc_now_iso(),
        "source": source,
        "best_price_egp": int(best["price_egp"]) if best else None,
        "best_store": best["store_name"] if best else None,
        "best_url": best["url"] if best else "",
        "in_stock_count": len(verified),
        "summary": summary,
        "top_listings": verified[:5],
        "alerted_keys": alerted_keys[-25:],
    }

    if notify and alert_reasons and best:
        lines = [
            f"<b>{pinfo['emoji']} {pinfo['label'].upper()} Priority Deal: {html.escape(str(mission.get('name') or mission.get('id')))}</b>",
            *[f"• {html.escape(r)}" for r in alert_reasons],
            "",
            f"<b>Best option:</b> <a href=\"{html.escape(best['url'])}\">{html.escape(best['store_name'])} — {int(best['price_egp']):,} EGP</a>",
            html.escape(best["title"]),
        ]
        _send_notification("\n".join(lines))

    return snap, alert_reasons


def run_due_missions(
    only: str = "non-ps5",
    source: str = "laptop",
    force: bool = False,
    notify: bool = False,
) -> dict[str, Any]:
    """Sync config + state, run enabled & due missions in priority order, and push updates."""
    cfg = sync_shopping_list()
    state = sync_missions_state()
    missions = sort_missions(cfg.get("missions") or [])

    ran: list[str] = []
    skipped: list[str] = []
    for m in missions:
        mid = str(m.get("id") or "")
        engine = str(m.get("engine") or "generic").lower()
        if only == "non-ps5" and engine == "ps5":
            continue
        if only not in ("all", "non-ps5") and only not in (mid.lower(), engine):
            continue
        if not is_mission_due(m, state, force=force):
            skipped.append(mid)
            continue

        if engine == "gta6":
            try:
                if str(SEARCHER_DIR / "gta6_watcher") not in sys.path:
                    sys.path.insert(0, str(SEARCHER_DIR / "gta6_watcher"))
                import gta6_monitor  # type: ignore
                g_state = gta6_monitor.run_once(notify=notify, source=source) if hasattr(gta6_monitor, "run_once") else None
                if isinstance(g_state, dict):
                    fresh = (load_missions_state().get("missions") or {}).get(mid)
                    state.setdefault("missions", {})[mid] = fresh if isinstance(fresh, dict) else build_gta6_snapshot_from_state(g_state, source=source)
                    ran.append(mid)
            except Exception as exc:
                print(f"[WARN] GTA6 mission failed: {exc}")
        elif engine == "ssd":
            try:
                if str(SEARCHER_DIR / "ssd_watcher") not in sys.path:
                    sys.path.insert(0, str(SEARCHER_DIR / "ssd_watcher"))
                import ssd_monitor  # type: ignore
                s_state = ssd_monitor.run_once(notify=notify, source=source) if hasattr(ssd_monitor, "run_once") else None
                if isinstance(s_state, dict):
                    fresh = (load_missions_state().get("missions") or {}).get(mid)
                    state.setdefault("missions", {})[mid] = fresh if isinstance(fresh, dict) else build_ssd_snapshot_from_state(s_state, source=source)
                    ran.append(mid)
            except Exception as exc:
                print(f"[WARN] SSD mission failed: {exc}")
        elif engine == "generic":
            prev_snap = (state.get("missions") or {}).get(mid)
            snap, reasons = run_generic_mission(m, prev_snapshot=prev_snap, notify=notify, source=source)
            sp = {str(x["store_key"]): (str(x.get("store_name") or ""), x["price_egp"]) for x in (snap.get("top_listings") or []) if x.get("store_key") and x.get("price_egp")}
            try:
                record_price_point(mid, snap.get("best_price_egp"), snap.get("best_store") or "", store_prices=sp)
            except Exception:
                pass
            push_mission_snapshot(mid, snap)
            state.setdefault("missions", {})[mid] = snap
            ran.append(mid)
            print(f"[INFO] Generic mission '{mid}' checked: {snap['summary']} alerts={len(reasons)}")

    return {"ran": ran, "skipped": skipped}


def main() -> int:
    parser = argparse.ArgumentParser(description="Unified Shopping Missions hub and sync CLI.")
    parser.add_argument("--sync", action="store_true", help="Sync shopping_list.json and missions_state.json with Cloudflare.")
    parser.add_argument("--is-enabled", metavar="ID", help="Print ON or OFF for a mission id (after syncing).")
    parser.add_argument("--is-due", metavar="ID", help="Print DUE or SKIP for a mission id (after syncing).")
    parser.add_argument("--sync-ps5-state", action="store_true", help="Update ps5 mission snapshot from root state.json.")
    parser.add_argument("--seed-all-states", action="store_true", help="Seed ps5, gta6, and ssd snapshots from local state files.")
    parser.add_argument("--seed-history", action="store_true", help="Backfill price_history.json from state.json, gta6_state.json, and ssd_state.json.")
    parser.add_argument("--history", nargs="?", const="all", metavar="ID", help="Print price trend history for one item or all items.")
    parser.add_argument("--run-due", action="store_true", help="Run enabled and due missions in priority order.")
    parser.add_argument("--only", default="non-ps5", help="Filter for --run-due (all, non-ps5, gta6, ssd, generic, or id).")
    parser.add_argument("--source", default="laptop", choices=("laptop", "cloud"))
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--notify", action="store_true")
    parser.add_argument("--list", action="store_true", help="Print current shopping list.")
    parser.add_argument("--add", metavar="NAME", help="Add a new generic shopping mission.")
    parser.add_argument("--target", type=float, help="Target price in EGP (for --add or --set-target).")
    parser.add_argument("--priority", default=DEFAULT_PRIORITY, help="high, medium, or low.")
    parser.add_argument("--notes", default="")
    parser.add_argument("--query", action="append", help="Search query (repeatable).")
    parser.add_argument("--url", action="append", help="Custom product URL (repeatable).")
    parser.add_argument("--set-priority", nargs=2, metavar=("ID", "PRIORITY"))
    parser.add_argument("--enable", metavar="ID")
    parser.add_argument("--disable", metavar="ID")
    parser.add_argument("--set-target", nargs=2, metavar=("ID", "PRICE"))
    parser.add_argument("--remove", metavar="ID")
    args = parser.parse_args()

    if args.is_enabled:
        cfg = sync_shopping_list()
        m = get_mission(args.is_enabled, cfg)
        print("ON" if (m is None or bool(m.get("enabled", True))) else "OFF")
        return 0

    if args.is_due:
        cfg = sync_shopping_list()
        st = sync_missions_state()
        m = get_mission(args.is_due, cfg)
        print("DUE" if (m and is_mission_due(m, st, force=args.force)) else "SKIP")
        return 0

    if args.sync:
        cfg = sync_shopping_list()
        st = sync_missions_state()
        ph = sync_price_history()
        print(f"Synced shopping_list ({len(cfg.get('missions') or [])} missions), missions_state ({len(st.get('missions') or {})} snapshots), price_history ({len(ph.get('missions') or {})} ledgers).")

    if args.seed_history:
        ph = seed_price_history_from_existing_states()
        print(f"Seeded price_history for: {', '.join(sorted((ph.get('missions') or {}).keys()))}")

    if args.history is not None:
        ph = load_price_history()
        cfg = load_shopping_list()
        target_ids = (
            [str(m["id"]) for m in sort_missions(cfg.get("missions") or [])]
            if args.history == "all"
            else [args.history]
        )
        for mid in target_ids:
            t = summarize_price_trend(mid, ph)
            if not t.get("has_history"):
                print(f"[{mid}] No price history recorded yet.")
                continue
            sign = "+" if t["delta_egp"] > 0 else ""
            print(
                f"[{mid}] {t['started_date']} ({t['started_price_egp']:,} EGP) -> "
                f"{t['latest_date']} ({t['latest_price_egp']:,} EGP) | "
                f"Delta: {sign}{t['delta_egp']:,} EGP ({sign}{t['delta_pct']}%) | "
                f"Low: {t['lowest_ever_egp']:,} ({t['lowest_ever_date']}, {t['lowest_ever_store']}) | "
                f"High: {t['highest_ever_egp']:,} ({t['highest_ever_date']}, {t['highest_ever_store']})"
            )
            for sd in t.get("store_deltas") or []:
                ds = "+" if sd["delta_egp"] > 0 else ""
                print(f"   - {sd['store_name']}: {sd['first_egp']:,} -> {sd['last_egp']:,} EGP ({ds}{sd['delta_egp']:,})")

    if args.seed_all_states:
        seeded = []
        if PS5_STATE_FILE.exists():
            record_ps5_state(source=args.source)
            seeded.append("ps5")
        if GTA6_STATE_FILE.exists():
            g = _read_json_safe(GTA6_STATE_FILE)
            if g:
                record_gta6_state(g, source=args.source)
                seeded.append("gta6")
        if SSD_STATE_FILE.exists():
            s = _read_json_safe(SSD_STATE_FILE)
            if s:
                record_ssd_state(s, source=args.source)
                seeded.append("ssd")
        print(f"Seeded missions_state for: {', '.join(seeded)}")

    if args.sync_ps5_state:
        record_ps5_state(source=args.source)
        print("Synced PS5 snapshot into missions_state.json.")

    if args.add:
        if args.target is None:
            parser.error("--add requires --target PRICE")
        m = add_mission(
            name=args.add,
            target_price_egp=args.target,
            priority=args.priority,
            notes=args.notes,
            queries=args.query,
            custom_urls=args.url,
        )
        print(f"Added mission '{m['id']}' ({m['name']}) [{m['priority']}] target={m['target_price_egp']} EGP")

    if args.set_priority:
        m = set_mission_priority(args.set_priority[0], args.set_priority[1])
        print(f"Updated '{m['id']}' priority -> {m['priority']}")

    if args.enable:
        m = set_mission_enabled(args.enable, True)
        print(f"Enabled '{m['id']}'")

    if args.disable:
        m = set_mission_enabled(args.disable, False)
        print(f"Disabled '{m['id']}'")

    if args.set_target:
        m = set_mission_target(args.set_target[0], float(args.set_target[1]))
        print(f"Updated '{m['id']}' target -> {m['target_price_egp']} EGP")

    if args.remove:
        m = remove_mission(args.remove)
        print(f"Removed '{m['id']}'")

    if args.run_due:
        res = run_due_missions(only=args.only, source=args.source, force=args.force, notify=args.notify)
        print(f"Missions run complete: ran={res['ran']} skipped={res['skipped']}")

    if args.list:
        cfg = sync_shopping_list()
        st = sync_missions_state()
        for m in sort_missions(cfg.get("missions") or []):
            p = priority_info(m.get("priority"))
            status = "ON" if m.get("enabled", True) else "OFF"
            snap = (st.get("missions") or {}).get(m["id"], {})
            print(f"{p['emoji']} [{status}] {m['id']} — {m['name']} | {p['label']} ({p['interval_minutes']}m) | target={m.get('target_price_egp')} | {snap.get('summary', 'not checked yet')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
