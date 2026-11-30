"""Verification suite for PS5 & QNB V2.1 (all 7 cases)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone

from bs4 import BeautifulSoup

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
            "vodafone_egypt": {
                "model": "No PS5 Slim Disc 1TB listed",
                "price_egp": 49999.0,
                "lowest_seen_price_egp": 49999.0,
                "in_stock": False,
            },
            "2b_egypt": {"price_egp": 48999.0, "in_stock": False},
            "dream_2000": {"price_egp": 57999.0, "in_stock": False},
            "raya": {"price_egp": None, "in_stock": False},
            "cairo_sales": {"price_egp": None, "in_stock": False},
            "games2egypt": {"price_egp": 48499.0, "in_stock": True},
            "games_world_eg": {"price_egp": 43499.0, "in_stock": True},
            "elghazawy": {"price_egp": None, "in_stock": False},
        },
    }


def main() -> None:
    nov30_utc = datetime(2026, 11, 29, 23, 10, 0, tzinfo=timezone.utc)  # Nov 30 01:10 Cairo
    dec01_utc = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)    # Dec 1 10:00 Cairo

    # Case 1: Changes present -> full V2 format with active Nov 30 offers, clickable in-stock links & Not yet match
    s1 = build_base_state()
    msg1 = monitor.format_status_message(s1, force_full=False, now=nov30_utc)
    assert "<b>Current PS5 &amp; QNB Status</b>" in msg1
    assert "<b>Last Checked:</b> Nov 30, 1:10 AM (Laptop)" in msg1
    assert "<b>Active QNB 18/24M Offers Today:</b>\nDubai Phone (18/24M until Nov 30)" in msg1
    assert "Vodafone Egypt (18/24M until Nov 30)" in msg1
    assert '<a href="https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white">B.TECH</a>' in msg1
    assert "- <b>Cairo Sales:</b> Out of stock\n<i>(QNB: No offer)</i>" in msg1
    assert "<b>Changes Since Previous Check</b>\n<b>(Nov 30, 12:17 AM Cairo):</b>" in msg1
    assert "- Noon Egypt: changed from IN STOCK to Out of stock (46,882 EGP)" in msg1
    assert "<b>Full Deal Match:</b>\nNot yet❌" in msg1
    print("[PASS] Case 1: Full V2 format with changes, active Nov 30 offers, and clickable stock links")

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
    s3["seen_stock"]["dubai_phone"]["in_stock"] = True
    s3["seen_stock"]["dream_2000"]["in_stock"] = True
    changes3 = monitor.compute_state_changes(build_base_state(), s3, "2026-11-30")
    assert any("Dubai Phone: back IN STOCK" in c for c in changes3)
    msg3 = monitor.format_status_message(s3, force_full=True, now=nov30_utc)
    assert "Dubai Phone — 2,167 EGP/mo (24M)</a> ✅" in msg3, f"Expected match missing:\n{msg3}"
    assert "Dream 2000 —" not in msg3, "Dream 2000 over-budget 18M should not match"
    assert "B.TECH —" not in msg3, "B.TECH 6/12M should not match"
    print("[PASS] Case 3: Full Deal Match & over-budget / 6-12M rejections")

    # Case 4: Dec 1 rollover -> Nov 30 offers automatically expire and no longer match
    msg4 = monitor.format_status_message(s3, force_full=True, now=dec01_utc)
    assert "<b>Active QNB 18/24M Offers Today:</b>\nNone today" in msg4
    assert "<i>(QNB: 6/12M only)</i>" in msg4
    assert "<b>Full Deal Match:</b>\nNot yet❌" in msg4
    assert "Dubai Phone — 2,167 EGP/mo" not in msg4
    print("[PASS] Case 4: Dec 1 automatic Nov 30 offer expiry rollover")

    # Case 5: False price protection when fallback/category page is not valid PS5 Slim Disc 1TB
    s5 = build_base_state()
    prev_vf = s5["seen_stock"]["vodafone_egypt"]
    fake_scrape = {
        "model": "Gaming  | Vodafone Egypt Shop",
        "price_egp": 56999.0,
        "url": "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming",
        "reachable": True,
        "valid_model": False,
        "in_stock": False,
    }
    merged_vf = monitor.merge_stock_entry(
        prev_entry=prev_vf,
        st=fake_scrape,
        new_lowest=prev_vf["lowest_seen_price_egp"],
        last_drop_alerted=None,
        last_alerted_key=None,
        early_alerted_key=None,
    )
    assert merged_vf["price_egp"] == 49999.0, f"Expected preserved 49999.0, got {merged_vf['price_egp']}"
    assert merged_vf["model"] == "No PS5 Slim Disc 1TB listed"
    s5_after = copy.deepcopy(s5)
    s5_after["seen_stock"]["vodafone_egypt"] = merged_vf
    assert monitor.compute_state_changes(s5, s5_after, "2026-11-30") == []
    print("[PASS] Case 5: False price change blocked when page is not valid PS5 Slim Disc 1TB")

    # Case 6: Store bank-installment page parser isolates QNB terms from other banks (e.g. CIB 36M)
    sample_bank_page = (
        "CIB Credit Cards: Installment up to 36 months with 0% interest until December 31, 2026. "
        + ("padding " * 80)
        + "QNB Egypt Free Installment Campaign: Pay with QNB Visa Platinum or all QNB individual credit cards "
        "on 18 or 24 months with 0% interest, 0% administrative fees, and 0% down payment. "
        "Offer valid until December 31, 2026. Send SMS to 1177."
    )
    qnb_snippet = monitor.extract_qnb_context(sample_bank_page)
    assert "36 months" not in qnb_snippet, "Other bank terms leaked into QNB snippet"
    parsed_qnb = monitor.parse_qnb_offer_text(qnb_snippet, "2b_egypt", "2B Egypt", "https://2b.com.eg/en/bank-installment")
    assert parsed_qnb["qualifies_18_24"] is True
    assert parsed_qnb["tenures"] == [18, 24]
    assert parsed_qnb["is_dec_2026"] is True
    assert parsed_qnb["expiry"] == "2026-12-31"
    print("[PASS] Case 6: Store bank-installment QNB parser detects Dec 2026 18/24M without leaking other banks")

    # Case 7: Clickable links only on IN STOCK / Full Deal Match + V2 9:00 AM daily check-in format
    assert '<a href="https://btech.com/' in msg3 and '<a href="https://www.amazon.eg/' in msg3
    assert '<a href="https://cairosales.com/' not in msg3
    assert '<a href="https://www.rayashop.com/' not in msg3
    daily_msg = monitor.build_daily_checkin_message(s3, nov30_utc)
    assert daily_msg.startswith("<b>Good Morning — Daily 9:00 AM Check-In</b>\n\n<b>Current PS5 &amp; QNB Status</b>")
    assert "<b>Hourly Check:</b>" in daily_msg and "Dubai Phone — 2,167 EGP/mo (24M)</a> ✅" in daily_msg
    assert "Games2Egypt" in msg1 and "Games World Egypt" in msg1 and "Elghazawy" in msg1
    btns = monitor.TELEGRAM_INLINE_BUTTONS["inline_keyboard"][0]
    assert [(b["text"], b["callback_data"]) for b in btns] == [
        ("Status", "cmd_status"),
        ("Full Report", "cmd_full"),
        ("Check Now", "cmd_check"),
    ]
    print("[PASS] Case 7: 12 stores, clickable links, inline buttons & V2 9:00 AM daily check-in")

    # Case 8: Games2Egypt (PS4 compatibility wording + related OOS vs JSON-LD InStock), Elghazawy, Games World Egypt
    g2e_html = """
    <html><head><title>Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1Y Warranty</title>
    <script type="application/ld+json">
    {"@type":"Product","name":"Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1Y Warranty",
     "description":"Backwards compatibility lets you enjoy over 4,000 PS4 games.",
     "offers":{"@type":"Offer","price":"48499.00","availability":"https://schema.org/InStock"}}
    </script></head><body>
    <h1>Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1Y Warranty</h1>
    <button>Add to Cart</button>
    <div>Related: Used PS5 — Out of Stock</div>
    </body></html>
    """
    soup_g2e = BeautifulSoup(g2e_html, "html.parser")
    txt_g2e = soup_g2e.get_text(" ", strip=True)
    prods_g2e = monitor.extract_json_ld_products(soup_g2e)
    ld_names_g2e = " ".join(str(p.get("name", "")) for p in prods_g2e)
    identity_g2e = f"{soup_g2e.title.get_text(' ', strip=True)} {soup_g2e.find('h1').get_text(' ', strip=True)} {ld_names_g2e}"
    assert monitor.is_valid_ps5_slim_disc_1tb(identity_g2e) is True
    assert monitor.is_valid_ps5_slim_disc_1tb(identity_g2e + " Backwards compatibility lets you enjoy over 4,000 PS4 games.") is True
    assert monitor.extract_price_egp(soup_g2e, txt_g2e, prods_g2e) == 48499.0
    assert monitor.detect_in_stock("games2egypt", soup_g2e, txt_g2e, prods_g2e) is True

    elg_html = """
    <html><head><title>Sony Playstation 5 PS5 Slim 1TB</title>
    <script type="application/ld+json">
    {"@type":"Product","name":"Sony Playstation 5 PS5 Slim 1TB","offers":{"@type":"Offer","price":"32500","availability":"https://schema.org/InStock"}}
    </script></head><body><h1>Sony Playstation 5 PS5 Slim 1TB</h1><div>Quantity Not available Notify Me</div></body></html>
    """
    soup_elg = BeautifulSoup(elg_html, "html.parser")
    assert monitor.detect_in_stock(
        "elghazawy", soup_elg, soup_elg.get_text(" ", strip=True), monitor.extract_json_ld_products(soup_elg)
    ) is False

    gw_html = """
    <html><head><title>Sony PlayStation 5 Slim Console (Disc Edition) - 1TB</title>
    <script type="application/ld+json">
    {"@type":"Product","name":"Sony PlayStation 5 Slim Console (Disc Edition) - 1TB","offers":{"@type":"Offer","price":"43499.00","availability":"http://schema.org/OutOfStock"}}
    </script></head><body><button>Add to Cart</button></body></html>
    """
    soup_gw = BeautifulSoup(gw_html, "html.parser")
    assert monitor.detect_in_stock(
        "games_world_eg", soup_gw, soup_gw.get_text(" ", strip=True), monitor.extract_json_ld_products(soup_gw)
    ) is False
    print("[PASS] Case 8: Games2Egypt InStock (with PS4 compatibility), Elghazawy OOS, and Games World OOS")
    print("ALL 8 V2.3 VERIFICATION CASES PASSED.")


if __name__ == "__main__":
    main()
