"""Verification tests for the standalone PS5 internal SSD cash watcher."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ssd_monitor


def main() -> None:
    # 1. Classifier accepts ready-to-install PS5 Gen4 1TB & 2TB drives with built-in cooling cover
    c1 = ssd_monitor.classify_ps5_ssd("Samsung 990 PRO with Heatsink 2TB PCIe 4.0 NVMe M.2 SSD (MZ-V9P2T0CW)")
    assert c1 == {"capacity": "2TB", "has_heatsink": True}, f"Unexpected: {c1}"

    c2 = ssd_monitor.classify_ps5_ssd("Lexar NM790 1TB M.2 2280 PCIe Gen4x4 NVMe Internal SSD with Heatsink")
    assert c2 == {"capacity": "1TB", "has_heatsink": True}, f"Unexpected: {c2}"

    c3 = ssd_monitor.classify_ps5_ssd("WD_BLACK SN850P 1TB NVMe SSD for PS5 Console")
    assert c3 == {"capacity": "1TB", "has_heatsink": True}

    # Bare drives without built-in cooling cover MUST be rejected
    assert ssd_monitor.classify_ps5_ssd("Lexar NM790 1TB M.2 2280 PCIe Gen4x4 NVMe Internal SSD") is None
    assert ssd_monitor.classify_ps5_ssd("WD_BLACK SN850X NVMe SSD 1TB - PCIe Gen 4.0 M.2 2280 (Without Heatsink)") is None

    # Budget guard: strictly under 10,000 EGP
    assert ssd_monitor.price_in_bounds("1TB", 9900) is True
    assert ssd_monitor.price_in_bounds("1TB", 10000) is False
    assert ssd_monitor.price_in_bounds("2TB", 9999) is True
    assert ssd_monitor.price_in_bounds("2TB", 15000) is False

    # 2. Classifier rejects CPUs, wrong capacities, SATA, Gen3, external drives & bundles
    bad_titles = (
        "AMD Ryzen 9 9900X3D 12-Core Processor",
        "Lexar NM790 4TB NVMe M.2 2280 SSD with Heatsink",
        "Lexar NM790 512GB M.2 NVMe SSD",
        "Samsung 970 EVO Plus 1TB PCIe Gen3 NVMe",
        "SanDisk Extreme 1TB Portable External USB SSD",
        "Kingston A400 960GB 2.5 inch SATA SSD",
        "Sony PlayStation 5 Console Disc 1TB",
    )
    for bad in bad_titles:
        assert ssd_monitor.classify_ps5_ssd(bad) is None, f"Should reject: {bad}"

    # 3. OpenCart search card parser keeps in-stock plug-and-play under 10,000 EGP and drops bare/over-budget/OOS items
    sample_opencart = """
    <div class="main-products">
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/nm790-1tb-hs">Lexar NM790 1TB with Heatsink M.2 NVMe SSD</a></div>
        <div class="price"><span class="price-new">7,900 EGP</span></div>
        <div class="stat-2">Coming soon</div>
      </div></div>
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/sn850x-1tb-hs">WD_BLACK SN850X 1TB with Heatsink NVMe SSD</a></div>
        <div class="price"><span class="price-new">9,900 EGP</span></div>
        <div class="stat-2">In Stock</div>
      </div></div>
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/sn850x-1tb-nohs">WD_BLACK SN850X 1TB (Without Heatsink) NVMe SSD</a></div>
        <div class="price"><span class="price-new">9,200 EGP</span></div>
        <div class="stat-2">In Stock</div>
      </div></div>
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/990pro-1tb-hs">Samsung 990 PRO 1TB with Heatsink NVMe SSD</a></div>
        <div class="price"><span class="price-new">10,800 EGP</span></div>
        <div class="stat-2">In Stock</div>
      </div></div>
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/cpu-9900x">AMD Ryzen 9 9900X 1TB</a></div>
        <div class="price"><span class="price-new">28,000 EGP</span></div>
        <div class="stat-2">In Stock</div>
      </div></div>
    </div>
    """
    parsed = ssd_monitor.parse_opencart_cards(sample_opencart, "elbadr", "https://elbadrgroupeg.store/")
    assert len(parsed) == 1
    assert parsed[0]["price_egp"] == 9900
    assert parsed[0]["capacity"] == "1TB" and parsed[0]["has_heatsink"] is True

    # 4. CompuMarts Shopify JSON parser
    sample_cm = {
        "resources": {
            "results": {
                "products": [
                    {"title": "Lexar NM790 1TB SSD with Heatsink", "price": "7900.00", "available": False, "url": "/products/nm790-1tb"},
                    {"title": "Lexar NM790 1TB NVMe Gen4 SSD with Heatsink", "price": "9500.00", "available": True, "url": "/products/nm790-1tb-live"},
                ]
            }
        }
    }
    cm_items = ssd_monitor.parse_compumarts_json(sample_cm)
    assert len(cm_items) == 1 and cm_items[0]["capacity"] == "1TB" and cm_items[0]["price_egp"] == 9500

    # 5. Alert dedup & >=300 EGP price-drop / steal logic under 10,000 EGP
    verified_sample = {
        "1TB": [{"store_key": "compumarts", "store_name": "CompuMarts Egypt", "title": "Lexar NM790 1TB with Heatsink", "url": "https://example.com/1tb", "capacity": "1TB", "has_heatsink": True, "price_egp": 8400, "in_stock": True}],
        "2TB": [{"store_key": "maximum", "store_name": "Maximum Hardware", "title": "Lexar NM790 2TB with Heatsink", "url": "https://example.com/2tb", "capacity": "2TB", "has_heatsink": True, "price_egp": 9900, "in_stock": True}],
    }
    alerts1, meta1 = ssd_monitor.evaluate_alerts(verified_sample, {})
    assert len(alerts1) == 2 and any("STEAL 1TB" in a for a in alerts1) and any("STEAL 2TB" in a for a in alerts1)
    alerts2, _ = ssd_monitor.evaluate_alerts(verified_sample, meta1)
    assert alerts2 == [], "Should not repeat already-alerted steal price"

    verified_drop_init = {
        "1TB": [{"store_key": "maximum", "store_name": "Maximum Hardware", "title": "Lexar NM790 1TB with Heatsink", "url": "https://example.com/1tb", "capacity": "1TB", "has_heatsink": True, "price_egp": 9500, "in_stock": True}],
        "2TB": [],
    }
    _, meta_init = ssd_monitor.evaluate_alerts(verified_drop_init, {})
    verified_drop = {
        "1TB": [{"store_key": "maximum", "store_name": "Maximum Hardware", "title": "Lexar NM790 1TB with Heatsink", "url": "https://example.com/1tb", "capacity": "1TB", "has_heatsink": True, "price_egp": 9100, "in_stock": True}],
        "2TB": [],
    }
    alerts3, _ = ssd_monitor.evaluate_alerts(verified_drop, meta_init)
    assert len(alerts3) == 1 and "PRICE DROP 1TB" in alerts3[0]

    msg = ssd_monitor.format_ssd_telegram_message(verified_drop, alert_reasons=alerts3)
    assert "Under 10,000 EGP" in msg and "9,100 EGP" in msg and "plug &amp; play" in msg

    # 6. Atomic ssd_state.json write & .env quote stripping
    orig_state_file = ssd_monitor.STATE_FILE
    orig_env_file = ssd_monitor.ENV_FILE
    orig_replace = ssd_monitor.os.replace
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        ssd_monitor.STATE_FILE = tmp_dir / "ssd_state.json"
        ssd_monitor.ENV_FILE = tmp_dir / ".env"
        try:
            ssd_monitor.save_state({"best_1tb": None, "step": 1})
            assert json.loads(ssd_monitor.STATE_FILE.read_text(encoding="utf-8"))["step"] == 1
            assert list(tmp_dir.glob("ssd_state.json.tmp.*")) == []

            def _boom_replace(src, dst):
                raise OSError("simulated rename failure")

            ssd_monitor.os.replace = _boom_replace
            try:
                ssd_monitor.save_state({"best_1tb": None, "step": 2})
                raise AssertionError("Expected OSError from simulated replace failure")
            except OSError:
                pass
            assert json.loads(ssd_monitor.STATE_FILE.read_text(encoding="utf-8"))["step"] == 1
            assert list(tmp_dir.glob("ssd_state.json.tmp.*")) == []

            ssd_monitor.ENV_FILE.write_text(
                '# comment\nTELEGRAM_BOT_TOKEN="tok_quoted_123"\nTELEGRAM_CHAT_ID=\'998877\'\n',
                encoding="utf-8",
            )
            tok, cid = ssd_monitor._read_env_telegram()
            assert tok == "tok_quoted_123" and cid == "998877"

            # 7. Optional WhatsApp CallMeBot alert mirroring helpers & safe no-op when unconfigured
            import os as _os
            wa_env_keys = (
                "WHATSAPP_PHONE",
                "WHATSAPP_APIKEY",
                "META_WA_TOKEN",
                "META_WA_PHONE_NUMBER_ID",
                "META_WA_TO",
                "META_WA_TEMPLATE",
                "META_WA_TEMPLATE_LANG",
                "META_WA_API_VERSION",
            )
            saved_wa_env = {k: _os.environ.pop(k, None) for k in wa_env_keys}
            try:
                assert ssd_monitor._read_env_whatsapp() == ("", "")
                assert ssd_monitor.send_whatsapp_alert("<b>SSD Steal</b>") is False
                ssd_monitor.ENV_FILE.write_text(
                    'WHATSAPP_PHONE="+20 100-555-1234"\nWHATSAPP_APIKEY=\'wa_key_456\'\n',
                    encoding="utf-8",
                )
                wp, wk = ssd_monitor._read_env_whatsapp()
                assert wp == "+20 100-555-1234" and wk == "wa_key_456"

                # 8. Official Meta WhatsApp Cloud API config & template parameter sanitization
                ssd_monitor.ENV_FILE.write_text(
                    'META_WA_TOKEN="EAAtesttoken123456789012345"\n'
                    'META_WA_PHONE_NUMBER_ID="1619025957961099"\n'
                    'META_WA_TO="+20 10 18086518"\n'
                    'META_WA_TEMPLATE="ps5_watcher_alert"\n',
                    encoding="utf-8",
                )
                mcfg = ssd_monitor._read_env_meta_whatsapp()
                assert mcfg["META_WA_PHONE_NUMBER_ID"] == "1619025957961099"
                assert mcfg["META_WA_TEMPLATE"] == "ps5_watcher_alert"
                assert mcfg["META_WA_TEMPLATE_LANG"] == "en_US"
            finally:
                for k, v in saved_wa_env.items():
                    if v is not None:
                        _os.environ[k] = v

            wa_txt = ssd_monitor.html_to_whatsapp_text(
                '<b>SSD</b> <i>Steal</i> &amp; <a href="https://example.com/ssd">Buy Now</a>'
            )
            assert wa_txt == "*SSD* _Steal_ & Buy Now (https://example.com/ssd)", f"Unexpected: {wa_txt}"
            wa_url = ssd_monitor.build_whatsapp_callmebot_url("+20 100-555-1234", "wa_key_456", "<b>Deal</b>")
            assert wa_url.startswith("https://api.callmebot.com/whatsapp.php?")
            assert "phone=201005551234" in wa_url and "apikey=wa_key_456" in wa_url

            mh, md = ssd_monitor.format_meta_wa_template_params("<b>SSD Steal</b>\nStore: Maximum\t\tPrice:    8,400 EGP")
            assert "\n" not in mh and "\n" not in md and "\t" not in md and "    " not in md
            mpayload = ssd_monitor.build_meta_whatsapp_payload("+20 10 18086518", "<b>SSD Steal</b>\n8,400 EGP")
            assert mpayload["messaging_product"] == "whatsapp" and mpayload["to"] == "201018086518"
            assert mpayload["template"]["components"][0]["parameters"][0]["text"] == "SSD Steal"
            # 9. WhatsApp-first update routing with Telegram fallback only on failure
            orig_ssd_is_wa = ssd_monitor.is_whatsapp_configured
            orig_ssd_wa = ssd_monitor.send_whatsapp_alert
            orig_ssd_tg = ssd_monitor.send_telegram_html
            ssd_calls: list[str] = []
            try:
                ssd_calls.clear()
                ssd_monitor.is_whatsapp_configured = lambda: True
                ssd_monitor.send_whatsapp_alert = lambda msg, timeout=15: (ssd_calls.append("wa_ok") or True)
                ssd_monitor.send_telegram_html = lambda msg: (ssd_calls.append("tg") or True)
                assert ssd_monitor.send_update_notification("<b>SSD</b>") is True
                assert ssd_calls == ["wa_ok"]

                ssd_calls.clear()
                ssd_monitor.send_whatsapp_alert = lambda msg, timeout=15: (ssd_calls.append("wa_fail") or False)
                assert ssd_monitor.send_update_notification("<b>SSD</b>") is True
                assert ssd_calls == ["wa_fail", "tg"]
            finally:
                ssd_monitor.is_whatsapp_configured = orig_ssd_is_wa
                ssd_monitor.send_whatsapp_alert = orig_ssd_wa
                ssd_monitor.send_telegram_html = orig_ssd_tg
        finally:
            ssd_monitor.os.replace = orig_replace
            ssd_monitor.STATE_FILE = orig_state_file
            ssd_monitor.ENV_FILE = orig_env_file

    # 10. Amazon search parser rejects Used / Amazon Resale listings while keeping brand-new
    amz_html = """
    <div>
      <div class="s-result-item" data-asin="B0USED0001">
        <h2><a href="/dp/B0USED0001"><span>Lexar NM790 1TB NVMe SSD with Heatsink</span></a></h2>
        <span class="a-price"><span class="a-offscreen">EGP 7,500.00</span></span>
        <div>Condition: Used - Very Good Sold by Amazon Resale</div>
      </div>
      <div class="s-result-item" data-asin="B0NEW00002">
        <h2><a href="/dp/B0NEW00002"><span>Lexar NM790 1TB NVMe SSD with Heatsink</span></a></h2>
        <span class="a-price"><span class="a-offscreen">EGP 8,900.00</span></span>
        <div>In stock Ships from Amazon</div>
      </div>
    </div>
    """
    amz_items = ssd_monitor.parse_amazon_search(amz_html)
    assert len(amz_items) == 1 and amz_items[0]["price_egp"] == 8900, f"Unexpected: {amz_items}"

    print("ALL 10 SSD CASH WATCHER TESTS PASSED.")


if __name__ == "__main__":
    main()
