"""Verification tests for the standalone PS5 internal SSD cash watcher."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ssd_monitor


def main() -> None:
    # 1. Classifier accepts verified PS5 Gen4 1TB & 2TB drives and detects heatsink
    c1 = ssd_monitor.classify_ps5_ssd("Samsung 990 PRO with Heatsink 2TB PCIe 4.0 NVMe M.2 SSD (MZ-V9P2T0CW)")
    assert c1 == {"capacity": "2TB", "has_heatsink": True}, f"Unexpected: {c1}"

    c2 = ssd_monitor.classify_ps5_ssd("Lexar NM790 1TB M.2 2280 PCIe Gen4x4 NVMe Internal SSD")
    assert c2 == {"capacity": "1TB", "has_heatsink": False}, f"Unexpected: {c2}"

    c3 = ssd_monitor.classify_ps5_ssd("WD_BLACK SN850P 1TB NVMe SSD for PS5 Console")
    assert c3 == {"capacity": "1TB", "has_heatsink": True}

    c4 = ssd_monitor.classify_ps5_ssd("WD_BLACK SN850X NVMe SSD 1TB - PCIe Gen 4.0 M.2 2280 (Without Heatsink)")
    assert c4 == {"capacity": "1TB", "has_heatsink": False}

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

    # 3. OpenCart search card parser extracts genuine in-stock price and filters Out Of Stock / Coming Soon
    sample_opencart = """
    <div class="main-products">
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/nm790-1tb">Lexar NM790 1TB M.2 NVMe SSD</a></div>
        <div class="price"><span class="price-new">7,900 EGP</span></div>
        <div class="stat-2">Coming soon</div>
      </div></div>
      <div class="product-layout"><div class="product-thumb">
        <div class="name"><a href="https://elbadrgroupeg.store/sn850x-1tb-hs">WD_BLACK SN850X 1TB with Heatsink NVMe SSD</a></div>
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
    assert parsed[0]["price_egp"] == 10800
    assert parsed[0]["capacity"] == "1TB" and parsed[0]["has_heatsink"] is True

    # 4. CompuMarts Shopify JSON parser
    sample_cm = {
        "resources": {
            "results": {
                "products": [
                    {"title": "Lexar NM790 1TB SSD with Heatsink", "price": "7900.00", "available": False, "url": "/products/nm790-1tb"},
                    {"title": "Lexar NM790 2TB NVMe Gen4 SSD with Heatsink", "price": "15900.00", "available": True, "url": "/products/nm790-2tb"},
                ]
            }
        }
    }
    cm_items = ssd_monitor.parse_compumarts_json(sample_cm)
    assert len(cm_items) == 1 and cm_items[0]["capacity"] == "2TB" and cm_items[0]["price_egp"] == 15900

    # 5. Alert dedup & >=300 EGP price-drop / steal logic
    verified_sample = {
        "1TB": [{"store_key": "compumarts", "store_name": "CompuMarts Egypt", "title": "Lexar NM790 1TB with Heatsink", "url": "https://example.com/1tb", "capacity": "1TB", "has_heatsink": True, "price_egp": 7900, "in_stock": True}],
        "2TB": [{"store_key": "elnekhely", "store_name": "El Nekhely Technology", "title": "Lexar NM790 2TB", "url": "https://example.com/2tb", "capacity": "2TB", "has_heatsink": False, "price_egp": 15499, "in_stock": True}],
    }
    alerts1, meta1 = ssd_monitor.evaluate_alerts(verified_sample, {})
    assert len(alerts1) == 1 and "STEAL 1TB" in alerts1[0]
    alerts2, _ = ssd_monitor.evaluate_alerts(verified_sample, meta1)
    assert alerts2 == [], "Should not repeat already-alerted steal price"

    verified_drop = {
        "1TB": verified_sample["1TB"],
        "2TB": [{"store_key": "elnekhely", "store_name": "El Nekhely Technology", "title": "Lexar NM790 2TB", "url": "https://example.com/2tb", "capacity": "2TB", "has_heatsink": False, "price_egp": 15000, "in_stock": True}],
    }
    alerts3, _ = ssd_monitor.evaluate_alerts(verified_drop, meta1)
    assert len(alerts3) == 1 and "PRICE DROP 2TB" in alerts3[0]

    msg = ssd_monitor.format_ssd_telegram_message(verified_drop, alert_reasons=alerts3)
    assert "Cash Only" in msg and "7,900 EGP" in msg and "15,000 EGP" in msg
    print("ALL 5 SSD CASH WATCHER TESTS PASSED.")


if __name__ == "__main__":
    main()
