"""Verification tests for the standalone GTA 6 PS5 trusted-store watcher."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gta6_monitor


def main() -> None:
    # 1. Classifier accepts Primary (PS5 / Primary 5) and Full accounts ONLY
    assert gta6_monitor.classify_gta6_variant("GTA 6 PS5 | Grand Theft Auto VI", "Standard / Primary PS5", "https://playpack.store/products/grand-theft-auto-vi-ps5-digital-account") == {
        "edition": "standard",
        "account_type": "primary",
    }
    assert gta6_monitor.classify_gta6_variant("Grand Theft Auto VI (GTA 6) PS", "Standard / Primary 5", "https://c4storeeg.com/gta6") == {
        "edition": "standard",
        "account_type": "primary",
    }
    assert gta6_monitor.classify_gta6_variant("Grand Theft Auto VI", "Ultimate / Full Account", "https://playpack.store/gta6") == {
        "edition": "ultimate",
        "account_type": "full",
    }

    # 2. Classifier strictly rejects Secondary (incl. "Secondry" typo), Xbox, PC, GTA 5, 3D clock, rentals, PS4-only
    bad_cases = (
        ("Grand Theft Auto VI (GTA 6) PS", "Standard / Secondary", "https://playpack.store/gta6"),
        ("Grand Theft Auto VI (GTA 6) PS", "Standard / Secondry", "https://c4storeeg.com/gta6"),
        ("Grand Theft Auto VI (GTA 6) PS", "Ultimate / Secondary", "https://playpack.store/gta6"),
        ("GTA 6 Xbox Series X|S", "Standard / Home", "https://playpack.store/x"),
        ("Grand Theft Auto 6 Clock [3D Printed]", "Black", "https://playpack.store/clock"),
        ("Grand Theft Auto V (GTA 5) PS5", "Primary PS5", "https://playpack.store/gta5"),
        ("Grand Theft Auto VI PS5", "Primary PS4", "https://c4storeeg.com/gta6"),
        ("Grand Theft Auto VI PC Steam", "Full Account", "https://playpack.store/pc"),
        ("Grand Theft Auto VI Weekly Rental", "Primary PS5", "https://c4storeeg.com/rent"),
    )
    for pt, vt, u in bad_cases:
        assert gta6_monitor.classify_gta6_variant(pt, vt, u) is None, f"Should reject: {pt} | {vt}"

    # 3. PiGamer & S7S Store blocked-domain guards (removed after real buyer scam reports)
    assert "s7sstore" not in gta6_monitor.STORE_META
    for bad_url in (
        "https://pigamer.com/product/grand-theft-auto-vi/",
        "https://s7sstore.com/products/grand-theft-auto-vi-ps",
    ):
        assert gta6_monitor.is_blocked_url(bad_url) is True
        assert gta6_monitor.classify_gta6_variant("Grand Theft Auto VI", "Primary PS5", bad_url) is None

    # 4. Shopify product .js parser (piasters -> EGP; Secondary excluded cleanly)
    sample_shopify = {
        "title": "Grand Theft Auto VI Standard Edition (Ps5) [Digital account]",
        "variants": [
            {"title": "English / Primary Ps5", "price": 265000, "available": True},
            {"title": "English / Secondary", "price": 165000, "available": True},
            {"title": "English / Full", "price": 420000, "available": False},
            {"title": "Ultimate / Primary PS5", "price": 325000, "available": True},
        ],
    }
    sp_rows = gta6_monitor.parse_shopify_product_js(
        sample_shopify, "playpack", "https://playpack.store/products/grand-theft-auto-vi-ps5-digital-account"
    )
    assert len(sp_rows) == 3
    prim_sp = [r for r in sp_rows if r["edition"] == "standard" and r["account_type"] == "primary"][0]
    assert prim_sp["price_egp"] == 2650 and prim_sp["in_stock"] is True

    # 5. WooCommerce HTML data-product_variations parser (Secondary excluded cleanly)
    sample_vars = [
        {"attributes": {"attribute_pa_account": "primary-ps5"}, "display_price": 2500, "is_in_stock": True},
        {"attributes": {"attribute_pa_account": "secondary"}, "display_price": 1500, "is_in_stock": True},
        {"attributes": {"attribute_pa_account": "full"}, "display_price": 3950, "is_in_stock": False},
    ]
    sample_html = f'<form data-product_variations="{gta6_monitor.html.escape(json.dumps(sample_vars), quote=True)}"></form>'
    wc_rows = gta6_monitor.parse_wc_html_variations(
        sample_html, "shikogamestore", "Grand Theft Auto VI (GTA 6) PS5", "https://shikogamestore.com/grand-theft-auto-vi-gta-6/"
    )
    assert len(wc_rows) == 2
    assert wc_rows[0]["account_type"] == "primary" and wc_rows[0]["price_egp"] == 2500 and wc_rows[0]["in_stock"] is True
    assert wc_rows[1]["account_type"] == "full" and wc_rows[1]["in_stock"] is False

    # 6. Alexandria physical branch priority sorting, <2K alert, [ALEX BRANCH] tag, +470 true cost & dedup
    assert gta6_monitor.STORE_META["c4storeeg"]["has_alex_branch"] is False, "C4 Store confirmed online-only via WhatsApp"
    unsorted_prim = [
        {"store_key": "c4storeeg", "store_name": "C4 Store", "trust": "100%", "has_alex_branch": False, "alex_area": "", "price_egp": 2150, "url": "https://c4storeeg.com/g"},
        {"store_key": "alex_walkin_demo", "store_name": "Alex Walk-In Store", "trust": "100%", "has_alex_branch": True, "alex_area": "Sidi Bishr, Alexandria", "price_egp": 2400, "url": "https://example.com/alex"},
    ]
    sorted_prim = gta6_monitor.sort_primary_listings(unsorted_prim)
    assert sorted_prim[0]["store_key"] == "alex_walkin_demo" and sorted_prim[1]["store_key"] == "c4storeeg", "Alex branch MUST rank first!"

    baseline_scan = {"primary": sorted_prim}
    a0, m0 = gta6_monitor.evaluate_alerts(baseline_scan, {})
    assert a0 == [], f"2,150/2,400 should NOT alert on first run: {a0}"

    exact_2000 = {"primary": [{"store_key": "c4storeeg", "store_name": "C4 Store", "trust": "100%", "has_alex_branch": False, "price_egp": 2000, "url": "https://c4storeeg.com/g"}]}
    a_2000, m_2000 = gta6_monitor.evaluate_alerts(exact_2000, m0)
    assert len(a_2000) == 1 and "PRIMARY PRICE DROP" in a_2000[0] and "TARGET HIT" not in a_2000[0], f"2,000 is drop only, not <2K target: {a_2000}"

    hit_alex = {"primary": [
        {"store_key": "alex_walkin_demo", "store_name": "Alex Walk-In Store", "trust": "100%", "has_alex_branch": True, "alex_area": "Sidi Bishr, Alexandria", "price_egp": 1999, "url": "https://example.com/alex"},
        {"store_key": "c4storeeg", "store_name": "C4 Store", "trust": "100%", "has_alex_branch": False, "alex_area": "", "price_egp": 2150, "url": "https://c4storeeg.com/g"},
    ]}
    a_hit, m_hit = gta6_monitor.evaluate_alerts(hit_alex, m_2000)
    assert len(a_hit) == 1 and a_hit[0].startswith("[ALEX BRANCH] TARGET HIT (<2K PRIMARY)")
    a_dup, _ = gta6_monitor.evaluate_alerts(hit_alex, m_hit)
    assert a_dup == [], "Should not repeat already-alerted target hit price"

    msg = gta6_monitor.format_gta6_message(hit_alex, alert_reasons=a_hit)
    assert "Priority 1 — Alexandria Physical Stores" in msg
    assert "Other Online Stores (+470 EGP Home Download)" in msg
    assert msg.index("Alexandria Physical Stores") < msg.index("Other Online Stores")
    assert "2,620 EGP" in msg and "1,999 EGP" in msg and "Secondary" not in msg

    # 7. Atomic state write
    orig_state = gta6_monitor.STATE_FILE
    orig_replace = gta6_monitor.os.replace
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        gta6_monitor.STATE_FILE = tmp_dir / "gta6_state.json"
        try:
            gta6_monitor.save_state({"best_primary": None, "step": 1})
            assert json.loads(gta6_monitor.STATE_FILE.read_text(encoding="utf-8"))["step"] == 1
            assert list(tmp_dir.glob("gta6_state.json.tmp.*")) == []

            def _boom(src, dst):
                raise OSError("simulated rename failure")

            gta6_monitor.os.replace = _boom
            try:
                gta6_monitor.save_state({"step": 2})
                raise AssertionError("Expected OSError")
            except OSError:
                pass
            assert json.loads(gta6_monitor.STATE_FILE.read_text(encoding="utf-8"))["step"] == 1
            assert list(tmp_dir.glob("gta6_state.json.tmp.*")) == []
        finally:
            gta6_monitor.os.replace = orig_replace
            gta6_monitor.STATE_FILE = orig_state

    # 8. WhatsApp-first routing + Meta Error 132018 sanitizer
    mh, md = gta6_monitor.format_meta_wa_template_params("<b>GTA 6 Alert</b>\nStore: S7S\t\tPrice:    1,950 EGP")
    assert "\n" not in mh and "\n" not in md and "\t" not in md and "    " not in md
    orig_is_wa = gta6_monitor.is_whatsapp_configured
    orig_wa = gta6_monitor.send_whatsapp_alert
    orig_tg = gta6_monitor.send_telegram_html
    calls: list[str] = []
    try:
        calls.clear()
        gta6_monitor.is_whatsapp_configured = lambda: True
        gta6_monitor.send_whatsapp_alert = lambda msg, timeout=15: (calls.append("wa_ok") or True)
        gta6_monitor.send_telegram_html = lambda msg: (calls.append("tg") or True)
        assert gta6_monitor.send_update_notification("<b>Test</b>") is True
        assert calls == ["wa_ok"]

        calls.clear()
        gta6_monitor.send_whatsapp_alert = lambda msg, timeout=15: (calls.append("wa_fail") or False)
        assert gta6_monitor.send_update_notification("<b>Test</b>") is True
        assert calls == ["wa_fail", "tg"]
    finally:
        gta6_monitor.is_whatsapp_configured = orig_is_wa
        gta6_monitor.send_whatsapp_alert = orig_wa
        gta6_monitor.send_telegram_html = orig_tg

    print("ALL 8 GTA 6 WATCHER TESTS PASSED.")


if __name__ == "__main__":
    main()
