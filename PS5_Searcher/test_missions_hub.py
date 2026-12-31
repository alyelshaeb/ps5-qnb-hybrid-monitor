"""Unit tests for the unified Shopping Missions hub, priority scheduler, sync merge & generic matcher."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile

SEARCHER_DIR = Path(__file__).resolve().parent
ROOT_DIR = SEARCHER_DIR.parent
for p in (str(SEARCHER_DIR), str(SEARCHER_DIR / "gta6_watcher"), str(SEARCHER_DIR / "ssd_watcher")):
    if p not in sys.path:
        sys.path.insert(0, p)

import missions_hub  # noqa: E402
import gta6_monitor  # noqa: E402
import ssd_monitor  # noqa: E402


def main() -> None:
    # 1. Verify canonical shopping_list.json preserves Aly's exact 3 items and priorities
    cfg = missions_hub.load_shopping_list()
    missions = cfg.get("missions") or []
    assert len(missions) == 3, f"Expected 3 initial missions, got {len(missions)}"
    by_id = {m["id"]: m for m in missions}
    assert set(by_id.keys()) == {"ps5", "gta6", "ssd"}
    assert by_id["ps5"]["priority"] == "high" and isinstance(by_id["ps5"]["enabled"], bool) and by_id["ps5"]["target_price_egp"] == 50000
    assert by_id["gta6"]["priority"] == "medium" and isinstance(by_id["gta6"]["enabled"], bool) and by_id["gta6"]["target_price_egp"] == 2499
    assert by_id["ssd"]["priority"] == "low" and isinstance(by_id["ssd"]["enabled"], bool) and by_id["ssd"]["target_price_egp"] == 8500
    assert "pigamer.com" in by_id["gta6"]["blocked_domains"] and "s7sstore.com" in by_id["gta6"]["blocked_domains"]
    print("[PASS] Case 1: Canonical shopping_list.json keeps exact 3 items & priorities")

    # 2. Priority sorting and due-interval scheduler (60m / 240m / 720m / disabled / force)
    active_ps5 = dict(by_id["ps5"], enabled=True)
    active_gta6 = dict(by_id["gta6"], enabled=True)
    active_ssd = dict(by_id["ssd"], enabled=True)
    sorted_m = missions_hub.sort_missions([active_ssd, active_ps5, active_gta6])
    assert [m["id"] for m in sorted_m] == ["ps5", "gta6", "ssd"]

    now = datetime(2026, 12, 29, 20, 0, tzinfo=timezone.utc)
    st = {
        "missions": {
            "ps5": {"last_checked_utc": (now - timedelta(minutes=65)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            "gta6": {"last_checked_utc": (now - timedelta(minutes=180)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            "ssd": {"last_checked_utc": (now - timedelta(minutes=719)).strftime("%Y-%m-%dT%H:%M:%SZ")},
        }
    }
    assert missions_hub.is_mission_due(active_ps5, st, now_utc=now) is True
    assert missions_hub.is_mission_due(active_gta6, st, now_utc=now) is False
    assert missions_hub.is_mission_due(active_ssd, st, now_utc=now) is False
    assert missions_hub.is_mission_due(active_gta6, st, now_utc=now, force=True) is True
    paused_ps5 = dict(by_id["ps5"], enabled=False)
    assert missions_hub.is_mission_due(paused_ps5, st, now_utc=now, force=True) is False
    print("[PASS] Case 2: Priority sorting & due-interval scheduling (1h / 4h / 12h)")

    # 3. Mission CRUD with temp shopping_list.json (add, priority, target, toggle, remove, max-15 guard)
    with tempfile.TemporaryDirectory() as td:
        tmp_list = Path(td) / "shopping_list.json"
        missions_hub.save_shopping_list(
            {"version": 1, "missions": list(missions)}, path=tmp_list, updated_by="test"
        )
        added = missions_hub.add_mission(
            name="iPhone 17 Pro",
            target_price_egp=55000,
            priority="high",
            notes="256GB Natural Titanium",
            path=tmp_list,
            sync_remote=False,
        )
        assert added["id"] == "iphone_17_pro" and added["engine"] == "generic" and added["priority"] == "high"
        missions_hub.set_mission_priority("iphone_17_pro", "low", path=tmp_list, sync_remote=False)
        missions_hub.set_mission_target("iphone_17_pro", 52000, path=tmp_list, sync_remote=False)
        missions_hub.set_mission_enabled("iphone_17_pro", False, path=tmp_list, sync_remote=False)
        reloaded = missions_hub.load_shopping_list(tmp_list)
        got = missions_hub.get_mission("iphone_17_pro", reloaded)
        assert got is not None and got["priority"] == "low" and got["target_price_egp"] == 52000 and got["enabled"] is False
        # Invalid priority rejection
        try:
            missions_hub.set_mission_priority("iphone_17_pro", "super_extreme", path=tmp_list, sync_remote=False)
            raise AssertionError("Expected ValueError for invalid priority")
        except ValueError:
            pass
        # Remove works
        missions_hub.remove_mission("iphone_17_pro", path=tmp_list, sync_remote=False)
        assert len(missions_hub.load_shopping_list(tmp_list)["missions"]) == 3
        # Max-15 guard
        for idx in range(12):
            missions_hub.add_mission(f"Test Item {idx}", 1000 + idx, path=tmp_list, sync_remote=False)
        try:
            missions_hub.add_mission("Overflow Item", 2000, path=tmp_list, sync_remote=False)
            raise AssertionError("Expected ValueError for >15 missions")
        except ValueError:
            pass
    print("[PASS] Case 3: CRUD add/priority/target/pause/remove & max-15 guard")

    # 4. Generic multi-store matcher filtering (must_include, reject_words, blocked_domains, price bounds)
    sample_mission = {
        "id": "airpods",
        "name": "AirPods Pro 2",
        "target_price_egp": 9500,
        "min_price_egp": 5000,
        "max_price_egp": 15000,
        "must_include": ["airpods", "pro"],
        "reject_words": ["used", "case", "cover", "copy"],
        "blocked_domains": ["scamshop.eg"],
    }
    assert missions_hub.matches_generic_mission("Apple AirPods Pro 2 USB-C", "https://myxprs.com/p/1", 9200, True, sample_mission) is True
    assert missions_hub.matches_generic_mission("Apple AirPods Pro 2 Case Cover", "https://myxprs.com/p/2", 9200, True, sample_mission) is False
    assert missions_hub.matches_generic_mission("Apple AirPods Pro 2 USED", "https://myxprs.com/p/3", 8000, True, sample_mission) is False
    assert missions_hub.matches_generic_mission("Apple AirPods Pro 2", "https://sub.scamshop.eg/p/4", 8900, True, sample_mission) is False
    assert missions_hub.matches_generic_mission("Apple AirPods Pro 2", "https://myxprs.com/p/5", 1200, True, sample_mission) is False
    assert missions_hub.matches_generic_mission("Apple AirPods Pro 2", "https://myxprs.com/p/6", 9200, False, sample_mission) is False
    print("[PASS] Case 4: Generic matcher rejects fakes, cases, blocked sites, OOS & bad prices")

    # 5. Per-mission state merge picks strictly newer last_checked_utc independently per item
    local_st = {
        "missions": {
            "ps5": {"last_checked_utc": "2026-12-29T20:00:00Z", "best_price_egp": 51000},
            "gta6": {"last_checked_utc": "2026-12-29T18:00:00Z", "best_price_egp": 3100},
            "ssd": {"last_checked_utc": "2026-12-29T19:00:00Z", "best_price_egp": 9500},
        }
    }
    remote_st = {
        "missions": {
            "ps5": {"last_checked_utc": "2026-12-29T19:00:00Z", "best_price_egp": 52000},
            "gta6": {"last_checked_utc": "2026-12-29T20:30:00Z", "best_price_egp": 2900},
            "custom": {"last_checked_utc": "2026-12-29T20:10:00Z", "best_price_egp": 7000},
        }
    }
    merged, local_has_newer = missions_hub.merge_missions_state_dicts(local_st, remote_st)
    assert local_has_newer is True
    assert merged["missions"]["ps5"]["best_price_egp"] == 51000
    assert merged["missions"]["gta6"]["best_price_egp"] == 2900
    assert merged["missions"]["ssd"]["best_price_egp"] == 9500
    assert merged["missions"]["custom"]["best_price_egp"] == 7000
    print("[PASS] Case 5: Per-mission timestamp sync merge keeps strictly newer snapshot per item")

    # 6. Built-in watcher overrides read cleanly without mutating module constants
    g_ov = gta6_monitor._load_mission_overrides()
    s_ov = ssd_monitor._load_mission_overrides()
    assert g_ov.get("ultimate_target") == 2499.0 and g_ov.get("std_target") == 1999.0
    assert s_ov.get("steal_1tb") == 8500.0 and s_ov.get("max_budget") == 9999.0
    assert gta6_monitor.ULTIMATE_PRIMARY_TARGET_EGP == 2499.0
    assert ssd_monitor.STEAL_THRESHOLDS_EGP["1TB"] == 8500.0
    print("[PASS] Case 6: Built-in GTA 6 & SSD watchers read mission calibration cleanly")

    # 7. Smart category routing (English & Arabic) picks exact right Egyptian stores
    c_lap, m_lap = missions_hub.classify_mission_category("Lenovo Legion 5 Laptop RTX 4060")
    assert c_lap == "laptops_pc" and "compumarts" in m_lap["stores"] and "elbadr" in m_lap["stores"] and "elnekhely" in m_lap["stores"]
    c_lap_ar, _ = missions_hub.classify_mission_category("لابتوب ديل جديد")
    assert c_lap_ar == "laptops_pc"
    c_phone, m_phone = missions_hub.classify_mission_category("iPhone 17 Pro 256GB")
    assert c_phone == "phones_tablets" and "xprs" in m_phone["stores"] and "2b_egypt" in m_phone["stores"] and "ehab_center" in m_phone["stores"]
    c_tv, m_tv = missions_hub.classify_mission_category("LG C4 OLED TV 55 inch")
    assert c_tv == "tv_appliances" and "ehab_center" in m_tv["stores"] and "2b_egypt" in m_tv["stores"] and "xprs" in m_tv["stores"]
    c_game, m_game = missions_hub.classify_mission_category("GTA 6 Primary PS5")
    assert c_game == "digital_games" and "c4storeeg" in m_game["stores"]
    c_audio, m_audio = missions_hub.classify_mission_category("Sony WH-1000XM5 Headphones")
    assert c_audio == "audio_accessories" and "xprs" in m_audio["stores"] and "2b_egypt" in m_audio["stores"] and "compumarts" in m_audio["stores"]
    c_ssd, _ = missions_hub.classify_mission_category("PS5 1TB Gen4 NVMe SSD Heatsink")
    assert c_ssd == "laptops_pc"
    print("[PASS] Case 7: Smart category routing picks exact right Egyptian stores (EN + AR)")

    # 8. Magento & Dubai Phone HTML parsers extract clean structured results
    magento_html = """
    <li class="product-item">
      <div class="product-item-info">
        <a class="product-item-link" href="https://2b.com.eg/en/lenovo-legion.html">Lenovo Legion 5 Laptop</a>
        <div class="price-wrapper" data-price-amount="62999"><span class="price">EGP 62,999</span></div>
      </div>
    </li>
    <li class="product-item">
      <div class="product-item-info">
        <a class="product-item-link" href="https://2b.com.eg/en/old-laptop.html">Old Laptop Out of stock</a>
        <div class="price-wrapper" data-price-amount="39999"><span class="price">EGP 39,999</span></div>
      </div>
    </li>
    """
    m_res = missions_hub.parse_magento_cards(magento_html, "2b_egypt", "2B Egypt", "https://2b.com.eg")
    assert len(m_res) == 2 and m_res[0]["price_egp"] == 62999.0 and m_res[0]["in_stock"] is True and m_res[1]["in_stock"] is False

    dp_html = """
    <div class="product-card">
      <a href="/en/shop/iphone-17-pro"><h3>Apple iPhone 17 Pro</h3></a>
      <span class="price">54,999 EGP</span>
    </div>
    """
    dp_res = missions_hub.parse_dubaiphone_cards(dp_html)
    assert len(dp_res) == 1 and dp_res[0]["price_egp"] == 54999.0 and dp_res[0]["store_key"] == "dubai_phone"
    print("[PASS] Case 8: Magento (2B/Raneen) and Dubai Phone HTML parsers work cleanly")

    # 9. Price history ledger recording, delta math & conflict-safe merge
    with tempfile.TemporaryDirectory() as td:
        tmp_h = Path(td) / "price_history.json"
        missions_hub.record_price_point("demo", 50000, "XPRS", date_str="2026-12-01", store_prices={"xprs": ("XPRS", 50000), "btech": ("B.TECH", 52000)}, path=tmp_h, push_remote=False)
        missions_hub.record_price_point("demo", 49000, "XPRS", date_str="2026-12-01", store_prices={"xprs": ("XPRS", 49000)}, path=tmp_h, push_remote=False)
        missions_hub.record_price_point("demo", 53900, "B.TECH", date_str="2026-12-29", store_prices={"xprs": ("XPRS", 55000), "btech": ("B.TECH", 53900)}, path=tmp_h, push_remote=False)
        trend = missions_hub.summarize_price_trend("demo", missions_hub.load_price_history(tmp_h))
        assert trend["has_history"] is True
        assert trend["started_price_egp"] == 49000 and trend["latest_price_egp"] == 53900
        assert trend["delta_egp"] == 4900 and trend["delta_pct"] == 10.0
        assert trend["lowest_ever_egp"] == 49000 and trend["highest_ever_egp"] == 53900
        merged = missions_hub.merge_price_history_dicts(
            {"missions": {"demo": {"daily": [{"date": "2026-12-01", "best_egp": 50000, "store": "XPRS"}], "by_store": {}}}},
            {"missions": {"demo": {"daily": [{"date": "2026-12-01", "best_egp": 48500, "store": "2B Egypt"}, {"date": "2026-12-10", "best_egp": 51000, "store": "XPRS"}], "by_store": {}}}},
        )
        assert merged["missions"]["demo"]["lowest_ever_egp"] == 48500
        assert len(merged["missions"]["demo"]["daily"]) == 2
    print("[PASS] Case 9: Price history ledger tracks daily lows, deltas & merges cleanly")

    print("ALL 9 UNIFIED MISSIONS HUB TESTS PASSED.")


if __name__ == "__main__":
    main()
