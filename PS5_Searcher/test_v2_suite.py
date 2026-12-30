"""Verification suite for PS5, QNB & NBE V2.11 (all 22 cases)."""

from __future__ import annotations

import copy
import inspect
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

SEARCHER_DIR = Path(__file__).resolve().parent
REPO_DIR = SEARCHER_DIR.parent
JARVIS_DIR = REPO_DIR / "Jarvis_System"
if str(SEARCHER_DIR) not in sys.path:
    sys.path.insert(0, str(SEARCHER_DIR))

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
            "raneen": {"price_egp": 49514.0, "in_stock": True},
            "miami_center": {"price_egp": None, "in_stock": False},
            "carrefour_eg": {"price_egp": None, "in_stock": False},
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
    assert "Raneen" in msg1 and "Miami Center" in msg1 and "Carrefour Egypt" in msg1
    cmds = [c["command"] for c in monitor.TELEGRAM_BOT_COMMANDS]
    assert cmds == ["status", "full", "check", "testcall", "help"]
    assert inspect.signature(monitor.send_telegram_message).parameters["with_buttons"].default is False
    assert inspect.signature(monitor.send_telegram_photo).parameters["with_buttons"].default is False
    print("[PASS] Case 7: 15 stores, clickable links, Menu commands & clean messages without bottom buttons")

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

    # Case 9: Bot/error page detector + merge_stock_entry preserves verified IN STOCK on cloud block
    is_blk_503, r1 = monitor.is_blocked_or_error_page("<html>Sorry! Something went wrong</html>", "Sorry! Something went wrong", 503)
    assert is_blk_503 is True and r1 == "http_503"
    is_blk_cf, _ = monitor.is_blocked_or_error_page("<html><title>Just a moment...</title></html>", "Just a moment...", 200)
    assert is_blk_cf is True
    is_blk_short, _ = monitor.is_blocked_or_error_page("<html><body>Loading...</body></html>", "Loading...", 200)
    assert is_blk_short is True
    prev_amz = {
        "model": "Sony PlayStation 5 SLIM Disc [ NEW 2023 Model ]",
        "price_egp": 46959.0,
        "url": "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ",
        "lowest_seen_price_egp": 46959.0,
        "last_price_drop_alerted_egp": None,
        "in_stock": True,
        "last_alerted_key": None,
        "early_stock_alerted_key": "amazon_eg:46959",
    }
    blocked_amz = {
        "store_name": "Amazon Egypt",
        "url": prev_amz["url"],
        "reachable": False,
        "fetch_status": "blocked",
        "valid_model": False,
        "in_stock": False,
        "price_egp": None,
    }
    merged_amz = monitor.merge_stock_entry(
        prev_entry=prev_amz,
        st=blocked_amz,
        new_lowest=46959.0,
        last_drop_alerted=None,
        last_alerted_key=None,
        early_alerted_key="amazon_eg:46959",
    )
    assert merged_amz["in_stock"] is True and merged_amz["price_egp"] == 46959.0
    print("[PASS] Case 9: Bot/503/Cloudflare block detection preserves prior IN STOCK status")

    # Case 10: Smart search discovery extracts JSON-LD ItemList, slug-based image links, Arabic PS5 links, and rejects junk
    search_html = """
    <html><head>
    <script type="application/ld+json">
    {"@type":"ItemList","itemListElement":[
      {"@type":"ListItem","item":{"name":"Sony PlayStation 5 Slim Console Disc Edition 1TB New Bundle","url":"/Product/99901/new-ps5-slim-disc-1tb-bundle"}},
      {"@type":"ListItem","item":{"name":"PlayStation 5 Console 825GB Digital Edition","url":"/Product/99902/ps5-fat-digital-825gb"}}
    ]}
    </script>
    </head><body>
      <a href="/ap/signin">Sign In</a>
      <a href="/Product/99903/playstation-5-slim-console-disc-edition-1tb-white"><img alt="Sony PS5 Slim 1TB Console"/></a>
      <a href="/Product/99904/ps5-dualsense-charging-station">Cooling &amp; Charging Station</a>
      <a href="/Product/99905/sony-ps5-arabic">بلايستيشن 5 سليم 1 تيرا نسخة الاقراص</a>
      <a href="/Product/99906/ps5-pro-2tb-console">PS5 Pro 2TB Console</a>
    </body></html>
    """
    search_soup = BeautifulSoup(search_html, "html.parser")
    item_urls = monitor.extract_json_ld_itemlist_urls(search_soup, "https://example.com/search")
    assert any("99901" in u for _, u in item_urls)
    found_urls = []
    seen_set = set()
    for lbl, u in item_urls:
        ok, _ = monitor._score_search_candidate(lbl, u)
        if ok and u not in seen_set:
            seen_set.add(u)
            found_urls.append(u)
    for a in search_soup.find_all("a", href=True):
        href = monitor.urljoin("https://example.com/search", a["href"])
        if href in seen_set:
            continue
        imgs = " ".join(str(img.get("alt") or "") for img in a.find_all("img"))
        ok, _ = monitor._score_search_candidate(f"{a.get_text(' ', strip=True)} {imgs}", href)
        if ok:
            seen_set.add(href)
            found_urls.append(href)
    assert "https://example.com/Product/99901/new-ps5-slim-disc-1tb-bundle" in found_urls
    assert "https://example.com/Product/99903/playstation-5-slim-console-disc-edition-1tb-white" in found_urls
    assert "https://example.com/Product/99905/sony-ps5-arabic" in found_urls
    assert all(bad not in "|".join(found_urls) for bad in ("99902", "99904", "99906", "signin"))
    print("[PASS] Case 10: Smart search discovers new ads from JSON-LD ItemList, image links & Arabic listings")

    # Case 11: Phase 2 Independent Auditor catches fake stock, wrong price, blocked flips & expired QNB offers
    prev_p2 = build_base_state()
    p1_stores = {
        "elghazawy": {
            "store_name": "Elghazawy",
            "url": "https://elghazawy.com/ps5",
            "reachable": True,
            "fetch_status": "ok",
            "model": "Sony PS5 Slim 1TB",
            "valid_model": True,
            "in_stock": True,  # Phase 1 wrongly claimed in stock
            "price_egp": 32500.0,
        },
        "games2egypt": {
            "store_name": "Games2Egypt",
            "url": "https://www.games2egypt.com/Product/999/new-ad",
            "reachable": True,
            "fetch_status": "ok",
            "model": "Sony PS5 Slim 1TB",
            "valid_model": True,
            "in_stock": True,
            "price_egp": 41000.0,  # Phase 1 misread price
            "is_new_ad": True,
        },
        "amazon_eg": {
            "store_name": "Amazon Egypt",
            "url": "https://www.amazon.eg/ps5",
            "reachable": False,
            "fetch_status": "blocked",
            "valid_model": False,
            "in_stock": False,  # Phase 1 blocked -> must preserve IN STOCK from prev_p2
            "price_egp": None,
        },
    }
    p1_qnb = {
        "active_by_store": {
            "btech": {"merchant_key": "btech", "expiry": "2026-11-29", "tenures": [18], "strict_triple_zero": True, "is_dec_2026": False},
            "dubai_phone": {"merchant_key": "dubai_phone", "expiry": "2026-12-31", "tenures": [18, 24], "strict_triple_zero": True, "is_dec_2026": True},
        },
        "nov_2026_qualifying": [],
        "dec_2026_qualifying": [],
        "non_qualifying": [],
    }

    def mock_recheck(s_key: str, s_name: str, s_url: str, slow: bool, verified_direct: bool) -> dict:
        if s_key == "elghazawy":
            return {"reachable": True, "fetch_status": "ok", "valid_model": True, "in_stock": False, "stock_channel": "Out of stock", "price_egp": 32500.0, "model": "Sony PS5 Slim 1TB"}
        if s_key == "games2egypt":
            return {"reachable": True, "fetch_status": "ok", "valid_model": True, "in_stock": True, "stock_channel": "Online / Alexandria Delivery", "price_egp": 48499.0, "model": "Sony PS5 Slim 1TB"}
        return {"reachable": False, "fetch_status": "blocked", "valid_model": False, "in_stock": False, "price_egp": None}

    audited_stores, audited_qnb, audit_rep = monitor.run_phase2_audit(
        p1_stores, p1_qnb, prev_p2, "2026-11-30", recheck_fn=mock_recheck
    )
    assert audited_stores["elghazawy"]["in_stock"] is False
    assert audited_stores["games2egypt"]["price_egp"] == 48499.0
    assert audited_stores["amazon_eg"]["in_stock"] is True and audited_stores["amazon_eg"]["price_egp"] == 46959.0
    assert "btech" not in audited_qnb["active_by_store"] and "dubai_phone" in audited_qnb["active_by_store"]
    assert "amazon_eg" in audit_rep["blocked_stores"]
    assert len(audit_rep["new_ads_found"]) == 1
    assert len(audit_rep["corrections_made"]) >= 4
    print("[PASS] Case 11: Phase 2 Auditor catches false stock, wrong price, blocked flip & expired QNB offer")

    # Case 12: Phase 2 audit line in Full V2 message without altering 3-line No-Change message
    s12 = copy.deepcopy(s2_curr)
    s12["last_audit"] = {"phase2_passed": True, "blocked_stores": ["amazon_eg"]}
    assert monitor.format_status_message(s12, force_full=False, now=nov30_utc) == expected_short
    full_12_blocked = monitor.format_status_message(s12, force_full=True, now=nov30_utc)
    assert "<i>Double-checked by Phase 2 (online blocked: Amazon Egypt — kept last confirmed status)</i>" in full_12_blocked
    s12["last_audit"] = {"phase2_passed": True, "blocked_stores": []}
    full_12_clean = monitor.format_status_message(s12, force_full=True, now=nov30_utc)
    assert "<i>Double-checked by Phase 2 (all 26 stores verified)</i>" in full_12_clean
    print("[PASS] Case 12: Phase 2 audit line in full message while preserving compact 3-line message")

    # Case 13: Games2Egypt 38699 footer trap & explicit OutOfStock + Notify me rejection vs real Alexandria pickup
    g2e_38699_html = """
    <html><head><title>Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1M Warranty</title>
    <script type="application/ld+json">
    {"@type":"Product","name":"Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1M Warranty",
     "offers":{"@type":"Offer","price":"40499.00","availability":"https://schema.org/OutOfStock"}}
    </script></head><body>
    <h1>Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1M Warranty</h1>
    <div>EGP 40,499 Notify me when available</div>
    <div>Alexandria City Centre City Centre Alexandria Mall Not available Call Directions</div>
    <footer>Our stores Maadi Point 90 Alexandria City Centre City Stars All stores Contact 16280</footer>
    </body></html>
    """
    soup_38699 = BeautifulSoup(g2e_38699_html, "html.parser")
    txt_38699 = soup_38699.get_text(" ", strip=True)
    prods_38699 = monitor.extract_json_ld_products(soup_38699)
    assert monitor.detect_in_stock("games2egypt", soup_38699, txt_38699, prods_38699) is False
    assert monitor.detect_alexandria_branch_pickup(txt_38699, soup=soup_38699) is False
    assert monitor._has_explicit_out_of_stock_metadata_and_notify(txt_38699, prods_38699) is True

    gw_neg_html = "<html><body><div>Store Mall Of Arab 6 October City Ready for Pick Up On: Today غير متاح حالياً Alexandria</div></body></html>"
    soup_gw_neg = BeautifulSoup(gw_neg_html, "html.parser")
    assert monitor.detect_alexandria_branch_pickup(soup_gw_neg.get_text(" ", strip=True), soup=soup_gw_neg) is False

    real_alex_html = "<html><body><div>Alexandria City Centre: In stock — Available for pickup today</div><footer>All stores Contact 16280</footer></body></html>"
    soup_real_alex = BeautifulSoup(real_alex_html, "html.parser")
    assert monitor.detect_alexandria_branch_pickup(soup_real_alex.get_text(" ", strip=True), soup=soup_real_alex) is True
    print("[PASS] Case 13: Games2Egypt footer branch pickup trap blocked while real Alexandria pickup still works")

    # Case 14: Stricter condition filter rejects Open Sealed, Display Unit, Demo Unit, Pre Owned, كسر زيرو while allowing valid listings
    for bad_title in (
        "Sony PlayStation 5 Slim 1TB Disc Edition - Open Sealed",
        "Sony PlayStation 5 Slim 1TB Disc Edition Open-Sealed",
        "Sony PlayStation 5 Slim Console Disc 1TB Display Unit",
        "Sony PlayStation 5 Slim Console Disc 1TB Demo Unit",
        "Sony PlayStation 5 Slim Console Disc 1TB Pre Owned",
        "بلايستيشن 5 سليم 1 تيرا نسخة الاقراص كسر زيرو",
        "Sony PlayStation 5 Slim 1TB Disc مفتوح",
    ):
        assert monitor.is_valid_ps5_slim_disc_1tb(bad_title) is False, f"Should reject: {bad_title}"
        assert monitor.is_valid_ps5_slim_disc_1tb(bad_title, is_verified_direct=True) is False, f"Direct should reject: {bad_title}"
        ok_cand, _ = monitor._score_search_candidate(bad_title, "https://example.com/p/1")
        assert ok_cand is False, f"Search candidate should reject: {bad_title}"

    assert monitor.is_valid_ps5_slim_disc_1tb("Sony PlayStation 5 Slim Console (Disc Edition) - 1TB - 1Y Warranty") is True
    assert monitor.is_valid_ps5_slim_disc_1tb("عرض جهاز بلايستيشن 5 سليم 1 تيرا نسخة الاقراص") is True
    print("[PASS] Case 14: Rejects Open Sealed, Display Unit, Demo Unit, Pre Owned & Arabic equivalents while allowing valid offers")

    # Case 15: 3-strike per-store failure watchdog triggers once at 3 strikes, does not spam same day, resets on recovery
    wd_state = {"consecutive_store_failures": {}, "store_failure_alerted_date": {}}
    assert monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-01") == []
    assert wd_state["consecutive_store_failures"]["vodafone_egypt"] == 1
    assert monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-01") == []
    assert wd_state["consecutive_store_failures"]["vodafone_egypt"] == 2
    warn3 = monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-01")
    assert len(warn3) == 1 and "Vodafone Egypt" in warn3[0] and "3 times" in warn3[0]
    assert wd_state["store_failure_alerted_date"]["vodafone_egypt"] == "2026-12-01"
    assert monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-01") == []
    assert wd_state["consecutive_store_failures"]["vodafone_egypt"] == 4
    # Recover cleanly -> resets counter to 0, so a subsequent 3-strike streak on a later day alerts again
    assert monitor.update_store_failure_watchdog(wd_state, [], "2026-12-01") == []
    assert wd_state["consecutive_store_failures"]["vodafone_egypt"] == 0
    assert monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-02") == []
    assert monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-02") == []
    warn_again = monitor.update_store_failure_watchdog(wd_state, ["vodafone_egypt"], "2026-12-02")
    assert len(warn_again) == 1 and "3 times" in warn_again[0]
    print("[PASS] Case 15: 3-strike store failure watchdog alerts once per day and resets on recovery")

    # Case 16: QNB flyer SHA256 hash change & new partner link detection seeds cleanly and alerts once per change
    seen_q = {"qnb_pdf_hashes": {}, "qnb_known_doc_links": []}
    base_hashes = {"envodaf": "AAA111", "enbtech": "BBB222"}
    base_links = [
        "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/envodaf",
        "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enbtech",
    ]
    cf0, nl0, uh0, ul0 = monitor.detect_qnb_flyer_and_partner_changes(seen_q, base_hashes, base_links)
    assert cf0 == [] and nl0 == [] and uh0["envodaf"] == "AAA111" and len(ul0) == 2

    seen_q["qnb_pdf_hashes"] = uh0
    seen_q["qnb_known_doc_links"] = ul0
    cf1, nl1, uh1, ul1 = monitor.detect_qnb_flyer_and_partner_changes(seen_q, base_hashes, base_links)
    assert cf1 == [] and nl1 == []

    updated_hashes_in = {"envodaf": "CCC333", "enbtech": "BBB222"}
    updated_links_in = base_links + ["https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enNewStore"]
    cf2, nl2, uh2, ul2 = monitor.detect_qnb_flyer_and_partner_changes(seen_q, updated_hashes_in, updated_links_in)
    assert len(cf2) == 1 and cf2[0]["key"] == "envodaf" and cf2[0]["name"] == "Vodafone Egypt"
    assert nl2 == ["https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enNewStore"]

    seen_q["qnb_pdf_hashes"] = uh2
    seen_q["qnb_known_doc_links"] = ul2
    cf3, nl3, _, _ = monitor.detect_qnb_flyer_and_partner_changes(seen_q, updated_hashes_in, updated_links_in)
    assert cf3 == [] and nl3 == []
    print("[PASS] Case 16: QNB flyer SHA256 diff & new partner link alert once without duplicate spam")

    # Case 17: New stores (Raneen Disc 1TB ok, Carrefour 825GB rejected) & candidate URL filtering (keep parens, block $store/product-category)
    assert monitor.is_valid_ps5_slim_disc_1tb("Sony PlayStation 5 Slim Disc Edition Console with Controller, 1TB SSD, UAE Version, CFI-2000 - White") is True
    assert monitor.is_valid_ps5_slim_disc_1tb("Sony PlayStation 5 Console , PS5 Disc Version With Controller The 825GB SSD allows ultra-fast load times") is False
    ok_r_bad, _ = monitor._score_search_candidate("playstation 5 slim", "https://www.raneen.com/en/catalogsearch/result/$store.vertexSearch.typedQueryUrl()")
    assert ok_r_bad is False
    ok_m_bad, _ = monitor._score_search_candidate("PS5 Accessories", "https://miamicenters.com/product-category/gameconsoles/ps5-accessories/")
    assert ok_m_bad is False
    ok_dp_good, _ = monitor._score_search_candidate("Sony PlayStation 5 Slim Standard Edition 1TB", "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)")
    assert ok_dp_good is True
    ok_gw_good, _ = monitor._score_search_candidate("Sony PlayStation 5 Slim Console (Disc Edition) - 1TB", "https://www.gamesworldegypt.com/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty")
    assert ok_gw_good is True
    print("[PASS] Case 17: Raneen Disc 1TB accepted, Carrefour 825GB rejected & URL filter preserves parens while dropping template/category links")

    # Case 18: Reversible NBE monitoring (portal row parsing, Nov pruning, Dubai Phone fee-split guard, and off-switch isolation)
    assert monitor.resolve_nbe_merchant_key("2B") == "2b_egypt"
    assert monitor.resolve_nbe_merchant_key("Dream") == "dream_2000"
    assert monitor.resolve_nbe_merchant_key("B-Tech") == "btech"
    assert monitor.resolve_nbe_merchant_key("Games World Egypt") == "games_world_eg"
    assert monitor.resolve_nbe_merchant_key("Cairo Trading (Casio)") is None

    nov_nbe_html = """
    <table>
      <tr><th>Merchant</th><th>Offer Details</th><th>Eligible cards</th><th>Offer Validity</th><th>Shop through</th></tr>
      <tr><td>2B</td><td>18 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 November 2026 until end of November 2026</td><td>Branches / Online</td></tr>
      <tr><td>Dubai Phone</td><td>18 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 November 2026 until end of November 2026</td><td>Branches / Online</td></tr>
      <tr><td>Dream</td><td>18 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 November 2026 until end of November 2026</td><td>Branches</td></tr>
      <tr><td>Games World Egypt</td><td>18 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 November 2026 until end of November 2026</td><td>Branches / Online</td></tr>
      <tr><td>El Ghazawy</td><td>12 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 November 2026 until end of November 2026</td><td>Branches</td></tr>
      <tr><td>B-Tech</td><td>12 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 November 2026 until end of November 2026</td><td>Branches</td></tr>
      <tr><td>Cairo Trading (Casio)</td><td>24 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 December 2026 until end of December 2026</td><td>Branches</td></tr>
    </table>
    """
    dec1_date = datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc).date()
    nov_q, nov_nq, _ = monitor.parse_nbe_portal_table_html(nov_nbe_html, "https://www.nbe.com.eg/test", dec1_date)
    assert nov_q == [] and nov_nq == [], f"Expected all expired Nov rows & Casio distractor pruned on Dec 1, got q={nov_q} nq={nov_nq}"

    dec_nbe_html = """
    <table>
      <tr><td>Dubai Phone</td><td>18 months installment with Zero interest / admin fees / down payment</td><td>Credit Cards</td><td>From 1 December 2026 until end of December 2026</td><td>Branches / Online</td></tr>
    </table>
    """
    dec_q, dec_nq, dec_hash = monitor.parse_nbe_portal_table_html(dec_nbe_html, "https://www.nbe.com.eg/monthly", dec1_date)
    assert len(dec_q) == 1 and dec_q[0]["merchant_key"] == "dubai_phone" and dec_q[0]["expiry"] == "2026-12-31" and dec_q[0]["tenures"] == [18]
    assert dec_nq == [] and len(dec_hash) == 64

    dp_live_nbe_text = (
        "Pay in 6 monthly installments with Triple Zero — 0% interest, 0% down payment, and 0% fees. "
        "Or pay in installments for up to 18 months with 0% down payment and 0% interest. "
        "The offer is valid until December 31. Administrative fees are applied and distributed across the monthly online installments."
    )
    dp_parsed = monitor.parse_nbe_offer_text(
        dp_live_nbe_text, "dubai_phone", "Dubai Phone", "https://www.dubaiphone.net/en/nbe"
    )
    assert dp_parsed["qualifies_18_24"] is False, "Dubai Phone 18M with admin fees must NOT qualify as Triple Zero"
    assert dp_parsed["non_qualifying_tenures"] == [6], f"Expected 6M non-qualifying, got {dp_parsed['non_qualifying_tenures']}"
    assert dp_parsed["expiry"] == "2026-12-31"

    nbe_state_on = build_base_state()
    nbe_state_on["nbe_enabled"] = True
    nbe_state_on["last_run_timestamp"] = "2026-12-01T18:00:00Z"
    nbe_state_on["previous_check_timestamp"] = "2026-12-01T17:00:00Z"
    nbe_state_on["seen_offers"]["qnb_nov_2026_18_24m"] = []
    nbe_state_on["seen_offers"]["qnb_dec_2026_18_24m"] = []
    nbe_state_on["seen_offers"]["qnb_dec_2026_non_qualifying"] = []
    nbe_state_on["seen_offers"]["nbe_dec_2026_18_24m"] = ["dubai_phone:2026-12-31:18"]
    nbe_state_on["seen_offers"]["nbe_dec_2026_non_qualifying"] = ["btech:2026-12-31:12"]
    nbe_state_on["seen_stock"]["dubai_phone"]["in_stock"] = True
    nbe_state_on["seen_stock"]["dubai_phone"]["price_egp"] = 51999
    nbe_msg_on = monitor.format_status_message(nbe_state_on, force_full=True, now=datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc))
    assert "Current PS5 &amp; Bank Status (NBE + QNB)" in nbe_msg_on
    assert "Active NBE 12/18/24M Offers Today:" in nbe_msg_on
    assert "Dubai Phone (18M until Dec 31)" in nbe_msg_on
    assert "2,778 EGP/mo (1,389 each) on 50K NBE + 1,999 cash (18M)" in nbe_msg_on

    nbe_state_off = copy.deepcopy(nbe_state_on)
    nbe_state_off["nbe_enabled"] = False
    nbe_msg_off = monitor.format_status_message(nbe_state_off, force_full=True, now=datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc))
    assert "NBE" not in nbe_msg_off, "Turning off nbe_enabled must hide all NBE text cleanly"
    assert "Current PS5 &amp; QNB Status" in nbe_msg_off
    nbe_prev_off = copy.deepcopy(nbe_state_off)
    nbe_prev_off["seen_offers"]["nbe_dec_2026_18_24m"] = []
    assert monitor.compute_state_changes(nbe_prev_off, nbe_state_off, "2026-12-01") == []

    print("[PASS] Case 18: NBE table parsing, Nov expiry pruning, Dubai Phone 18M fee guard & one-switch reversibility")

    # Case 19: CallMeBot direct-hit voice alert URL builder, truncation & safe no-op when unconfigured
    long_msg = "Perfect   PS5   deal! " + ("Dubai Phone at 51999 pounds with QNB 24 months zero fees. " * 10)
    call_url = monitor.build_callmebot_url("@Aly_Elshaeb", long_msg)
    assert call_url.startswith("https://api.callmebot.com/start.php?")
    assert "user=%40Aly_Elshaeb" in call_url
    assert "lang=en-US-Standard-B" in call_url
    assert "rpt=2" in call_url
    assert "cc=no" in call_url
    parsed_qs = parse_qs(urlparse(call_url).query)
    spoken_text = parsed_qs["text"][0]
    assert len(spoken_text) <= 240 and spoken_text.endswith("...") and "   " not in spoken_text

    prev_cmb = os.environ.pop("CALLMEBOT_USER", None)
    try:
        assert monitor.send_callmebot_voice_alert("test call") is False
    finally:
        if prev_cmb is not None:
            os.environ["CALLMEBOT_USER"] = prev_cmb
    print("[PASS] Case 19: CallMeBot voice call URL formatting, 240-char limit & safe unconfigured guard")

    # Case 20: Custom TLS SIP caller (display sanitization, MD5 & SHA-256 digest auth, safe unconfigured guard)
    assert monitor.sanitize_sip_display_name("PS5! Deal @ Dubai Phone #1 (2026) Extra Long Title") == "PS5 Deal Dubai Phone 1 2026 Extr"
    assert monitor.sanitize_sip_display_name("   !!!   ") == "PS5 PERFECT DEAL"

    md5_ch = 'Digest realm="sip.linphone.org", nonce="abc123", opaque="op99", qop="auth"'
    md5_hdr = monitor.build_sip_digest_header("jarvis_main", "secret123", "INVITE", "sip:elshaeb@sip.linphone.org", md5_ch, cnonce="deadbeef12345678")
    assert md5_hdr.startswith("Digest ") and 'username="jarvis_main"' in md5_hdr and 'qop=auth' in md5_hdr and 'opaque="op99"' in md5_hdr
    m_md5 = re.search(r'response="([0-9a-f]+)"', md5_hdr)
    assert m_md5 and len(m_md5.group(1)) == 32

    sha_ch = 'Digest realm="sip.linphone.org", nonce="xyz789", opaque="op256", algorithm=SHA-256, qop="auth"'
    sha_hdr = monitor.build_sip_digest_header("jarvis_main", "secret123", "INVITE", "sip:elshaeb@sip.linphone.org", sha_ch, cnonce="deadbeef12345678")
    assert "algorithm=SHA-256" in sha_hdr and 'qop=auth' in sha_hdr and 'opaque="op256"' in sha_hdr
    m_sha = re.search(r'response="([0-9a-f]+)"', sha_hdr)
    assert m_sha and len(m_sha.group(1)) == 64

    saved_sip = {k: os.environ.pop(k, None) for k in ("SIP_DOMAIN", "SIP_PORT", "SIP_CALLER_USER", "SIP_CALLER_PASS", "SIP_TARGET_USER")}
    try:
        assert monitor.send_sip_voice_call("Test") is False
    finally:
        for k, v in saved_sip.items():
            if v is not None:
                os.environ[k] = v
    print("[PASS] Case 20: Custom TLS SIP caller sanitization, MD5/SHA-256 Digest auth & safe unconfigured guard")

    # Case 21: Rich direct-hit Caller ID formatting and Smart Redial retry/stop behavior
    assert monitor.format_sip_deal_caller_id("Dubai Phone", 51999, "QNB", 24) == "PS5 52k QNB 24M - Dubai Phone"
    assert monitor.format_sip_deal_caller_id("2B Egypt", 48999, "NBE", 18) == "PS5 49k NBE 18M - 2B Egypt"
    long_cid = monitor.format_sip_deal_caller_id("Games World Egypt", 43499, "QNB", 18)
    assert len(long_cid) <= 32 and long_cid.startswith("PS5 43k QNB 18M - ")

    orig_place = monitor._place_single_sip_call
    dummy_sip = {
        "SIP_DOMAIN": "sip.linphone.org",
        "SIP_PORT": "5061",
        "SIP_CALLER_USER": "jarvis_main",
        "SIP_CALLER_PASS": "testpass",
        "SIP_TARGET_USER": "elshaeb",
    }
    prev_sip = {k: os.environ.get(k) for k in dummy_sip}
    for k, v in dummy_sip.items():
        os.environ[k] = v
    try:
        seq1 = iter(["answered_or_declined"])
        calls1 = []
        monitor._place_single_sip_call = lambda *a, **kw: (calls1.append(a), next(seq1))[1]
        assert monitor.send_sip_voice_call("Test", ring_seconds=5, max_attempts=3, retry_delay_seconds=0) is True
        assert len(calls1) == 1

        seq2 = iter(["ring_unanswered", "answered_or_declined"])
        calls2 = []
        monitor._place_single_sip_call = lambda *a, **kw: (calls2.append(a), next(seq2))[1]
        assert monitor.send_sip_voice_call("Test", ring_seconds=5, max_attempts=3, retry_delay_seconds=0) is True
        assert len(calls2) == 2

        seq3 = iter(["ring_unanswered", "ring_unanswered", "ring_unanswered"])
        calls3 = []
        monitor._place_single_sip_call = lambda *a, **kw: (calls3.append(a), next(seq3))[1]
        assert monitor.send_sip_voice_call("Test", ring_seconds=5, max_attempts=3, retry_delay_seconds=0) is True
        assert len(calls3) == 3

        seq4 = iter(["error"])
        calls4 = []
        monitor._place_single_sip_call = lambda *a, **kw: (calls4.append(a), next(seq4))[1]
        assert monitor.send_sip_voice_call("Test", ring_seconds=5, max_attempts=3, retry_delay_seconds=0) is False
        assert len(calls4) == 1
    finally:
        monitor._place_single_sip_call = orig_place
        for k, v in prev_sip.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    print("[PASS] Case 21: Rich direct-hit Caller ID format & Smart Redial retry/stop guarantees")

    # Case 22: RFC 3711 Appendix B.3 SRTP key derivation, ITU-T G.711 PCMU/PCMA, SDP answer parsing & SRTP packet framing
    mk = bytes.fromhex("E1F97A0D3E018BE0D64FA32C06DE4139")
    ms = bytes.fromhex("0EC675AD498AFEEBB6960B3AABE6")
    ek, ak, ss = monitor.derive_srtp_session_keys(mk, ms)
    assert ek.hex().upper() == "C61E7A93744F39EE10734AFE3FF7A087"
    assert ss.hex().upper() == "30CBBC08863D8C85D49DB34A9AE1"
    assert ak.hex().upper() == "CEBE321F6FF7716B6FD4AB49AF256A156D38BAA4"

    assert monitor.pcm16_to_g711(b"\x00\x00", 0) == b"\xff"
    assert monitor.pcm16_to_g711(b"\x00\x00", 8) == b"\xd5"
    import struct as _st

    assert monitor.pcm16_to_g711(_st.pack("<h", 32635), 0) == b"\x80"

    sample_sdp = "v=0\r\nc=IN IP4 176.31.149.179\r\nt=0 0\r\nm=audio 17662 RTP/SAVP 0 8\r\n"
    assert monitor.parse_sdp_audio_answer(sample_sdp) == ("176.31.149.179", 17662, 0)

    rtp_hdr = _st.pack(">BBHII", 0x80, 0x80, 1, 0, 123456)
    srtp_pkt = monitor.build_srtp_packet(rtp_hdr, b"\xff" * 160, ek, ak, ss, 123456, 1)
    assert len(srtp_pkt) == 182 and srtp_pkt[:12] == rtp_hdr and srtp_pkt[12:172] != (b"\xff" * 160)
    print("[PASS] Case 22: RFC 3711 Appendix B.3 SRTP keys, ITU-T G.711 codec, SDP parsing & 182-byte SRTP framing")

    # Case 23: Two-way G.711 decode, SRTP RX decrypt + tamper rejection, resampling, SDP crypto extraction & Jarvis prompt
    sine_pcm = b"".join(_st.pack("<h", int(12000 * (-1 if (i // 4) % 2 else 1))) for i in range(160))
    for pt_codec in (0, 8):
        enc_g = monitor.pcm16_to_g711(sine_pcm, pt_codec)
        dec_pcm = monitor.g711_to_pcm16(enc_g, pt_codec)
        assert len(dec_pcm) == len(sine_pcm)
        first_in = _st.unpack_from("<h", sine_pcm, 0)[0]
        first_out = _st.unpack_from("<h", dec_pcm, 0)[0]
        assert abs(first_out - first_in) < 600

        hdr_rt = _st.pack(">BBHII", 0x80, pt_codec & 0x7F, 42, 6720, 998877)
        pkt_rt = monitor.build_srtp_packet(hdr_rt, enc_g, ek, ak, ss, 998877, 42, roc=0)
        dec_rt = monitor.decrypt_srtp_packet(pkt_rt, ek, ak, ss, roc=0)
        assert dec_rt == (pt_codec, 42, 998877, enc_g)
        tampered = pkt_rt[:-1] + bytes([pkt_rt[-1] ^ 0xFF])
        assert monitor.decrypt_srtp_packet(tampered, ek, ak, ss, roc=0) is None

    up16 = monitor.upsample_8k_to_16k(sine_pcm)
    assert len(up16) == len(sine_pcm) * 2
    pcm24_chunk1 = b"".join(_st.pack("<h", 3000) for _ in range(10))  # 20 bytes = 3 groups + 2 leftover
    down1, carry1 = monitor.downsample_24k_to_8k(pcm24_chunk1)
    assert len(down1) == 6 and len(carry1) == 2
    down2, carry2 = monitor.downsample_24k_to_8k(b"".join(_st.pack("<h", 3000) for _ in range(2)), carry=carry1)
    assert len(down2) == 2 and len(carry2) == 0 and _st.unpack_from("<h", down2, 0)[0] == 3000

    import base64 as _b64

    fake_key30 = bytes(range(30))
    sdp_with_crypto = (
        "v=0\r\nc=IN IP4 176.31.149.179\r\nt=0 0\r\nm=audio 17662 RTP/SAVP 0\r\n"
        f"a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:{_b64.b64encode(fake_key30).decode('ascii')}\r\n"
    )
    assert monitor.parse_sdp_crypto_key(sdp_with_crypto) == fake_key30

    sample_state = {
        "last_run_timestamp": "2026-12-02T01:00:00Z",
        "seen_stock": {
            "dubai_phone": {
                "store_name": "Dubai Phone",
                "in_stock": True,
                "price_egp": 48999,
                "url": "https://www.dubaiphone.net/ps5",
            },
            "btech": {"store_name": "B.TECH", "in_stock": False},
        },
        "seen_offers": {"qnb_dec_2026_18_24m": ["dubai_phone:2026-12-31:24"]},
    }
    sys_prompt = monitor.build_jarvis_system_prompt(sample_state, deal_context="Dubai Phone 48,999 EGP")
    assert "Dubai Phone" in sys_prompt and "48,999 EGP" in sys_prompt and "send_telegram_info" in sys_prompt
    print("[PASS] Case 23: Two-way G.711 decode, SRTP RX decrypt + tamper rejection, resampling & Jarvis prompt")

    # Case 24: British J.A.R.V.I.S. ("Sir"), Celsius units, pre-search filler order & live web lookup helper
    assert "J.A.R.V.I.S." in sys_prompt
    assert 'NEVER call him "Aly"' in sys_prompt
    assert "ALWAYS reply ONLY in crisp British English" in sys_prompt
    assert "Celsius" in sys_prompt
    assert "ONCE BEFORE calling it" in sys_prompt
    assert "Egyptian Arabic" in sys_prompt
    assert "lookup_info" in sys_prompt

    class _MockResp:
        def __init__(self, text="", json_data=None, ok=True):
            self.text = text
            self._json = json_data
            self.ok = ok

        def json(self):
            return self._json

    orig_req_get = monitor.requests.get
    seen_wttr_urls = []
    try:
        def _mock_get(url, **kwargs):
            if "wttr.in" in url:
                seen_wttr_urls.append(url)
                return _MockResp(text="Cairo: +20C Clear")
            if "open.er-api.com" in url:
                return _MockResp(json_data={"rates": {"EGP": 54.08}})
            if "api.duckduckgo.com" in url:
                return _MockResp(json_data={"AbstractText": "Cairo is the capital of Egypt."})
            if "wikipedia.org" in url:
                return _MockResp(json_data={"query": {"search": [{"title": "Cairo", "snippet": "<b>Largest</b> city in Egypt."}]}})
            if "news.google.com" in url:
                return _MockResp(text="<rss><channel><item><title>Cairo Weather Update</title><pubDate>Tue, 02 Dec 2026 03:00:00 GMT</pubDate></item></channel></rss>")
            return _MockResp(ok=False)

        monitor.requests.get = _mock_get
        web_res = monitor.lookup_web_info("weather in Cairo and USD exchange rate")
        assert seen_wttr_urls and "&m" in seen_wttr_urls[0]
        assert "Weather: Cairo: +20C Clear" in web_res
        assert "1 USD = 54.08 EGP" in web_res
        assert "Wikipedia: Cairo: Largest city in Egypt." in web_res
        assert "Recent News: Cairo Weather Update" in web_res
        assert len(web_res) <= 1400
    finally:
        monitor.requests.get = orig_req_get

    print("[PASS] Case 24: British J.A.R.V.I.S. (Sir), Celsius, pre-search filler order & live web lookup")

    # 25. V2.15/V2.16 Alnilam Male British Voice, Telephony Clarity Filter, Price Badges, Mute & Extra Promos
    py_src = (SEARCHER_DIR / "monitor.py").read_text(encoding="utf-8")
    cs_src = (JARVIS_DIR / "jarvis_live_bridge.cs").read_text(encoding="utf-8")
    assert '"voiceName": "Alnilam"' in py_src and "en-gb-concierge-1" not in py_src
    assert '{ "voiceName", "Alnilam" }' in cs_src and "en-gb-concierge-1" not in cs_src

    dc_pcm = b"".join(int(1000).to_bytes(2, "little", signed=True) for _ in range(16))
    dc_out, prev_dc = monitor.enhance_telephony_clarity_pcm16(dc_pcm, 0)
    assert prev_dc == 1000
    dc_samples = [int.from_bytes(dc_out[i : i + 2], "little", signed=True) for i in range(0, len(dc_out), 2)]
    assert dc_samples[1] == 1000

    hf_pcm = b"".join(
        int(1000 if (idx % 2 == 0) else -1000).to_bytes(2, "little", signed=True) for idx in range(16)
    )
    hf_out, _ = monitor.enhance_telephony_clarity_pcm16(hf_pcm, 0)
    hf_samples = [int.from_bytes(hf_out[i : i + 2], "little", signed=True) for i in range(0, len(hf_out), 2)]
    assert max(abs(x) for x in hf_samples[1:]) >= 1650

    today_str = monitor.utc_now().astimezone(monitor.CAIRO_TZ).strftime("%Y-%m-%d")
    d_old = (datetime.strptime(today_str, "%Y-%m-%d") - timedelta(days=5)).strftime("%Y-%m-%d")
    d_yest = (datetime.strptime(today_str, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    v15_state = {
        "last_run_timestamp": "2026-12-02T05:00:00Z",
        "last_run_source": "github",
        "seen_stock": {
            "btech": {
                "store_name": "B.TECH",
                "in_stock": True,
                "price_egp": 34000,
                "url": "https://btech.com/test",
            }
        },
        "price_history": {
            "btech": [
                {"date": d_old, "price_egp": 36000},
                {"date": d_yest, "price_egp": 36000},
            ]
        },
        "seen_offers": {
            "qnb_dec_2026_18_24m": ["B.TECH (until 2026-12-31)"],
            "extra_egypt_promos": [
                {"provider": "ValU", "title": "ValU 0% promo on electronics at B.TECH", "url": "https://example.com", "date": "Tue, 02 Dec"}
            ],
        },
        "nbe_enabled": False,
    }
    monitor.update_price_history(v15_state, {"btech": {"in_stock": True, "price_egp": 34000}}, today_str)
    badge1 = monitor.compute_price_drop_badge(v15_state["price_history"], "btech", 34000, today_str)
    assert badge1 is not None and "Lowest this month" in badge1 and "2,000 EGP" in badge1

    badge2 = monitor.compute_price_drop_badge(
        {"noon_eg": [{"date": d_old, "price_egp": 33000}, {"date": d_yest, "price_egp": 35000}]},
        "noon_eg",
        34400,
        today_str,
    )
    assert badge2 == "Dropped 600 EGP"

    assert monitor.is_call_alerts_muted(v15_state) is False
    orig_save_state = monitor.save_state
    monitor.save_state = lambda s: None
    try:
        mute_msg = monitor.mute_deal_call_alerts(v15_state, 12)
    finally:
        monitor.save_state = orig_save_state
    assert "now muted until" in mute_msg and "Cairo" in mute_msg
    assert monitor.is_call_alerts_muted(v15_state) is True

    status_html = monitor.format_status_message(v15_state, force_full=True)
    assert "Lowest this month" in status_html
    assert "Extra Egypt Promos" in status_html and "ValU" in status_html

    j_prompt = monitor.build_jarvis_system_prompt(v15_state, morning_context="Today Cairo 23C | USD/EGP 54.1")
    assert "Lowest this month" in j_prompt
    assert "Live Morning Briefing Context: Today Cairo 23C" in j_prompt
    assert "ValU 0% promo on electronics" in j_prompt
    print("[PASS] Case 25: Male Charon British voice, clarity filter, price badges, mute & extra promos")

    # 26. V2.15 Morning Briefing Trigger, Live Store/Mute Tools & Cloudflare Worker Route
    wf_src = (REPO_DIR / ".github" / "workflows" / "ps5_monitor.yml").read_text(encoding="utf-8")
    wk_src = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "--morning-briefing" in py_src and "check_store_live" in py_src and "mute_alerts_today" in py_src
    assert "check_store_live" in cs_src and "mute_alerts_today" in cs_src
    assert "morning_briefing" in wf_src and "--morning-briefing" in wf_src
    assert '"/morning-briefing"' in wk_src and ('"v2.15"' in wk_src or '"v2.16"' in wk_src or '"v3.0"' in wk_src or '"v3.1"' in wk_src or '"v3.2"' in wk_src or '"v3.3"' in wk_src or '"v3.4"' in wk_src or '"v3.5"' in wk_src)
    print("[PASS] Case 26: Wake-up morning briefing workflow, live store/mute tools & Worker route")

    # 27. V2.16 Anti-Interrupt VAD, Follow-Up Memory, Live Bank Check & Sports+Web Topic Dossier
    assert "realtimeInputConfig" in py_src and "START_SENSITIVITY_LOW" in py_src and "320" in py_src
    assert "realtimeInputConfig" in cs_src and "START_SENSITIVITY_LOW" in cs_src and "320" in cs_src
    assert "check_bank_offers_live" in py_src and "check_bank_offers_live" in cs_src
    assert "follow-up question on the SAME topic" in j_prompt
    assert "AT MOST ONCE" in j_prompt

    class _MockResp27:
        def __init__(self, text="", json_data=None, ok=True):
            self.text = text
            self._json = json_data
            self.ok = ok

        def json(self):
            return self._json

    orig_get_27 = monitor.requests.get
    try:
        def _mock_get_27(url, **kwargs):
            ev_obj = {
                "name": "Real Madrid at Real Sociedad",
                "date": "2026-12-02T18:00Z",
                "competitions": [
                    {
                        "venue": {"fullName": "Reale Arena", "address": {"city": "San Sebastian"}},
                        "status": {"type": {"shortDetail": "Scheduled"}},
                    }
                ],
            }
            if "sports/soccer/all/teams/" in url:
                return _MockResp27(json_data={"team": {"displayName": "Real Madrid", "nextEvent": [ev_obj]}})
            if "site.api.espn.com" in url:
                return _MockResp27(json_data={"leagues": [{"abbreviation": "LALIGA"}], "events": [ev_obj]})
            if "api.met.no" in url:
                return _MockResp27(
                    json_data={
                        "properties": {
                            "timeseries": [
                                {"time": "2026-12-02T12:00:00Z", "data": {"instant": {"details": {"air_temperature": 18.6}}}},
                                {"time": "2026-12-03T12:00:00Z", "data": {"instant": {"details": {"air_temperature": 18.5}}}},
                            ]
                        }
                    }
                )
            if "egypt.gold-price-today.com" in url:
                return _MockResp27(text="24 6,365 21 5,570 18 4,775")
            if "api.gold-api.com" in url:
                return _MockResp27(json_data={"price": 3600.0})
            if "html.duckduckgo.com" in url:
                return _MockResp27(
                    text='<a class="result__snippet" href="#">Real Madrid face Real Sociedad tonight in La Liga at Reale Arena.</a>'
                )
            return _MockResp27(ok=False)

        monitor.requests.get = _mock_get_27
        sports_dossier = monitor.lookup_web_info("Real Madrid match today")
        assert "Real Madrid at Real Sociedad" in sports_dossier
        assert "08:00 PM Cairo time" in sports_dossier
        assert "Reale Arena, San Sebastian" in sports_dossier
        assert "Web Search:" in sports_dossier

        alex_weather = monitor.lookup_web_info("weather in Alexandria tomorrow")
        assert "Alexandria 3-Day Forecast (Celsius)" in alex_weather and "18.5C" in alex_weather

        gold_res = monitor.lookup_web_info("current gold price in Egypt")
        assert "Live Gold Prices Today" in gold_res and "21K: 5,570 EGP/g" in gold_res and "3,600.00/oz" in gold_res
    finally:
        monitor.requests.get = orig_get_27
    print("[PASS] Case 27: Anti-interrupt VAD, follow-up topic memory, bank live check & ESPN Cairo kickoff")

    # 28. V2.17 Tavily/Serper free search support, cloud blocked-store filter, stale lock recovery & listener wiring
    orig_tavily = os.environ.get("TAVILY_API_KEY")
    orig_serper = os.environ.get("SERPER_API_KEY")
    orig_get_28 = monitor.requests.get
    orig_post_28 = monitor.requests.post
    try:
        ddg_called = []

        def _mock_get_28(url, **kwargs):
            if "html.duckduckgo.com" in url:
                ddg_called.append(url)
            return _MockResp27(ok=False)

        def _mock_post_28(url, **kwargs):
            if "api.tavily.com/search" in url:
                return _MockResp27(
                    json_data={
                        "answer": "Jose Mourinho is the manager of Real Madrid in December 2026.",
                        "results": [{"title": "Real Madrid Coach", "content": "Mourinho leads Real Madrid."}],
                    }
                )
            if "google.serper.dev/search" in url:
                return _MockResp27(
                    json_data={
                        "answerBox": {"answer": "Cairo Tower is 187 metres tall."},
                        "knowledgeGraph": {"title": "Cairo Tower", "type": "Landmark", "description": "Iconic tower in Zamalek, Cairo."},
                        "organic": [{"title": "Cairo Tower", "snippet": "Located on Gezira Island in Cairo."}],
                    }
                )
            return _MockResp27(ok=False)

        monitor.requests.get = _mock_get_28
        monitor.requests.post = _mock_post_28

        os.environ["TAVILY_API_KEY"] = "tvly-test-key"
        os.environ.pop("SERPER_API_KEY", None)
        tav_res = monitor.lookup_web_info("Who is the current Real Madrid manager?")
        assert "Live Search Answer: Jose Mourinho is the manager of Real Madrid" in tav_res
        assert "Real Madrid Coach: Mourinho leads Real Madrid." in tav_res
        assert not ddg_called, "Tavily hit should skip fragile DDG HTML scraper"

        os.environ["SERPER_API_KEY"] = "serper-test-key"
        serp_res = monitor.lookup_web_info("How tall is Cairo Tower?")
        assert "Answer Box: Cairo Tower is 187 metres tall." in serp_res
        assert "Cairo Tower (Landmark)" in serp_res
        assert not ddg_called, "Serper hit should skip fragile DDG HTML scraper"
    finally:
        monitor.requests.get = orig_get_28
        monitor.requests.post = orig_post_28
        if orig_tavily is None:
            os.environ.pop("TAVILY_API_KEY", None)
        else:
            os.environ["TAVILY_API_KEY"] = orig_tavily
        if orig_serper is None:
            os.environ.pop("SERPER_API_KEY", None)
        else:
            os.environ["SERPER_API_KEY"] = orig_serper

    wd_cloud_state = {"consecutive_store_failures": {}, "store_failure_alerted_date": {}}
    for _ in range(3):
        w_cloud = monitor.update_store_failure_watchdog(
            wd_cloud_state,
            ["dubai_phone", "noon_eg", "amazon_eg", "btech"],
            "2026-12-02",
            ignore_cloud_blocked=True,
        )
    assert len(w_cloud) == 1 and "B.TECH" in w_cloud[0]
    assert "dubai_phone" not in wd_cloud_state["consecutive_store_failures"]
    assert "noon_eg" not in wd_cloud_state["consecutive_store_failures"]

    listener_src = (JARVIS_DIR / "jarvis_inbound_listener.ps1").read_text(encoding="utf-8")
    sip_src = (JARVIS_DIR / "send_sip_call.ps1").read_text(encoding="utf-8")
    local_check_src = (SEARCHER_DIR / "run_local_check.ps1").read_text(encoding="utf-8")
    assert "TAVILY_API_KEY" in cs_src and "SERPER_API_KEY" in cs_src
    assert "TAVILY_API_KEY" in listener_src and "SERPER_API_KEY" in listener_src
    assert "TAVILY_API_KEY" in sip_src and "SERPER_API_KEY" in sip_src
    assert "TAVILY_API_KEY" in wf_src and "SERPER_API_KEY" in wf_src
    assert "Stale local_check.lock detected" in local_check_src
    print("[PASS] Case 28: Free Tavily/Serper web search, cloud blocked-store filter & stale lock recovery")

    # 29. V2.18 Strict %PDF- flyer validation, Phase 2 failed-download guard & cloud laptop-overwrite guard
    import hashlib

    class _FakePdfSess:
        def __init__(self, content: bytes, ctype: str = "application/pdf", status_code: int = 200):
            self._content = content
            self._ctype = ctype
            self.status_code = status_code

        def get(self, url, **kwargs):
            class _R:
                pass
            r = _R()
            r.content = self._content
            r.status_code = self.status_code
            r.headers = {"Content-Type": self._ctype}
            r.raise_for_status = lambda: None
            return r

    class _NoopBrowser:
        def fetch_bytes(self, url):
            return None

    fake_html_err = b"<html><title>QNB - Application Error</title></html>" * 70
    txt_bad, sha_bad = monitor.fetch_pdf_bytes_and_text(
        _FakePdfSess(fake_html_err, ctype="application/pdf"), _NoopBrowser(), "https://www.qnb.com.eg/enbtech"
    )
    assert txt_bad == "" and sha_bad is None

    real_pdf_bytes = b"%PDF-1.7\n" + (b"0" * 12000)
    txt_good, sha_good = monitor.fetch_pdf_bytes_and_text(
        _FakePdfSess(real_pdf_bytes, ctype="application/pdf"), _NoopBrowser(), "https://www.qnb.com.eg/enbtech"
    )
    assert sha_good == hashlib.sha256(real_pdf_bytes).hexdigest().upper()

    snap_src = (SEARCHER_DIR / "fetch_local_snapshot.ps1").read_text(encoding="utf-8")
    p2_src = (SEARCHER_DIR / "run_local_phase2.ps1").read_text(encoding="utf-8")
    assert "Test-ValidPdfFile" in snap_src and "%PDF-" in snap_src
    assert "Test-ValidPdfFile" in p2_src and "%PDF-" in p2_src
    assert "INVALID_PDF_SKIPPED" in snap_src
    assert "else {\n                $confirmedChanged = $false" in p2_src or "else {\r\n                $confirmedChanged = $false" in p2_src
    assert "last_laptop_heartbeat" in wf_src and "lhb > ohb" in wf_src
    print("[PASS] Case 29: Strict %PDF- flyer guard, Phase 2 error suppression & cloud laptop-heartbeat guard")

    # 30. V3.0 Unified Engine: removed-product handling, Gemini Vision OCR fallback & cache, NBE empty hash guard, & local runner wiring
    dubai_404_html = "<html><head><title>Product Not Found | Dubai Phone - Dubai Phone</title></head><body>Page Not Found</body></html>"
    assert monitor._is_removed_product_page(dubai_404_html, "Page Not Found", status_code=200) is True
    assert monitor._is_removed_product_page("<html><body>HTTP 404</body></html>", "404", status_code=404) is True
    assert monitor._is_removed_product_page("<html><body>Verify you are human</body></html>", "Verify you are human", status_code=403) is False
    assert monitor.is_blocked_or_error_page(dubai_404_html, "Page Not Found", status_code=200) == (False, "not_found")

    class _Fake404Sess:
        def get(self, url, **kwargs):
            class _R:
                pass
            r = _R()
            r.status_code = 200
            r.text = dubai_404_html
            r.content = dubai_404_html.encode("utf-8")
            r.headers = {"Content-Type": "text/html"}
            r.raise_for_status = lambda: None
            return r

    not_found_res = monitor.inspect_product_url(
        _Fake404Sess(), _NoopBrowser(), "dubai_phone", "Dubai Phone", "https://www.dubaiphone.net/en/shop/removed"
    )
    assert not_found_res["reachable"] is True
    assert not_found_res["fetch_status"] == "ok"
    assert not_found_res["valid_model"] is False
    assert not_found_res["in_stock"] is False

    # Verify Gemini OCR fallback & SHA256 cache on scanned PDF (< 80 extracted chars)
    orig_extract = monitor.extract_pdf_text
    orig_ocr = monitor._ocr_pdf_with_gemini
    ocr_calls: list[str] = []
    try:
        monitor.extract_pdf_text = lambda raw: ""
        monitor._ocr_pdf_with_gemini = lambda raw, label="": (
            ocr_calls.append(label) or "Dubai Phone 18 months 0% interest 0% admin fee 0% down payment Visa Platinum valid until December 31, 2026"
        )
        ocr_cache: dict[str, str] = {}
        txt1, sha1 = monitor.fetch_pdf_bytes_and_text(
            _FakePdfSess(real_pdf_bytes), _NoopBrowser(), "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endubaiphone", ocr_cache=ocr_cache
        )
        assert "18 months" in txt1 and len(ocr_calls) == 1
        assert sha1 in ocr_cache
        txt2, sha2 = monitor.fetch_pdf_bytes_and_text(
            _FakePdfSess(real_pdf_bytes), _NoopBrowser(), "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endubaiphone", ocr_cache=ocr_cache
        )
        assert txt2 == txt1 and sha2 == sha1 and len(ocr_calls) == 1, "Second call should hit SHA256 OCR cache"
    finally:
        monitor.extract_pdf_text = orig_extract
        monitor._ocr_pdf_with_gemini = orig_ocr

    # Empty/non-matching NBE portal rows should return empty hash "" (never empty-string SHA256)
    _, _, empty_nbe_hash = monitor.parse_nbe_portal_table_html(
        "<html><body><table><tr><td>Bose</td><td>3% discount</td></tr></table></body></html>",
        "https://www.nbe.com.eg/test",
        monitor.date(2026, 12, 2),
    )
    assert empty_nbe_hash == ""

    assert ".venv\\Scripts\\python.exe" in local_check_src
    assert '"monitor.py"), "--local"' in local_check_src
    assert 'parser.add_argument("--local"' in (SEARCHER_DIR / "monitor.py").read_text(encoding="utf-8")
    print("[PASS] Case 30: Removed-product handling, Gemini PDF OCR + cache, NBE empty-hash guard & unified local runner")

    # 31. V3.1 Safeguards: 10-minute retry watchdog, native interrupt signal trap, run marker & step streaming
    mon_src_31 = (SEARCHER_DIR / "monitor.py").read_text(encoding="utf-8")
    lc_src_31 = (SEARCHER_DIR / "run_local_check.ps1").read_text(encoding="utf-8")
    retry_src_31 = (SEARCHER_DIR / "retry_if_interrupted.ps1").read_text(encoding="utf-8")
    assert "Ps5InterruptLogger" in lc_src_31 and "SetConsoleCtrlHandler" in lc_src_31
    assert "interrupt_audit.log" in lc_src_31 and "run_marker.json" in lc_src_31
    assert "-Stream" in lc_src_31 and '"-u"' in lc_src_31
    assert "run_marker.json" in retry_src_31 and "retry_state.json" in retry_src_31
    assert "local_check.lock" in retry_src_31 and "run_local_check.ps1" in retry_src_31
    assert "[STEP] Checking QNB bank flyers" in mon_src_31
    assert "[STEP] Checking all 26 target stores" in mon_src_31
    assert "[STEP] Running Phase 2 independent verification audit" in mon_src_31
    assert "_BLOCKED_ASSET_URL_RE" in mon_src_31 and "unroute_all" in mon_src_31
    print("[PASS] Case 31: 10m retry watchdog, streaming logs, step markers & native interrupt audit")

    # Case 32: V3.2 Full NBE/QNB audit grid (26 stores), NBE Primary priority & under-3K fee-inclusive plan selector
    assert len(monitor.TARGET_STORES) == 26, f"Expected 26 stores, got {len(monitor.TARGET_STORES)}"
    assert len(monitor.STORE_DISPLAY_ORDER) == 26
    assert monitor.PRIMARY_BANK == "NBE"
    for new_k in ("el_hoda_tel", "rizkalla", "sharaf_dg", "al_sheikh", "elaraby", "cairo_cart", "ehab_center", "shamy_stores", "taha_game_shop", "xprs", "kimo_store"):
        assert new_k in monitor.TARGET_STORES, f"Missing audited store: {new_k}"
        assert new_k in dict(monitor.QNB_DISPLAY_ORDER)
    assert monitor.resolve_nbe_merchant_key("El-Hoda Tel") == "el_hoda_tel"
    assert monitor.resolve_nbe_merchant_key("Rizkalla") == "rizkalla"
    assert monitor.resolve_nbe_merchant_key("Sharaf DG") == "sharaf_dg"
    assert monitor.resolve_nbe_merchant_key("El Araby Group") == "elaraby"
    assert monitor.resolve_nbe_merchant_key("Ehab Group") is None  # headset/accessories only, no PS5 console
    assert monitor.resolve_nbe_merchant_key("Ehab Center") == "ehab_center"
    assert "enGeideaInstallments" in monitor.QNB_PDF_LABELS
    assert "nbe_installments_dir" in monitor.NBE_PORTAL_PAGES

    # Under 3,000 EGP/mo selector: standard fee plan under 3K succeeds when Triple Zero isn't available; Triple Zero wins if present
    eff_noon_24 = monitor.calculate_effective_monthly(45490.0, 24, 0.22)
    assert eff_noon_24 < 3000.0 and abs(eff_noon_24 - 2312.41) < 0.05
    best_fee_plan = monitor.choose_under_3k_plan(
        45490.0,
        [
            {"bank": "NBE", "tenure": 12, "fee_rate": 0.1495, "is_triple_zero": False},
            {"bank": "NBE", "tenure": 24, "fee_rate": 0.2616, "is_triple_zero": False},
            {"bank": "NBE", "tenure": 36, "fee_rate": 0.3540, "is_triple_zero": False},
        ],
    )
    assert best_fee_plan is not None and best_fee_plan["tenure"] == 24 and best_fee_plan["monthly"] < 3000.0
    tz_wins = monitor.choose_under_3k_plan(
        45490.0,
        [
            {"bank": "NBE", "tenure": 24, "fee_rate": 0.2616, "is_triple_zero": False},
            {"bank": "NBE", "tenure": 18, "fee_rate": 0.0, "is_triple_zero": True},
        ],
    )
    assert tz_wins is not None and tz_wins["is_triple_zero"] is True and tz_wins["tenure"] == 18

    # NBE appears BEFORE QNB in status output when nbe_enabled=True
    nbe_idx = nbe_msg_on.index("Active NBE 12/18/24M Offers Today:")
    qnb_idx = nbe_msg_on.index("Active QNB 18/24M Offers Today:")
    assert nbe_idx < qnb_idx, "NBE (Primary) must appear before QNB (Secondary)"
    assert "(NBE:" in nbe_msg_on and "| QNB:" in nbe_msg_on
    assert "Under 3,000 EGP/mo Options (NBE 50K Card + Cash in Alexandria):" in nbe_msg_on

    wk_32 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    ps1_32 = (Path(monitor.__file__).resolve().parent / "run_local_check.ps1").read_text(encoding="utf-8")
    assert "all 26 stores verified" in wk_32 and "all 26 stores and bank offers right now" in wk_32
    assert "NBE + QNB" in wk_32 and "NBE_STANDARD_COMMISSION_RATES" in wk_32
    assert "all 26 stores verified" in ps1_32 and '"taha_game_shop"' in ps1_32 and '"xprs"' in ps1_32 and '"kimo_store"' in ps1_32
    print("[PASS] Case 32: 24-store audit grid, NBE primary priority, Geidea/Installments portal & under-3K fee selector")

    # Case 33: V3.3 Disc-only enforcement, Alexandria store/channel guard & Amazon buybox isolation
    for bad_dig in (
        "PlayStation 5 (UAE Version) Console Digital Version",
        "PS5 Slim Digital 1TB",
        "بلايستيشن 5 بدون أقراص",
    ):
        assert monitor.is_valid_ps5_slim_disc_1tb(bad_dig) is False
        assert monitor.is_valid_ps5_slim_disc_1tb(bad_dig, is_verified_direct=True) is False
    assert monitor.is_valid_ps5_slim_disc_1tb("Sony PlayStation 5 Slim Disc 1TB (NO DIGITAL GAME CODE)") is True

    assert set(monitor.STORE_ALEXANDRIA_INFO.keys()) == set(monitor.TARGET_STORES.keys())
    for alex_k in ("btech", "games2egypt", "ehab_center", "shamy_stores", "taha_game_shop", "kimo_store"):
        assert monitor.is_offer_accessible_in_alexandria(alex_k, "Branches") is True
    for cairo_online_k in ("sharaf_dg", "al_sheikh", "games_world_eg", "xprs"):
        assert monitor.is_offer_accessible_in_alexandria(cairo_online_k, "Branches") is False
        assert monitor.is_offer_accessible_in_alexandria(cairo_online_k, "Online") is True
    assert monitor.is_offer_accessible_in_alexandria("el_hoda_tel", "Branches") is False
    assert monitor.is_offer_accessible_in_alexandria("el_hoda_tel", "Online") is False

    amz_trap_html = """
    <html><head><title>Sony PlayStation 5 Slim Console Disc, 1 TB</title></head>
    <body>
      <h1>Sony PlayStation 5 Slim Console Disc, 1 TB</h1>
      <div id="desktop_buybox">Delivering to Alexandria - See All Buying Options</div>
      <div id="sponsoredProductsCarousel">
        <span>Tornado Air Conditioner 2.25 HP</span>
        <span>EGP 45,300.00</span>
        <button>Add to Cart</button>
      </div>
    </body></html>
    """
    amz_soup = BeautifulSoup(amz_trap_html, "html.parser")
    amz_txt = amz_soup.get_text(" ", strip=True)
    assert monitor.extract_price_egp(amz_soup, amz_txt, [], store_key="amazon_eg") is None
    assert monitor.detect_in_stock("amazon_eg", amz_soup, amz_txt, []) is False
    wk_33 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "ALEXANDRIA_BRANCH_STORES" in wk_33 and "NO_ONLINE_NO_ALEX_STORES" in wk_33
    print("[PASS] Case 33: Disc-only digital rejection, Alexandria offer guard & Amazon buybox isolation")

    # Case 34: V3.4 NBE Month-1 upfront fee breakdown, credit limits, search PNG/Digital filter & Jarvis strategy rules
    bd = monitor.calculate_nbe_standard_breakdown(49510.0, 24)
    assert bd["monthly_installment_egp"] == 2063
    assert bd["upfront_fee_egp"] == 12952
    assert bd["min_limit_egp"] == 49510
    assert bd["comfortable_limit_egp"] == 62462
    assert bd["effective_avg_monthly_egp"] < 3000.0

    ok_png, _ = monitor._score_search_candidate(
        "Sony PlayStation 5 CD Edition",
        "https://elhodatell.com/wp-content/uploads/2025/09/Sony-PlayStation-5.png",
    )
    assert ok_png is False
    ok_dig_url, _ = monitor._score_search_candidate(
        "PlayStation 5 Digital Edition 825GB",
        "https://example.com/ps5-fat-digital-825gb",
    )
    assert ok_dig_url is False

    nbe_state_34 = copy.deepcopy(nbe_state_on)
    nbe_state_34["seen_stock"]["el_hoda_tel"] = {"price_egp": 44500.0, "in_stock": True}
    msg_34 = monitor.format_status_message(
        nbe_state_34, force_full=True, now=datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
    )
    assert "Month-1 fee" in msg_34
    std_section = msg_34.split("Under 3,000 EGP/mo Options", 1)[1]
    assert "El-Hoda Tel" not in std_section

    j_prompt_34 = monitor.build_jarvis_system_prompt(nbe_state_34)
    assert "El-Hoda Tel" not in j_prompt_34
    assert "Month-1 bill" in j_prompt_34 and "WAITING" in j_prompt_34
    assert "Slim Digital 825GB" in j_prompt_34

    wk_34 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "Month-1 fee" in wk_34

    dp_long_page = (
        "Home NBE Installments with Ahly Bank Card, No Interest - Dubai Phone "
        + ("Navigation Menu Links Terms Support " * 12)
        + "Pay in 6 months with Triple Zero - 0% interest, 0% down payment, and 0% fees. "
        + "Or pay over up to 24 months with 0% interest and 0% down payment. Period The offer is valid until December 31. "
        + ("Spacer words for long page layout checking " * 12)
        + "Important note One price for cash and installments. Administrative fees are applied and distributed across the monthly online installments."
    )
    dp_ctx = monitor.extract_nbe_context(dp_long_page)
    dp_ctx_parsed = monitor.parse_nbe_offer_text(
        dp_ctx, "dubai_phone", "Dubai Phone", "https://www.dubaiphone.net/en/nbe"
    )
    assert dp_ctx_parsed["qualifies_18_24"] is False
    assert dp_ctx_parsed["expiry"] == "2026-12-31"
    assert 6 in dp_ctx_parsed["non_qualifying_tenures"]
    print("[PASS] Case 34: NBE Month-1 upfront fee breakdown, credit limit rules, PNG/Digital search filter, long NBE context & wait strategy")

    # Case 35: V4.0 Option-1 split (50K NBE limit + cash down payment in Alexandria, 50/50 brother split)
    assert monitor.NBE_CREDIT_LIMIT_EGP == 50000.0
    nbe_12_ok = monitor.parse_nbe_offer_text(
        "2B 12 months installment with 0% interest, 0% admin fees, 0% down payment Credit Cards valid until end of December 2026",
        "2b_egypt",
        "2B Egypt",
        "https://2b.com.eg/en/bank-installment",
    )
    assert nbe_12_ok["tenures"] == [12] and nbe_12_ok["qualifies_18_24"] is True
    nbe_6_only = monitor.parse_nbe_offer_text(
        "Dubai Phone 6 months installment Triple Zero 0% interest 0% admin fees 0% down payment valid until end of December 2026",
        "dubai_phone",
        "Dubai Phone",
        "https://www.dubaiphone.net/en/nbe",
    )
    assert nbe_6_only["qualifies_18_24"] is False and 6 in nbe_6_only["non_qualifying_tenures"]

    assert monitor.is_nbe_split_eligible_store("games2egypt", 52899.0) is True
    assert monitor.is_nbe_split_eligible_store("btech", 55444.0) is True
    assert monitor.is_nbe_split_eligible_store("amazon_eg", 48555.0) is True
    assert monitor.is_nbe_split_eligible_store("noon_eg", 53000.0) is False
    assert monitor.is_nbe_split_eligible_store("amazon_eg", 54000.0) is False
    assert monitor.is_nbe_split_eligible_store("sharaf_dg", 51000.0) is False
    assert monitor.is_nbe_split_eligible_store("el_hoda_tel", 44500.0) is False

    split_bd = monitor.calculate_nbe_split_breakdown(52899.0, 24)
    assert split_bd["cash_down_payment_egp"] == 2899
    assert split_bd["financed_egp"] == 50000
    assert split_bd["monthly_total_egp"] == 2083
    assert split_bd["monthly_per_person_egp"] == 1042
    assert split_bd["upfront_fee_egp"] == 13080
    assert split_bd["total_paid_egp"] == 65979
    assert split_bd["effective_avg_monthly_egp"] < 3000.0

    assert monitor.choose_nbe_split_tenure(52899.0, [18]) == (18, 2777.78, 2899)
    assert monitor.choose_nbe_split_tenure(52899.0, [12]) is None
    assert monitor.choose_nbe_split_tenure(35000.0, [12]) == (12, 2916.67, 0)

    nbe_state_35 = copy.deepcopy(nbe_state_on)
    nbe_state_35["seen_stock"]["games2egypt"] = {"price_egp": 52899.0, "in_stock": True, "edition": "slim_disc_1tb"}
    nbe_state_35["seen_stock"]["noon_eg"] = {"price_egp": 53000.0, "in_stock": True, "edition": "slim_disc_1tb"}
    nbe_state_35["seen_stock"]["amazon_eg"] = {"price_egp": 54000.0, "in_stock": True, "edition": "slim_disc_1tb"}
    msg_35 = monitor.format_status_message(
        nbe_state_35, force_full=True, now=datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
    )
    assert "cash + 50K NBE" in msg_35
    std_35 = msg_35.split("Under 3,000 EGP/mo Options", 1)[1]
    assert "Games2Egypt" in std_35
    assert "Amazon Egypt" not in std_35 and "Noon Egypt" not in std_35

    wk_35 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "NBE_CREDIT_LIMIT_EGP" in wk_35 and "Active NBE 12/18/24M Offers Today:" in wk_35
    print("[PASS] Case 35: 50K NBE limit, cash down payment in Alexandria, 50/50 split & tenure threshold checks")

    # Case 36: V4.0 Live Deal Overhaul (NBE-only, 50K limit, Slim Disc 1TB + Slim Digital 825GB, silent background execution)
    cfg_36 = monitor.json.loads((Path(monitor.__file__).resolve().parent / "monitor_config.json").read_text(encoding="utf-8"))
    assert cfg_36.get("enable_nbe_monitoring") is True and cfg_36.get("enable_qnb_monitoring") is False
    assert monitor.is_qnb_enabled() is False

    assert monitor.classify_ps5_target_model("Sony PlayStation 5 Slim Console Disc Edition 1TB") == "slim_disc_1tb"
    assert monitor.classify_ps5_target_model("Sony PlayStation 5 Slim Digital Edition 825GB CFI-2100B") == "slim_digital_825gb"
    assert monitor.classify_ps5_target_model("PlayStation 5 Console 825GB Digital Edition") is None
    assert monitor.classify_ps5_target_model("PlayStation 5 Slim Digital Edition 1TB") is None
    assert monitor.classify_ps5_target_model("PlayStation 5 Pro 2TB Console") is None
    assert monitor.classify_ps5_target_model("Used PS5 Slim Digital 825GB Open Box") is None
    ok_slim_dig, _ = monitor._score_search_candidate(
        "Sony PlayStation 5 Slim Digital Edition 825GB",
        "https://www.games2egypt.com/Product/44282/sony-playstation-5-slim-console-digital-edition-825-gb-1y-warranty",
    )
    assert ok_slim_dig is True

    nbe_only_36 = copy.deepcopy(nbe_state_35)
    nbe_only_36["qnb_enabled"] = False
    nbe_only_36["seen_offers"]["qnb_dec_2026_18_24m"] = ["dubai_phone:2026-12-31:24"]
    nbe_only_36["seen_stock"]["btech"] = {"price_egp": 48555.0, "in_stock": True, "edition": "slim_digital_825gb"}
    msg_36 = monitor.format_status_message(
        nbe_only_36, force_full=True, now=datetime(2026, 12, 1, 18, 0, tzinfo=timezone.utc)
    )
    assert "Current PS5 &amp; NBE Status (Alexandria)" in msg_36
    assert "QNB" not in msg_36
    assert "[Slim Digital 825GB]" in msg_36 and "[Slim Disc 1TB]" in msg_36
    assert "0 cash + 50K NBE" in msg_36 and "2,899 cash + 50K NBE" in msg_36

    j_prompt_36 = monitor.build_jarvis_system_prompt(nbe_only_36)
    assert "50,000 EGP" in j_prompt_36 and "5 to 6 days" in j_prompt_36
    assert "Slim Disc" in j_prompt_36 and "Slim Digital 825GB" in j_prompt_36
    assert "Active December QNB" not in j_prompt_36 and "checking QNB" not in j_prompt_36

    base_36 = Path(monitor.__file__).resolve().parent
    assert "shell.Run cmd, 0, False" in (REPO_DIR / "run_silent.vbs").read_text(encoding="utf-8")
    assert "CreateNoWindow" in (base_36 / "run_local_check.ps1").read_text(encoding="utf-8")
    assert "powershell.exe" not in (base_36 / "retry_if_interrupted.ps1").read_text(encoding="utf-8")
    assert (base_36 / "make_tasks_silent.bat").exists() and (base_36 / "make_tasks_silent.ps1").exists()
    assert "NBE_CREDIT_LIMIT_EGP = 50000" in wk_35 and "qnb_enabled" in wk_35
    print("[PASS] Case 36: V4.0 NBE-only, 50K limit, Slim Disc 1TB + Slim Digital 825GB & silent background checks")

    # Case 37: V4.1 Two-direction NBE focus (Dir 1 >50K physical Alex, Dir 2 <=50K online/Alex, NBE partners prioritized)
    for p_key in (
        "btech",
        "dubai_phone",
        "2b_egypt",
        "dream_2000",
        "raya",
        "cairo_sales",
        "raneen",
        "miami_center",
        "rizkalla",
        "amazon_eg",
        "noon_eg",
        "games_world_eg",
        "sharaf_dg",
        "elghazawy",
        "xprs",
    ):
        assert monitor.is_nbe_partner_store(p_key) is True, f"Expected NBE partner: {p_key}"
    for non_p_key in ("al_sheikh", "cairo_cart", "vodafone_egypt", "elaraby", "ehab_center", "shamy_stores", "taha_game_shop", "games2egypt", "carrefour_eg", "kimo_store"):
        assert monitor.is_nbe_partner_store(non_p_key) is False, f"Expected non-NBE partner: {non_p_key}"

    assert monitor.classify_nbe_buy_direction("btech", 55440.0) == "direction_1_physical_alex"
    assert monitor.classify_nbe_buy_direction("games2egypt", 52899.0) == "direction_1_physical_alex"
    assert monitor.classify_nbe_buy_direction("amazon_eg", 54000.0) is None
    assert monitor.classify_nbe_buy_direction("noon_eg", 53000.0) is None
    assert monitor.classify_nbe_buy_direction("amazon_eg", 48000.0) == "direction_2_card_only"
    assert monitor.classify_nbe_buy_direction("games_world_eg", 46000.0) == "direction_2_card_only"
    assert monitor.classify_nbe_buy_direction("btech", 48555.0) == "direction_2_card_only"
    assert monitor.classify_nbe_buy_direction("el_hoda_tel", 44500.0) is None

    s37 = copy.deepcopy(nbe_only_36)
    s37["seen_stock"]["btech"] = {
        "price_egp": 55440.0,
        "in_stock": True,
        "edition": "slim_disc_1tb",
        "url": "https://btech.com/disc",
    }
    s37["seen_stock"]["games2egypt"] = {
        "price_egp": 47899.0,
        "in_stock": True,
        "edition": "slim_digital_825gb",
        "url": "https://games2egypt.com/dig",
        "models": {
            "slim_digital_825gb": {"price_egp": 47899.0, "in_stock": True, "url": "https://games2egypt.com/dig"},
            "slim_disc_1tb": {"price_egp": 52899.0, "in_stock": True, "url": "https://games2egypt.com/disc"},
        },
    }
    s37["seen_stock"]["noon_eg"] = {
        "price_egp": 49000.0,
        "in_stock": True,
        "edition": "slim_digital_825gb",
        "url": "https://noon.com/dig",
    }
    s37["seen_stock"]["al_sheikh"] = {
        "price_egp": 46000.0,
        "in_stock": True,
        "edition": "slim_digital_825gb",
        "url": "https://alsheikhstores.com/dig",
    }
    s37["seen_stock"]["amazon_eg"] = {
        "price_egp": 54000.0,
        "in_stock": True,
        "edition": "slim_disc_1tb",
        "url": "https://amazon.eg/disc",
    }
    msg_37 = monitor.format_status_message(s37, force_full=True, now=datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc))
    assert "Direction 2 — 50,000 EGP or Less" in msg_37
    assert "Direction 1 — Over 50,000 EGP" in msg_37
    dir2_sec = msg_37.split("Direction 2 — 50,000 EGP or Less", 1)[1].split("Direction 1 — Over 50,000 EGP", 1)[0]
    dir1_sec = msg_37.split("Direction 1 — Over 50,000 EGP", 1)[1]
    assert "Noon Egypt [Slim Digital 825GB] [NBE Partner]" in dir2_sec
    assert dir2_sec.index("Noon Egypt") < dir2_sec.index("Al Sheikh Stores")
    assert "B.TECH [Slim Disc 1TB] [NBE Partner]" in dir1_sec
    assert "Total 68,520 EGP" in dir1_sec and "Total 65,979 EGP" in dir1_sec
    assert dir1_sec.index("B.TECH") < dir1_sec.index("Games2Egypt")
    assert "Amazon Egypt" not in dir1_sec

    jp_37 = monitor.build_jarvis_system_prompt(s37)
    assert "Direction 1" in jp_37 and "Direction 2" in jp_37 and "[NBE Partner]" in jp_37

    wk_37 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "NBE_PARTNER_STORES" in wk_37 and "Direction 1 — Over" in wk_37 and "Direction 2 —" in wk_37 and "= Total " in wk_37
    print("[PASS] Case 37: Two-direction NBE routing (Dir 1 >50K physical Alex, Dir 2 <=50K online/Alex, NBE partner priority)")

    # Case 38: V4.3 Digital 825GB primary focus & Disc 1TB secondary steal threshold (<=2,000 EGP above Digital)
    assert monitor.is_disc_steal(49500.0, 47899.0) is True
    assert monitor.is_disc_steal(49899.0, 47899.0) is True
    assert monitor.is_disc_steal(52899.0, 47899.0) is False

    s38 = copy.deepcopy(s37)
    # Normal-gap Disc at NBE Partner B.TECH (55,440) vs Digital at B.TECH (57,333) -> Digital ranks BEFORE normal Disc in Dir 1
    s38["seen_stock"]["btech"] = {
        "price_egp": 57333.0,
        "in_stock": True,
        "edition": "slim_digital_825gb",
        "url": "https://btech.com/dig",
        "models": {
            "slim_digital_825gb": {"price_egp": 57333.0, "in_stock": True, "url": "https://btech.com/dig"},
            "slim_disc_1tb": {"price_egp": 55440.0, "in_stock": True, "url": "https://btech.com/disc"},
        },
    }
    # Rare steal Disc at Games2Egypt (47,800 vs best eligible Digital 46,000 -> +1,800 EGP <= 2,000)
    s38["seen_stock"]["games2egypt"] = {
        "price_egp": 47899.0,
        "in_stock": True,
        "edition": "slim_digital_825gb",
        "url": "https://games2egypt.com/dig",
        "models": {
            "slim_digital_825gb": {"price_egp": 47899.0, "in_stock": True, "url": "https://games2egypt.com/dig"},
            "slim_disc_1tb": {"price_egp": 47800.0, "in_stock": True, "url": "https://games2egypt.com/disc"},
        },
    }
    s38["seen_stock"].pop("noon_eg", None)
    msg_38 = monitor.format_status_message(s38, force_full=True, now=datetime(2026, 12, 10, 13, 0, tzinfo=timezone.utc))
    dir2_38 = msg_38.split("Direction 2 — 50,000 EGP or Less", 1)[1].split("Direction 1 — Over 50,000 EGP", 1)[0]
    assert "DISC STEAL!" in dir2_38
    dir1_38 = msg_38.split("Direction 1 — Over 50,000 EGP", 1)[1]
    assert "(Secondary — Disc)" in dir1_38
    assert dir1_38.index("Slim Digital 825GB") < dir1_38.index("Slim Disc 1TB")

    jp_38 = monitor.build_jarvis_system_prompt(s38)
    assert "PRIMARY TARGET" in jp_38 and "SECONDARY TARGET" in jp_38 and "rare steal" in jp_38
    assert "DISC_STEAL_MAX_DIFF_EGP" in wk_37 or "DISC_STEAL_MAX_DIFF_EGP" in (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    wk_38 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "DISC_STEAL_MAX_DIFF_EGP" in wk_38 and "DISC STEAL!" in wk_38 and "(Secondary — Disc)" in wk_38
    print("[PASS] Case 38: Digital 825GB primary priority & Disc 1TB secondary/steal detection")

    # Case 39: V4.4 2-Controller bundle detection & steal highlighting (both Digital & Disc)
    assert monitor.has_two_controllers("Sony PlayStation 5 Slim Digital Edition 825GB With 2 Controllers") is True
    assert monitor.has_two_controllers("PlayStation 5 Slim Disc Console With Extra DualSense Wireless Controller") is True
    assert monitor.has_two_controllers("PlayStation 5 Slim Digital 825GB DualSense Double Pack") is True
    assert monitor.has_two_controllers("بلايستيشن 5 سليم 825 جيجا مع 2 ذراع") is True
    assert monitor.has_two_controllers("Sony PlayStation 5 Slim Console (Disc Edition) - 1TB") is False
    assert monitor.has_two_controllers("DualSense Charging Station for 2 Controllers") is False

    assert monitor.classify_ps5_target_model("Sony PlayStation 5 Slim Digital Edition 825GB With 2 Controllers") == "slim_digital_825gb_2c"
    assert monitor.classify_ps5_target_model("Sony PlayStation 5 Slim Console Disc Edition 1TB + Extra Controller") == "slim_disc_1tb_2c"
    assert monitor.classify_ps5_target_model("Sony PlayStation 5 Slim Digital Edition 825GB") == "slim_digital_825gb"
    assert monitor.classify_ps5_target_model("Sony PlayStation 5 Slim Console Disc Edition 1TB") == "slim_disc_1tb"

    assert monitor.is_bundle_steal(49500.0, 46000.0, is_disc=False) is True
    assert monitor.is_bundle_steal(54000.0, 46000.0, is_disc=False) is False
    assert monitor.is_bundle_steal(51000.0, 46000.0, is_disc=True) is True

    s39 = copy.deepcopy(s38)
    s39["seen_stock"]["2b_egypt"] = {
        "price_egp": 49500.0,
        "in_stock": True,
        "edition": "slim_digital_825gb_2c",
        "url": "https://2b.com.eg/ps5-dig-2c",
    }
    msg_39 = monitor.format_status_message(s39, force_full=True, now=datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc))
    dir2_39 = msg_39.split("Direction 2 — 50,000 EGP or Less", 1)[1].split("Direction 1 — Over 50,000 EGP", 1)[0]
    assert "Slim Digital 825GB + 2 Controllers" in dir2_39
    assert "2-CONTROLLER STEAL!" in dir2_39

    wk_39 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    assert "slim_digital_825gb_2c" in wk_39 and "BUNDLE_STEAL_MAX_EXTRA_EGP" in wk_39 and "2-CONTROLLER STEAL!" in wk_39
    print("[PASS] Case 39: 2-controller PS5 bundle detection & steal highlighting")

    # Case 40: V4.5 Shamy Stores (Store #23, 4 Alexandria branches) via Shopify suggest.json
    shamy_cfg = monitor.TARGET_STORES["shamy_stores"]
    assert shamy_cfg.get("shopify_suggest_only") is True
    assert monitor.STORE_ALEXANDRIA_INFO["shamy_stores"]["has_alexandria_branch"] is True
    assert monitor.STORE_ALEXANDRIA_INFO["shamy_stores"]["nbe_partner"] is False
    assert monitor.is_offer_accessible_in_alexandria("shamy_stores", "Branches") is True
    assert monitor.classify_nbe_buy_direction("shamy_stores", 50990.0) == "direction_1_physical_alex"

    mock_shopify_payload = {
        "resources": {
            "results": {
                "products": [
                    {
                        "title": "PlayStation 5 Slim Matte 825GB – Digital Edition 1 Year Warranty",
                        "url": "/products/ps5-slim-digital-825gb?_pos=1&_psq=playstation+5+slim&_ss=e&_v=1.0",
                        "price": "50990.00",
                        "available": True,
                    },
                    {
                        "title": "PlayStation 5 Slim – Disc Edition (Matte) 1Y Warranty",
                        "url": "/products/ps5-slim-disc-matte-1y-warranty?_pos=2",
                        "price": "56990.00",
                        "available": True,
                    },
                    {
                        "title": "Disc Drive for PS5 Digital Edition Consoles",
                        "url": "/products/disc-drive-for-ps5",
                        "price": "8490.00",
                        "available": True,
                    },
                    {
                        "title": "PlayStation 5 Pro Console 2TB",
                        "url": "/products/ps5-pro-2tb",
                        "price": "79990.00",
                        "available": True,
                    },
                    {
                        "title": "EA Sports FC 26 - PS5",
                        "url": "/products/fc-26-ps5",
                        "price": "3200.00",
                        "available": True,
                    },
                ]
            }
        }
    }
    shamy_res = monitor.parse_shopify_suggest_products(
        mock_shopify_payload,
        store_key="shamy_stores",
        store_name="Shamy Stores",
        base_url="https://shamystores.com",
        direct_urls=(shamy_cfg["direct_digital_url"], shamy_cfg["direct_url"]),
    )
    assert shamy_res["in_stock"] is True and shamy_res["valid_model"] is True
    assert shamy_res["edition"] == "slim_digital_825gb"
    assert shamy_res["price_egp"] == 50990.0
    assert shamy_res["url"] == "https://shamystores.com/products/ps5-slim-digital-825gb"
    assert "models" in shamy_res and len(shamy_res["models"]) == 2
    assert shamy_res["models"]["slim_disc_1tb"]["price_egp"] == 56990.0
    assert '"shamy_stores"' in wk_32 and "Shamy Stores" in wk_32 and '"shamy_stores"' in ps1_32
    print("[PASS] Case 40: Shamy Stores Shopify JSON extraction, filtering & 24-store integration")

    # Case 41: V4.6 Taha Game Shop (Store #24, 3 Alexandria branches) via WooCommerce Store API
    taha_cfg = monitor.TARGET_STORES["taha_game_shop"]
    assert taha_cfg.get("wc_store_api_only") is True
    assert monitor.STORE_ALEXANDRIA_INFO["taha_game_shop"]["has_alexandria_branch"] is True
    assert monitor.STORE_ALEXANDRIA_INFO["taha_game_shop"]["nbe_partner"] is False
    assert monitor.is_offer_accessible_in_alexandria("taha_game_shop", "Branches") is True
    assert monitor.classify_nbe_buy_direction("taha_game_shop", 47000.0) == "direction_2_card_only"

    mock_wc_products = [
        {
            "id": 17109,
            "name": "PlayStation 5 Slim Console Digital Edition EA SPORTS FC 26 Bundle 825GB 3 Months Warranty",
            "permalink": "https://tahagame.com/product/playstation-5-slim-console-digital-edition-ea-sports-fc-26-bundle-3-months-warranty/",
            "prices": {"price": "47000", "currency_minor_unit": 0},
            "is_in_stock": True,
        },
        {
            "id": 17172,
            "name": "PlayStation 5 Slim Console Digital Edition 825GB 3 Months Warranty",
            "permalink": "https://tahagame.com/product/playstation-5-slim-console-digital-edition-825gb-3-months-warranty/",
            "prices": {"price": "47000", "currency_minor_unit": 0},
            "is_in_stock": True,
        },
        {
            "id": 12604,
            "name": "PlayStation 5 Slim Console Disc Edition 3 Months Warranty",
            "permalink": "https://tahagame.com/product/playstation-5-slim-console-1-year-warranty-ibs/",
            "prices": {"price": "51800", "currency_minor_unit": 0},
            "is_in_stock": True,
        },
        {
            "id": 15937,
            "name": "PlayStation 5 Slim Console Disc USED",
            "permalink": "https://tahagame.com/product/playstation-5-slim-console-disc-used/",
            "prices": {"price": "42000", "currency_minor_unit": 0},
            "is_in_stock": True,
        },
        {
            "id": 99999,
            "name": "Custom Faceplate PS5 Slim Console",
            "permalink": "https://tahagame.com/product/faceplate/",
            "prices": {"price": "1800", "currency_minor_unit": 0},
            "is_in_stock": True,
        },
        {
            "id": 88888,
            "name": "PlayStation 5 Pro Console 2TB",
            "permalink": "https://tahagame.com/product/ps5-pro-2tb/",
            "prices": {"price": "79990", "currency_minor_unit": 0},
            "is_in_stock": True,
        },
    ]
    taha_res = monitor.parse_wc_store_products(
        mock_wc_products,
        store_key="taha_game_shop",
        store_name="Taha Game Shop",
        direct_urls=(taha_cfg["direct_digital_url"], taha_cfg["direct_url"]),
        fallback_url=taha_cfg["direct_digital_url"],
    )
    assert taha_res["in_stock"] is True and taha_res["valid_model"] is True
    assert taha_res["edition"] == "slim_digital_825gb"
    assert taha_res["price_egp"] == 47000.0
    assert taha_res["url"] == taha_cfg["direct_digital_url"]
    assert "models" in taha_res and len(taha_res["models"]) == 2
    assert taha_res["models"]["slim_disc_1tb"]["price_egp"] == 51800.0
    assert '"taha_game_shop"' in wk_32 and "Taha Game Shop" in wk_32 and '"taha_game_shop"' in ps1_32
    print("[PASS] Case 41: Taha Game Shop WooCommerce JSON extraction, filtering & 24-store integration")

    # Case 42: Secret redaction in exceptions, Gemini header auth & atomic state.json writes
    redacted_tg = monitor._sanitize_exception_text(
        "HTTPSConnectionPool: Max retries exceeded for /bot987654:AAFakeSecretTokenXYZ/sendMessage"
    )
    assert "987654:AAFakeSecretTokenXYZ" not in redacted_tg and "bot<REDACTED>" in redacted_tg
    redacted_url = monitor._sanitize_exception_text(
        "GET https://api.callmebot.com/start.php?user=@secret_handle&text=hi&key=AIzaFakeKey12345"
    )
    assert "@secret_handle" not in redacted_url and "AIzaFakeKey12345" not in redacted_url
    assert "user=<REDACTED>" in redacted_url and "key=<REDACTED>" in redacted_url

    orig_gem_key = os.environ.get("GEMINI_API_KEY")
    orig_post_42 = monitor.requests.post
    captured_ocr_call: dict = {}
    try:
        os.environ["GEMINI_API_KEY"] = "AIzaTestHeaderKey999"

        def _mock_ocr_post(url, **kwargs):
            captured_ocr_call["url"] = url
            captured_ocr_call["params"] = kwargs.get("params")
            captured_ocr_call["headers"] = kwargs.get("headers")

            class _Resp42:
                status_code = 200

                @staticmethod
                def json():
                    return {"candidates": [{"content": {"parts": [{"text": "OCR OK"}]}}]}

            return _Resp42()

        monitor.requests.post = _mock_ocr_post
        ocr_out = monitor._ocr_pdf_with_gemini(b"%PDF-1.7\n" + (b"X" * 11000), label="test.pdf")
        assert ocr_out == "OCR OK"
        assert captured_ocr_call["params"] is None
        assert captured_ocr_call["headers"] == {"x-goog-api-key": "AIzaTestHeaderKey999"}
        assert "AIzaTestHeaderKey999" not in captured_ocr_call["url"]
    finally:
        monitor.requests.post = orig_post_42
        if orig_gem_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = orig_gem_key

    orig_state_file = monitor.STATE_FILE
    orig_replace = monitor.os.replace
    with tempfile.TemporaryDirectory() as tmpdir_42:
        tmp_state_path = Path(tmpdir_42) / "state.json"
        monitor.STATE_FILE = tmp_state_path
        try:
            monitor.save_state({"ok": True, "count": 1})
            assert monitor.json.loads(tmp_state_path.read_text(encoding="utf-8")) == {"ok": True, "count": 1}
            assert list(Path(tmpdir_42).glob("state.json.tmp.*")) == []

            def _boom_replace(src, dst):
                raise OSError("simulated rename failure")

            monitor.os.replace = _boom_replace
            try:
                monitor.save_state({"ok": False, "count": 2})
                raise AssertionError("Expected OSError from simulated replace failure")
            except OSError:
                pass
            assert monitor.json.loads(tmp_state_path.read_text(encoding="utf-8")) == {"ok": True, "count": 1}
            assert list(Path(tmpdir_42).glob("state.json.tmp.*")) == []
        finally:
            monitor.os.replace = orig_replace
            monitor.STATE_FILE = orig_state_file

    print("[PASS] Case 42: Exception URL secret redaction, Gemini header auth & atomic state.json writes")

    # Case 43: XPRS (Store #25, NBE partner online) & Kimo Store (Store #26, Alexandria branch) via Shopify suggest.json
    xprs_cfg = monitor.TARGET_STORES["xprs"]
    assert xprs_cfg.get("shopify_suggest_only") is True
    assert monitor.STORE_ALEXANDRIA_INFO["xprs"]["has_alexandria_branch"] is False
    assert monitor.STORE_ALEXANDRIA_INFO["xprs"]["nbe_partner"] is True
    assert monitor.resolve_nbe_merchant_key("XPRS") == "xprs"
    assert monitor.classify_nbe_buy_direction("xprs", 50555.0) is None
    assert monitor.classify_nbe_buy_direction("xprs", 49555.0) == "direction_2_card_only"

    mock_xprs_payload = {
        "resources": {
            "results": {
                "products": [
                    {
                        "title": "Sony PlayStation 5 Slim Digital Edition - 1 Year Warranty",
                        "url": "/products/sony-playstation-5-slim-digital-edition-1year-warranty?_pos=1",
                        "price": "50555.00",
                        "available": True,
                    },
                    {
                        "title": "Sony PlayStation 5 Slim Standard Edition - 1 Year Warranty",
                        "url": "/products/sony-ps5-slim-standard-edition-1-year-warranty?_pos=2",
                        "price": "58999.00",
                        "available": True,
                    },
                    {
                        "title": "Sony DualSense wireless controller for PS5",
                        "url": "/products/sony-dualsense-wireless-controller-for-ps5",
                        "price": "4499.00",
                        "available": True,
                    },
                ]
            }
        }
    }
    xprs_res = monitor.parse_shopify_suggest_products(
        mock_xprs_payload,
        store_key="xprs",
        store_name="XPRS",
        base_url="https://myxprs.com",
        direct_urls=(xprs_cfg["direct_digital_url"], xprs_cfg["direct_url"]),
    )
    assert xprs_res["in_stock"] is True and xprs_res["valid_model"] is True
    assert xprs_res["edition"] == "slim_digital_825gb" and xprs_res["price_egp"] == 50555.0
    assert xprs_res["models"]["slim_disc_1tb"]["price_egp"] == 58999.0

    kimo_cfg = monitor.TARGET_STORES["kimo_store"]
    assert kimo_cfg.get("shopify_suggest_only") is True
    assert monitor.STORE_ALEXANDRIA_INFO["kimo_store"]["has_alexandria_branch"] is True
    assert monitor.STORE_ALEXANDRIA_INFO["kimo_store"]["nbe_partner"] is False
    assert monitor.resolve_nbe_merchant_key("Kimo Store") == "kimo_store"
    assert monitor.classify_nbe_buy_direction("kimo_store", 52000.0) == "direction_1_physical_alex"

    mock_kimo_payload = {
        "resources": {
            "results": {
                "products": [
                    {
                        "title": "Sony PlayStation 5 Console (Digital Edition) 825GB SSD (Open Box) (1 Month Warranty)",
                        "url": "/products/sony-playstation-5-console-digital-edition-825gb-ssd-open-box-1-month-warranty",
                        "price": "33999.00",
                        "available": True,
                    },
                    {
                        "title": "Sony PlayStation 5 Console CFI-2116 (Slim & Standard Edition) 1TB SSD",
                        "url": "/products/sony-playstation-5-console-cfi-2116-slim-edition-1tb-ssd-6-months",
                        "price": "40444.00",
                        "available": False,
                    },
                ]
            }
        }
    }
    kimo_res = monitor.parse_shopify_suggest_products(
        mock_kimo_payload,
        store_key="kimo_store",
        store_name="Kimo Store",
        base_url="https://kimostore.net",
        direct_urls=(kimo_cfg["direct_digital_url"], kimo_cfg["direct_url"]),
    )
    assert kimo_res["in_stock"] is False and kimo_res["valid_model"] is True
    assert kimo_res["edition"] == "slim_disc_1tb" and kimo_res["price_egp"] == 40444.0
    assert '"xprs"' in wk_32 and '"kimo_store"' in wk_32
    assert '"xprs"' in ps1_32 and '"kimo_store"' in ps1_32
    print("[PASS] Case 43: XPRS & Kimo Store Shopify JSON extraction, filtering & 26-store integration")

    # Case 44: Optional CallMeBot WhatsApp urgent alert mirroring, formatting, redaction & safe no-op
    assert monitor.normalize_whatsapp_phone("+20 100-123-4567") == "201001234567"
    wa_formatted = monitor.html_to_whatsapp_text(
        '<b>Deal</b> <i>Live</i> &amp; <a href="https://example.com/ps5">Buy Now</a>'
    )
    assert wa_formatted == "*Deal* _Live_ & Buy Now (https://example.com/ps5)", f"Got: {wa_formatted}"
    wa_same_link = monitor.html_to_whatsapp_text('<a href="https://example.com/ps5">https://example.com/ps5</a>')
    assert wa_same_link == "https://example.com/ps5"
    wa_long = monitor.html_to_whatsapp_text("<b>Alert:</b> " + ("X" * 1500), max_len=200)
    assert len(wa_long) <= 200 and wa_long.endswith("(Full details on Telegram)")
    wa_url = monitor.build_whatsapp_callmebot_url("+20 100-123-4567", "987654", "<b>Deal</b> Live")
    assert wa_url.startswith("https://api.callmebot.com/whatsapp.php?")
    assert "phone=201001234567" in wa_url and "apikey=987654" in wa_url and "text=%2ADeal%2A+Live" in wa_url
    redacted_wa = monitor._sanitize_exception_text(
        "GET https://api.callmebot.com/whatsapp.php?phone=201001234567&text=hi&apikey=987654"
    )
    assert "201001234567" not in redacted_wa and "987654" not in redacted_wa
    assert "phone=<REDACTED>" in redacted_wa and "apikey=<REDACTED>" in redacted_wa

    orig_wa_phone_44 = monitor.os.environ.pop("WHATSAPP_PHONE", None)
    orig_wa_key_44 = monitor.os.environ.pop("WHATSAPP_APIKEY", None)
    meta_keys_44 = (
        "META_WA_TOKEN",
        "META_WA_PHONE_NUMBER_ID",
        "META_WA_TO",
        "META_WA_TEMPLATE",
        "META_WA_TEMPLATE_LANG",
        "META_WA_API_VERSION",
    )
    saved_meta_44 = {k: monitor.os.environ.pop(k, None) for k in meta_keys_44}
    try:
        assert monitor.send_whatsapp_alert("<b>Test</b>") is False
        assert monitor.is_whatsapp_configured() is False
    finally:
        if orig_wa_phone_44 is not None:
            monitor.os.environ["WHATSAPP_PHONE"] = orig_wa_phone_44
        if orig_wa_key_44 is not None:
            monitor.os.environ["WHATSAPP_APIKEY"] = orig_wa_key_44
        for k, v in saved_meta_44.items():
            if v is not None:
                monitor.os.environ[k] = v
    print("[PASS] Case 44: CallMeBot WhatsApp mirroring, HTML formatting, redaction & safe no-op")

    # Case 45: Official Meta WhatsApp Cloud API formatting, Error 132018 sanitizer, Bearer redaction & config precedence
    h45, d45 = monitor.format_meta_wa_template_params("<b>BIG DROP</b>\nStore: XPRS\t\tPrice:    48,555 EGP\nLine 3")
    for part45 in (h45, d45):
        assert "\n" not in part45 and "\r" not in part45 and "\t" not in part45 and "    " not in part45
    assert h45 == "BIG DROP" and "Store: XPRS" in d45 and "Line 3" in d45

    payload45 = monitor.build_meta_whatsapp_payload("+20 10 18086518", "<b>Deal</b>\nXPRS 48,555 EGP")
    assert payload45["messaging_product"] == "whatsapp"
    assert payload45["to"] == "201018086518"
    assert payload45["type"] == "template"
    params45 = payload45["template"]["components"][0]["parameters"]
    assert len(params45) == 2 and params45[0]["text"] == "Deal" and params45[1]["text"] == "XPRS 48,555 EGP"

    redacted_meta45 = monitor._sanitize_exception_text("Authorization: Bearer EAA1234567890abcdefghijklmno")
    assert "EAA1234567890" not in redacted_meta45 and "<REDACTED>" in redacted_meta45

    saved_all_45 = {
        k: monitor.os.environ.pop(k, None)
        for k in ("WHATSAPP_PHONE", "WHATSAPP_APIKEY", "META_WA_TOKEN", "META_WA_PHONE_NUMBER_ID", "META_WA_TO")
    }
    try:
        assert monitor.is_whatsapp_configured() is False
        monitor.os.environ["META_WA_TOKEN"] = "EAAtesttoken123456789012345"
        monitor.os.environ["META_WA_PHONE_NUMBER_ID"] = "1619025957961099"
        monitor.os.environ["META_WA_TO"] = "+20 10 18086518"
        assert monitor.is_meta_whatsapp_configured() is True
        assert monitor.is_whatsapp_configured() is True
        monitor.os.environ.pop("META_WA_TOKEN", None)
        monitor.os.environ.pop("META_WA_PHONE_NUMBER_ID", None)
        monitor.os.environ.pop("META_WA_TO", None)
        monitor.os.environ["WHATSAPP_PHONE"] = "201001234567"
        monitor.os.environ["WHATSAPP_APIKEY"] = "123456"
        assert monitor.is_meta_whatsapp_configured() is False
        assert monitor.is_whatsapp_configured() is True
    finally:
        for k in ("WHATSAPP_PHONE", "WHATSAPP_APIKEY", "META_WA_TOKEN", "META_WA_PHONE_NUMBER_ID", "META_WA_TO"):
            monitor.os.environ.pop(k, None)
            if saved_all_45[k] is not None:
                monitor.os.environ[k] = saved_all_45[k]
    print("[PASS] Case 45: Official Meta WhatsApp payload, Error 132018 sanitizer & token redaction")

    # Case 46: WhatsApp-first automatic update routing with Telegram safety fallback only on failure
    orig_is_wa_46 = monitor.is_whatsapp_configured
    orig_send_wa_46 = monitor.send_whatsapp_alert
    orig_send_tg_46 = monitor.send_telegram_message
    calls_46: list[str] = []
    try:
        # 1. WhatsApp configured & succeeds -> Telegram is NOT called
        calls_46.clear()
        monitor.is_whatsapp_configured = lambda: True
        monitor.send_whatsapp_alert = lambda msg, timeout=15: (calls_46.append("wa_ok") or True)
        monitor.send_telegram_message = lambda msg, with_buttons=False: (calls_46.append("tg") or True)
        assert monitor.send_update_notification("<b>Update</b>") is True
        assert calls_46 == ["wa_ok"], f"Unexpected calls: {calls_46}"

        # 2. WhatsApp configured & fails -> falls back to Telegram
        calls_46.clear()
        monitor.send_whatsapp_alert = lambda msg, timeout=15: (calls_46.append("wa_fail") or False)
        assert monitor.send_update_notification("<b>Update</b>") is True
        assert calls_46 == ["wa_fail", "tg"], f"Unexpected calls: {calls_46}"

        # 3. WhatsApp not configured -> goes straight to Telegram
        calls_46.clear()
        monitor.is_whatsapp_configured = lambda: False
        assert monitor.send_update_notification("<b>Update</b>") is True
        assert calls_46 == ["tg"], f"Unexpected calls: {calls_46}"
    finally:
        monitor.is_whatsapp_configured = orig_is_wa_46
        monitor.send_whatsapp_alert = orig_send_wa_46
        monitor.send_telegram_message = orig_send_tg_46
    print("[PASS] Case 46: WhatsApp-first update routing with Telegram fallback only on failure")

    # Case 47: Two-way WhatsApp webhook, quick commands & Workers AI chat wiring
    wk_47 = (JARVIS_DIR / "cloudflare-worker" / "worker.js").read_text(encoding="utf-8")
    wr_47 = (JARVIS_DIR / "cloudflare-worker" / "wrangler.jsonc").read_text(encoding="utf-8")
    for token in (
        "/whatsapp/",
        "/missions",
        "/missions-state",
        "/price-history",
        "handleWhatsAppMessage",
        "handleWhatsAppAiChat",
        "sendWhatsAppCommandMenu",
        "sendWhatsAppPowerButtons",
        "sendWhatsAppShoppingList",
        "sendWhatsAppPriorityPicker",
        "applyMissionAction",
        "classifyCategoryWa",
        "formatPriceHistoryWhatsApp",
        "cmd_history",
        "list_reply",
        "button_reply",
        "META_WA_WEBHOOK_SECRET",
        "META_WA_VERIFY_TOKEN",
        "wa_seen:",
        "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    ):
        assert token in wk_47, f"Missing {token!r} in worker.js"
    for cfg_token in ("POWER_KV", '"AI"', "*/5 * * * *"):
        assert cfg_token in wr_47, f"Missing {cfg_token!r} in wrangler.jsonc"
    print("[PASS] Case 47: Two-way WhatsApp webhook, commands & AI chat wiring")

    # Case 48: Amazon Used / Amazon Resale Buy Box rejection & WhatsApp reply-context wiring
    amz_used_html = """
    <html><head><title>Sony PlayStation 5 SLIM Disc [ NEW 2023 Model ]</title></head><body>
    <h1>Sony PlayStation 5 SLIM Disc [ NEW 2023 Model ]</h1>
    <div id="corePriceDisplay_desktop_feature_div"><span>EGP 40,501.65</span></div>
    <div id="desktop_buybox">
      <div id="buybox">
        <div id="usedOnlyBuybox">
          <div id="usedBuySection">Used : EGP 40,501.65</div>
          <div>Used: Very Good | Sold by Amazon Resale Fulfilled by Amazon Condition: Used: Very Good</div>
          <input id="add-to-cart-button" type="submit" value="Add to Cart" />
        </div>
      </div>
    </div>
    </body></html>
    """
    soup_amz_used = BeautifulSoup(amz_used_html, "html.parser")
    txt_amz_used = soup_amz_used.get_text(" ", strip=True)
    assert monitor.is_amazon_used_buybox(soup_amz_used) is True
    assert monitor.detect_in_stock("amazon_eg", soup_amz_used, txt_amz_used, []) is False
    assert monitor.extract_price_sources(soup_amz_used, txt_amz_used, [], store_key="amazon_eg") == {
        "json_ld": None,
        "meta": None,
        "dom": None,
    }

    amz_new_html = """
    <html><head><title>Sony PlayStation 5 SLIM Disc [ NEW 2023 Model ]</title></head><body>
    <h1>Sony PlayStation 5 SLIM Disc [ NEW 2023 Model ]</h1>
    <div id="corePriceDisplay_desktop_feature_div"><span>EGP 51,999.00</span></div>
    <div id="desktop_buybox">
      <div id="buybox">
        <div id="buyNewSection"><span id="newBuyBoxPrice">EGP 51,999.00</span></div>
        <input id="add-to-cart-button" type="submit" value="Add to Cart" />
        <div id="olpLinkWidget_feature_div">Used &amp; new (3) from EGP 40,501.65</div>
      </div>
    </div>
    </body></html>
    """
    soup_amz_new = BeautifulSoup(amz_new_html, "html.parser")
    txt_amz_new = soup_amz_new.get_text(" ", strip=True)
    assert monitor.is_amazon_used_buybox(soup_amz_new) is False
    assert monitor.detect_in_stock("amazon_eg", soup_amz_new, txt_amz_new, []) is True
    assert monitor.extract_price_egp(soup_amz_new, txt_amz_new, [], store_key="amazon_eg") == 51999.0

    for tok48 in ("/wa-alert-log", "msg?.context?.id", "wa_alert:", 'url.searchParams.get("replace") === "1"'):
        assert tok48 in wk_47, f"Missing {tok48!r} in worker.js"
    print("[PASS] Case 48: Amazon Used/Resale Buy Box blocked & WhatsApp reply-context wired")

    # Case 49: Dynamic January 2027 & future-month NBE expiry & news rollover
    assert monitor.parse_nbe_expiry("Valid until end of January 2027") == "2027-01-31"
    assert monitor.parse_nbe_expiry("Valid until January 31, 2027") == "2027-01-31"
    assert monitor.parse_nbe_expiry("Valid until 31/01/2027") == "2027-01-31"
    assert monitor.parse_nbe_expiry("Valid until January 31") == "2027-01-31"
    nbe_news_src = inspect.getsource(monitor.check_nbe_news_announcements)
    assert "December+2026" not in nbe_news_src
    for tok49 in ('"xprs"', '"shamy"', '"12"', "now_cairo.day >= 25"):
        assert tok49 in nbe_news_src, f"Missing {tok49!r} in check_nbe_news_announcements"
    print("[PASS] Case 49: Dynamic January 2027 NBE expiry & news rollover")

    # Case 50: Out-of-stock NBE offer spam cap (max 3/day, >=5h gap) & pure digital-only focus + store expansion
    seen_50: dict = {}
    t_0900 = datetime(2026, 12, 30, 7, 0, 0, tzinfo=timezone.utc)   # 09:00 Cairo
    t_1000 = datetime(2026, 12, 30, 8, 0, 0, tzinfo=timezone.utc)   # 10:00 Cairo (1h gap)
    t_1405 = datetime(2026, 12, 30, 12, 5, 0, tzinfo=timezone.utc)  # 14:05 Cairo (5h+ gap)
    t_1910 = datetime(2026, 12, 30, 17, 10, 0, tzinfo=timezone.utc) # 19:10 Cairo (5h+ gap)
    t_2355 = datetime(2026, 12, 30, 21, 55, 0, tzinfo=timezone.utc) # 23:55 Cairo (cap=3)
    t_next = datetime(2026, 12, 31, 7, 0, 0, tzinfo=timezone.utc)   # next day reset
    k50 = "dubai_phone:2026-12-31:12"
    assert monitor.should_send_oos_nbe_offer_alert(seen_50, k50, t_0900, "2026-12-30") == (True, 1)
    assert monitor.should_send_oos_nbe_offer_alert(seen_50, k50, t_1000, "2026-12-30") == (False, 1)
    assert monitor.should_send_oos_nbe_offer_alert(seen_50, k50, t_1405, "2026-12-30") == (True, 2)
    assert monitor.should_send_oos_nbe_offer_alert(seen_50, k50, t_1910, "2026-12-30") == (True, 3)
    assert monitor.should_send_oos_nbe_offer_alert(seen_50, k50, t_2355, "2026-12-30") == (False, 3)
    assert monitor.should_send_oos_nbe_offer_alert(seen_50, k50, t_next, "2026-12-31") == (True, 1)

    assert monitor.is_valid_ps5_slim_digital_825gb(
        "Sony PlayStation 5 Slim Digital Edition - 2 Year Warranty", store_key="xprs"
    ) is True
    assert monitor.is_valid_ps5_slim_digital_825gb(
        "Outlet PlayStation 5 Slim Digital 825GB", store_key="shamy_stores"
    ) is False
    assert monitor.is_valid_ps5_slim_digital_825gb(
        "PlayStation 5 Slim Digital Edition 1TB", store_key="xprs"
    ) is False
    assert monitor.is_valid_ps5_slim_digital_825gb(
        "PlayStation 5 Console 825GB Digital Edition", store_key="xprs"
    ) is False
    assert monitor.is_digital_only_focus() is True
    assert "direct_digital_url" in monitor.TARGET_STORES["2b_egypt"]
    assert monitor.resolve_nbe_merchant_key("Tradeline") == "xprs"
    assert monitor.resolve_nbe_merchant_key("Shamy Stores") == "shamy_stores"
    print("[PASS] Case 50: 3/day OOS NBE offer cap, pure digital-only focus & expanded store checks")

    # Case 51: 5-minute XPRS 12-month NBE sniper on Cloudflare Worker & monitor.py EasyPay URL
    for tok51 in (
        "runXprsNbeSniper",
        "XPRS_EASYPAY_URL",
        "myxprs.com/pages/easypayoffers",
        "xprs_nbe_sniper:v1",
        "/xprs-sniper",
        "schedMin === 20 || schedMin === 50",
    ):
        assert tok51 in wk_47, f"Missing {tok51!r} in worker.js"
    assert monitor.STORE_NBE_OFFER_PAGES["xprs"]["url"] == "https://myxprs.com/pages/easypayoffers"
    print("[PASS] Case 51: 5-minute XPRS 12-month NBE sniper wired & EasyPay URL updated")

    # Case 52: Isolated per-card & per-plan XPRS EasyPay parsing (blocks Forsa/Misr bleed & fee-plan false jackpots)
    xprs_cur_html = """
    <div>Valid 1 – 31 December 2026</div>
    <article class="xeo-card"><img alt="Banque Misr"/>
      <ul class="xeo-plans">
        <li class="xeo-plan">6 mo <span class="ar">أشهر</span> 0% interest · 0% fees</li>
        <li class="xeo-plan">18 mo <span class="ar">شهر</span> 0% interest · 16% fees</li>
        <li class="xeo-plan">24 mo <span class="ar">شهر</span> 0% interest · 20% fees</li>
      </ul>
    </article>
    <article class="xeo-card"><img alt="NBE"/>
      <ul class="xeo-plans">
        <li class="xeo-plan">6 mo <span class="ar">أشهر</span> 0% interest · 0% fees · 0% down</li>
      </ul>
    </article>
    <article class="xeo-card"><img alt="Forsa"/>
      <ul class="xeo-plans">
        <li class="xeo-plan">12 mo 0% interest · 7% fees</li>
        <li class="xeo-plan">18 mo 0% interest · 10% fees</li>
      </ul>
    </article>
    """
    p_cur = monitor.parse_xprs_easypay_nbe(BeautifulSoup(xprs_cur_html, "html.parser"), "https://myxprs.com/pages/easypayoffers")
    assert p_cur is not None and p_cur["qualifies_18_24"] is False and p_cur["tenures"] == [] and p_cur["non_qualifying_tenures"] == [6]

    xprs_trap_html = """
    <div>Valid 1 – 31 January 2027</div>
    <article class="xeo-card"><img alt="NBE"/>
      <ul class="xeo-plans">
        <li class="xeo-plan">6 mo 0% interest · 0% fees · 0% down</li>
        <li class="xeo-plan">18 mo 0% interest · 16% fees</li>
        <li class="xeo-plan">24 mo 0% interest · 20% fees</li>
      </ul>
    </article>
    """
    p_trap = monitor.parse_xprs_easypay_nbe(BeautifulSoup(xprs_trap_html, "html.parser"), "https://myxprs.com/pages/easypayoffers")
    assert p_trap is not None and p_trap["qualifies_18_24"] is False and p_trap["fee_rate"] == 0.16 and 18 in p_trap["fee_tenures"]

    xprs_jackpot_html = """
    <div>Valid 1 – 31 January 2027</div>
    <article class="xeo-card"><img alt="NBE"/>
      <ul class="xeo-plans">
        <li class="xeo-plan">6 mo 0% interest · 0% fees · 0% down</li>
        <li class="xeo-plan">12 mo 0% interest · 0% fees · 0% down</li>
      </ul>
    </article>
    """
    p_win = monitor.parse_xprs_easypay_nbe(BeautifulSoup(xprs_jackpot_html, "html.parser"), "https://myxprs.com/pages/easypayoffers")
    assert p_win is not None and p_win["qualifies_18_24"] is True and p_win["tenures"] == [12] and p_win["expiry"] == "2027-01-31"
    for tok52 in ("zeroFee12PlusMonths", "hasZeroFee12Plus", "LIVE XPRS 5-MINUTE SNIPER:"):
        assert tok52 in wk_47, f"Missing {tok52!r} in worker.js"
    print("[PASS] Case 52: Isolated per-card & per-plan XPRS EasyPay parsing blocks both false alarms")
    print("ALL 52 V4.8 VERIFICATION CASES PASSED.")


if __name__ == "__main__":
    main()
