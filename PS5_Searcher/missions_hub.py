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

GENERIC_SHOPIFY_STORES: tuple[tuple[str, str, str], ...] = (
    ("xprs", "XPRS", "https://myxprs.com"),
    ("shamy_stores", "Shamy Stores", "https://shamystores.com"),
    ("kimo_store", "Kimo Store", "https://kimostore.net"),
    ("al_sheikh", "Al Sheikh Stores", "https://alsheikhstores.com"),
)

GENERIC_WC_STORES: tuple[tuple[str, str, str], ...] = (
    ("taha_game_shop", "Taha Game Shop", "https://tahagame.com"),
    ("miami_center", "Miami Center", "https://miamicenters.com"),
)

GENERIC_OPENCART_STORES: tuple[tuple[str, str, str], ...] = (
    ("maximum", "Maximum Hardware", "https://maximumhardware.store"),
    ("elbadr", "El Badr Group", "https://elbadrgroupeg.store"),
)

OUT_OF_STOCK_RE = re.compile(
    r"(?:out\s*of\s*stock|coming\s*soon|pre[\s-]*order|sold\s*out|unavailable|"
    r"notify\s*me|نفذت\s*الكمية|غير\s*متوفر|قريبا)",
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

    mission = {
        "id": final_id,
        "name": clean_name,
        "engine": "generic",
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
    ineligible = {"el_hoda_tel"}
    listings: list[dict[str, Any]] = []
    for store_key, entry in seen_stock.items():
        if store_key in ineligible:
            continue
        if not isinstance(entry, dict) or not entry.get("in_stock") or entry.get("price_egp") is None:
            continue
        try:
            price = round(float(entry["price_egp"]))
        except Exception:
            continue
        if price < 30000:
            continue
        listings.append({
            "store_key": store_key,
            "store_name": store_key.replace("_", " ").title(),
            "title": str(entry.get("edition") or "PS5 Slim"),
            "price_egp": price,
            "url": str(entry.get("url") or ""),
        })
    listings.sort(key=lambda x: x["price_egp"])
    best = listings[0] if listings else None

    nbe_offers = (state_dict.get("seen_offers") or {}).get("nbe_dec_2026_18_24m") or []
    active_nbe_count = len(nbe_offers) if isinstance(nbe_offers, list) else 0
    summary = (
        f"Best in stock: {best['store_name']} — {best['price_egp']:,} EGP"
        if best
        else "No verified PS5 Slim in stock right now"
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
    return push_mission_snapshot("ps5", snap)


def record_gta6_state(gta_state: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    snap = build_gta6_snapshot_from_state(gta_state, source=source)
    return push_mission_snapshot("gta6", snap)


def record_ssd_state(ssd_state: dict[str, Any], source: str = "laptop") -> dict[str, Any]:
    snap = build_ssd_snapshot_from_state(ssd_state, source=source)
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
        resp = requests.get(url, headers=HEADERS, timeout=15)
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
        resp = requests.get(url, headers=HEADERS, timeout=15)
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
        resp = requests.get(url, headers=HEADERS, timeout=15)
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
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if not resp.ok:
            return results
        soup = BeautifulSoup(resp.text, "html.parser")
        host = urlparse(url).netloc.replace("www.", "")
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


def run_generic_mission(
    mission: dict[str, Any],
    prev_snapshot: dict[str, Any] | None = None,
    notify: bool = False,
    source: str = "laptop",
) -> tuple[dict[str, Any], list[str]]:
    """Scan reusable Egypt stores + custom URLs for any generic shopping mission."""
    queries = [str(q).strip() for q in (mission.get("queries") or [mission.get("name") or ""]) if str(q).strip()]
    custom_urls = [str(u).strip() for u in (mission.get("custom_urls") or []) if str(u).strip()]

    candidates: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = []
        for q in queries[:3]:
            for sk, sn, base in GENERIC_SHOPIFY_STORES:
                futs.append(pool.submit(_search_shopify_store, sk, sn, base, q))
            for sk, sn, base in GENERIC_WC_STORES:
                futs.append(pool.submit(_search_wc_store, sk, sn, base, q))
            for sk, sn, base in GENERIC_OPENCART_STORES:
                futs.append(pool.submit(_search_opencart_store, sk, sn, base, q))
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
                    snap = build_gta6_snapshot_from_state(g_state, source=source)
                    push_mission_snapshot(mid, snap)
                    state.setdefault("missions", {})[mid] = snap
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
                    snap = build_ssd_snapshot_from_state(s_state, source=source)
                    push_mission_snapshot(mid, snap)
                    state.setdefault("missions", {})[mid] = snap
                    ran.append(mid)
            except Exception as exc:
                print(f"[WARN] SSD mission failed: {exc}")
        elif engine == "generic":
            prev_snap = (state.get("missions") or {}).get(mid)
            snap, reasons = run_generic_mission(m, prev_snapshot=prev_snap, notify=notify, source=source)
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
        print(f"Synced shopping_list ({len(cfg.get('missions') or [])} missions) and missions_state ({len(st.get('missions') or {})} snapshots).")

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
