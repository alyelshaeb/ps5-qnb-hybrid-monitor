"""Verification suite for PS5 & QNB V2 formatting, diff tracking, matching, and expiry rollover."""

from __future__ import annotations

import copy
from datetime import datetime, timezone

import monitor


def build_base_state() -> dict:
    return {
        "last_run_source": "laptop",
        "last_run_timestamp": "2026-11-29T23:10:00Z",
        "previous_check_timestamp": "2026-11-29T22:17:00Z",
        "last_changes": ["Noon Egypt: changed from IN STOCK to Out of stock (46,882 EGP)"],
        "has_changes_from_previous": True,
        "seen_offers": {
            "qnb_dec_2026_18_24m": [],
            "qnb_nov_2026_18_24m": [
                "vodafone_egypt:2026-11-30:18,24",
                "dubai_phone:2026-11-30:18,24",
                "dream_2000:2026-11-30:18",
                "2b_egypt:2026-11-30:18",
            ],
            "qnb_dec_2026_non_qualifying": [
                "raya:2026-12-31:6,12",
                "btech:2026-12-31:6,12",
            ],
            "qnb_news_alerts": [],
        },
        "seen_stock": {
            "btech": {"price_egp": 51999.0, "in_stock": True},
            "amazon_eg": {"price_egp": 46959.0, "in_stock": True},
            "noon_eg": {"price_egp": 46882.0, "in_stock": False},
            "dubai_phone": {"price_egp": 51999.0, "in_stock": False},
            "vodafone_egypt": {"price_egp": 49999.0, "in_stock": False},
            "2b_egypt": {"price_egp": 48999.0, "in_stock": False},
            "dream_2000": {"price_egp": 57999.0, "in_stock": False},
            "raya": {"price_egp": None, "in_stock": False},
            "cairo_sales": {"price_egp": None, "in_stock": False},
        },
    }


def main() -> None:
    nov30_utc = datetime(2026, 11, 29, 23, 10, 0, tzinfo=timezone.utc)  # Nov 30 01:10 Cairo
    dec01_utc = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)    # Dec 1 10:00 Cairo

    # Case 1: Changes present -> full V2 format with active Nov 30 offers, QNB notes & Not yet match
    s1 = build_base_state()
    msg1 = monitor.format_status_message(s1, force_full=False, now=nov30_utc)
    assert "<b>Current PS5 &amp; QNB Status</b>" in msg1
    assert "<b>Last Checked:</b> Nov 30, 1:10 AM (Laptop)" in msg1
    assert "<b>Active QNB 18/24M Offers Today:</b>\nDubai Phone (18/24M until Nov 30)" in msg1
    assert "Vodafone Egypt (18/24M until Nov 30)" in msg1
    assert "- <b>B.TECH:</b> IN STOCK — 51,999 EGP\n<i>(QNB: 6/12M only)</i>" in msg1
    assert "- <b>Cairo Sales:</b> Out of stock\n<i>(QNB: No offer)</i>" in msg1
    assert "<b>Changes Since Previous Check</b>\n<b>(Nov 30, 12:17 AM Cairo):</b>" in msg1
    assert "- Noon Egypt: changed from IN STOCK to Out of stock (46,882 EGP)" in msg1
    assert "<b>Full Deal Match:</b>\nNot yet❌" in msg1
    print("[PASS] Case 1: Full V2 format with changes & active Nov 30 offers")

    # Case 2: Identical pull (no changes) -> exact compact message; force_full=True still shows table
    s2_prev = build_base_state()
    s2_curr = copy.deepcopy(s2_prev)
    s2_curr["last_run_source"] = "github"
    s2_curr["last_run_timestamp"] = "2026-11-29T23:50:00Z"  # Nov 30, 1:50 AM Cairo
    changes2 = monitor.compute_state_changes(s2_prev, s2_curr, "2026-11-30")
    assert changes2 == [], f"Expected no changes, got {changes2}"
    s2_curr["previous_check_timestamp"] = s2_prev["last_run_timestamp"]
    s2_curr["last_changes"] = changes2
    s2_curr["has_changes_from_previous"] = False
    short_msg = monitor.format_status_message(s2_curr, force_full=False, now=nov30_utc)
    expected_short = (
        "<b>Current PS5 &amp; QNB Status</b>\n"
        "<b>Last Checked:</b> Nov 30, 1:50 AM (Online Backup)\n"
        "No changes happened from the last update"
    )
    assert short_msg == expected_short, f"Unexpected short message:\n{short_msg}"
    full_override = monitor.format_status_message(s2_curr, force_full=True, now=nov30_utc)
    assert "- No changes happened from the last update" in full_override
    assert "<b>Hourly Check:</b>" in full_override
    print("[PASS] Case 2: Identical pull compact message & full override")

    # Case 3: Live QNB cross-reference match & strict rejections
    s3 = build_base_state()
    # Dubai Phone back in stock at 51,999 EGP with active 18/24M -> 2,167 EGP/mo on 24M (< 3,000) -> MATCH!
    s3["seen_stock"]["dubai_phone"]["in_stock"] = True
    # Dream 2000 back in stock at 57,999 EGP with active 18M only -> 3,222 EGP/mo (>= 3,000) -> MUST REJECT!
    s3["seen_stock"]["dream_2000"]["in_stock"] = True
    # B.TECH in stock at 51,999 EGP with 6/12M only -> MUST REJECT!
    changes3 = monitor.compute_state_changes(build_base_state(), s3, "2026-11-30")
    assert any("Dubai Phone: back IN STOCK" in c for c in changes3)
    msg3 = monitor.format_status_message(s3, force_full=True, now=nov30_utc)
    assert "Dubai Phone — 2,167 EGP/mo (24M) ✅" in msg3, f"Expected match missing:\n{msg3}"
    assert "Dream 2000 —" not in msg3, "Dream 2000 over-budget 18M should not match"
    assert "B.TECH —" not in msg3, "B.TECH 6/12M should not match"
    print("[PASS] Case 3: Full Deal Match & over-budget / 6-12M rejections")

    # Case 4: Dec 1 rollover -> Nov 30 offers automatically expire and no longer match
    msg4 = monitor.format_status_message(s3, force_full=True, now=dec01_utc)
    assert "<b>Active QNB 18/24M Offers Today:</b>\nNone today" in msg4
    assert "<i>(QNB: 6/12M only)</i>" in msg4  # Dec 31 non-qualifying offers remain active
    assert "<b>Full Deal Match:</b>\nNot yet❌" in msg4
    assert "Dubai Phone — 2,167 EGP/mo" not in msg4
    print("[PASS] Case 4: Dec 1 automatic Nov 30 offer expiry rollover")
    print("ALL 4 V2 VERIFICATION CASES PASSED.")


if __name__ == "__main__":
    main()
