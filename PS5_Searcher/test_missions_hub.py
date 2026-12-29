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
    assert by_id["ps5"]["priority"] == "high" and by_id["ps5"]["enabled"] is True and by_id["ps5"]["target_price_egp"] == 50000
    assert by_id["gta6"]["priority"] == "medium" and by_id["gta6"]["enabled"] is True and by_id["gta6"]["target_price_egp"] == 2499
    assert by_id["ssd"]["priority"] == "low" and by_id["ssd"]["enabled"] is True and by_id["ssd"]["target_price_egp"] == 8500
    assert "pigamer.com" in by_id["gta6"]["blocked_domains"] and "s7sstore.com" in by_id["gta6"]["blocked_domains"]
    print("[PASS] Case 1: Canonical shopping_list.json keeps exact 3 items & priorities")

    # 2. Priority sorting and due-interval scheduler (60m / 240m / 720m / disabled / force)
    sorted_m = missions_hub.sort_missions([by_id["ssd"], by_id["ps5"], by_id["gta6"]])
    assert [m["id"] for m in sorted_m] == ["ps5", "gta6", "ssd"]

    now = datetime(2026, 12, 29, 20, 0, tzinfo=timezone.utc)
    st = {
        "missions": {
            "ps5": {"last_checked_utc": (now - timedelta(minutes=65)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            "gta6": {"last_checked_utc": (now - timedelta(minutes=180)).strftime("%Y-%m-%dT%H:%M:%SZ")},
            "ssd": {"last_checked_utc": (now - timedelta(minutes=719)).strftime("%Y-%m-%dT%H:%M:%SZ")},
        }
    }
    assert missions_hub.is_mission_due(by_id["ps5"], st, now_utc=now) is True
    assert missions_hub.is_mission_due(by_id["gta6"], st, now_utc=now) is False
    assert missions_hub.is_mission_due(by_id["ssd"], st, now_utc=now) is False
    assert missions_hub.is_mission_due(by_id["gta6"], st, now_utc=now, force=True) is True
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

    print("ALL 6 UNIFIED MISSIONS HUB TESTS PASSED.")


if __name__ == "__main__":
    main()
