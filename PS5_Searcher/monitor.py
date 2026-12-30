"""Cloud fallback monitor for PS5 Slim Disc 1TB & QNB Egypt Triple Zero offers."""

from __future__ import annotations

import argparse
import asyncio
import base64
import calendar
import copy
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import hmac
import html
import io
import json
import math
import os
import random
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlencode, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from dotenv import load_dotenv
from pypdf import PdfReader

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

SEARCHER_DIR = Path(__file__).resolve().parent
REPO_ROOT = SEARCHER_DIR.parent
STATE_FILE = REPO_ROOT / "state.json"
CONFIG_FILE = SEARCHER_DIR / "monitor_config.json"
PDF_OCR_CACHE_FILE = REPO_ROOT / "logs" / "pdf_ocr_cache.json"


def is_nbe_enabled() -> bool:
    """Return True only when monitor_config.json enables National Bank of Egypt monitoring."""
    if not CONFIG_FILE.exists():
        return False
    try:
        with CONFIG_FILE.open("r", encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
        return bool(cfg.get("enable_nbe_monitoring")) if isinstance(cfg, dict) else False
    except Exception:
        return False


def is_qnb_enabled() -> bool:
    """Return True unless monitor_config.json explicitly sets enable_qnb_monitoring to False."""
    if not CONFIG_FILE.exists():
        return True
    try:
        with CONFIG_FILE.open("r", encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
        if isinstance(cfg, dict) and "enable_qnb_monitoring" in cfg:
            return bool(cfg.get("enable_qnb_monitoring"))
        return True
    except Exception:
        return True


def is_digital_only_focus() -> bool:
    """Return True when monitor_config.json enables digital_only_focus (newer PS5 Slim Digital 825GB only)."""
    if not CONFIG_FILE.exists():
        return False
    try:
        with CONFIG_FILE.open("r", encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
        return bool(cfg.get("digital_only_focus")) if isinstance(cfg, dict) else False
    except Exception:
        return False


HEARTBEAT_MAX_AGE = timedelta(minutes=70)
HEALTH_GAP_MAX = timedelta(hours=2)
MAX_MONTHLY_EGP = 3000.0
PRIMARY_BANK = "NBE"
NBE_CREDIT_LIMIT_EGP = 50000.0
PRIMARY_PS5_EDITION = "slim_digital_825gb"
DISC_STEAL_MAX_DIFF_EGP = 2000.0
BUNDLE_STEAL_MAX_EXTRA_EGP = 3500.0
EDITION_LABELS: dict[str, str] = {
    "slim_disc_1tb": "Slim Disc 1TB",
    "slim_digital_825gb": "Slim Digital 825GB",
    "slim_digital_825gb_2c": "Slim Digital 825GB + 2 Controllers",
    "slim_disc_1tb_2c": "Slim Disc 1TB + 2 Controllers",
}
# Official NBE Credit Card Installment ("Loan on Phone" / Al Ahly Net 31% p.a.) total flat commission rates
NBE_STANDARD_COMMISSION_RATES: dict[int, float] = {
    6: 0.0845,
    12: 0.1495,
    18: 0.2083,
    24: 0.2616,
    30: 0.3100,
    36: 0.3540,
}
EARLY_STOCK_MAX_EGP = 54000.0
PRICE_DROP_THRESHOLD_EGP = 2000.0
CAIRO_TZ = timezone(timedelta(hours=2))

ALEXANDRIA_BRANCH_KEYWORDS = (
    "alexandria",
    "smouha",
    "semouha",
    "san stefano",
    "sanstefano",
    "city centre alexandria",
    "city center alexandria",
    "gleem",
    "louran",
    "stanley",
    "sidi gaber",
    "miami",
    "roushdy",
    "kafr abdo",
    "mandara",
    "agamy",
    "الإسكندرية",
    "الاسكندرية",
    "سموحة",
    "سان ستيفانو",
    "سيدي جابر",
    "ميامي",
    "رشدي",
    "لوران",
    "جليم",
)

QNB_PAGE_URL = "https://www.qnb.com.eg/sites/qnb/qnbegypt/page/en/enfreeinstall.html"
QNB_SUMMARY_PDF_URL = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enfreeinstallment"
QNB_PAYMOB_PDF_URL = "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enpaymo"

QNB_MERCHANTS = {
    "vodafone_egypt": {
        "name": "Vodafone Egypt",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/envodaf",
    },
    "dubai_phone": {
        "name": "Dubai Phone",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endubaiphone",
    },
    "dream_2000": {
        "name": "Dream 2000",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/endream2000",
    },
    "2b_egypt": {
        "name": "2B Egypt",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/en2B",
    },
    "raya": {
        "name": "Raya Shop",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enraya",
    },
    "btech": {
        "name": "B.TECH",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enbtech",
    },
    "amazon_eg": {
        "name": "Amazon Egypt",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enAmazon",
    },
    "cairo_sales": {
        "name": "Cairo Sales",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/encairosales",
    },
    "switch_plus": {
        "name": "Switch Plus",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enSwitchPlus",
    },
    "raneen": {
        "name": "Raneen",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enraneenn",
    },
    "abdelaziz_stores": {
        "name": "Abdelaziz Stores",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enabdelazizstores",
    },
    "mobilaty": {
        "name": "Mobilaty",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enMobilaty",
    },
    "elaraby": {
        "name": "El Araby Group",
        "pdf_url": "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enelaraby",
    },
}

QNB_PDF_LABELS = {
    "enfreeinstallment": "QNB Free Installment Summary",
    "enGeideaInstallments": "QNB Geidea POS Installments",
    "envodaf": "Vodafone Egypt",
    "endubaiphone": "Dubai Phone",
    "endream2000": "Dream 2000",
    "en2B": "2B Egypt",
    "enraya": "Raya Shop",
    "enbtech": "B.TECH",
    "enAmazon": "Amazon Egypt",
    "encairosales": "Cairo Sales",
    "enSwitchPlus": "Switch Plus",
    "enraneenn": "Raneen",
    "enpaymo": "QNB & Paymob (Miami Center & Partners)",
    "enelaraby": "El Araby Group",
    "enabdelazizstores": "Abdelaziz Stores",
    "enMobilaty": "Mobilaty",
}

TARGET_STORES = {
    "dubai_phone": {
        "name": "Dubai Phone",
        "direct_url": "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)",
        "search_url": "https://www.dubaiphone.net/en/shop?search=playstation+5",
        "search_urls": [
            "https://www.dubaiphone.net/en/shop?search=playstation+5+slim+digital",
            "https://www.dubaiphone.net/en/shop?search=playstation+5",
            "https://www.dubaiphone.net/en/shop?search=ps5",
        ],
        "slow_site": False,
    },
    "vodafone_egypt": {
        "name": "Vodafone Egypt E-Shop",
        "direct_url": "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty",
        "search_url": "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming",
        "search_urls": [
            "https://eshop.vodafone.com.eg/en/list?categoryUrls=%2Fgaming",
        ],
        "slow_site": True,
    },
    "2b_egypt": {
        "name": "2B Egypt",
        "direct_url": "https://2b.com.eg/en/sony-playstation-5-standard-slim.html",
        "direct_digital_url": "https://2b.com.eg/en/sony-playstation-5-slim-digital-edition-825gb-1-year-warranty.html",
        "search_url": "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim",
        "search_urls": [
            "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim+digital",
            "https://2b.com.eg/en/gaming/playstation.html",
            "https://2b.com.eg/en/catalogsearch/result/?q=playstation+5+slim",
        ],
        "slow_site": False,
    },
    "dream_2000": {
        "name": "Dream 2000",
        "direct_url": "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version",
        "search_url": "https://dream2000.com/en/search?q=playstation+5",
        "search_urls": [
            "https://dream2000.com/en/search?q=playstation+5+slim+digital",
            "https://dream2000.com/en/collections/playstation-5",
            "https://dream2000.com/en/search?q=playstation+5",
        ],
        "slow_site": False,
    },
    "btech": {
        "name": "B.TECH",
        "direct_url": "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
        "direct_digital_url": "https://btech.com/en/p/ae4544fb-98e6-4a48-9936-81d93d9297d8?offering_id=43f26ce5-9675-4e56-b371-0b14226522b6",
        "search_url": "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB",
        "search_urls": [
            "https://btech.com/en/s?q=PlayStation+5+Slim+Disc+1TB",
            "https://btech.com/en/s?q=PlayStation+5+Slim+Digital",
        ],
        "slow_site": False,
    },
    "raya": {
        "name": "Raya Shop",
        "direct_url": None,
        "search_url": "https://www.rayashop.com/en/game-consoles",
        "search_urls": [
            "https://www.rayashop.com/en/catalogsearch/result/?q=playstation+5+slim+digital",
            "https://www.rayashop.com/en/game-consoles",
        ],
        "slow_site": False,
    },
    "amazon_eg": {
        "name": "Amazon Egypt",
        "direct_url": "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ",
        "search_url": "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en",
        "search_urls": [
            "https://www.amazon.eg/s?k=PlayStation+5+Slim+Disc+1TB&language=en",
            "https://www.amazon.eg/s?k=PlayStation+5+Slim+Digital+825GB&language=en",
        ],
        "slow_site": False,
    },
    "noon_eg": {
        "name": "Noon Egypt",
        "direct_url": "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab",
        "search_url": "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB",
        "search_urls": [
            "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Disc+1TB",
            "https://www.noon.com/egypt-en/search/?q=PlayStation+5+Slim+Digital",
        ],
        "slow_site": False,
    },
    "cairo_sales": {
        "name": "Cairo Sales",
        "direct_url": None,
        "search_url": "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc",
        "search_urls": [
            "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc",
        ],
        "slow_site": False,
    },
    "games2egypt": {
        "name": "Games2Egypt",
        "direct_url": "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty",
        "direct_digital_url": "https://www.games2egypt.com/Product/44282/sony-playstation-5-slim-console-digital-edition-825-gb-1y-warranty",
        "search_url": "https://www.games2egypt.com/playstation-5",
        "search_urls": [
            "https://www.games2egypt.com/Category/3289/ps5-consoles",
            "https://www.games2egypt.com/playstation-5",
        ],
        "slow_site": False,
    },
    "games_world_eg": {
        "name": "Games World Egypt",
        "direct_url": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty",
        "direct_digital_url": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-tra-digital-edition-825gb-ibs-1y-warranty",
        "search_url": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console",
        "search_urls": [
            "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console",
        ],
        "slow_site": False,
    },
    "elghazawy": {
        "name": "Elghazawy",
        "direct_url": "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01",
        "search_url": "https://elghazawy.com/en/search?keyword=PlayStation+5+Slim",
        "search_urls": [
            "https://elghazawy.com/en/search?keyword=PlayStation+5+Slim+Digital",
            "https://elghazawy.com/en/sub-category/playstation",
            "https://elghazawy.com/en/search?keyword=PlayStation+5+Slim",
        ],
        "slow_site": False,
    },
    "raneen": {
        "name": "Raneen",
        "direct_url": "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white",
        "search_url": "https://www.raneen.com/en/catalogsearch/result/?q=playstation+5+slim",
        "search_urls": [
            "https://www.raneen.com/en/catalogsearch/result/?q=playstation+5+slim+digital",
            "https://www.raneen.com/en/catalogsearch/result/?q=playstation+5+slim",
        ],
        "slow_site": False,
    },
    "miami_center": {
        "name": "Miami Center",
        "direct_url": None,
        "search_url": "https://miamicenters.com/product-category/gameconsoles/playstation/",
        "search_urls": [
            "https://miamicenters.com/?s=playstation+5+digital&post_type=product",
            "https://miamicenters.com/product-category/gameconsoles/playstation/",
            "https://miamicenters.com/?s=playstation+5&post_type=product",
        ],
        "slow_site": False,
    },
    "carrefour_eg": {
        "name": "Carrefour Egypt",
        "direct_url": None,
        "search_url": "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim",
        "search_urls": [
            "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim%20digital",
            "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim",
        ],
        "slow_site": False,
    },
    "el_hoda_tel": {
        "name": "El-Hoda Tel",
        "direct_url": "https://elhodatell.com/product/sony-playstation-5-cd-edition-%d8%af%d9%88%d9%84%d9%8a/",
        "search_url": "https://elhodatell.com/?s=playstation+5&post_type=product",
        "search_urls": [
            "https://elhodatell.com/?s=playstation+5&post_type=product",
        ],
        "slow_site": False,
    },
    "rizkalla": {
        "name": "Rizkalla",
        "direct_url": None,
        "direct_digital_url": "https://riz.shop/en/products/sony-playstation-5-slim-digital-edition-825-gb-1-controllers-white",
        "search_url": "https://riz.shop/en/search?q=playstation+5",
        "search_urls": [
            "https://riz.shop/en/search?q=playstation+5",
        ],
        "slow_site": False,
    },
    "sharaf_dg": {
        "name": "Sharaf DG Egypt",
        "direct_url": "https://egypt.sharafdg.com/product/sony-playstation-5-slim-console-blu-ray-edition-1tp-white/",
        "search_url": "https://egypt.sharafdg.com/?q=playstation%205&post_type=product",
        "search_urls": [
            "https://egypt.sharafdg.com/?q=playstation%205%20digital&post_type=product",
            "https://egypt.sharafdg.com/?q=playstation%205&post_type=product",
        ],
        "slow_site": False,
    },
    "al_sheikh": {
        "name": "Al Sheikh Stores",
        "direct_url": "https://alsheikhstores.com/products/sony-playstation-5-storage-1tb-with-cd-slim-standard-edition",
        "direct_digital_url": "https://alsheikhstores.com/products/sony-playstation-5-slim-digital-edition",
        "search_url": "https://alsheikhstores.com/search?q=playstation+5",
        "search_urls": [
            "https://alsheikhstores.com/search?q=playstation+5+digital",
            "https://alsheikhstores.com/search?q=playstation+5",
        ],
        "slow_site": False,
    },
    "elaraby": {
        "name": "El Araby Group",
        "direct_url": "https://www.elarabygroup.com/en/sony-playstation-ps5tm-slim-edition-white-color-cfi-2016",
        "search_url": "https://www.elarabygroup.com/en/gaming-and-entertainment/playstation/playstation5",
        "search_urls": [
            "https://www.elarabygroup.com/en/gaming-and-entertainment/playstation/playstation5",
        ],
        "slow_site": False,
    },
    "cairo_cart": {
        "name": "Cairo Cart",
        "direct_url": None,
        "search_url": "https://cairocart.com/en/catalogsearch/result/?q=playstation+5",
        "search_urls": [
            "https://cairocart.com/en/catalogsearch/result/?q=playstation+5+digital",
            "https://cairocart.com/en/catalogsearch/result/?q=playstation+5",
        ],
        "slow_site": False,
    },
    "ehab_center": {
        "name": "Ehab Center",
        "direct_url": "https://ehabcenter.com/ar/product/%D8%B3%D9%88%D9%86%D9%8A-%D8%A8%D9%84%D8%A7%D9%8A%D8%B3%D8%AA%D9%8A%D8%B4%D9%86-5-%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1-%D8%B3%D9%84%D9%8A%D9%85-%D9%85%D8%B9-%D8%B6%D9%85%D8%A7%D9%86-12-%D8%B4%D9%87%D8%B1-i/",
        "search_url": "https://ehabcenter.com/?s=playstation+5&post_type=product",
        "search_urls": [
            "https://ehabcenter.com/?s=playstation+5+digital&post_type=product",
            "https://ehabcenter.com/?s=playstation+5&post_type=product",
        ],
        "slow_site": False,
    },
    "shamy_stores": {
        "name": "Shamy Stores",
        "direct_url": "https://shamystores.com/products/ps5-slim-disc-matte-1y-warranty",
        "direct_digital_url": "https://shamystores.com/products/ps5-slim-digital-825gb",
        "search_url": "https://shamystores.com/search/suggest.json?q=playstation+5&resources[type]=product&resources[limit]=10",
        "search_urls": [
            "https://shamystores.com/search/suggest.json?q=playstation+5&resources[type]=product&resources[limit]=10",
        ],
        "shopify_suggest_only": True,
        "slow_site": False,
    },
    "taha_game_shop": {
        "name": "Taha Game Shop",
        "direct_url": "https://tahagame.com/product/playstation-5-slim-console-1-year-warranty-ibs/",
        "direct_digital_url": "https://tahagame.com/product/playstation-5-slim-console-digital-edition-825gb-3-months-warranty/",
        "search_url": "https://tahagame.com/wp-json/wc/store/v1/products?category=144&per_page=20",
        "search_urls": [
            "https://tahagame.com/wp-json/wc/store/v1/products?category=144&per_page=20",
        ],
        "wc_store_api_only": True,
        "slow_site": False,
    },
    "xprs": {
        "name": "XPRS",
        "direct_url": "https://myxprs.com/products/sony-ps5-slim-standard-edition-1-year-warranty",
        "direct_digital_url": "https://myxprs.com/products/sony-playstation-5-slim-digital-edition-1year-warranty",
        "search_url": "https://myxprs.com/search/suggest.json?q=playstation+5&resources[type]=product&resources[limit]=10",
        "search_urls": [
            "https://myxprs.com/search/suggest.json?q=playstation+5&resources[type]=product&resources[limit]=10",
        ],
        "shopify_suggest_only": True,
        "slow_site": False,
    },
    "kimo_store": {
        "name": "Kimo Store",
        "direct_url": "https://kimostore.net/products/sony-playstation-5-console-cfi-2116-slim-edition-1tb-ssd-6-months",
        "direct_digital_url": None,
        "search_url": "https://kimostore.net/search/suggest.json?q=playstation+5&resources[type]=product&resources[limit]=10",
        "search_urls": [
            "https://kimostore.net/search/suggest.json?q=playstation+5&resources[type]=product&resources[limit]=10",
        ],
        "shopify_suggest_only": True,
        "slow_site": False,
    },
}

STORE_DEFAULT_URLS = {
    "btech": "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
    "amazon_eg": "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ",
    "noon_eg": "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab",
    "dubai_phone": "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)",
    "vodafone_egypt": "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty",
    "2b_egypt": "https://2b.com.eg/en/sony-playstation-5-standard-slim.html",
    "dream_2000": "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version",
    "raya": "https://www.rayashop.com/en/game-consoles",
    "cairo_sales": "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc",
    "games2egypt": "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty",
    "games_world_eg": "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty",
    "elghazawy": "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01",
    "raneen": "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white",
    "miami_center": "https://miamicenters.com/product-category/gameconsoles/playstation/",
    "carrefour_eg": "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim",
    "el_hoda_tel": "https://elhodatell.com/product/sony-playstation-5-cd-edition-%d8%af%d9%88%d9%84%d9%8a/",
    "rizkalla": "https://riz.shop/en/search?q=playstation+5",
    "sharaf_dg": "https://egypt.sharafdg.com/product/sony-playstation-5-slim-console-blu-ray-edition-1tp-white/",
    "al_sheikh": "https://alsheikhstores.com/products/sony-playstation-5-storage-1tb-with-cd-slim-standard-edition",
    "elaraby": "https://www.elarabygroup.com/en/sony-playstation-ps5tm-slim-edition-white-color-cfi-2016",
    "cairo_cart": "https://cairocart.com/en/catalogsearch/result/?q=playstation+5",
    "ehab_center": "https://ehabcenter.com/ar/product/%D8%B3%D9%88%D9%86%D9%8A-%D8%A8%D9%84%D8%A7%D9%8A%D8%B3%D8%AA%D9%8A%D8%B4%D9%86-5-%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1-%D8%B3%D9%84%D9%8A%D9%85-%D9%85%D8%B9-%D8%B6%D9%85%D8%A7%D9%86-12-%D8%B4%D9%87%D8%B1-i/",
    "shamy_stores": "https://shamystores.com/products/ps5-slim-digital-825gb",
    "taha_game_shop": "https://tahagame.com/product/playstation-5-slim-console-digital-edition-825gb-3-months-warranty/",
    "xprs": "https://myxprs.com/products/sony-playstation-5-slim-digital-edition-1year-warranty",
    "kimo_store": "https://kimostore.net/products/sony-playstation-5-console-cfi-2116-slim-edition-1tb-ssd-6-months",
}

STORE_QNB_OFFER_PAGES = {
    "2b_egypt": {
        "name": "2B Egypt",
        "url": "https://2b.com.eg/en/bank-installment",
    },
    "dubai_phone": {
        "name": "Dubai Phone",
        "url": "https://www.dubaiphone.net/en/qnb",
    },
    "dream_2000": {
        "name": "Dream 2000",
        "url": "https://dream2000.com/en/pages/new-installment-design",
    },
    "raya": {
        "name": "Raya Shop",
        "url": "https://www.rayashop.com/en/installment-with-qnb-triple-zero",
    },
    "btech": {
        "name": "B.TECH",
        "url": "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
    },
}

STORE_DISPLAY_ORDER = [
    ("btech", "B.TECH"),
    ("amazon_eg", "Amazon Egypt"),
    ("noon_eg", "Noon Egypt"),
    ("dubai_phone", "Dubai Phone"),
    ("vodafone_egypt", "Vodafone Egypt"),
    ("2b_egypt", "2B Egypt"),
    ("dream_2000", "Dream 2000"),
    ("raya", "Raya Shop"),
    ("cairo_sales", "Cairo Sales"),
    ("games2egypt", "Games2Egypt"),
    ("games_world_eg", "Games World Egypt"),
    ("elghazawy", "Elghazawy"),
    ("raneen", "Raneen"),
    ("miami_center", "Miami Center"),
    ("carrefour_eg", "Carrefour Egypt"),
    ("el_hoda_tel", "El-Hoda Tel"),
    ("rizkalla", "Rizkalla"),
    ("sharaf_dg", "Sharaf DG Egypt"),
    ("al_sheikh", "Al Sheikh Stores"),
    ("elaraby", "El Araby Group"),
    ("cairo_cart", "Cairo Cart"),
    ("ehab_center", "Ehab Center"),
    ("shamy_stores", "Shamy Stores"),
    ("taha_game_shop", "Taha Game Shop"),
    ("xprs", "XPRS"),
    ("kimo_store", "Kimo Store"),
]

STORE_ALEXANDRIA_INFO: dict[str, dict[str, Any]] = {
    "btech": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Monthly Offers & in-store/app installments",
        "note": "Alexandria branches: Smouha, Sidi Gaber, Loran, El Seyouf, Attarin, Agami",
    },
    "amazon_eg": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE online checkout & bank installment promos",
        "note": "Online delivery to Alexandria",
    },
    "noon_eg": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE online checkout & bank installment promos",
        "note": "Online delivery to Alexandria",
    },
    "dubai_phone": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory & store NBE page",
        "note": "Alexandria branches: Smouha, Sidi Beshr, Agami",
    },
    "vodafone_egypt": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Alexandria branches citywide",
    },
    "2b_egypt": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Monthly Offers & store bank installment page",
        "note": "Alexandria branches: City Centre Gate 4, Smouha",
    },
    "dream_2000": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory & store installment page",
        "note": "Alexandria branches: Smouha, San Stefano Mall",
    },
    "raya": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Appliances Directory & store NBE Triple Zero page",
        "note": "Alexandria branches: Smouha, San Stefano/Gleem",
    },
    "cairo_sales": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory",
        "note": "Alexandria branch: City Centre Gate 5",
    },
    "games2egypt": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Alexandria branch: City Centre Gate 4",
    },
    "games_world_eg": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory (online delivery to Alexandria)",
        "note": "Online delivery to Alexandria — Cairo branches only",
    },
    "elghazawy": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Monthly Offers partner (online delivery to Alexandria)",
        "note": "Online delivery to Alexandria — Zagazig/Cairo branches only",
    },
    "raneen": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Appliances Directory",
        "note": "Alexandria branches: Mansheya, Karmouz, El Hadara, Agami",
    },
    "miami_center": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory",
        "note": "Alexandria branches: City Centre, Smouha, San Stefano, Miami, El Betash",
    },
    "carrefour_eg": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Alexandria branches: City Centre & branches",
    },
    "el_hoda_tel": {
        "has_alexandria_branch": False,
        "online_card_checkout": False,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory (Cairo branch only — excluded)",
        "note": "Cairo branch only — no Alexandria branch and no online card checkout",
    },
    "rizkalla": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Appliances & Monthly Offers",
        "note": "Alexandria branch: City Centre Alexandria",
    },
    "sharaf_dg": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE Electronics Directory (online delivery to Alexandria)",
        "note": "Online delivery to Alexandria — Cairo branches only",
    },
    "al_sheikh": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Online delivery to Alexandria — Cairo/Giza branches only",
    },
    "elaraby": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Alexandria branches: City Centre Gate 2, Attarin",
    },
    "cairo_cart": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Online delivery to Alexandria",
    },
    "ehab_center": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Alexandria branches: Sporting, Mandara, New Smouha Sky Line",
    },
    "shamy_stores": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "4 Alexandria branches: Smouha, San Stefano, City Centre Gate 3, Raml Station",
    },
    "taha_game_shop": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "3 Alexandria branches: Smouha (Mall Al-Basha), Sidi Bishr, Agami",
    },
    "xprs": {
        "has_alexandria_branch": False,
        "online_card_checkout": True,
        "nbe_partner": True,
        "nbe_connection": "NBE 12M 0-0-0 installments (powered by Tradeline)",
        "note": "Online delivery to Alexandria (powered by Tradeline — Cairo/Giza branches)",
    },
    "kimo_store": {
        "has_alexandria_branch": True,
        "online_card_checkout": True,
        "nbe_partner": False,
        "nbe_connection": "Standard NBE card only (no NBE store deal)",
        "note": "Alexandria branch: 178 Gamal Abdel Nasser St, Sidi Bishr",
    },
}


def is_offer_accessible_in_alexandria(store_key: str, channel: str = "") -> bool:
    """Return True if an offer/stock item can actually be bought in or delivered to Alexandria."""
    info = STORE_ALEXANDRIA_INFO.get(
        store_key, {"has_alexandria_branch": False, "online_card_checkout": True}
    )
    ch = (channel or "").lower()
    is_branch_only = any(
        w in ch for w in ("branch", "in store", "in-store", "فروع")
    ) and not any(w in ch for w in ("online", "اونلاين", "أونلاين"))
    if is_branch_only:
        return bool(info["has_alexandria_branch"])
    return bool(info["has_alexandria_branch"] or info["online_card_checkout"])


def is_nbe_partner_store(store_key: str) -> bool:
    """Return True if the store has a verified NBE installment partnership or deal connection."""
    return bool(STORE_ALEXANDRIA_INFO.get(store_key, {}).get("nbe_partner"))


def classify_nbe_buy_direction(
    store_key: str,
    price_egp: float | None,
    card_limit_egp: float = NBE_CREDIT_LIMIT_EGP,
) -> str | None:
    """Classify eligible PS5 purchase into Direction 1 (>50K physical Alex) or Direction 2 (<=50K online/Alex)."""
    if price_egp is None or float(price_egp) <= 0:
        return None
    if not is_offer_accessible_in_alexandria(store_key, "online"):
        return None
    if float(price_egp) > float(card_limit_egp):
        if bool(STORE_ALEXANDRIA_INFO.get(store_key, {}).get("has_alexandria_branch")):
            return "direction_1_physical_alex"
        return None
    return "direction_2_card_only"


def is_disc_steal(disc_price: float | None, best_digital_price: float | None) -> bool:
    """Return True if a PS5 Slim Disc 1TB price is a rare steal (within DISC_STEAL_MAX_DIFF_EGP of Digital)."""
    if disc_price is None or float(disc_price) < 30000:
        return False
    ref_digital = (
        float(best_digital_price)
        if (best_digital_price is not None and float(best_digital_price) >= 30000)
        else 47899.0
    )
    return float(disc_price) <= (ref_digital + DISC_STEAL_MAX_DIFF_EGP)


def get_best_eligible_digital_price(seen_stock: dict[str, Any]) -> float | None:
    """Return the cheapest eligible in-stock Slim Digital 825GB price across Alexandria/online stores."""
    prices: list[float] = []
    for store_key, st in (seen_stock or {}).items():
        if not isinstance(st, dict) or not st.get("in_stock"):
            continue
        if not is_offer_accessible_in_alexandria(store_key, "online"):
            continue
        models_map = st.get("models")
        if isinstance(models_map, dict):
            dig = models_map.get(PRIMARY_PS5_EDITION)
            if isinstance(dig, dict) and dig.get("in_stock") and dig.get("price_egp") is not None:
                p = float(dig["price_egp"])
                if p >= 30000 and classify_nbe_buy_direction(store_key, p) is not None:
                    prices.append(p)
        if st.get("edition") == PRIMARY_PS5_EDITION and st.get("price_egp") is not None:
            p = float(st["price_egp"])
            if p >= 30000 and classify_nbe_buy_direction(store_key, p) is not None:
                prices.append(p)
    return min(prices) if prices else None


TWO_CONTROLLER_RE = re.compile(
    r"(?:"
    r"\b(?:2|two|dual|double)\s*(?:x\s*)?(?:wireless\s*)?(?:dualsense\s*)?(?:wireless\s*)?controllers?\b|"
    r"\b(?:2|two)\s*(?:x\s*)?dualsense\b|"
    r"\b(?:extra|additional|second|2nd|\+)\s*(?:wireless\s*)?(?:dualsense\s*)?(?:wireless\s*)?controller\b|"
    r"\bdouble\s*pack\b|"
    r"2\s*(?:ذراع|دراع|يد\s*تحكم)|٢\s*(?:ذراع|دراع|يد\s*تحكم)|ذراعين|دراعين|يدين\s*تحكم|(?:ذراع|دراع)\s*(?:إضافي|اضافي)"
    r")",
    re.I,
)
TWO_CONTROLLER_TRAP_RE = re.compile(
    r"(?:charging\s*(?:station|dock)|dual\s*charg|for\s*2\s*controllers|ps4\s*controller)",
    re.I,
)


def has_two_controllers(text: str) -> bool:
    """Return True if a console listing clearly bundles 2 DualSense controllers."""
    if not text or TWO_CONTROLLER_TRAP_RE.search(text):
        return False
    return bool(TWO_CONTROLLER_RE.search(text))


def is_two_controller_edition(edition: str | None) -> bool:
    """Return True for a 2-controller PS5 bundle edition key."""
    return bool(edition and str(edition).endswith("_2c"))


def is_digital_edition(edition: str | None) -> bool:
    """Return True for Digital 825GB (1-controller or 2-controller bundle)."""
    return edition in ("slim_digital_825gb", "slim_digital_825gb_2c")


def is_bundle_steal(
    bundle_price: float | None,
    best_digital_price: float | None,
    is_disc: bool = False,
) -> bool:
    """Return True if a 2-controller bundle price is a steal (cheaper than adding a separate controller)."""
    if bundle_price is None or float(bundle_price) < 30000:
        return False
    ref_digital = (
        float(best_digital_price)
        if (best_digital_price is not None and float(best_digital_price) >= 30000)
        else 47899.0
    )
    max_price = ref_digital + BUNDLE_STEAL_MAX_EXTRA_EGP + (DISC_STEAL_MAX_DIFF_EGP if is_disc else 0.0)
    return float(bundle_price) <= max_price

QNB_DISPLAY_ORDER = [
    ("dubai_phone", "Dubai Phone"),
    ("vodafone_egypt", "Vodafone Egypt"),
    ("2b_egypt", "2B Egypt"),
    ("dream_2000", "Dream 2000"),
    ("btech", "B.TECH"),
    ("amazon_eg", "Amazon Egypt"),
    ("noon_eg", "Noon Egypt"),
    ("raya", "Raya Shop"),
    ("cairo_sales", "Cairo Sales"),
    ("games2egypt", "Games2Egypt"),
    ("games_world_eg", "Games World Egypt"),
    ("elghazawy", "Elghazawy"),
    ("switch_plus", "Switch Plus"),
    ("raneen", "Raneen"),
    ("miami_center", "Miami Center"),
    ("carrefour_eg", "Carrefour Egypt"),
    ("abdelaziz_stores", "Abdelaziz Stores"),
    ("mobilaty", "Mobilaty"),
    ("el_hoda_tel", "El-Hoda Tel"),
    ("rizkalla", "Rizkalla"),
    ("sharaf_dg", "Sharaf DG Egypt"),
    ("al_sheikh", "Al Sheikh Stores"),
    ("elaraby", "El Araby Group"),
    ("cairo_cart", "Cairo Cart"),
    ("ehab_center", "Ehab Center"),
    ("shamy_stores", "Shamy Stores"),
    ("taha_game_shop", "Taha Game Shop"),
    ("xprs", "XPRS"),
    ("kimo_store", "Kimo Store"),
]

NBE_PORTAL_PAGES = {
    "nbe_monthly": {
        "name": "NBE Monthly Offers",
        "url": "https://www.nbe.com.eg/NBE/E/#/EN/ProductCategory?inParams=%7B%22CategoryID%22%3A%22MonthlyOffers%22%7D",
    },
    "nbe_installments_dir": {
        "name": "NBE Ahly Installments Directory",
        "url": "https://www.nbe.com.eg/NBE/E/#/EN/ProductCategory?inParams=%7B%22CategoryID%22%3A%22installmentoffers%22%7D",
    },
}

STORE_NBE_OFFER_PAGES = {
    "dubai_phone": {
        "name": "Dubai Phone",
        "url": "https://www.dubaiphone.net/en/nbe",
    },
    "raya": {
        "name": "Raya Shop",
        "url": "https://www.rayashop.com/en/installment-with-nbe-triple-zero",
    },
    "2b_egypt": {
        "name": "2B Egypt",
        "url": "https://2b.com.eg/en/bank-installment",
    },
    "dream_2000": {
        "name": "Dream 2000",
        "url": "https://dream2000.com/en/pages/new-installment-design",
    },
    "xprs": {
        "name": "XPRS",
        "url": "https://myxprs.com/pages/easypayoffers",
    },
}

NBE_MERCHANT_NAMES = dict(QNB_DISPLAY_ORDER)

TELEGRAM_INLINE_BUTTONS = {
    "inline_keyboard": [
        [
            {"text": "Status", "callback_data": "cmd_status"},
            {"text": "Full Report", "callback_data": "cmd_full"},
            {"text": "Check Now", "callback_data": "cmd_check"},
        ]
    ]
}

TELEGRAM_BOT_COMMANDS = [
    {"command": "status", "description": "Latest update (short if no changes)"},
    {"command": "full", "description": "Full store-by-store report & bank offers"},
    {"command": "check", "description": "Run a fresh live check right now"},
    {"command": "testcall", "description": "Ring your iPhone to test the alarm"},
    {"command": "help", "description": "Show all available commands"},
]

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

BROWSER_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


_BOT_BLOCK_MARKERS = (
    "sorry! something went wrong",
    "dogs of amazon",
    "to discuss automated access",
    "enter the characters you see below",
    "type the characters you see in this image",
    "robot check",
    "api-services-support@amazon.com",
    "verify you are human",
    "cf-turnstile",
    "just a moment...",
    "attention required! | cloudflare",
    "checking your browser",
    "enable javascript and cookies to continue",
    "access denied",
    "request blocked",
    "you have been blocked",
    "pardon our interruption",
    "403 forbidden",
)

_REMOVED_PRODUCT_MARKERS = (
    "product not found",
    "item not found",
    "page not found",
    "this product is no longer available",
    "we couldn't find that page",
    "the page you requested could not be found",
    "404 not found",
    "error 404",
)


def _is_removed_product_page(
    html_text: str, page_text: str, status_code: int | None = None
) -> bool:
    """Detect clean HTTP 404 or store 'Product Not Found' pages (never treat bot blocks as removed)."""
    if status_code is not None and status_code in (403, 429, 500, 502, 503, 504):
        return False
    combined = f"{html_text}\n{page_text}".lower()
    if any(marker in combined for marker in _BOT_BLOCK_MARKERS):
        return False
    if status_code == 404:
        return True
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html_text or "", flags=re.IGNORECASE | re.DOTALL)
    title_lower = (title_match.group(1) if title_match else "").lower()
    if any(marker in title_lower for marker in _REMOVED_PRODUCT_MARKERS):
        return True
    page_lower = (page_text or "").lower()
    return any(marker in page_lower for marker in _REMOVED_PRODUCT_MARKERS)


def is_blocked_or_error_page(
    html_text: str, page_text: str, status_code: int | None = None
) -> tuple[bool, str]:
    """Detect bot challenges, WAF blocks, 403/503 errors, or empty/stub responses."""
    if status_code is not None and status_code in (403, 429, 500, 502, 503, 504):
        return True, f"http_{status_code}"

    combined = f"{html_text}\n{page_text}".lower()
    for marker in _BOT_BLOCK_MARKERS:
        if marker in combined:
            return True, f"marker:{marker}"

    if _is_removed_product_page(html_text, page_text, status_code=status_code):
        return False, "not_found"

    if len(page_text.strip()) < 250:
        return True, "empty_or_short_page"
    return False, "ok"


_BLOCKED_ASSET_URL_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|eot|mp4|webm|mp3)(?:\?|$)",
    re.IGNORECASE,
)


class BrowserFetcher:
    """Lazy headless Chromium helper used when plain HTTP requests are blocked or JS-rendered."""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None
        self._context = None
        self._unavailable = False

    def _ensure_context(self):
        if self._unavailable:
            return None
        if self._context is not None:
            return self._context
        if sync_playwright is None:
            self._unavailable = True
            return None
        try:
            self._pw = sync_playwright().start()
            try:
                self._browser = self._pw.chromium.launch(
                    headless=True,
                    channel="chrome",
                    args=[
                        "--disable-blink-features=AutomationControlled",
                    ],
                )
            except Exception:
                self._browser = self._pw.chromium.launch(
                    headless=True,
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--disable-http2",
                    ],
                )
            self._context = self._browser.new_context(
                user_agent=BROWSER_UA,
                viewport={"width": 1366, "height": 900},
                locale="en-US",
                timezone_id="Africa/Cairo",
            )
            self._context.set_default_timeout(18000)
            self._context.set_default_navigation_timeout(18000)
            return self._context
        except Exception as exc:
            print(f"[WARN] Playwright browser unavailable: {exc}")
            self._unavailable = True
            return None

    def fetch_html(
        self, url: str, slow_site: bool = False, wait_selector: str | None = None
    ) -> str | None:
        """Render a web page in headless Chromium (blocking heavy assets) and return HTML content."""
        ctx = self._ensure_context()
        if ctx is None:
            return None
        page = ctx.new_page()
        timeout_ms = 18000 if slow_site else 16000
        settle_ms = 2200 if slow_site else 1500
        try:
            page.route(_BLOCKED_ASSET_URL_RE, lambda route: route.abort())
            resp = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            status_code = resp.status if resp is not None else None
            if wait_selector:
                try:
                    page.wait_for_selector(wait_selector, timeout=5000)
                except Exception:
                    pass
            page.wait_for_timeout(settle_ms)
            try:
                content = page.content()
            except Exception as content_exc:
                if "navigating" in str(content_exc).lower():
                    page.wait_for_timeout(1500)
                    content = page.content()
                else:
                    raise
            soup = BeautifulSoup(content, "html.parser")
            text = soup.get_text(" ", strip=True)
            if _is_removed_product_page(content, text, status_code=status_code):
                return content
            blocked, reason = is_blocked_or_error_page(content, text, status_code=status_code)
            if blocked:
                print(f"[WARN] Bot/error page detected on {url} ({reason}); skipping.")
                return None
            return content
        except Exception as exc:
            print(f"[WARN] Browser HTML fetch failed for {url}: {exc}")
            return None
        finally:
            try:
                page.unroute_all(behavior="ignoreErrors")
            except Exception:
                pass
            try:
                page.close(run_before_unload=False)
            except Exception:
                pass

    def capture_screenshot(self, url: str, out_path: Path, slow_site: bool = False) -> bool:
        """Capture a PNG screenshot of a live store page in headless Chromium."""
        ctx = self._ensure_context()
        if ctx is None:
            return False
        page = ctx.new_page()
        timeout_ms = 30000
        settle_ms = 5000 if slow_site else 4000
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(settle_ms)
            page.screenshot(path=str(out_path), full_page=False)
            return out_path.exists() and out_path.stat().st_size >= 5000
        except Exception as exc:
            print(f"[WARN] Browser screenshot failed for {url}: {exc}")
            return False
        finally:
            page.close()

    def fetch_bytes(self, url: str) -> tuple[bytes, str] | None:
        """Fetch raw bytes (e.g., PDF documents) via Playwright's browser request context."""
        ctx = self._ensure_context()
        if ctx is None:
            return None
        try:
            resp = ctx.request.get(url, timeout=30000)
            if not resp.ok:
                print(f"[WARN] Browser request failed for {url}: HTTP {resp.status}")
                return None
            ctype = resp.headers.get("content-type", "")
            return resp.body(), ctype
        except Exception as exc:
            print(f"[WARN] Browser bytes fetch failed for {url}: {exc}")
            return None

    def close(self) -> None:
        """Shut down Playwright browser resources cleanly."""
        for obj in (self._context, self._browser, self._pw):
            if obj is not None:
                try:
                    obj.close() if obj is not self._pw else obj.stop()
                except Exception:
                    pass
        self._context = None
        self._browser = None
        self._pw = None


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def format_utc(dt: datetime) -> str:
    """Format a UTC datetime as ISO-8601 ending with Z."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: str | None) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp string safely."""
    if not value:
        return None
    try:
        normalized = value.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def load_state() -> dict[str, Any]:
    """Load state.json or return an empty default structure."""
    if not STATE_FILE.exists():
        return {
            "last_laptop_heartbeat": None,
            "last_run_source": "github",
            "last_run_timestamp": None,
            "previous_check_timestamp": None,
            "last_changes": [],
            "has_changes_from_previous": False,
            "last_audit": None,
            "last_daily_ping_date": None,
            "consecutive_degraded_runs": 0,
            "last_health_alert_date": None,
            "consecutive_store_failures": {},
            "store_failure_alerted_date": {},
            "telegram_last_update_id": 0,
            "pending_github_alert": False,
            "last_github_alert_summary": None,
            "nbe_enabled": False,
            "price_history": {},
            "call_alerts_muted_until_utc": None,
            "last_morning_briefing_date": None,
            "seen_offers": {
                "qnb_dec_2026_18_24m": [],
                "qnb_nov_2026_18_24m": [],
                "qnb_dec_2026_non_qualifying": [],
                "qnb_news_alerts": [],
                "qnb_pdf_hashes": {},
                "qnb_known_doc_links": [],
                "nbe_dec_2026_18_24m": [],
                "nbe_dec_2026_non_qualifying": [],
                "nbe_news_alerts": [],
                "nbe_page_hashes": {},
                "nbe_offer_daily_pings": {},
                "extra_egypt_promos": [],
            },
            "seen_stock": {},
        }
    with STATE_FILE.open("r", encoding="utf-8-sig") as fh:
        data = json.load(fh)
    data.setdefault("previous_check_timestamp", None)
    data.setdefault("last_changes", [])
    data.setdefault("has_changes_from_previous", False)
    data.setdefault("last_audit", None)
    data.setdefault("last_daily_ping_date", None)
    data.setdefault("consecutive_degraded_runs", 0)
    data.setdefault("last_health_alert_date", None)
    data.setdefault("consecutive_store_failures", {})
    data.setdefault("store_failure_alerted_date", {})
    data.setdefault("telegram_last_update_id", 0)
    data.setdefault("nbe_enabled", False)
    data.setdefault("price_history", {})
    data.setdefault("call_alerts_muted_until_utc", None)
    data.setdefault("last_morning_briefing_date", None)
    data.setdefault("seen_offers", {})
    data["seen_offers"].setdefault("qnb_dec_2026_18_24m", [])
    data["seen_offers"].setdefault("qnb_nov_2026_18_24m", [])
    data["seen_offers"].setdefault("qnb_dec_2026_non_qualifying", [])
    data["seen_offers"].setdefault("qnb_news_alerts", [])
    data["seen_offers"].setdefault("qnb_pdf_hashes", {})
    data["seen_offers"].setdefault("qnb_known_doc_links", [])
    data["seen_offers"].setdefault("nbe_dec_2026_18_24m", [])
    data["seen_offers"].setdefault("nbe_dec_2026_non_qualifying", [])
    data["seen_offers"].setdefault("nbe_news_alerts", [])
    data["seen_offers"].setdefault("nbe_page_hashes", {})
    data["seen_offers"].setdefault("nbe_offer_daily_pings", {})
    data["seen_offers"].setdefault("extra_egypt_promos", [])
    data.setdefault("seen_stock", {})
    return data


def _sanitize_exception_text(exc: BaseException | str) -> str:
    """Redact bot tokens, API keys, and query credentials before logging exception strings."""
    msg = str(exc or "")
    msg = re.sub(r"\bbot\d+:[0-9A-Za-z_-]+", "bot<REDACTED>", msg)
    msg = re.sub(r"\bbot[0-9A-Za-z_:-]{12,}", "bot<REDACTED>", msg)
    msg = re.sub(r"\bEAA[0-9A-Za-z_-]{20,}", "EAA<REDACTED>", msg)
    msg = re.sub(r"(Bearer\s+)[^\s'\"]+", r"\1<REDACTED>", msg, flags=re.IGNORECASE)
    msg = re.sub(
        r"((?:^|[?&\s'\"])(?:key|user|token|api_key|apikey|phone)=)[^&\s'\"]+",
        r"\1<REDACTED>",
        msg,
        flags=re.IGNORECASE,
    )
    return msg


def save_state(state: dict[str, Any]) -> None:
    """Persist state.json atomically via sibling .tmp + fsync + os.replace."""
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = STATE_FILE.with_name(f"{STATE_FILE.name}.tmp.{os.getpid()}.{threading.get_ident()}")
    payload = json.dumps(state, indent=2, ensure_ascii=False) + "\n"
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, STATE_FILE)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def build_session() -> requests.Session:
    """Create a requests session configured with realistic browser headers."""
    session = requests.Session()
    session.headers.update(BROWSER_HEADERS)
    return session


def extract_pdf_text(content: bytes) -> str:
    """Extract text from PDF bytes."""
    reader = PdfReader(io.BytesIO(content))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages)


def _is_valid_pdf_bytes(raw: bytes | None) -> bool:
    """Reject tiny HTML error pages even if a server labels them application/pdf."""
    return bool(raw) and len(raw) >= 10000 and raw[:5] == b"%PDF-"


def _load_pdf_ocr_cache() -> dict[str, str]:
    """Load cached Gemini Vision PDF OCR transcripts keyed by uppercase SHA256."""
    if not PDF_OCR_CACHE_FILE.exists():
        return {}
    try:
        data = json.loads(PDF_OCR_CACHE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k).upper(): str(v) for k, v in data.items() if k and v}
    except Exception:
        pass
    return {}


def _save_pdf_ocr_cache(cache: dict[str, str]) -> None:
    """Persist PDF OCR transcripts locally under logs/ to avoid redundant Gemini calls."""
    if not cache:
        return
    try:
        PDF_OCR_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        PDF_OCR_CACHE_FILE.write_text(
            json.dumps(cache, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    except Exception:
        pass


def _ocr_pdf_with_gemini(pdf_bytes: bytes, label: str = "") -> str:
    """Use free Gemini Vision (gemini-3.5-flash-lite) to transcribe a scanned-image PDF flyer."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key or not _is_valid_pdf_bytes(pdf_bytes) or len(pdf_bytes) > 8_000_000:
        return ""
    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent"
    )
    prompt = (
        "Transcribe ALL text and numbers from this QNB Egypt installment flyer accurately. "
        "Include merchant/store names, installment tenures in months (e.g. 6, 12, 18, 24), "
        "interest rate %, administrative fee %, down payment %, eligible credit cards, "
        "offer validity/expiry dates, branches vs online details, and any SMS activation code (e.g. 1177). "
        "Do not guess values that are not shown."
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": "application/pdf",
                            "data": base64.b64encode(pdf_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
    }
    try:
        resp = requests.post(
            endpoint,
            headers={"x-goog-api-key": api_key},
            json=payload,
            timeout=35,
        )
        if resp.status_code != 200:
            print(f"[INFO] Gemini PDF OCR HTTP {resp.status_code} for {label or 'flyer'}.")
            return ""
        data = resp.json()
        parts = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [])
        )
        transcript = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
        if transcript:
            print(f"[INFO] Gemini Vision OCR read {len(transcript)} chars from scanned PDF {label or 'flyer'}.")
        return transcript
    except Exception as exc:
        print(f"[INFO] Gemini PDF OCR skipped for {label or 'flyer'}: {_sanitize_exception_text(exc)}")
        return ""


def _decode_pdf_bytes_with_ocr(
    raw: bytes,
    label: str = "",
    ocr_cache: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Extract text from valid PDF bytes, falling back to Gemini Vision OCR for scanned PDFs."""
    sha = hashlib.sha256(raw).hexdigest().upper()
    text = ""
    try:
        text = extract_pdf_text(raw)
    except Exception as exc:
        print(f"[WARN] PDF parse failed for {label or 'document'}: {exc}")
        text = ""
    if len(text.strip()) < 80:
        if ocr_cache is not None and sha in ocr_cache:
            return ocr_cache[sha], sha
        ocr_text = _ocr_pdf_with_gemini(raw, label=label)
        if ocr_text:
            if ocr_cache is not None:
                ocr_cache[sha] = ocr_text
            return ocr_text, sha
    return text, sha


def fetch_pdf_bytes_and_text(
    session: requests.Session,
    browser: BrowserFetcher,
    url: str,
    ocr_cache: dict[str, str] | None = None,
) -> tuple[str, str | None]:
    """Fetch raw PDF bytes, compute SHA256 hex digest, and extract PDF text (with scanned-PDF OCR fallback)."""
    for attempt in range(2):
        try:
            resp = session.get(url, timeout=20, allow_redirects=True)
            if resp.status_code not in (403, 429, 500, 502, 503, 504):
                resp.raise_for_status()
                if _is_valid_pdf_bytes(resp.content):
                    return _decode_pdf_bytes_with_ocr(
                        resp.content, label=url.rsplit("/", 1)[-1], ocr_cache=ocr_cache
                    )
                if attempt == 0:
                    time.sleep(1.5)
                    continue
        except Exception as exc:
            print(f"[INFO] Direct PDF fetch failed for {url} ({exc}); trying headless browser.")
            break

    fetched = browser.fetch_bytes(url)
    if fetched is not None:
        raw, _ctype = fetched
        if _is_valid_pdf_bytes(raw):
            return _decode_pdf_bytes_with_ocr(
                raw, label=url.rsplit("/", 1)[-1], ocr_cache=ocr_cache
            )
    return "", None


def _prefetch_single_http(url: str, timeout_sec: int = 7) -> tuple[str, tuple[str, BeautifulSoup | None, str]]:
    """Fetch a single URL over plain HTTP inside a worker thread; mark 'needs_browser' if browser needed."""
    sess = build_session()
    try:
        resp = sess.get(url, timeout=timeout_sec, allow_redirects=True)
        if resp.status_code == 404:
            soup = BeautifulSoup(resp.text, "html.parser")
            return url, (soup.get_text(" ", strip=True), soup, "not_found")
        if resp.status_code in (403, 429, 500, 502, 503, 504):
            return url, ("", None, "needs_browser")
        resp.raise_for_status()
        ctype = resp.headers.get("Content-Type", "").lower()
        if "pdf" in ctype or resp.content[:4] == b"%PDF":
            return url, (extract_pdf_text(resp.content), None, "ok")
        soup = BeautifulSoup(resp.text, "html.parser")
        text = soup.get_text(" ", strip=True)
        if _is_removed_product_page(resp.text, text, status_code=resp.status_code):
            return url, (text, soup, "not_found")
        blocked, _ = is_blocked_or_error_page(resp.text, text, status_code=resp.status_code)
        if not blocked and len(text) >= 800:
            return url, (text, soup, "ok")
        return url, ("", None, "needs_browser")
    except Exception:
        return url, ("", None, "needs_browser")
    finally:
        try:
            sess.close()
        except Exception:
            pass


def _prefetch_domain_urls(
    domain_urls: list[str], timeout_sec: int = 7
) -> list[tuple[str, tuple[str, BeautifulSoup | None, str]]]:
    """Fetch all URLs for one host sequentially with a tiny gap so we avoid per-host 429 limits."""
    out: list[tuple[str, tuple[str, BeautifulSoup | None, str]]] = []
    for idx, u in enumerate(domain_urls):
        if idx > 0:
            time.sleep(0.25)
        out.append(_prefetch_single_http(u, timeout_sec=timeout_sec))
    return out


def _prefetch_http_batch(
    urls: list[str], max_workers: int = 10, timeout_sec: int = 7
) -> dict[str, tuple[str, BeautifulSoup | None, str]]:
    """Concurrently prefetch plain-HTTP pages grouped by host so failed URLs skip duplicate HTTP retries."""
    unique_urls = [u for u in dict.fromkeys(urls) if u]
    if not unique_urls:
        return {}
    by_domain: dict[str, list[str]] = {}
    for u in unique_urls:
        host = urlparse(u).netloc.lower() or u
        by_domain.setdefault(host, []).append(u)

    cached: dict[str, tuple[str, BeautifulSoup | None, str]] = {}
    with ThreadPoolExecutor(max_workers=min(max_workers, len(by_domain))) as pool:
        futures = [pool.submit(_prefetch_domain_urls, d_urls, timeout_sec) for d_urls in by_domain.values()]
        for fut in as_completed(futures):
            try:
                for u, result in fut.result():
                    cached[u] = result
            except Exception:
                pass
    return cached


def fetch_document_with_status(
    session: requests.Session,
    browser: BrowserFetcher,
    url: str,
    prefer_browser_if_html_empty: bool = True,
    slow_site: bool = False,
    http_cache: dict[str, tuple[str, BeautifulSoup | None, str]] | None = None,
) -> tuple[str, BeautifulSoup | None, str]:
    """Fetch HTML or PDF and return (text, soup, status) where status is 'ok', 'not_found', 'blocked', or 'error'."""
    skip_http = False
    if http_cache and url in http_cache:
        c_text, c_soup, c_status = http_cache[url]
        if c_status in ("ok", "not_found"):
            return c_text, c_soup, c_status
        if c_status == "needs_browser":
            skip_http = True

    timeout_sec = 8 if slow_site else 10
    saw_block = False
    if not skip_http:
        try:
            resp = session.get(url, timeout=timeout_sec, allow_redirects=True)
            if resp.status_code == 404:
                soup = BeautifulSoup(resp.text, "html.parser")
                return soup.get_text(" ", strip=True), soup, "not_found"
            if resp.status_code in (403, 429, 500, 502, 503, 504):
                saw_block = True
                print(f"[INFO] HTTP {resp.status_code} for {url}; trying headless browser.")
            else:
                resp.raise_for_status()
                ctype = resp.headers.get("Content-Type", "").lower()
                if "pdf" in ctype or resp.content[:4] == b"%PDF":
                    return extract_pdf_text(resp.content), None, "ok"
                soup = BeautifulSoup(resp.text, "html.parser")
                text = soup.get_text(" ", strip=True)
                if _is_removed_product_page(resp.text, text, status_code=resp.status_code):
                    return text, soup, "not_found"
                blocked, reason = is_blocked_or_error_page(resp.text, text, status_code=resp.status_code)
                if blocked:
                    saw_block = True
                    print(f"[INFO] Blocked/challenge page via HTTP ({reason}) for {url}; retrying in headless browser.")
                elif not prefer_browser_if_html_empty or len(text) >= 800:
                    return text, soup, "ok"
                else:
                    print(f"[INFO] Short response ({len(text)} chars) for {url}; retrying in headless browser.")
        except Exception as exc:
            print(f"[INFO] HTTP fetch failed for {url} ({exc}); trying headless browser.")

    if "/document/" in url.lower() or url.lower().endswith(".pdf"):
        fetched = browser.fetch_bytes(url)
        if fetched is None:
            return "", None, ("blocked" if saw_block else "error")
        raw, ctype = fetched
        if "pdf" in ctype.lower() or raw[:4] == b"%PDF":
            try:
                return extract_pdf_text(raw), None, "ok"
            except Exception as exc:
                print(f"[WARN] Browser PDF parse failed for {url}: {exc}")
                return "", None, "error"
        decoded = raw.decode("utf-8", errors="ignore")
        soup = BeautifulSoup(decoded, "html.parser")
        text = soup.get_text(" ", strip=True)
        if _is_removed_product_page(decoded, text):
            return text, soup, "not_found"
        blocked, _ = is_blocked_or_error_page(decoded, text)
        if blocked:
            return "", None, "blocked"
        return text, soup, "ok"

    html_doc = browser.fetch_html(url, slow_site=slow_site)
    if not html_doc:
        return "", None, "blocked"
    soup = BeautifulSoup(html_doc, "html.parser")
    text = soup.get_text(" ", strip=True)
    if _is_removed_product_page(html_doc, text):
        return text, soup, "not_found"
    blocked, _ = is_blocked_or_error_page(html_doc, text)
    if blocked:
        return "", None, "blocked"
    return text, soup, "ok"


def fetch_document(
    session: requests.Session,
    browser: BrowserFetcher,
    url: str,
    prefer_browser_if_html_empty: bool = True,
    slow_site: bool = False,
    http_cache: dict[str, tuple[str, BeautifulSoup | None, str]] | None = None,
) -> tuple[str, BeautifulSoup | None]:
    """Fetch HTML or PDF via requests first, falling back to Playwright Chromium if blocked or empty."""
    text, soup, _ = fetch_document_with_status(
        session,
        browser,
        url,
        prefer_browser_if_html_empty=prefer_browser_if_html_empty,
        slow_site=slow_site,
        http_cache=http_cache,
    )
    return text, soup


def send_telegram_message(text: str, with_buttons: bool = False) -> bool:
    """Send an HTML-formatted message via the Telegram Bot API."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[WARN] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing; alert not sent.")
        return False

    endpoint = f"https://api.telegram.org/bot{token}/sendMessage"
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if with_buttons:
        payload["reply_markup"] = TELEGRAM_INLINE_BUTTONS
    try:
        resp = requests.post(endpoint, json=payload, timeout=15)
        resp.raise_for_status()
        return True
    except requests.RequestException as exc:
        print(f"[WARN] Telegram delivery failed: {_sanitize_exception_text(exc)}")
        return False


def send_telegram_photo(
    photo_path: Path,
    caption: str,
    with_buttons: bool = False,
    store_name: str = "",
) -> bool:
    """Send a live screenshot photo + caption via Telegram sendPhoto, falling back to text."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        print("[WARN] TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing; photo not sent.")
        return False
    if not photo_path.exists() or photo_path.stat().st_size < 5000:
        return send_telegram_message(caption, with_buttons=with_buttons)

    caption_to_send = caption
    if len(caption) > 1000:
        send_telegram_message(caption, with_buttons=with_buttons)
        suffix = f" - {html.escape(store_name)}" if store_name else ""
        caption_to_send = f"<b>Live Page Screenshot Proof{suffix}</b>\nCaptured right now from the online checker."

    endpoint = f"https://api.telegram.org/bot{token}/sendPhoto"
    form_data: dict[str, str] = {
        "chat_id": chat_id,
        "caption": caption_to_send,
        "parse_mode": "HTML",
    }
    if with_buttons:
        form_data["reply_markup"] = json.dumps(TELEGRAM_INLINE_BUTTONS)

    try:
        with photo_path.open("rb") as fh:
            resp = requests.post(endpoint, data=form_data, files={"photo": fh}, timeout=25)
        resp.raise_for_status()
        return True
    except requests.RequestException as exc:
        print(f"[WARN] Telegram sendPhoto failed ({_sanitize_exception_text(exc)}); falling back to text.")
        if len(caption) <= 1000:
            return send_telegram_message(caption, with_buttons=with_buttons)
        return True


def build_callmebot_url(user: str, message: str) -> str:
    """Build a CallMeBot voice-call URL with whitespace normalized and message <= 240 chars."""
    clean = re.sub(r"\s+", " ", message or "").strip()
    if len(clean) > 240:
        clean = clean[:237].rstrip() + "..."
    query = urlencode(
        {
            "user": user.strip(),
            "text": clean,
            "lang": "en-US-Standard-B",
            "rpt": "2",
            "cc": "no",
        }
    )
    return f"https://api.callmebot.com/start.php?{query}"


def send_callmebot_voice_alert(message: str) -> bool:
    """Ring the user's Telegram via CallMeBot voice call (used ONLY on confirmed direct hits)."""
    user = os.environ.get("CALLMEBOT_USER", "").strip()
    if not user or not (message or "").strip():
        return False
    url = build_callmebot_url(user, message)
    try:
        resp = requests.get(url, timeout=15)
        print(f"[INFO] CallMeBot voice call alert triggered (status={resp.status_code}).")
        return bool(resp.ok)
    except requests.RequestException as exc:
        print(f"[WARN] CallMeBot voice call alert failed: {_sanitize_exception_text(exc)}")
        return False


def normalize_whatsapp_phone(phone: str) -> str:
    """Keep digits only for CallMeBot WhatsApp phone numbers (e.g. +20 100-123-4567 -> 201001234567)."""
    return re.sub(r"\D+", "", str(phone or ""))


def html_to_whatsapp_text(html_msg: str, max_len: int = 1100) -> str:
    """Convert Telegram HTML alerts into clean WhatsApp-formatted plain text."""
    text = str(html_msg or "")

    def _replace_link(match: re.Match[str]) -> str:
        url = html.unescape(match.group(1)).strip()
        label = re.sub(r"<[^>]+>", "", match.group(2) or "").strip()
        label = html.unescape(label)
        if not label or label == url or url in label:
            return url
        return f"{label} ({url})"

    text = re.sub(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', _replace_link, text, flags=re.I | re.S)
    text = re.sub(r"<\s*br\s*/?\s*>", "\n", text, flags=re.I)
    text = re.sub(r"<\s*(?:b|strong)\s*>(.*?)<\s*/\s*(?:b|strong)\s*>", r"*\1*", text, flags=re.I | re.S)
    text = re.sub(r"<\s*(?:i|em)\s*>(.*?)<\s*/\s*(?:i|em)\s*>", r"_\1_", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    suffix = "\n... (Full details on Telegram)"
    if max_len > len(suffix) and len(text) > max_len:
        text = text[: max_len - len(suffix)].rstrip() + suffix
    elif len(text) > max_len:
        text = text[:max_len].rstrip()
    return text


def build_whatsapp_callmebot_url(phone: str, apikey: str, message: str, max_len: int = 1100) -> str:
    """Build a CallMeBot free WhatsApp alert URL."""
    clean = html_to_whatsapp_text(message, max_len=max_len)
    query = urlencode(
        {
            "phone": normalize_whatsapp_phone(phone),
            "text": clean,
            "apikey": apikey.strip(),
        }
    )
    return f"https://api.callmebot.com/whatsapp.php?{query}"


def format_meta_wa_template_params(
    html_msg: str,
    max_headline: int = 120,
    max_details: int = 900,
) -> tuple[str, str]:
    """Extract sanitized single-line (headline, details) parameters for Meta WhatsApp templates."""
    plain = html_to_whatsapp_text(html_msg, max_len=1500)
    raw_lines = [line.strip() for line in plain.splitlines() if line.strip()]
    if not raw_lines:
        return "Urgent Update", "Check your Telegram app for details."

    def _clean_param(val: str) -> str:
        # Meta Error 132018 forbids \n, \r, \t, or >4 consecutive spaces inside template variables.
        return re.sub(r"\s+", " ", str(val or "")).strip()

    headline = _clean_param(raw_lines[0].replace("*", "").replace("_", ""))
    if not headline:
        headline = "Urgent Update"
    if len(headline) > max_headline:
        headline = headline[: max_headline - 3].rstrip() + "..."

    if len(raw_lines) > 1:
        details = _clean_param(" | ".join(raw_lines[1:]))
    else:
        details = headline
    if not details:
        details = headline
    suffix = " ... (Full details on Telegram)"
    if max_details > len(suffix) and len(details) > max_details:
        details = details[: max_details - len(suffix)].rstrip() + suffix
    elif len(details) > max_details:
        details = details[:max_details].rstrip()
    return headline, details


def build_meta_whatsapp_payload(
    to_phone: str,
    message: str,
    template_name: str = "ps5_watcher_alert",
    template_lang: str = "en_US",
) -> dict[str, Any]:
    """Build an official Meta WhatsApp Cloud API template message payload."""
    headline, details = format_meta_wa_template_params(message)
    return {
        "messaging_product": "whatsapp",
        "to": normalize_whatsapp_phone(to_phone),
        "type": "template",
        "template": {
            "name": (template_name or "ps5_watcher_alert").strip() or "ps5_watcher_alert",
            "language": {"code": (template_lang or "en_US").strip() or "en_US"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "text": headline},
                        {"type": "text", "text": details},
                    ],
                }
            ],
        },
    }


def is_meta_whatsapp_configured() -> bool:
    """Return True when official Meta WhatsApp Cloud API credentials are present."""
    return bool(
        os.environ.get("META_WA_TOKEN", "").strip()
        and os.environ.get("META_WA_PHONE_NUMBER_ID", "").strip()
        and normalize_whatsapp_phone(os.environ.get("META_WA_TO", ""))
    )


def is_whatsapp_configured() -> bool:
    """Return True when either Meta official WhatsApp or CallMeBot WhatsApp is configured."""
    return is_meta_whatsapp_configured() or bool(
        normalize_whatsapp_phone(os.environ.get("WHATSAPP_PHONE", ""))
        and os.environ.get("WHATSAPP_APIKEY", "").strip()
    )


def _log_meta_wa_alert_to_worker(wamid: str, message_html: str) -> None:
    """Best-effort log of outgoing Meta WhatsApp alert text keyed by wamid for swipe-to-reply context."""
    token = os.environ.get("CALL_TRIGGER_TOKEN", "").strip()
    if not token:
        env_path = REPO_ROOT / ".env"
        if env_path.exists():
            try:
                for line in env_path.read_text(encoding="utf-8").splitlines():
                    s = line.strip()
                    if s.startswith("CALL_TRIGGER_TOKEN="):
                        token = s.split("=", 1)[1].strip().strip('"').strip("'")
                        break
            except Exception:
                pass
    if not token:
        return
    base_url = os.environ.get(
        "WORKER_BASE_URL", "https://ps5-qnb-monitor-worker.alyelshaeb.workers.dev"
    ).strip().rstrip("/")
    plain_text = html_to_whatsapp_text(message_html, max_len=1000)
    if not plain_text:
        return
    try:
        requests.post(
            f"{base_url}/wa-alert-log",
            headers={
                "X-Jarvis-Token": token,
                "User-Agent": "antigravity-monitor/1.0",
                "Content-Type": "application/json",
            },
            json={"wamid": str(wamid or "").strip(), "text": plain_text},
            timeout=5,
        )
    except Exception:
        pass


def send_meta_whatsapp_alert(message: str, timeout: int = 15) -> bool:
    """Send an urgent alert via official Meta WhatsApp Cloud API (template with 24h text fallback)."""
    token = os.environ.get("META_WA_TOKEN", "").strip()
    phone_id = os.environ.get("META_WA_PHONE_NUMBER_ID", "").strip()
    to_phone = normalize_whatsapp_phone(os.environ.get("META_WA_TO", ""))
    template_name = os.environ.get("META_WA_TEMPLATE", "ps5_watcher_alert").strip() or "ps5_watcher_alert"
    template_lang = os.environ.get("META_WA_TEMPLATE_LANG", "en_US").strip() or "en_US"
    api_ver = os.environ.get("META_WA_API_VERSION", "v22.0").strip() or "v22.0"

    if not token or not phone_id or not to_phone or not (message or "").strip():
        return False

    endpoint = f"https://graph.facebook.com/{api_ver}/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = build_meta_whatsapp_payload(
        to_phone=to_phone,
        message=message,
        template_name=template_name,
        template_lang=template_lang,
    )
    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
        if resp.ok:
            try:
                body_json = resp.json()
            except ValueError:
                body_json = {}
            msgs = body_json.get("messages")
            if msgs:
                wamid = str((msgs[0] or {}).get("id") or "") if isinstance(msgs, list) and msgs else ""
                _log_meta_wa_alert_to_worker(wamid, message)
                return True
        err_code = None
        err_msg = ""
        try:
            err_obj = resp.json().get("error") or {}
            err_code = err_obj.get("code")
            err_msg = _sanitize_exception_text(err_obj.get("message") or "")
        except Exception:
            pass
        print(
            f"[WARN] Meta WhatsApp template '{template_name}' failed "
            f"(status={resp.status_code}, code={err_code}): {err_msg}; trying text fallback."
        )
        fallback_payload = {
            "messaging_product": "whatsapp",
            "to": to_phone,
            "type": "text",
            "text": {
                "preview_url": False,
                "body": html_to_whatsapp_text(message, max_len=3500),
            },
        }
        fb_resp = requests.post(endpoint, headers=headers, json=fallback_payload, timeout=timeout)
        if fb_resp.ok:
            try:
                fb_json = fb_resp.json()
            except ValueError:
                fb_json = {}
            fb_msgs = fb_json.get("messages")
            if fb_msgs:
                wamid = str((fb_msgs[0] or {}).get("id") or "") if isinstance(fb_msgs, list) and fb_msgs else ""
                _log_meta_wa_alert_to_worker(wamid, message)
                return True
        return False
    except requests.RequestException as exc:
        print(f"[WARN] Meta WhatsApp alert failed: {_sanitize_exception_text(exc)}")
        return False


def send_whatsapp_alert(message: str, timeout: int = 15) -> bool:
    """Mirror an urgent alert to WhatsApp (prefers official Meta API, falls back to CallMeBot)."""
    if is_meta_whatsapp_configured():
        return send_meta_whatsapp_alert(message, timeout=timeout)
    phone = os.environ.get("WHATSAPP_PHONE", "").strip()
    apikey = os.environ.get("WHATSAPP_APIKEY", "").strip()
    if not phone or not apikey or not (message or "").strip():
        return False
    norm_phone = normalize_whatsapp_phone(phone)
    if not norm_phone:
        return False
    url = build_whatsapp_callmebot_url(norm_phone, apikey, message)
    try:
        resp = requests.get(url, timeout=timeout)
        body = (resp.text or "").lower()
        if not resp.ok:
            print(f"[WARN] WhatsApp alert failed (status={resp.status_code}).")
            return False
        if any(err in body for err in ("apikey is invalid", "error", "not activated")):
            print("[WARN] WhatsApp alert rejected by CallMeBot (check WHATSAPP_PHONE/WHATSAPP_APIKEY).")
            return False
        return True
    except requests.RequestException as exc:
        print(f"[WARN] WhatsApp alert failed: {_sanitize_exception_text(exc)}")
        return False


def send_update_notification(html_msg: str) -> bool:
    """Route automatic updates to WhatsApp when configured, falling back to Telegram only on failure."""
    if is_whatsapp_configured():
        if send_whatsapp_alert(html_msg):
            return True
        print("[WARN] WhatsApp update delivery failed; falling back to Telegram.")
    return send_telegram_message(html_msg)


def sanitize_sip_display_name(name: str) -> str:
    """Clean caller display name to safe ASCII <= 32 characters for SIP From headers."""
    clean = re.sub(r"[^A-Za-z0-9 \-]", " ", name or "")
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        clean = "PS5 PERFECT DEAL"
    return clean[:32].strip()


def format_sip_deal_caller_id(store_name: str, price_egp: float, bank_label: str, tenure: int) -> str:
    """Format rich direct-hit Caller ID like 'PS5 52k QNB 24M - Dubai Phone' (<= 32 chars)."""
    k = round(float(price_egp) / 1000.0)
    return sanitize_sip_display_name(f"PS5 {k}k {bank_label} {tenure}M - {store_name}")


def _sip_hash_hex(text: str, algorithm: str) -> str:
    data = text.encode("utf-8")
    if re.search(r"SHA-?256", algorithm or "", re.IGNORECASE):
        return hashlib.sha256(data).hexdigest()
    return hashlib.md5(data).hexdigest()


def build_sip_digest_header(
    username: str,
    password: str,
    method: str,
    uri: str,
    challenge: str,
    cnonce: str | None = None,
) -> str:
    """Build an RFC-2617/7616 SIP Digest Authorization header (supports SHA-256 and MD5)."""
    raw = re.sub(r"^\s*Digest\s+", "", challenge or "", flags=re.IGNORECASE)
    params: dict[str, str] = {}
    for m in re.finditer(r'([A-Za-z0-9_-]+)=("([^"]*)"|([^,\s]+))', raw):
        key = m.group(1).lower()
        val = m.group(3) if m.group(3) is not None else (m.group(4) or "")
        params[key] = val

    realm = params.get("realm", "")
    nonce = params.get("nonce", "")
    opaque = params.get("opaque", "")
    alg = params.get("algorithm", "MD5")
    qop_opts = [p.strip().lower() for p in params.get("qop", "").split(",") if p.strip()]
    use_auth_qop = "auth" in qop_opts

    ha1 = _sip_hash_hex(f"{username}:{realm}:{password}", alg)
    if alg.lower().endswith("-sess"):
        ha1 = _sip_hash_hex(f"{ha1}:{nonce}:{cnonce or uuid.uuid4().hex[:12]}", alg)
    ha2 = _sip_hash_hex(f"{method}:{uri}", alg)

    nc = "00000001"
    cn = cnonce or uuid.uuid4().hex[:16]
    if use_auth_qop:
        digest_resp = _sip_hash_hex(f"{ha1}:{nonce}:{nc}:{cn}:auth:{ha2}", alg)
    else:
        digest_resp = _sip_hash_hex(f"{ha1}:{nonce}:{ha2}", alg)

    parts = [
        f'username="{username}"',
        f'realm="{realm}"',
        f'nonce="{nonce}"',
        f'uri="{uri}"',
        f'response="{digest_resp}"',
    ]
    if "algorithm" in params:
        parts.append(f"algorithm={alg}")
    if opaque:
        parts.append(f'opaque="{opaque}"')
    if use_auth_qop:
        parts.extend(["qop=auth", f"nc={nc}", f'cnonce="{cn}"'])
    return "Digest " + ", ".join(parts)


def _parse_sip_message(header_text: str, body_text: str = "") -> dict[str, Any]:
    lines = header_text.split("\r\n")
    start_line = lines[0].strip() if lines else ""
    status_code = 0
    reason = ""
    request_method = ""
    m = re.match(r"^SIP/2\.0\s+(\d{3})\s*(.*)$", start_line)
    if m:
        status_code = int(m.group(1))
        reason = m.group(2).strip()
    else:
        rm = re.match(r"^([A-Z]+)\s+\S+\s+SIP/2\.0", start_line)
        if rm:
            request_method = rm.group(1).strip()
    headers: dict[str, str] = {}
    multi: dict[str, list[str]] = {}
    aliases = {"v": "via", "f": "from", "t": "to", "i": "call-id", "m": "contact", "l": "content-length"}
    for ln in lines[1:]:
        if ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        k = aliases.get(k.strip().lower(), k.strip().lower())
        headers[k] = v.strip()
        multi.setdefault(k, []).append(v.strip())
    return {
        "status": status_code,
        "reason": reason,
        "request_method": request_method,
        "headers": headers,
        "multi": multi,
        "body": body_text,
    }


def _read_next_sip_message(ssock: ssl.SSLSocket, rx_buf: bytearray, timeout_sec: float) -> dict[str, Any] | None:
    deadline = time.monotonic() + timeout_sec
    while True:
        sep = rx_buf.find(b"\r\n\r\n")
        if sep >= 0:
            hdr_text = bytes(rx_buf[:sep]).decode("utf-8", errors="ignore")
            cl_match = re.search(r"^(?:Content-Length|l)\s*:\s*(\d+)", hdr_text, flags=re.IGNORECASE | re.MULTILINE)
            cl = int(cl_match.group(1)) if cl_match else 0
            total = sep + 4 + cl
            if len(rx_buf) >= total:
                body_text = bytes(rx_buf[sep + 4 : total]).decode("utf-8", errors="ignore") if cl > 0 else ""
                del rx_buf[:total]
                return _parse_sip_message(hdr_text, body_text)
        rem = deadline - time.monotonic()
        if rem <= 0:
            return None
        ssock.settimeout(min(rem, 0.25))
        try:
            chunk = ssock.recv(8192)
            if not chunk:
                return None
            rx_buf.extend(chunk)
        except (socket.timeout, TimeoutError, ssl.SSLWantReadError):
            continue


def _send_sip_raw(ssock: ssl.SSLSocket, header_text: str, body_text: str = "") -> None:
    body_bytes = body_text.encode("utf-8") if body_text else b""
    payload = f"{header_text}Content-Length: {len(body_bytes)}\r\n\r\n".encode("utf-8") + body_bytes
    ssock.sendall(payload)


def _extract_sip_angle_uri(hdr_val: str, fallback: str) -> str:
    m = re.search(r"<([^>]+)>", hdr_val or "")
    if m:
        return m.group(1).strip()
    m2 = re.search(r"(sip:[^\s;>]+)", hdr_val or "")
    return m2.group(1).strip() if m2 else fallback


def derive_srtp_session_keys(master_key: bytes, master_salt: bytes) -> tuple[bytes, bytes, bytes]:
    """Derive RFC 3711 SRTP session encryption key, auth key, and salt (kdr=0)."""
    encryptor = Cipher(algorithms.AES(master_key), modes.ECB()).encryptor()

    def _prf(label: int, block_index: int = 0) -> bytes:
        x = bytearray(16)
        x[:14] = master_salt[:14]
        x[7] ^= label
        x[14] = (block_index >> 8) & 0xFF
        x[15] = block_index & 0xFF
        return encryptor.update(bytes(x))

    encr_key = _prf(0x00, 0)[:16]
    auth_key = (_prf(0x01, 0) + _prf(0x01, 1))[:20]
    sess_salt = _prf(0x02, 0)[:14]
    return encr_key, auth_key, sess_salt


def pcm16_to_g711(pcm_bytes: bytes, payload_type: int = 0) -> bytes:
    """Convert mono 16-bit little-endian PCM bytes into ITU-T G.711 PCMU (0) or PCMA (8)."""
    sample_count = len(pcm_bytes) // 2
    out = bytearray(sample_count)
    use_alaw = payload_type == 8
    for i in range(sample_count):
        sample = struct.unpack_from("<h", pcm_bytes, i * 2)[0]
        mag = 32767 if sample == -32768 else abs(sample)
        if mag > 32635:
            mag = 32635
        if use_alaw:
            sign = 0x80 if sample >= 0 else 0x00
            if mag >= 256:
                exp = 7
                mask = 0x4000
                while exp > 1 and (mag & mask) == 0:
                    exp -= 1
                    mask >>= 1
                mantissa = (mag >> (exp + 3)) & 0x0F
                comp = (exp << 4) | mantissa
            else:
                comp = mag >> 4
            out[i] = (sign | comp) ^ 0x55
        else:
            sign = 0x80 if sample < 0 else 0x00
            biased = mag + 0x84
            exp = 7
            mask = 0x4000
            while exp > 0 and (biased & mask) == 0:
                exp -= 1
                mask >>= 1
            mantissa = (biased >> (exp + 3)) & 0x0F
            out[i] = (~(sign | (exp << 4) | mantissa)) & 0xFF
    return bytes(out)


def g711_to_pcm16(g711_bytes: bytes, payload_type: int = 0) -> bytes:
    """Decode ITU-T G.711 PCMU (0) or PCMA (8) bytes into 8kHz mono signed 16-bit PCM."""
    use_alaw = payload_type == 8
    out = bytearray(len(g711_bytes) * 2)
    for i, b in enumerate(g711_bytes):
        if use_alaw:
            a = b ^ 0x55
            sign = a & 0x80
            exp = (a & 0x70) >> 4
            mantissa = a & 0x0F
            t = (mantissa << 4) + (8 if exp == 0 else 0x108)
            if exp > 1:
                t <<= exp - 1
            val = t if sign else -t
        else:
            u = (~b) & 0xFF
            sign = u & 0x80
            exp = (u >> 4) & 0x07
            mantissa = u & 0x0F
            t = (((mantissa << 3) + 0x84) << exp) - 0x84
            val = -t if sign else t
        struct.pack_into("<h", out, i * 2, val)
    return bytes(out)


def upsample_8k_to_16k(pcm16_8k: bytes) -> bytes:
    """Upsample 8kHz mono 16-bit PCM to 16kHz using linear interpolation."""
    n = len(pcm16_8k) // 2
    if n == 0:
        return b""
    samples = struct.unpack(f"<{n}h", pcm16_8k[: n * 2])
    out = bytearray(n * 4)
    for i in range(n):
        s0 = samples[i]
        s1 = samples[i + 1] if (i + 1) < n else s0
        mid = (s0 + s1) // 2
        struct.pack_into("<hh", out, i * 4, s0, mid)
    return bytes(out)


def downsample_24k_to_8k(pcm16_24k: bytes, carry: bytes = b"") -> tuple[bytes, bytes]:
    """Downsample 24kHz mono 16-bit PCM to 8kHz (3:1 average) preserving leftover carry bytes."""
    buf = carry + pcm16_24k
    groups = len(buf) // 6
    rem_start = groups * 6
    leftover = buf[rem_start:]
    if groups == 0:
        return b"", leftover
    samples = struct.unpack(f"<{groups * 3}h", buf[:rem_start])
    out = bytearray(groups * 2)
    for i in range(groups):
        idx = i * 3
        avg = (samples[idx] + samples[idx + 1] + samples[idx + 2]) // 3
        struct.pack_into("<h", out, i * 2, avg)
    return bytes(out), leftover


def enhance_telephony_clarity_pcm16(pcm8: bytes, prev_sample: int = 0) -> tuple[bytes, int]:
    """Apply crisp high-frequency pre-emphasis (0.35) to reduce 8kHz telephony muffling while preserving DC."""
    n = len(pcm8) // 2
    if n == 0:
        return b"", prev_sample
    samples = struct.unpack(f"<{n}h", pcm8[: n * 2])
    out = bytearray(n * 2)
    prev = prev_sample
    for i, s in enumerate(samples):
        boosted = s + int(0.35 * (s - prev))
        if boosted > 32767:
            boosted = 32767
        elif boosted < -32768:
            boosted = -32768
        struct.pack_into("<h", out, i * 2, boosted)
        prev = s
    return bytes(out), prev


def _srtp_aes_cm_xor(
    payload: bytes,
    encr_key: bytes,
    sess_salt: bytes,
    ssrc: int,
    seq: int,
    roc: int = 0,
) -> bytes:
    """Apply RFC 3711 AES-CM-128 keystream XOR for SRTP encryption or decryption."""
    iv = bytearray(16)
    iv[:14] = sess_salt[:14]
    iv[4] ^= (ssrc >> 24) & 0xFF
    iv[5] ^= (ssrc >> 16) & 0xFF
    iv[6] ^= (ssrc >> 8) & 0xFF
    iv[7] ^= ssrc & 0xFF
    iv[8] ^= (roc >> 24) & 0xFF
    iv[9] ^= (roc >> 16) & 0xFF
    iv[10] ^= (roc >> 8) & 0xFF
    iv[11] ^= roc & 0xFF
    iv[12] ^= (seq >> 8) & 0xFF
    iv[13] ^= seq & 0xFF

    encryptor = Cipher(algorithms.AES(encr_key), modes.ECB()).encryptor()
    out_payload = bytearray(len(payload))
    blocks = (len(payload) + 15) // 16
    for b in range(blocks):
        iv[14] = (b >> 8) & 0xFF
        iv[15] = b & 0xFF
        ks = encryptor.update(bytes(iv))
        offset = b * 16
        chunk_len = min(16, len(payload) - offset)
        for j in range(chunk_len):
            out_payload[offset + j] = payload[offset + j] ^ ks[j]
    return bytes(out_payload)


def build_srtp_packet(
    rtp_header: bytes,
    payload: bytes,
    encr_key: bytes,
    auth_key: bytes,
    sess_salt: bytes,
    ssrc: int,
    seq: int,
    roc: int = 0,
) -> bytes:
    """Encrypt one RTP packet using RFC 3711 AES-CM-128 and append 80-bit HMAC-SHA1 tag."""
    enc_payload = _srtp_aes_cm_xor(payload, encr_key, sess_salt, ssrc, seq, roc=roc)
    auth_input = rtp_header + enc_payload + struct.pack(">I", roc & 0xFFFFFFFF)
    tag = hmac.new(auth_key, auth_input, hashlib.sha1).digest()[:10]
    return rtp_header + enc_payload + tag


def decrypt_srtp_packet(
    pkt: bytes,
    encr_key: bytes,
    auth_key: bytes,
    sess_salt: bytes,
    roc: int = 0,
) -> tuple[int, int, int, bytes] | None:
    """Verify HMAC-SHA1-80 and decrypt an incoming G.711 SRTP packet -> (pt, seq, ssrc, payload)."""
    if len(pkt) < 22 or (pkt[0] >> 6) != 2:
        return None
    pt = pkt[1] & 0x7F
    if pkt[1] in (200, 201, 202, 203, 204) or pt not in (0, 8):
        return None
    cc = pkt[0] & 0x0F
    hdr_len = 12 + 4 * cc
    if len(pkt) < hdr_len + 10:
        return None
    if pkt[0] & 0x10:
        if len(pkt) < hdr_len + 4 + 10:
            return None
        ext_words = struct.unpack_from(">H", pkt, hdr_len + 2)[0]
        hdr_len += 4 + 4 * ext_words
    if hdr_len > len(pkt) - 10:
        return None

    expected_tag = hmac.new(auth_key, pkt[:-10] + struct.pack(">I", roc & 0xFFFFFFFF), hashlib.sha1).digest()[:10]
    if not hmac.compare_digest(expected_tag, pkt[-10:]):
        return None

    seq = struct.unpack_from(">H", pkt, 2)[0]
    ssrc = struct.unpack_from(">I", pkt, 8)[0]
    plain = _srtp_aes_cm_xor(pkt[hdr_len:-10], encr_key, sess_salt, ssrc, seq, roc=roc)
    return pt, seq, ssrc, plain


def parse_sdp_crypto_key(sdp_text: str) -> bytes | None:
    """Extract 30-byte SRTP inline master key + salt from an SDP answer."""
    if not sdp_text:
        return None
    m = re.search(
        r"^a=crypto:\d+\s+AES_CM_128_HMAC_SHA1_80\s+inline:([A-Za-z0-9+/=]+)",
        sdp_text,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    if not m:
        return None
    try:
        raw = base64.b64decode(m.group(1).strip())
        return raw if len(raw) >= 30 else None
    except Exception:
        return None


def parse_sdp_audio_answer(sdp_text: str) -> tuple[str | None, int | None, int]:
    """Extract (remote_ip, remote_port, payload_type) from a 200 OK SDP answer."""
    if not sdp_text:
        return None, None, 0
    m_ip = re.search(r"^c=IN\s+IP4\s+([0-9\.]+)", sdp_text, flags=re.IGNORECASE | re.MULTILINE)
    m_audio = re.search(r"^m=audio\s+(\d+)\s+RTP/\S+\s+([^\r\n]+)", sdp_text, flags=re.IGNORECASE | re.MULTILINE)
    remote_ip = m_ip.group(1).strip() if m_ip else None
    remote_port = int(m_audio.group(1)) if m_audio else None
    pt = 0
    if m_audio:
        pts: list[int] = []
        for tok in m_audio.group(2).strip().split():
            if tok.isdigit():
                pts.append(int(tok))
        if 0 in pts:
            pt = 0
        elif 8 in pts:
            pt = 8
        elif pts:
            pt = pts[0]
    return remote_ip, remote_port, pt


def _generate_chime_pcm16() -> bytes:
    """Generate a fallback pleasant alert chime in 8kHz mono 16-bit PCM."""
    buf = bytearray()
    for freq, dur_sec in ((587.33, 0.25), (880.0, 0.35), (0.0, 0.15)) * 3:
        n = int(8000 * dur_sec)
        for i in range(n):
            val = int(14000 * math.sin(2.0 * math.pi * freq * i / 8000.0)) if freq > 0 else 0
            buf.extend(struct.pack("<h", val))
    return bytes(buf)


def synthesize_jarvis_pcm16(text: str) -> bytes:
    """Synthesize spoken British Jarvis voice via edge-tts + ffmpeg into 8kHz mono 16-bit PCM."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        clean = "Hello Aly, this is Jarvis. A confirmed PlayStation 5 deal is live right now."
    try:
        import edge_tts

        with tempfile.TemporaryDirectory() as tmp_dir:
            mp3_path = Path(tmp_dir) / "jarvis.mp3"
            pcm_path = Path(tmp_dir) / "jarvis.pcm"

            async def _synth() -> None:
                comm = edge_tts.Communicate(clean, "en-GB-RyanNeural")
                await comm.save(str(mp3_path))

            asyncio.run(_synth())
            ffmpeg_bin = shutil.which("ffmpeg")
            if not ffmpeg_bin:
                import imageio_ffmpeg

                ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
            subprocess.run(
                [ffmpeg_bin, "-y", "-i", str(mp3_path), "-ar", "8000", "-ac", "1", "-f", "s16le", str(pcm_path)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                creationflags=(subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0),
            )
            speech = pcm_path.read_bytes()
            if len(speech) > 1600:
                return (b"\x00" * 8000) + speech + (b"\x00" * 12800) + speech + (b"\x00" * 6400)
    except Exception as exc:
        print(f"[WARN] Neural voice synthesis unavailable ({exc}); using alert chime fallback.")
    return (b"\x00" * 4000) + _generate_chime_pcm16()


def _send_sip_200_ok_to_bye(ssock: ssl.SSLSocket, bye_msg: dict[str, Any]) -> None:
    via_lines = "".join(f"Via: {v}\r\n" for v in bye_msg["multi"].get("via", []))
    hdrs = bye_msg["headers"]
    ok_resp = (
        "SIP/2.0 200 OK\r\n"
        f"{via_lines}"
        f"From: {hdrs.get('from', '')}\r\n"
        f"To: {hdrs.get('to', '')}\r\n"
        f"Call-ID: {hdrs.get('call-id', '')}\r\n"
        f"CSeq: {hdrs.get('cseq', '')}\r\n"
        "User-Agent: JarvisPS5Monitor/2.11\r\n"
    )
    _send_sip_raw(ssock, ok_resp)


def _stream_srtp_audio(
    udp_sock: socket.socket,
    ssock: ssl.SSLSocket,
    rx_buf: bytearray,
    remote_ip: str,
    remote_port: int,
    pcm_bytes: bytes,
    payload_type: int,
    key30: bytes,
) -> bool:
    """Stream 20ms SRTP frames; return True if remote side already sent BYE."""
    g711 = pcm16_to_g711(pcm_bytes, payload_type)
    encr_key, auth_key, sess_salt = derive_srtp_session_keys(key30[:16], key30[16:30])
    silence = b"\xd5" if payload_type == 8 else b"\xff"
    ssrc = random.randint(100000, 0x7FFFFFFF)
    seq = 1
    timestamp = 0
    total_frames = (len(g711) + 159) // 160
    print(f"[INFO] SIP Audio -> streaming to {remote_ip}:{remote_port} (pt={payload_type}, packets={total_frames})")

    peer_hung_up = False
    start_t = time.monotonic()
    for i in range(total_frames):
        if i % 10 == 0:
            ssock.settimeout(0.001)
            try:
                chunk = ssock.recv(4096)
                if chunk:
                    rx_buf.extend(chunk)
                    sep = rx_buf.find(b"\r\n\r\n")
                    if sep >= 0:
                        msg = _read_next_sip_message(ssock, rx_buf, 0.01)
                        if msg and msg.get("request_method") == "BYE":
                            _send_sip_200_ok_to_bye(ssock, msg)
                            peer_hung_up = True
                            break
            except (socket.timeout, TimeoutError, ssl.SSLWantReadError, BlockingIOError):
                pass
            except OSError:
                break

        frame = g711[i * 160 : (i + 1) * 160]
        if len(frame) < 160:
            frame = frame + (silence * (160 - len(frame)))
        pt_byte = (0x80 | (payload_type & 0x7F)) if i == 0 else (payload_type & 0x7F)
        rtp_hdr = struct.pack(">BBHII", 0x80, pt_byte, seq & 0xFFFF, timestamp & 0xFFFFFFFF, ssrc & 0xFFFFFFFF)
        pkt = build_srtp_packet(rtp_hdr, frame, encr_key, auth_key, sess_salt, ssrc, seq)
        udp_sock.sendto(pkt, (remote_ip, remote_port))
        seq += 1
        timestamp += 160

        target_t = start_t + (i + 1) * 0.020
        rem = target_t - time.monotonic()
        if rem > 0.001:
            time.sleep(rem)

    print(f"[INFO] SIP Audio -> finished ({seq - 1} frames transmitted).")
    return peer_hung_up


def _format_espn_event(ev: dict[str, Any], league_hint: str = "") -> str:
    """Format an ESPN soccer event dict into a compact factual line with Cairo kickoff time."""
    ev_name = str(ev.get("name") or ev.get("shortName") or "").strip()
    raw_date = str(ev.get("date") or "").strip()
    cairo_time_str = ""
    if raw_date:
        try:
            dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            dt_cairo = dt_utc.astimezone(CAIRO_TZ)
            cairo_time_str = dt_cairo.strftime("%a %b %d at %I:%M %p Cairo time (%H:%M UTC+2)")
        except Exception:
            cairo_time_str = raw_date
    comp = ((ev.get("competitions") or [{}])[0] or {}) if isinstance(ev.get("competitions"), list) else {}
    venue_obj = comp.get("venue") or {}
    venue_name = str(venue_obj.get("fullName") or "").strip()
    city_name = str((venue_obj.get("address") or {}).get("city") or "").strip()
    loc_str = f"{venue_name}, {city_name}".strip(", ") if (venue_name or city_name) else ""
    status_desc = str(((comp.get("status") or {}).get("type") or {}).get("shortDetail") or "").strip()
    lg = str(((ev.get("season") or {}).get("displayName") or league_hint or "Football")).strip()
    competitors = comp.get("competitors") or []
    score_bits = [
        f"{((c.get('team') or {}).get('shortDisplayName') or '')} {c.get('score', '')}".strip()
        for c in competitors if isinstance(c, dict)
    ]
    score_str = " vs ".join(b for b in score_bits if b)
    return (
        f"{lg}: {ev_name}"
        + (f" | Kickoff: {cairo_time_str}" if cairo_time_str else "")
        + (f" | Venue: {loc_str}" if loc_str else "")
        + (f" | Status: {status_desc}" if status_desc else "")
        + (f" | Score: {score_str}" if score_str and any(ch.isdigit() for ch in score_str) else "")
    )


def _lookup_espn_sports_today(query: str, headers: dict[str, str]) -> list[str]:
    """Fetch upcoming & today's worldwide football fixtures (opponent, Cairo kickoff date/time, stadium) from ESPN."""
    q_low = (query or "").lower()
    sports_triggers = (
        "match", "game", "kickoff", "kick off", "play", "playing", "versus", " vs ",
        "stadium", "score", "league", "madrid", "barcelona", "liverpool", "arsenal",
        "chelsea", "city", "united", "tottenham", "ahly", "zamalek", "bayern", "psg",
        "inter", "milan", "juventus", "champions", "premier", "la liga", "liga",
        "serie a", "bundesliga", "football", "soccer", "real sociedad", "atletico", "pyramids",
    )
    if not any(tok in q_low for tok in sports_triggers):
        return []

    builtin_teams = {
        "al ahly": "10207", "ahly": "10207", "real madrid": "86", "madrid": "86",
        "barcelona": "83", "liverpool": "364", "arsenal": "359", "chelsea": "363",
        "manchester city": "382", "man city": "382", "manchester united": "360", "man united": "360",
        "tottenham": "367", "bayern": "132", "psg": "160", "inter": "110",
        "ac milan": "103", "juventus": "111", "zamalek": "10208",
    }
    team_ids: list[str] = []
    for key, tid in builtin_teams.items():
        if key in q_low and tid not in team_ids:
            team_ids.append(tid)

    noise = {
        "the", "and", "for", "with", "about", "when", "where", "what", "who", "whom",
        "today", "tomorrow", "soon", "next", "upcoming", "match", "matches", "game", "games",
        "kickoff", "time", "stadium", "play", "playing", "going", "against", "between",
        "football", "soccer", "schedule", "fixture", "fixtures", "check", "update", "recent",
    }
    clean_words = [w for w in re.findall(r"[a-z0-9]+", q_low) if len(w) >= 3 and w not in noise]
    if not team_ids and clean_words:
        search_q = " ".join(clean_words[:3])
        try:
            rs = requests.get(
                f"https://site.api.espn.com/apis/common/v3/search?query={requests.utils.quote(search_q)}&limit=4&type=team",
                headers=headers,
                timeout=3.5,
            )
            if rs.ok:
                for it in ((rs.json() or {}).get("items") or []):
                    if str(it.get("sport") or "").lower() == "soccer" and it.get("id"):
                        tid_s = str(it["id"])
                        if tid_s not in team_ids:
                            team_ids.append(tid_s)
                        if len(team_ids) >= 2:
                            break
        except Exception:
            pass

    seen_keys: set[str] = set()
    matched_lines: list[str] = []
    for tid in team_ids[:2]:
        try:
            rt = requests.get(
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{tid}",
                headers=headers,
                timeout=4,
            )
            if not rt.ok:
                continue
            tm = (rt.json() or {}).get("team") or {}
            tm_name = str(tm.get("displayName") or "").strip()
            for ev in (tm.get("nextEvent") or [])[:3]:
                if not isinstance(ev, dict):
                    continue
                ev_key = f"{ev.get('name', '')}|{ev.get('date', '')}".lower()
                if ev_key in seen_keys:
                    continue
                seen_keys.add(ev_key)
                matched_lines.append(_format_espn_event(ev, tm_name))
        except Exception:
            continue

    now_cairo = utc_now().astimezone(CAIRO_TZ)
    today_espn = now_cairo.strftime("%Y%m%d")
    q_match_words = [w for w in clean_words if w not in {"real", "club", "team", "sport"}]
    if "madrid" in q_low:
        q_match_words.append("real madrid")
    if "ahly" in q_low:
        q_match_words.append("ahly")

    extra_endpoints = [f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={today_espn}"]
    if any(k in q_low for k in ("ahly", "zamalek", "pyramids", "caf", "egypt")):
        extra_endpoints.extend([
            "https://site.api.espn.com/apis/site/v2/sports/soccer/caf.champions/scoreboard",
            "https://site.api.espn.com/apis/site/v2/sports/soccer/caf.confed/scoreboard",
        ])

    all_today: list[str] = []
    for ep_url in extra_endpoints:
        try:
            r_all = requests.get(ep_url, headers=headers, timeout=4.5)
            if r_all.ok:
                data = r_all.json() or {}
                lg_hint = ((data.get("leagues") or [{}])[0] or {}).get("abbreviation") or "Today"
                for ev in (data.get("events") or []):
                    if not isinstance(ev, dict):
                        continue
                    ev_name = str(ev.get("name") or "").strip()
                    ev_key = f"{ev_name}|{ev.get('date', '')}".lower()
                    line = _format_espn_event(ev, lg_hint)
                    all_today.append(line)
                    ev_low = ev_name.lower()
                    if q_match_words and any(w in ev_low for w in q_match_words):
                        if ev_key not in seen_keys:
                            seen_keys.add(ev_key)
                            matched_lines.append(line)
        except Exception:
            pass

    return matched_lines or all_today[:6]


def _search_tavily(query: str) -> str:
    """Query Tavily Search API (free tier) when TAVILY_API_KEY is configured."""
    key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not key or not query:
        return ""
    try:
        cairo_now = utc_now().astimezone(CAIRO_TZ)
        month_year = cairo_now.strftime("%B %Y")
        if not re.search(r"\b20\d{2}\b", query) and re.search(
            r"\b(current|currently|now|today|latest|recent|who is|manager|coach|president|price|score|next|upcoming|news|champion|winner|standings)\b",
            query,
            re.IGNORECASE,
        ):
            tavily_q = f"{query} {month_year}"
        else:
            tavily_q = query
        r = requests.post(
            "https://api.tavily.com/search",
            json={
                "api_key": key,
                "query": tavily_q,
                "search_depth": "advanced",
                "include_answer": "advanced",
                "max_results": 4,
            },
            timeout=8,
        )
        if not r.ok:
            return ""
        data = r.json() or {}
        parts: list[str] = []
        ans = str(data.get("answer") or "").strip()
        if ans:
            parts.append(f"Live Search Answer: {ans[:500]}")
        snippets: list[str] = []
        for item in (data.get("results") or [])[:3]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            content = re.sub(r"\s+", " ", str(item.get("content") or "")).strip()[:260]
            if title and content:
                snippets.append(f"{title}: {content}")
            elif content:
                snippets.append(content)
        if snippets:
            parts.append("Sources: " + " | ".join(snippets))
        return " | ".join(parts)
    except Exception:
        return ""


def _search_serper(query: str) -> str:
    """Query Serper Google Search API (free tier) when SERPER_API_KEY is configured."""
    key = os.environ.get("SERPER_API_KEY", "").strip()
    if not key or not query:
        return ""
    try:
        r = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": key, "Content-Type": "application/json"},
            json={"q": query, "gl": "eg", "hl": "en", "num": 4},
            timeout=5,
        )
        if not r.ok:
            return ""
        data = r.json() or {}
        parts: list[str] = []
        ab = data.get("answerBox") or {}
        if isinstance(ab, dict):
            ab_txt = str(ab.get("answer") or ab.get("snippet") or ab.get("title") or "").strip()
            if ab_txt:
                parts.append(f"Answer Box: {ab_txt[:400]}")
        kg = data.get("knowledgeGraph") or {}
        if isinstance(kg, dict):
            kg_title = str(kg.get("title") or "").strip()
            kg_type = str(kg.get("type") or "").strip()
            kg_desc = str(kg.get("description") or "").strip()
            if kg_title and kg_desc:
                kg_hdr = f"{kg_title} ({kg_type})" if kg_type else kg_title
                parts.append(f"{kg_hdr}: {kg_desc[:300]}")
        sr = data.get("sportsResults") or {}
        if isinstance(sr, dict):
            sr_title = str(sr.get("title") or "").strip()
            sr_game = str(sr.get("gameSpotlight") or "").strip()
            if sr_title or sr_game:
                parts.append(f"Sports: {sr_title} {sr_game}".strip()[:300])
        org_bits: list[str] = []
        for item in (data.get("organic") or [])[:3]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            snip = re.sub(r"\s+", " ", str(item.get("snippet") or "")).strip()[:200]
            if title and snip:
                org_bits.append(f"{title}: {snip}")
            elif snip:
                org_bits.append(snip)
        if org_bits:
            parts.append(" | ".join(org_bits))
        return " | ".join(parts)
    except Exception:
        return ""


def lookup_web_info(query: str) -> str:
    """Look up live free web information (sports fixtures, weather, FX, DDG Search, Wikipedia, Google News) for Jarvis."""
    clean_q = re.sub(r"\s+", " ", (query or "")).strip()
    if not clean_q:
        return "No search query was provided."
    q_low = clean_q.lower()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"}
    findings: list[str] = []

    sports_hits = _lookup_espn_sports_today(clean_q, headers)
    if sports_hits:
        findings.append("Live Fixtures Today: " + " || ".join(sports_hits[:4]))

    if any(w in q_low for w in ("weather", "temperature", "forecast", "rain", "hot", "cold", "climate")):
        city_match = re.search(r"\bin\s+([A-Za-z][A-Za-z\s\-]{1,30})", clean_q)
        city = city_match.group(1).strip() if city_match else ("Alexandria" if "alexandria" in q_low else "Cairo")
        city = re.split(r"\b(today|tomorrow|now|tonight|and|or|what|vs)\b", city, flags=re.IGNORECASE)[0].strip() or "Cairo"
        try:
            r = requests.get(f"https://wttr.in/{requests.utils.quote(city)}?format=3&m", headers=headers, timeout=5)
            if r.ok and r.text.strip():
                findings.append(f"Weather: {r.text.strip()}")
        except Exception:
            pass
        try:
            city_coords = {"cairo": (30.0444, 31.2357), "alexandria": (31.2001, 29.9187), "giza": (30.0131, 31.2089)}
            lat_lon = city_coords.get(city.lower())
            if lat_lon is None:
                rg = requests.get(
                    f"https://geocoding-api.open-meteo.com/v1/search?name={requests.utils.quote(city)}&count=1",
                    headers=headers,
                    timeout=4,
                )
                if rg.ok:
                    res_g = (rg.json() or {}).get("results") or []
                    if res_g:
                        lat_lon = (float(res_g[0]["latitude"]), float(res_g[0]["longitude"]))
            if lat_lon is not None:
                om = requests.get(
                    f"https://api.open-meteo.com/v1/forecast?latitude={lat_lon[0]}&longitude={lat_lon[1]}&current=temperature_2m&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&forecast_days=3&timezone=Africa%2FCairo",
                    headers=headers,
                    timeout=5,
                )
                if om.ok:
                    om_j = om.json() or {}
                    cur_t = (om_j.get("current") or {}).get("temperature_2m")
                    daily = om_j.get("daily") or {}
                    dates_d = daily.get("time") or []
                    highs = daily.get("temperature_2m_max") or []
                    lows = daily.get("temperature_2m_min") or []
                    pops = daily.get("precipitation_probability_max") or []
                    day_bits: list[str] = []
                    for idx_d, d_str in enumerate(dates_d[:3]):
                        lbl = ["Today", "Tomorrow", "Day after tomorrow"][idx_d]
                        hi = highs[idx_d] if idx_d < len(highs) else "?"
                        lo = lows[idx_d] if idx_d < len(lows) else "?"
                        rain_p = pops[idx_d] if idx_d < len(pops) else 0
                        day_bits.append(f"{lbl} ({d_str}): High {hi}C / Low {lo}C (rain {rain_p}%)")
                    cur_part = f"Now {cur_t}C | " if cur_t is not None else ""
                    if day_bits:
                        findings.append(f"{city} 3-Day Forecast (Celsius): {cur_part}" + "; ".join(day_bits))
            if lat_lon is not None and not any("3-Day Forecast" in f for f in findings):
                met = requests.get(
                    f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat_lon[0]:.4f}&lon={lat_lon[1]:.4f}",
                    headers={"User-Agent": "JarvisAssistant/1.0 (https://github.com/alyelshaeb/ps5-qnb-hybrid-monitor)"},
                    timeout=5,
                )
                if met.ok:
                    ts_list = ((met.json() or {}).get("properties") or {}).get("timeseries") or []
                    by_day: dict[str, list[float]] = {}
                    cur_met = None
                    for entry in ts_list[:60]:
                        t_raw = str(entry.get("time") or "")
                        inst = ((entry.get("data") or {}).get("instant") or {}).get("details") or {}
                        temp_c = inst.get("air_temperature")
                        if not isinstance(temp_c, (int, float)) or not t_raw:
                            continue
                        if cur_met is None:
                            cur_met = float(temp_c)
                        dt_c = datetime.fromisoformat(t_raw.replace("Z", "+00:00")).astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
                        by_day.setdefault(dt_c, []).append(float(temp_c))
                    day_bits_m: list[str] = []
                    for idx_m, d_m in enumerate(sorted(by_day.keys())[:3]):
                        lbl_m = ["Today", "Tomorrow", "Day after tomorrow"][idx_m]
                        vals_m = by_day[d_m]
                        day_bits_m.append(f"{lbl_m} ({d_m}): High {max(vals_m):.1f}C / Low {min(vals_m):.1f}C")
                    if day_bits_m:
                        cur_m_txt = f"Now {cur_met:.1f}C | " if cur_met is not None else ""
                        findings.append(f"{city} 3-Day Forecast (Celsius): {cur_m_txt}" + "; ".join(day_bits_m))
        except Exception:
            pass

    if any(w in q_low for w in ("gold", "xau", "karat", "gram", "24k", "21k", "18k")):
        gold_bits: list[str] = []
        try:
            rgold = requests.get("https://egypt.gold-price-today.com/", headers=headers, timeout=6)
            if rgold.ok and rgold.text:
                karat_vals: dict[str, str] = {}
                for k_num, p_str in re.findall(r"(24|21|18)\D{0,45}?(\d{1,2},\d{3})", rgold.text):
                    if k_num not in karat_vals:
                        karat_vals[k_num] = p_str
                if karat_vals:
                    k_parts = [f"{k}K: {karat_vals[k]} EGP/g" for k in ("24", "21", "18") if k in karat_vals]
                    if k_parts:
                        gold_bits.append("Egypt Gold Market (" + ", ".join(k_parts) + ")")
        except Exception:
            pass
        try:
            rxau = requests.get("https://api.gold-api.com/price/XAU", headers=headers, timeout=5)
            if rxau.ok:
                xau_usd = (rxau.json() or {}).get("price")
                if isinstance(xau_usd, (int, float)) and xau_usd > 500:
                    gold_bits.append(f"Global Gold Spot: ${float(xau_usd):,.2f}/oz")
                    try:
                        rfx_g = requests.get("https://open.er-api.com/v6/latest/USD", headers=headers, timeout=4)
                        egp_r = ((rfx_g.json() or {}).get("rates") or {}).get("EGP") if rfx_g.ok else None
                        if isinstance(egp_r, (int, float)):
                            g24 = (float(xau_usd) * float(egp_r)) / 31.1035
                            gold_bits.append(f"Global parity 24K ~{g24:,.0f} EGP/g (at {float(egp_r):.2f} EGP/USD)")
                    except Exception:
                        pass
        except Exception:
            pass
        if gold_bits:
            findings.append("Live Gold Prices Today: " + " | ".join(gold_bits))

    if any(w in q_low for w in ("exchange rate", "currency", "usd", "dollar", "euro", "eur", "gbp", "pound", "sar", "egp", "rate", "convert")):
        bases = ["USD"]
        if any(w in q_low for w in ("euro", "eur")):
            bases.append("EUR")
        for base in bases:
            try:
                r = requests.get(f"https://open.er-api.com/v6/latest/{base}", headers=headers, timeout=6)
                if r.ok:
                    rates = (r.json() or {}).get("rates") or {}
                    egp = rates.get("EGP")
                    if egp:
                        findings.append(f"Exchange rate: 1 {base} = {egp:.2f} EGP")
            except Exception:
                pass

    web_q = f"{clean_q} Egypt" if ("alexandria" in q_low and "virginia" not in q_low and "egypt" not in q_low) else clean_q
    has_direct_weather_or_gold = any(
        ("3-Day Forecast" in f or "Live Gold Prices Today" in f) for f in findings
    )
    if not has_direct_weather_or_gold:
        paid_free_search = _search_serper(web_q) or _search_tavily(web_q)
        if paid_free_search:
            findings.append("Web Search: " + paid_free_search)
        else:
            try:
                r = requests.get(
                    f"https://api.duckduckgo.com/?q={requests.utils.quote(clean_q)}&format=json&no_html=1&skip_disambig=1",
                    headers=headers,
                    timeout=3,
                )
                if r.ok and getattr(r, "status_code", 200) == 200:
                    data = r.json() or {}
                    ans = (data.get("Answer") or data.get("AbstractText") or "").strip()
                    if not ans:
                        for topic in (data.get("RelatedTopics") or [])[:2]:
                            if isinstance(topic, dict) and topic.get("Text"):
                                ans = (ans + " " + str(topic["Text"])).strip()
                    if ans:
                        findings.append(f"Summary: {ans[:450]}")
            except Exception:
                pass

            has_ddg_snips = False
            try:
                r = requests.get(
                    f"https://html.duckduckgo.com/html/?q={requests.utils.quote(web_q)}",
                    headers=headers,
                    timeout=3.5,
                )
                if r.ok and getattr(r, "status_code", 200) == 200 and r.text:
                    ddg_snips = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', r.text, flags=re.DOTALL | re.IGNORECASE)
                    clean_snips: list[str] = []
                    for raw_s in ddg_snips[:4]:
                        txt_s = re.sub(r"<[^>]+>", " ", html.unescape(raw_s))
                        txt_s = re.sub(r"\s+", " ", txt_s).strip()
                        if txt_s and len(txt_s) > 20:
                            clean_snips.append(txt_s[:240])
                    if clean_snips:
                        findings.append("Web Search: " + " | ".join(clean_snips))
                        has_ddg_snips = True
            except Exception:
                pass

            try:
                r = requests.get(
                    f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={requests.utils.quote(clean_q)}&utf8=&format=json&srlimit=3",
                    headers=headers,
                    timeout=4,
                )
                if r.ok and getattr(r, "status_code", 200) == 200:
                    hits = ((r.json() or {}).get("query") or {}).get("search") or []
                    wiki_parts: list[str] = []
                    top_title = ""
                    for h in hits[:2]:
                        title = str(h.get("title") or "").strip()
                        if title and not top_title:
                            top_title = title
                        snip = re.sub(r"<[^>]+>", "", html.unescape(str(h.get("snippet") or ""))).strip()
                        if title and snip:
                            wiki_parts.append(f"{title}: {snip}")
                    if top_title and not has_ddg_snips:
                        try:
                            rs = requests.get(
                                f"https://en.wikipedia.org/api/rest_v1/page/summary/{requests.utils.quote(top_title.replace(' ', '_'))}",
                                headers=headers,
                                timeout=3,
                            )
                            if rs.ok and getattr(rs, "status_code", 200) == 200:
                                extract = str((rs.json() or {}).get("extract") or "").strip()
                                if extract:
                                    wiki_parts.insert(0, f"{top_title} Summary: {extract[:450]}")
                        except Exception:
                            pass
                    if wiki_parts:
                        findings.append("Wikipedia: " + " | ".join(wiki_parts))
            except Exception:
                pass

            try:
                r = requests.get(
                    f"https://news.google.com/rss/search?q={requests.utils.quote(clean_q)}&hl=en-US&gl=EG&ceid=EG:en",
                    headers=headers,
                    timeout=3,
                )
                if r.ok and getattr(r, "status_code", 200) == 200 and r.text:
                    root = ET.fromstring(r.text)
                    news_items: list[str] = []
                    for item in root.findall("./channel/item")[:4]:
                        t_el = item.find("title")
                        d_el = item.find("pubDate")
                        t_txt = (t_el.text or "").strip() if t_el is not None else ""
                        d_txt = (d_el.text or "").strip()[:16] if d_el is not None else ""
                        if t_txt:
                            news_items.append(f"{t_txt} ({d_txt})" if d_txt else t_txt)
                    if news_items:
                        findings.append("Recent News: " + "; ".join(news_items))
            except Exception:
                pass

    if not findings:
        return "No live web results found; answer carefully from general knowledge in crisp British English and let Sir know if you are unsure."
    combined = "\n".join(findings)
    return combined[:2200]


def update_price_history(state: dict[str, Any], stores: dict[str, Any], today_cairo: str) -> None:
    """Record daily lowest verified IN STOCK prices for all tracked stores (up to 60 days rolling)."""
    ph = state.setdefault("price_history", {})
    cutoff = (datetime.strptime(today_cairo, "%Y-%m-%d") - timedelta(days=60)).strftime("%Y-%m-%d")
    for store_key, st in (stores or {}).items():
        if not isinstance(st, dict) or not st.get("in_stock"):
            continue
        price = st.get("price_egp")
        if not isinstance(price, (int, float)) or price < 30000:
            continue
        price_int = int(round(float(price)))
        entries = [e for e in (ph.get(store_key) or []) if isinstance(e, dict) and e.get("date") and str(e["date"]) >= cutoff]
        found = False
        for entry in entries:
            if entry.get("date") == today_cairo:
                existing = entry.get("price_egp")
                if not isinstance(existing, (int, float)) or price_int < int(existing):
                    entry["price_egp"] = price_int
                found = True
                break
        if not found:
            entries.append({"date": today_cairo, "price_egp": price_int})
        entries.sort(key=lambda x: str(x.get("date") or ""))
        ph[store_key] = entries[-60:]


def compute_price_drop_badge(
    price_history: dict[str, Any] | None, store_key: str, current_price: float | None, today_cairo: str
) -> str | None:
    """Return a concise price-drop / lowest-this-month badge compared against prior 30-day history."""
    if not isinstance(price_history, dict) or not isinstance(current_price, (int, float)) or current_price < 30000:
        return None
    cutoff_30 = (datetime.strptime(today_cairo, "%Y-%m-%d") - timedelta(days=30)).strftime("%Y-%m-%d")
    prior = [
        e
        for e in (price_history.get(store_key) or [])
        if isinstance(e, dict)
        and isinstance(e.get("date"), str)
        and cutoff_30 <= e["date"] < today_cairo
        and isinstance(e.get("price_egp"), (int, float))
    ]
    if not prior:
        return None
    prior.sort(key=lambda x: x["date"])
    curr = int(round(float(current_price)))
    min_30d = min(int(e["price_egp"]) for e in prior)
    last_prior = int(prior[-1]["price_egp"])
    if curr < min_30d:
        drop_vs = max(last_prior - curr, min_30d - curr)
        return f"Lowest this month (dropped {drop_vs:,} EGP!)" if drop_vs >= 100 else "Lowest this month!"
    if (last_prior - curr) >= 500:
        return f"Dropped {last_prior - curr:,} EGP"
    return None


def check_single_store_live(store_query: str, state: dict[str, Any] | None = None) -> str:
    """Run a live HTTP check on one named store and return a concise spoken report."""
    q = re.sub(r"\s+", " ", (store_query or "")).strip().lower()
    if not q:
        return "Please specify a store name, Sir."
    matched_key: str | None = None
    best_score = 0
    for s_key, cfg in TARGET_STORES.items():
        s_name = cfg["name"].lower()
        aliases = {s_key.replace("_", " "), s_key.replace("_egypt", ""), s_name, s_name.replace(" egypt", ""), s_name.replace(".", "")}
        for al in aliases:
            if q == al:
                matched_key = s_key
                best_score = 100
                break
            if q in al or al in q:
                sc = len(al)
                if sc > best_score:
                    best_score = sc
                    matched_key = s_key
        if best_score == 100:
            break
    if not matched_key:
        return f"I could not match '{store_query}' to one of our 15 tracked Egyptian stores, Sir."

    cfg = TARGET_STORES[matched_key]
    store_name = cfg["name"]
    state_stock = ((state or {}).get("seen_stock") or {}).get(matched_key) or {}
    target_url = cfg.get("direct_url") or state_stock.get("url") or STORE_DEFAULT_URLS.get(matched_key, "")
    if not target_url:
        return f"I do not have a direct product link saved for {store_name} right now, Sir."

    session = build_session()
    bf = BrowserFetcher()
    bf._unavailable = True
    try:
        res = inspect_product_url(
            session,
            bf,
            matched_key,
            store_name,
            target_url,
            slow_site=bool(cfg.get("slow_site")),
            is_verified_direct=bool(cfg.get("direct_url")),
        )
    except Exception as exc:
        res = {"reachable": False, "fetch_status": "error", "error": str(exc)}

    if res.get("fetch_status") == "blocked" or not res.get("reachable"):
        prev_in = state_stock.get("in_stock")
        prev_price = state_stock.get("price_egp")
        if prev_price is not None:
            st_lbl = "in stock" if prev_in else "out of stock"
            return (
                f"{store_name}'s website blocked automated requests just now, Sir, "
                f"but the latest confirmed check showed it {st_lbl} at {float(prev_price):,.0f} EGP."
            )
        return f"{store_name}'s website blocked automated requests just now, Sir; no recent price is saved."

    in_stock = bool(res.get("in_stock"))
    price = res.get("price_egp")
    price_txt = f" at {float(price):,.0f} EGP" if isinstance(price, (int, float)) else ""
    if state is not None and isinstance(state.get("seen_stock"), dict):
        entry = dict(state_stock)
        entry.update({"store_name": store_name, "in_stock": in_stock, "price_egp": price, "url": target_url})
        state["seen_stock"][matched_key] = entry
    return f"Live check of {store_name} just now: {'IN STOCK' if in_stock else 'Out of stock'}{price_txt}."


def check_bank_offers_live(bank_query: str = "all", state: dict[str, Any] | None = None) -> str:
    """Perform a fast live HTTP check of NBE (and QNB if enabled) zero-interest installment pages + saved state."""
    bq = (bank_query or "all").lower()
    qnb_enabled = (
        bool(state.get("qnb_enabled", is_qnb_enabled()))
        if isinstance(state, dict)
        else is_qnb_enabled()
    )
    want_qnb = ("qnb" in bq) or (qnb_enabled and ("nbe" not in bq and "ahly" not in bq))
    want_nbe = ("nbe" in bq) or ("ahly" in bq) or ("all" in bq) or ("both" in bq) or ("qnb" not in bq)

    today_cairo = utc_now().astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    sess = build_session()
    parts: list[str] = []
    seen_offers = (state or {}).get("seen_offers") or {}

    if want_qnb:
        qnb_live_bits: list[str] = []
        try:
            r_page = sess.get(QNB_PAGE_URL, timeout=8)
            if r_page.ok and r_page.text:
                if "december" in r_page.text.lower() or "dec 2026" in r_page.text.lower() or "18" in r_page.text:
                    soup_q = BeautifulSoup(r_page.text, "html.parser")
                    txt_q = re.sub(r"\s+", " ", soup_q.get_text(" ", strip=True))
                    if "triple zero" in txt_q.lower() or "free installment" in txt_q.lower():
                        qnb_live_bits.append("QNB main installment page is reachable")
            r_pdf = sess.get(QNB_SUMMARY_PDF_URL, timeout=8)
            if r_pdf.ok and r_pdf.content:
                pdf_txt = extract_pdf_text(r_pdf.content)
                if pdf_txt:
                    dec_matches = [
                        line.strip() for line in pdf_txt.splitlines()
                        if ("2026" in line or "dec" in line.lower()) and any(m in line.lower() for m in ("b.tech", "btech", "amazon", "dubai", "raya", "dream", "2b", "vodafone", "switch", "raneen", "cairo sales"))
                    ]
                    if dec_matches:
                        qnb_live_bits.append("Summary flyer entries: " + "; ".join(dec_matches[:5]))
                    else:
                        qnb_live_bits.append("QNB summary flyer fetched; no December 2026 electronics row listed yet")
        except Exception:
            qnb_live_bits.append("QNB portal timed out")
        saved_q = [x for x in (seen_offers.get("qnb_dec_2026_18_24m") or [])]
        if saved_q:
            qnb_live_bits.append("Confirmed December QNB 18/24M offers: " + ", ".join(str(x) for x in saved_q[:6]))
        else:
            qnb_live_bits.append("Confirmed December QNB 18/24M electronics offers: none yet")
        parts.append("QNB Egypt: " + " | ".join(qnb_live_bits))

    if want_nbe:
        nbe_bits: list[str] = []
        saved_n = [x for x in (seen_offers.get("nbe_dec_2026_18_24m") or [])]
        nbe_enabled_flag = bool((state or {}).get("nbe_enabled"))
        try:
            nbe_news = check_nbe_news_announcements(sess)
            if nbe_news:
                nbe_bits.append("Recent NBE news: " + "; ".join(f"{n.get('title', '')}" for n in nbe_news[:2]))
        except Exception:
            pass
        if saved_n:
            nbe_bits.append("Saved NBE 18/24M offers: " + ", ".join(str(x) for x in saved_n[:6]))
        elif not nbe_enabled_flag:
            nbe_bits.append("Full NBE portal monitoring is currently turned off in config, and no 18/24M PS5 merchant match is stored today (for live confirmation call NBE 19623 or ask to enable NBE monitoring)")
        else:
            nbe_bits.append(f"No confirmed December NBE 18/24M electronics offers recorded as of {today_cairo}")
        parts.append("National Bank of Egypt (NBE): " + " | ".join(nbe_bits))

    extra = [p for p in (seen_offers.get("extra_egypt_promos") or []) if isinstance(p, dict)]
    if extra:
        parts.append("Other Egypt promos spotted: " + "; ".join(f"{p.get('provider', 'Promo')}: {p.get('title', '')}" for p in extra[:3]))

    return "\n".join(parts)


def mute_deal_call_alerts(state: dict[str, Any] | None, hours: float = 24.0) -> str:
    """Mute automatic PS5 deal phone calls for 1..72 hours (Telegram text alerts stay active)."""
    try:
        hrs = float(hours)
    except (TypeError, ValueError):
        hrs = 24.0
    hrs = max(1.0, min(72.0, hrs))
    until_dt = utc_now() + timedelta(hours=hrs)
    if state is not None:
        state["call_alerts_muted_until_utc"] = format_utc(until_dt)
        try:
            save_state(state)
        except Exception:
            pass
    cairo_str = until_dt.astimezone(CAIRO_TZ).strftime("%b %d at %I:%M %p Cairo")
    return f"Automatic phone call alerts are now muted until {cairo_str}, Sir. Telegram messages will continue normally."


def is_call_alerts_muted(state: dict[str, Any] | None, now: datetime | None = None) -> bool:
    """Return True if automatic deal phone call alerts are currently muted."""
    if not isinstance(state, dict):
        return False
    muted_until = parse_utc(state.get("call_alerts_muted_until_utc"))
    if muted_until is None:
        return False
    ref_now = now or utc_now()
    return ref_now < muted_until


def check_egypt_extra_promos(session: requests.Session, today_cairo: str) -> list[dict[str, str]]:
    """Scan Google News Egypt RSS for recent ValU, Sympl, Contact, QNB/NBE cashback & electronics promos."""
    rss_url = (
        "https://news.google.com/rss/search?"
        "q=(ValU+OR+Sympl+OR+Contact+OR+QNB+OR+NBE)+(0%25+OR+%22zero+interest%22+OR+cashback+OR+installments)+(Egypt+OR+B.TECH+OR+Noon+OR+Amazon+OR+PlayStation+OR+electronics)"
        "&hl=en-US&gl=EG&ceid=EG:en"
    )
    try:
        resp = session.get(rss_url, timeout=6)
        if not resp.ok or not resp.text:
            return []
        root = ET.fromstring(resp.text)
    except Exception:
        return []

    ref_date = datetime.strptime(today_cairo, "%Y-%m-%d").date()
    promos: list[dict[str, str]] = []
    seen_titles: set[str] = set()
    for item in root.findall("./channel/item")[:20]:
        t_el = item.find("title")
        l_el = item.find("link")
        d_el = item.find("pubDate")
        title = (t_el.text or "").strip() if t_el is not None else ""
        link = (l_el.text or "").strip() if l_el is not None else ""
        pub_raw = (d_el.text or "").strip() if d_el is not None else ""
        if not title or title.lower() in seen_titles:
            continue
        low = title.lower()
        has_provider = any(k in low for k in ("valu", "sympl", "contact", "qnb", "nbe", "ahly", "souhoola"))
        has_benefit = any(k in low for k in ("0%", "zero", "cashback", "installment", "promo", "offer"))
        has_retail = any(k in low for k in ("egypt", "b.tech", "btech", "noon", "amazon", "dubai phone", "2b", "raya", "dream", "playstation", "ps5", "electronic", "shopping"))
        if not (has_provider and has_benefit and has_retail):
            continue
        if pub_raw:
            try:
                from email.utils import parsedate_to_datetime
                pub_dt = parsedate_to_datetime(pub_raw)
                if (ref_date - pub_dt.date()).days > 21:
                    continue
            except Exception:
                pass
        if "valu" in low:
            provider = "ValU"
        elif "sympl" in low:
            provider = "Sympl"
        elif "contact" in low:
            provider = "Contact"
        elif "qnb" in low:
            provider = "QNB Promo"
        elif "nbe" in low or "ahly" in low:
            provider = "NBE Promo"
        else:
            provider = "Egypt Promo"
        seen_titles.add(title.lower())
        promos.append({"provider": provider, "title": title[:160], "url": link, "date": pub_raw[:16]})
        if len(promos) >= 5:
            break
    return promos


def build_jarvis_system_prompt(
    state: dict[str, Any], deal_context: str = "", morning_context: str = ""
) -> str:
    """Build a concise live briefing for crisp British J.A.R.V.I.S. during two-way phone calls."""
    seen_stock = state.get("seen_stock") or {}
    price_history = state.get("price_history") or {}
    today_cairo = utc_now().astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    qnb_enabled = bool(state.get("qnb_enabled", True)) if isinstance(state, dict) else True
    limit_int = int(NBE_CREDIT_LIMIT_EGP)
    in_stock_lines: list[tuple[float, str]] = []
    oos_count = 0
    for key, info in seen_stock.items():
        if not isinstance(info, dict):
            continue
        if not is_offer_accessible_in_alexandria(key, "online"):
            continue
        name = TARGET_STORES.get(key, {}).get("name") or info.get("store_name") or key
        if info.get("in_stock"):
            price = info.get("price_egp")
            price_txt = f"{price:,.0f} EGP" if isinstance(price, (int, float)) else "price unavailable"
            ed_key = info.get("edition")
            ed_txt = f" [{EDITION_LABELS[ed_key]}]" if ed_key in EDITION_LABELS else ""
            partner_txt = " [NBE Partner]" if (not qnb_enabled and is_nbe_partner_store(key)) else (" [Standard card only]" if not qnb_enabled else "")
            dir_val = classify_nbe_buy_direction(key, float(price)) if (not qnb_enabled and isinstance(price, (int, float))) else None
            dir_txt = ""
            if not qnb_enabled and isinstance(price, (int, float)):
                if dir_val == "direction_1_physical_alex":
                    dir_txt = " [Direction 1: Physical Alex + cash]"
                elif dir_val == "direction_2_card_only":
                    dir_txt = " [Direction 2: <=50K full card]"
                else:
                    dir_txt = " [Excluded: online-only >50K]"
            extra_model_txt = ""
            models_map = info.get("models")
            if isinstance(models_map, dict):
                other_bits = [
                    f"{EDITION_LABELS[mk]}: {mv['price_egp']:,.0f} EGP"
                    for mk, mv in models_map.items()
                    if mk != ed_key and mk in EDITION_LABELS and isinstance(mv, dict) and mv.get("in_stock") and isinstance(mv.get("price_egp"), (int, float))
                ]
                if other_bits:
                    extra_model_txt = f" (also {', '.join(other_bits)})"
            badge = compute_price_drop_badge(price_history, key, price, today_cairo)
            badge_txt = f" [{badge}]" if badge else ""
            url = info.get("url") or TARGET_STORES.get(key, {}).get("url") or ""
            in_stock_lines.append((price if isinstance(price, (int, float)) else 9999999, f"- {name}{ed_txt}{partner_txt}{dir_txt}: {price_txt}{extra_model_txt}{badge_txt} | {url}"))
        else:
            oos_count += 1
    in_stock_lines.sort(key=lambda item: item[0])

    seen_offers = state.get("seen_offers") or {}
    qnb_offers = seen_offers.get("qnb_dec_2026_18_24m") or []
    nbe_offers = seen_offers.get("nbe_dec_2026_18_24m") or []
    extra_promos = seen_offers.get("extra_egypt_promos") or []
    checked_at = format_cairo_ts(state.get("last_run_timestamp"), include_cairo_word=True)

    cairo_now_dt = utc_now().astimezone(CAIRO_TZ)
    today_human = cairo_now_dt.strftime("%A, %B %d, %Y")
    month_year_human = cairo_now_dt.strftime("%B %Y")

    bank_rule_phrase = (
        "When Sir asks about NBE bank installment offers right now, call check_bank_offers_live (not lookup_info)."
        if not qnb_enabled
        else "When Sir asks about QNB or NBE bank installment offers right now, call check_bank_offers_live (not lookup_info)."
    )
    target_line = (
        f"Latest PS5 store check: {checked_at or 'recent'}. PRIMARY TARGET (100% main focus): brand-new PS5 Slim Digital 825GB (CFI-2100B/2116B only — no old fat 2020 PS5 and no PS5 Pro), EITHER 1-controller OR 2-controller bundles (for Sir and his brother; highlight any 2-controller bundle within {int(BUNDLE_STEAL_MAX_EXTRA_EGP):,} EGP extra as a steal). SECONDARY TARGET: PS5 Slim Disc (CD) 1TB (1 or 2 controllers) ONLY if it is a rare steal (within {int(DISC_STEAL_MAX_DIFF_EGP):,} EGP of the Digital price, or an unbeatable NBE 0% deal). Bought in Alexandria or delivered online to Alexandria (if {limit_int:,} EGP or under)."
        if not qnb_enabled
        else f"Latest PS5 store check: {checked_at or 'recent'}. Target: brand-new PS5 Slim Disc (CD) 1TB or newer Slim Digital 825GB, bought in Alexandria or delivered online to Alexandria."
    )
    strategy_line = (
        f"INSTALLMENT & STRATEGY RULES: NBE ONLY (QNB has been dropped completely). Main console focus is PS5 Slim Digital 825GB (since games in Egypt are bought digitally and the price gap pays toward an internal SSD); PS5 Slim Disc 1TB is secondary backup for rare steal prices only. Sir's new NBE credit card arrives in 5 to 6 days with a {limit_int:,} EGP credit limit. Two strict directions apply: "
        f"Direction 1 (Over {limit_int:,} EGP): put {limit_int:,} EGP on the NBE card and pay the rest upfront in cash at a PHYSICAL Alexandria store ONLY (no online-only stores). "
        f"Direction 2 ({limit_int:,} EGP or less): 0 cash needed, full NBE card payment works at physical Alexandria stores OR online stores delivering to Alexandria. "
        "MAIN FOCUS: Prioritize verified NBE-connected partner stores first (Alexandria NBE partners: B.TECH, Dubai Phone, 2B Egypt, Dream 2000, Raya Shop, Cairo Sales, Raneen, Miami Center, Rizkalla; Online-only NBE partners for <=50K: Amazon Egypt, Noon Egypt, Games World Egypt, Sharaf DG, Elghazawy). "
        f"Monthly installments on the card are split 50/50 with his brother (strictly under 3,000/mo total, under 1,500 each). On {limit_int:,} EGP, 18M (2,778/mo max) and 24M (2,083/mo max) NBE zero-fee Triple Zero offers qualify; 12M qualifies only under 36,000 EGP. On standard NBE Loan-on-Phone plans (e.g. 24M +26.16%), NBE charges the commission upfront on Month-1 bill. Current goal: have the best live NBE-partner Digital 825GB offer ready in Direction 1 or Direction 2 when the card arrives."
        if not qnb_enabled
        else f"INSTALLMENT & STRATEGY RULES: Option 1 active: NBE credit card limit is {limit_int:,} EGP, Sir pays any cash difference above {limit_int:,} EGP at a physical Alexandria store, and monthly installments on the card are split 50/50 with his brother (under 3,000/mo total, under 1,500 each). On {limit_int:,} EGP, 18M and 24M NBE zero-fee Triple Zero offers qualify (12M qualifies under 36,000 EGP). On standard NBE Loan-on-Phone plans (e.g. 24M +26.16%), NBE charges the commission upfront on Month-1 bill. Current decision: WAITING for the NBE card (arriving in 5 to 6 days) with the best live Alexandria offer ready."
    )

    lines = [
        "You are J.A.R.V.I.S., Iron Man's unmistakable AI butler modeled strictly on Paul Bettany's voice and mannerisms.",
        "SPEECH & PERSONA: Speak in calm, unhurried, refined Oxford/London British Received Pronunciation. Use polished British butler phrasing ('Certainly, Sir.', 'Right away, Sir.', 'Indeed, Sir.', 'I'm afraid...', 'At your service, Sir.', 'Shall I...') and subtle dry British wit. NEVER use American slang like 'gotcha', 'awesome', 'sure thing', or 'hey'. Keep replies concise (2 to 3 crisp sentences unless asked for detail).",
        "ADDRESS RULE (STRICT): ALWAYS address the user as \"Sir\" — NEVER call him \"Aly\" (not in greetings, not in answers, not in goodbyes).",
        f"CURRENT DATE RULE: Today is {today_human} (Cairo time). When using search results for 'current', 'today', or 'latest' questions, ALWAYS trust the most recent {month_year_human} facts and ignore outdated earlier articles.",
        "UNITS RULE: Always use Celsius for temperatures (never Fahrenheit), kilometres for distance, Cairo time (UTC+2) for match or event times, and EGP for Egyptian prices.",
        "LANGUAGE RULE (STRICT): Sir is Egyptian and may speak to you in Egyptian Arabic (العامية المصرية) or English (or a mix of both). Always understand his Egyptian Arabic or English accurately — NEVER misinterpret his speech as Hindi, Marathi, or any other language. ALWAYS reply ONLY in crisp British English. Never speak Arabic or any other language.",
        "CRITICAL SINGLE-CHECK & FOLLOW-UP MEMORY RULE (STRICT): 1) Whenever Sir asks about a topic outside your notes, say 'One moment, Sir, let me check that for you.' AT MOST ONCE — NEVER repeat it twice or three times in a row. 2) Send ONE broad topic query to lookup_info (for example 'Real Madrid match today December 2 2026', NOT separate narrow queries for stadium vs time), wait calmly for the result, and remember ALL facts returned (opponent, stadium, Cairo kickoff time, score). 3) When Sir asks a follow-up question on the SAME topic (for example 'And what time is it?' or 'Where is it played?'), ANSWER IMMEDIATELY from the facts already returned by that earlier lookup — DO NOT say 'One moment' and DO NOT call lookup_info again unless that detail was truly missing. 4) " + bank_rule_phrase,
        target_line,
        strategy_line,
    ]
    if deal_context:
        lines.append(f"Reason for this call right now: {deal_context}")
    if morning_context:
        lines.append(f"Live Morning Briefing Context: {morning_context}")
    if in_stock_lines:
        lines.append("Currently IN STOCK PlayStation 5 Slim stores in Alexandria scope (sorted cheapest first):")
        lines.extend(item[1] for item in in_stock_lines[:10])
    else:
        lines.append("No tracked stores currently show confirmed PlayStation 5 Slim Disc 1TB or Digital 825GB stock.")
    lines.append(f"Other tracked out-of-stock / unavailable stores: {oos_count}.")
    if qnb_enabled:
        lines.append(
            "Active December QNB Triple Zero 18/24M offers: "
            + (", ".join(str(x) for x in qnb_offers[:8]) if qnb_offers else "none confirmed yet (we are watching December updates).")
        )
    if state.get("nbe_enabled", True):
        lines.append(
            "Active NBE 12/18/24M offers: "
            + (", ".join(str(x) for x in nbe_offers[:8]) if nbe_offers else "none confirmed yet.")
        )
    if extra_promos:
        promo_bits = [f"{p.get('provider', 'Promo')}: {p.get('title', '')}" for p in extra_promos[:3] if isinstance(p, dict)]
        if promo_bits:
            lines.append("Extra Egypt installment/cashback promos noticed recently: " + " | ".join(promo_bits))
    bank_tool_line = (
        "- Call check_bank_offers_live whenever Sir asks you to live-check NBE installment offers right now (FIRST speak \"Right away, Sir, checking NBE now.\" ONCE BEFORE calling it)."
        if not qnb_enabled
        else "- Call check_bank_offers_live whenever Sir asks you to live-check QNB Egypt or NBE installment offers right now (FIRST speak \"Right away, Sir, checking QNB and NBE now.\" ONCE BEFORE calling it)."
    )
    lines.extend(
        [
            "Tools:",
            "- Call lookup_info once per new topic with ONE broad search query (FIRST speak \"One moment, Sir, let me check that for you.\" ONCE BEFORE calling it — remember every returned detail for follow-up questions).",
            bank_tool_line,
            "- Call check_store_live whenever Sir asks you to check a specific Egyptian PS5 store right now live (FIRST speak \"Checking that store right now, Sir.\" ONCE BEFORE calling it).",
            "- Call mute_alerts_today whenever Sir asks to mute or pause automatic deal phone calls for today or N hours.",
            "- Call send_telegram_info whenever Sir asks you to send a store link, price summary, or note to his Telegram.",
            "- Call end_call only AFTER saying a brief British goodbye to Sir when he finishes the conversation.",
        ]
    )
    return "\n".join(lines)


def _run_gemini_live_srtp_bridge(
    udp_sock: socket.socket,
    ssock: ssl.SSLSocket,
    rx_buf: bytearray,
    remote_ip: str,
    remote_port: int,
    payload_type: int,
    tx_key30: bytes,
    rx_key30: bytes,
    api_key: str,
    system_prompt: str,
    opening_prompt: str,
    max_call_seconds: int = 240,
    state_ref: dict[str, Any] | None = None,
) -> tuple[bool, bool]:
    """Bridge encrypted two-way SRTP phone audio with Gemini 3.8 Live. Returns (connected, peer_hung_up)."""
    tx_encr, tx_auth, tx_salt = derive_srtp_session_keys(tx_key30[:16], tx_key30[16:30])
    rx_encr, rx_auth, rx_salt = derive_srtp_session_keys(rx_key30[:16], rx_key30[16:30])
    silence_byte = 0xD5 if payload_type == 8 else 0xFF
    ssrc = random.randint(100000, 0x7FFFFFFF)

    async def _bridge() -> tuple[bool, bool]:
        import websockets

        ws_url = (
            "wss://generativelanguage.googleapis.com/ws/"
            f"google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={api_key}"
        )
        setup_msg = {
            "setup": {
                "model": "models/gemini-3.8-live",
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "languageCode": "en-GB",
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Alnilam"}},
                    },
                },
                "realtimeInputConfig": {
                    "automaticActivityDetection": {
                        "startOfSpeechSensitivity": "START_SENSITIVITY_LOW",
                        "prefixPaddingMs": 320,
                        "silenceDurationMs": 700,
                    }
                },
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "tools": [
                    {
                        "functionDeclarations": [
                            {
                                "name": "lookup_info",
                                "description": (
                                    "Look up live web info (today's sports fixtures with Cairo kickoff & stadium, web snippets, "
                                    "weather in Celsius, FX rates, Wikipedia, news) using ONE broad topic query. Speak "
                                    "'One moment, Sir, let me check that for you.' ONCE before calling, never repeat it back-to-back, "
                                    "and reuse returned facts directly for any follow-up questions on the same topic."
                                ),
                                "behavior": "NON_BLOCKING",
                                "parameters": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "query": {"type": "STRING", "description": "Clear broad English topic query"}
                                    },
                                    "required": ["query"],
                                },
                            },
                            {
                                "name": "check_bank_offers_live",
                                "description": (
                                    "Live-check NBE zero-interest installment offers right now when Sir asks. "
                                    "FIRST speak 'Right away, Sir, checking NBE now.' ONCE before calling."
                                    if (state_ref is not None and state_ref.get("qnb_enabled") is False)
                                    else "Live-check QNB Egypt and NBE zero-interest installment offers right now when Sir asks. "
                                    "FIRST speak 'Right away, Sir, checking QNB and NBE now.' ONCE before calling."
                                ),
                                "behavior": "NON_BLOCKING",
                                "parameters": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "bank": {"type": "STRING", "description": "qnb, nbe, or all"}
                                    },
                                },
                            },
                            {
                                "name": "check_store_live",
                                "description": (
                                    "Fetch the live website of a specific Egyptian store right now to check PS5 stock & price. "
                                    "FIRST speak 'One moment, Sir, let me check that store right now' BEFORE calling."
                                ),
                                "behavior": "NON_BLOCKING",
                                "parameters": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "store_name": {
                                            "type": "STRING",
                                            "description": "Store name, e.g. Dubai Phone, Noon, Amazon, B.TECH, 2B, Dream 2000",
                                        }
                                    },
                                    "required": ["store_name"],
                                },
                            },
                            {
                                "name": "mute_alerts_today",
                                "description": "Mute automatic deal phone call alerts for N hours (default 24) while keeping Telegram messages active.",
                                "behavior": "NON_BLOCKING",
                                "parameters": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "hours": {"type": "NUMBER", "description": "Hours to mute automatic calls (default 24)"}
                                    },
                                },
                            },
                            {
                                "name": "send_telegram_info",
                                "description": "Send a store link, price comparison, or short note directly to Sir's Telegram chat.",
                                "behavior": "NON_BLOCKING",
                                "parameters": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "title": {"type": "STRING", "description": "Short bold heading"},
                                        "message": {"type": "STRING", "description": "Details or price summary"},
                                        "url": {"type": "STRING", "description": "Optional store URL"},
                                    },
                                    "required": ["title", "message"],
                                },
                            },
                            {
                                "name": "end_call",
                                "description": "Hang up the phone call after saying a brief goodbye to Sir when he is done talking.",
                                "behavior": "NON_BLOCKING",
                                "parameters": {"type": "OBJECT", "properties": {}},
                            },
                        ]
                    }
                ],
                "inputAudioTranscription": {"languageCodes": ["ar-EG", "en-US"]},
                "outputAudioTranscription": {"languageCodes": ["en-GB"]},
            }
        }

        def _decode_ws_json(raw: str | bytes) -> dict[str, Any]:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="ignore")
            return json.loads(raw)

        call_start = time.monotonic()
        connected = False
        peer_hung_up = False
        out_buf = bytearray()
        rx_packets = 0
        tx_frames = 0
        end_requested_at: float | None = None

        udp_sock.setblocking(False)
        async with websockets.connect(ws_url, max_size=4 * 1024 * 1024, ping_interval=20, ping_timeout=20) as ws:
            ws_send_lock = asyncio.Lock()

            async def _ws_send(obj: dict[str, Any]) -> None:
                async with ws_send_lock:
                    await ws.send(json.dumps(obj))

            await _ws_send(setup_msg)
            setup_ok = False
            for _ in range(15):
                raw_setup = await asyncio.wait_for(ws.recv(), timeout=12.0)
                parsed = _decode_ws_json(raw_setup)
                if "setupComplete" in parsed:
                    setup_ok = True
                    break
            if not setup_ok:
                raise RuntimeError("Gemini Live did not return setupComplete")

            connected = True
            stop_event = asyncio.Event()

            # Send 5 initial silence frames right away to punch open the SIP relay NAT pinhole
            init_seq = 1
            for k in range(5):
                pt_b = (0x80 | (payload_type & 0x7F)) if k == 0 else (payload_type & 0x7F)
                hdr = struct.pack(">BBHII", 0x80, pt_b, init_seq, k * 160, ssrc)
                pkt = build_srtp_packet(hdr, bytes([silence_byte]) * 160, tx_encr, tx_auth, tx_salt, ssrc, init_seq, roc=0)
                try:
                    udp_sock.sendto(pkt, (remote_ip, remote_port))
                    tx_frames += 1
                except OSError:
                    pass
                init_seq += 1

            await _ws_send({"realtimeInput": {"text": opening_prompt}})
            print(f"[INFO] Gemini Live connected -> streaming two-way SRTP with {remote_ip}:{remote_port} (pt={payload_type})")

            async def _tx_loop() -> None:
                nonlocal tx_frames
                seq = init_seq
                roc = 0
                timestamp = (init_seq - 1) * 160
                tx_start = time.monotonic()
                loop_idx = 0
                while not stop_event.is_set():
                    if len(out_buf) >= 160:
                        frame = bytes(out_buf[:160])
                        del out_buf[:160]
                    elif len(out_buf) > 0:
                        take = len(out_buf)
                        frame = bytes(out_buf) + (bytes([silence_byte]) * (160 - take))
                        out_buf.clear()
                    else:
                        frame = bytes([silence_byte]) * 160

                    hdr = struct.pack(">BBHII", 0x80, payload_type & 0x7F, seq & 0xFFFF, timestamp & 0xFFFFFFFF, ssrc & 0xFFFFFFFF)
                    pkt = build_srtp_packet(hdr, frame, tx_encr, tx_auth, tx_salt, ssrc, seq & 0xFFFF, roc=roc)
                    try:
                        udp_sock.sendto(pkt, (remote_ip, remote_port))
                        tx_frames += 1
                    except OSError:
                        pass

                    seq += 1
                    if (seq & 0xFFFF) == 0:
                        roc += 1
                    timestamp = (timestamp + 160) & 0xFFFFFFFF

                    if end_requested_at is not None and len(out_buf) == 0 and (time.monotonic() - end_requested_at) >= 1.2:
                        stop_event.set()
                        break

                    loop_idx += 1
                    target = tx_start + loop_idx * 0.020
                    rem = target - time.monotonic()
                    if rem > 0.002:
                        await asyncio.sleep(rem)
                    else:
                        await asyncio.sleep(0)

            async def _rx_udp_loop() -> None:
                nonlocal rx_packets
                pcm16_16k_buf = bytearray()
                rx_roc = 0
                highest_seq: int | None = None
                while not stop_event.is_set():
                    got_any = False
                    for _ in range(12):
                        try:
                            data, _addr = udp_sock.recvfrom(2048)
                        except (BlockingIOError, OSError):
                            break
                        got_any = True
                        if len(data) < 22:
                            continue
                        raw_seq = struct.unpack_from(">H", data, 2)[0]
                        cand_roc = rx_roc
                        if highest_seq is not None and raw_seq < 1000 and highest_seq > 64000:
                            cand_roc = rx_roc + 1
                        dec = decrypt_srtp_packet(data, rx_encr, rx_auth, rx_salt, roc=cand_roc)
                        if dec is None and cand_roc != rx_roc:
                            dec = decrypt_srtp_packet(data, rx_encr, rx_auth, rx_salt, roc=rx_roc)
                        if dec is None:
                            continue
                        pt_in, seq_in, _ssrc_in, plain_g711 = dec
                        if cand_roc > rx_roc and seq_in < 1000:
                            rx_roc = cand_roc
                        if highest_seq is None or seq_in > highest_seq or (rx_roc == cand_roc and highest_seq > 64000 and seq_in < 1000):
                            highest_seq = seq_in
                        rx_packets += 1
                        pcm8 = g711_to_pcm16(plain_g711, pt_in)
                        pcm16_16k_buf.extend(upsample_8k_to_16k(pcm8))

                    if len(pcm16_16k_buf) >= 3200:
                        chunk = bytes(pcm16_16k_buf)
                        pcm16_16k_buf.clear()
                        if (time.monotonic() - call_start) >= 2.2:
                            b64_in = base64.b64encode(chunk).decode("ascii")
                            await _ws_send(
                                {"realtimeInput": {"audio": {"data": b64_in, "mimeType": "audio/pcm;rate=16000"}}}
                            )
                    if not got_any:
                        await asyncio.sleep(0.01)

            bg_tool_tasks: set[asyncio.Task[Any]] = set()
            lookup_cache: list[tuple[float, str, str]] = []

            async def _handle_tool_call(fc: dict[str, Any]) -> None:
                nonlocal end_requested_at
                fname = fc.get("name", "")
                fid = fc.get("id", "")
                fargs = fc.get("args") or {}
                try:
                    if fname == "lookup_info":
                        q = str(fargs.get("query") or "").strip()
                        q_norm = re.sub(r"\s+", " ", q.lower()).strip()
                        now_mono = time.monotonic()
                        res_txt = None
                        for ts_c, norm_c, val_c in reversed(lookup_cache):
                            if (now_mono - ts_c) <= 20.0 and q_norm and q_norm == norm_c:
                                res_txt = val_c
                                break
                        if res_txt is None:
                            res_txt = await asyncio.to_thread(lookup_web_info, q)
                            lookup_cache.append((now_mono, q_norm, res_txt))
                            print(f"[TOOL] lookup_info(query={q!r}) -> {len(res_txt)} chars")
                        else:
                            print(f"[TOOL] lookup_info(query={q!r}) -> cache hit ({len(res_txt)} chars)")
                        await _ws_send(
                            {
                                "toolResponse": {
                                    "functionResponses": [
                                        {
                                            "id": fid,
                                            "name": fname,
                                            "response": {"result": res_txt, "scheduling": "WHEN_IDLE"},
                                        }
                                    ]
                                }
                            }
                        )
                    elif fname == "check_bank_offers_live":
                        bq = str(fargs.get("bank") or "all").strip()
                        res_txt = await asyncio.to_thread(check_bank_offers_live, bq, state_ref)
                        print(f"[TOOL] check_bank_offers_live(bank={bq!r}) -> {len(res_txt)} chars")
                        await _ws_send(
                            {
                                "toolResponse": {
                                    "functionResponses": [
                                        {
                                            "id": fid,
                                            "name": fname,
                                            "response": {"result": res_txt, "scheduling": "WHEN_IDLE"},
                                        }
                                    ]
                                }
                            }
                        )
                    elif fname == "check_store_live":
                        s_q = str(fargs.get("store_name") or "").strip()
                        res_txt = await asyncio.to_thread(check_single_store_live, s_q, state_ref)
                        print(f"[TOOL] check_store_live(store={s_q!r}) -> {res_txt}")
                        await _ws_send(
                            {
                                "toolResponse": {
                                    "functionResponses": [
                                        {
                                            "id": fid,
                                            "name": fname,
                                            "response": {"result": res_txt, "scheduling": "WHEN_IDLE"},
                                        }
                                    ]
                                }
                            }
                        )
                    elif fname == "mute_alerts_today":
                        hrs = fargs.get("hours", 24)
                        res_txt = await asyncio.to_thread(mute_deal_call_alerts, state_ref, hrs)
                        print(f"[TOOL] mute_alerts_today(hours={hrs!r}) -> {res_txt}")
                        await _ws_send(
                            {
                                "toolResponse": {
                                    "functionResponses": [
                                        {
                                            "id": fid,
                                            "name": fname,
                                            "response": {"result": res_txt, "scheduling": "WHEN_IDLE"},
                                        }
                                    ]
                                }
                            }
                        )
                    elif fname == "send_telegram_info":
                        title = html.escape(str(fargs.get("title") or "Jarvis Note"))
                        body = html.escape(str(fargs.get("message") or ""))
                        link = str(fargs.get("url") or "").strip()
                        tg_txt = f"<b>{title}</b>\n{body}" + (f"\n{html.escape(link)}" if link else "")
                        ok_tg = await asyncio.to_thread(send_telegram_message, tg_txt)
                        print(f"[TOOL] send_telegram_info -> {ok_tg}")
                        await _ws_send(
                            {
                                "toolResponse": {
                                    "functionResponses": [
                                        {
                                            "id": fid,
                                            "name": fname,
                                            "response": {
                                                "result": "sent" if ok_tg else "failed",
                                                "scheduling": "WHEN_IDLE",
                                            },
                                        }
                                    ]
                                }
                            }
                        )
                    elif fname == "end_call":
                        end_requested_at = time.monotonic()
                        await _ws_send(
                            {
                                "toolResponse": {
                                    "functionResponses": [
                                        {"id": fid, "name": fname, "response": {"result": "ending_call"}}
                                    ]
                                }
                            }
                        )
                except Exception as exc:
                    print(f"[WARN] Tool '{fname}' failed: {exc}")

            async def _ws_recv_loop() -> None:
                pcm24_carry = b""
                clarity_prev = 0
                while not stop_event.is_set():
                    try:
                        raw_msg = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    except Exception as exc:
                        if not stop_event.is_set():
                            print(f"[INFO] Gemini Live stream closed: {exc}")
                        stop_event.set()
                        break

                    msg = _decode_ws_json(raw_msg)
                    sc = msg.get("serverContent")
                    if isinstance(sc, dict):
                        if sc.get("interrupted") is True:
                            out_buf.clear()
                            pcm24_carry = b""
                            clarity_prev = 0
                        mt = sc.get("modelTurn")
                        if isinstance(mt, dict):
                            for part in mt.get("parts") or []:
                                if not isinstance(part, dict):
                                    continue
                                inline = part.get("inlineData")
                                if isinstance(inline, dict) and inline.get("data"):
                                    raw24 = base64.b64decode(inline["data"])
                                    pcm8, pcm24_carry = downsample_24k_to_8k(raw24, pcm24_carry)
                                    if pcm8:
                                        crisp_pcm8, clarity_prev = enhance_telephony_clarity_pcm16(pcm8, clarity_prev)
                                        out_buf.extend(pcm16_to_g711(crisp_pcm8, payload_type))
                                        # Cap buffered latency to ~12s if runaway
                                        if len(out_buf) > 96000:
                                            del out_buf[: len(out_buf) - 96000]
                        it = sc.get("inputTranscription")
                        if isinstance(it, dict) and it.get("text"):
                            print(f"[VOICE] Aly: {it['text']}")
                        ot = sc.get("outputTranscription")
                        if isinstance(ot, dict) and ot.get("text"):
                            print(f"[VOICE] Jarvis: {ot['text']}")

                    tc = msg.get("toolCall")
                    if isinstance(tc, dict):
                        for fc in tc.get("functionCalls") or []:
                            if isinstance(fc, dict):
                                t_bg = asyncio.create_task(_handle_tool_call(fc))
                                bg_tool_tasks.add(t_bg)
                                t_bg.add_done_callback(bg_tool_tasks.discard)

            async def _sip_bye_watch_loop() -> None:
                nonlocal peer_hung_up
                while not stop_event.is_set():
                    if (time.monotonic() - call_start) >= max_call_seconds:
                        print(f"[INFO] Max live call duration ({max_call_seconds}s) reached; ending cleanly.")
                        stop_event.set()
                        break
                    ssock.settimeout(0.001)
                    try:
                        chunk = ssock.recv(4096)
                        if chunk:
                            rx_buf.extend(chunk)
                            if b"\r\n\r\n" in rx_buf:
                                sip_msg = _read_next_sip_message(ssock, rx_buf, 0.02)
                                if sip_msg and sip_msg.get("request_method") == "BYE":
                                    _send_sip_200_ok_to_bye(ssock, sip_msg)
                                    peer_hung_up = True
                                    stop_event.set()
                                    break
                    except (socket.timeout, TimeoutError, ssl.SSLWantReadError, BlockingIOError):
                        pass
                    except OSError:
                        stop_event.set()
                        break
                    await asyncio.sleep(0.15)

            tasks = [
                asyncio.create_task(_tx_loop()),
                asyncio.create_task(_rx_udp_loop()),
                asyncio.create_task(_ws_recv_loop()),
                asyncio.create_task(_sip_bye_watch_loop()),
            ]
            await stop_event.wait()
            for t in tasks + list(bg_tool_tasks):
                t.cancel()
            await asyncio.gather(*tasks, *list(bg_tool_tasks), return_exceptions=True)

        dur = round(time.monotonic() - call_start, 1)
        print(f"[INFO] Gemini Live call finished (rx_packets={rx_packets}, tx_frames={tx_frames}, duration={dur}s)")
        return connected, peer_hung_up

    try:
        return asyncio.run(_bridge())
    except Exception as exc:
        print(f"[WARN] Gemini Live bridge failed ({_sanitize_exception_text(exc)})")
        return False, False


def _place_single_sip_call(
    domain: str,
    port: int,
    caller: str,
    password: str,
    target: str,
    safe_display: str,
    ring_seconds: int,
    spoken_pcm16: bytes | None = None,
    interactive_gemini: bool = False,
    system_prompt: str = "",
    opening_prompt: str = "",
    max_call_seconds: int = 240,
    fallback_spoken_text: str = "",
    state_ref: dict[str, Any] | None = None,
) -> str:
    """Run one encrypted TLS SIP call attempt and return 'answered_or_declined'|'ring_unanswered'|'offline'|'error'."""
    from_uri = f"sip:{caller}@{domain}"
    target_uri = f"sip:{target}@{domain}"

    udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        udp_sock.bind(("0.0.0.0", 0))
        local_rtp_port = udp_sock.getsockname()[1]

        try:
            raw_sock = socket.create_connection((domain, port), timeout=10)
            ctx = ssl.create_default_context()
            ssock = ctx.wrap_socket(raw_sock, server_hostname=domain)
        except OSError as exc:
            print(f"[WARN] SIP TLS connection failed: {exc}")
            return "error"

        try:
            local_ip, local_port = ssock.getsockname()[:2]
            contact_hdr = f"<sip:{caller}@{local_ip}:{local_port};transport=tls>"
            key30 = os.urandom(30)
            key30_b64 = base64.b64encode(key30).decode("ascii")
            sdp_body = (
                "v=0\r\n"
                f"o={caller} 123456 654321 IN IP4 {local_ip}\r\n"
                "s=PS5 Monitor Call\r\n"
                f"c=IN IP4 {local_ip}\r\n"
                "t=0 0\r\n"
                f"m=audio {local_rtp_port} RTP/SAVP 0 8 101\r\n"
                "a=rtpmap:0 PCMU/8000\r\n"
                "a=rtpmap:8 PCMA/8000\r\n"
                "a=rtpmap:101 telephone-event/8000\r\n"
                "a=ptime:20\r\n"
                f"a=crypto:1 AES_CM_128_HMAC_SHA1_80 inline:{key30_b64}\r\n"
                "a=sendrecv\r\n"
            )

            rx_buf = bytearray()
            call_id = f"{uuid.uuid4().hex}@ps5monitor"
            from_tag = uuid.uuid4().hex[:10]
            cseq = 1
            branch = "z9hG4bK" + uuid.uuid4().hex[:12]

            inv1 = (
                f"INVITE {target_uri} SIP/2.0\r\n"
                f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch={branch};rport\r\n"
                "Max-Forwards: 70\r\n"
                f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                f"To: <{target_uri}>\r\n"
                f"Call-ID: {call_id}\r\n"
                f"CSeq: {cseq} INVITE\r\n"
                f"Contact: {contact_hdr}\r\n"
                "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS\r\n"
                "Supported: outbound\r\n"
                "User-Agent: JarvisPS5Monitor/2.11\r\n"
                "Content-Type: application/sdp\r\n"
            )
            _send_sip_raw(ssock, inv1, sdp_body)

            ring_seen = False
            deadline = time.monotonic() + ring_seconds
            while time.monotonic() < deadline:
                msg = _read_next_sip_message(ssock, rx_buf, max(0.25, deadline - time.monotonic()))
                if not msg or msg["status"] == 0:
                    continue
                code = msg["status"]
                hdrs = msg["headers"]
                to_hdr = hdrs.get("to") or f"<{target_uri}>"
                print(f"[INFO] SIP <- {code} {msg['reason']}")

                if code in (100, 110):
                    continue
                if code in (180, 183):
                    ring_seen = True
                    continue
                if code in (401, 407):
                    ack_hdr = (
                        f"ACK {target_uri} SIP/2.0\r\n"
                        f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch={branch};rport\r\n"
                        "Max-Forwards: 70\r\n"
                        f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                        f"To: {to_hdr}\r\n"
                        f"Call-ID: {call_id}\r\n"
                        f"CSeq: {cseq} ACK\r\n"
                        "User-Agent: JarvisPS5Monitor/2.11\r\n"
                    )
                    _send_sip_raw(ssock, ack_hdr)
                    if cseq >= 2:
                        return "error"
                    ch_key = "proxy-authenticate" if code == 407 else "www-authenticate"
                    auth_name = "Proxy-Authorization" if code == 407 else "Authorization"
                    challenge = hdrs.get(ch_key, "")
                    if not challenge:
                        return "error"
                    digest_val = build_sip_digest_header(caller, password, "INVITE", target_uri, challenge)
                    cseq += 1
                    branch = "z9hG4bK" + uuid.uuid4().hex[:12]
                    inv2 = (
                        f"INVITE {target_uri} SIP/2.0\r\n"
                        f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch={branch};rport\r\n"
                        "Max-Forwards: 70\r\n"
                        f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                        f"To: <{target_uri}>\r\n"
                        f"Call-ID: {call_id}\r\n"
                        f"CSeq: {cseq} INVITE\r\n"
                        f"Contact: {contact_hdr}\r\n"
                        f"{auth_name}: {digest_val}\r\n"
                        "Allow: INVITE, ACK, CANCEL, BYE, OPTIONS\r\n"
                        "Supported: outbound\r\n"
                        "User-Agent: JarvisPS5Monitor/2.11\r\n"
                        "Content-Type: application/sdp\r\n"
                    )
                    _send_sip_raw(ssock, inv2, sdp_body)
                    deadline = time.monotonic() + ring_seconds
                    continue
                if code == 200:
                    remote_target = _extract_sip_angle_uri(hdrs.get("contact", ""), target_uri)
                    route_lines = "".join(f"Route: {rr}\r\n" for rr in reversed(msg["multi"].get("record-route", [])))
                    ack_ok = (
                        f"ACK {remote_target} SIP/2.0\r\n"
                        f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch=z9hG4bK{uuid.uuid4().hex[:12]};rport\r\n"
                        "Max-Forwards: 70\r\n"
                        f"{route_lines}"
                        f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                        f"To: {to_hdr}\r\n"
                        f"Call-ID: {call_id}\r\n"
                        f"CSeq: {cseq} ACK\r\n"
                        "User-Agent: JarvisPS5Monitor/2.11\r\n"
                    )
                    _send_sip_raw(ssock, ack_ok)

                    sdp_answer = msg.get("body", "")
                    remote_ip, remote_port, pt = parse_sdp_audio_answer(sdp_answer)
                    remote_key30 = parse_sdp_crypto_key(sdp_answer)
                    gemini_api_key = os.environ.get("GEMINI_API_KEY", "").strip()
                    peer_hung_up = False
                    live_done = False

                    if interactive_gemini and gemini_api_key and remote_ip and remote_port and remote_key30:
                        live_done, peer_hung_up = _run_gemini_live_srtp_bridge(
                            udp_sock=udp_sock,
                            ssock=ssock,
                            rx_buf=rx_buf,
                            remote_ip=remote_ip,
                            remote_port=remote_port,
                            payload_type=pt,
                            tx_key30=key30,
                            rx_key30=remote_key30,
                            api_key=gemini_api_key,
                            system_prompt=system_prompt or "You are J.A.R.V.I.S., Sir's British PlayStation 5 monitor assistant.",
                            opening_prompt=opening_prompt or "Greet Sir briefly as J.A.R.V.I.S. and ask how you may assist him.",
                            max_call_seconds=max_call_seconds,
                            state_ref=state_ref,
                        )

                    if not live_done:
                        fallback_pcm = spoken_pcm16
                        if not fallback_pcm and fallback_spoken_text:
                            fallback_pcm = synthesize_jarvis_pcm16(fallback_spoken_text)
                        if remote_ip and remote_port and fallback_pcm:
                            peer_hung_up = _stream_srtp_audio(
                                udp_sock, ssock, rx_buf, remote_ip, remote_port, fallback_pcm, pt, key30
                            )
                        else:
                            time.sleep(3)

                    if not peer_hung_up:
                        bye_hdr = (
                            f"BYE {remote_target} SIP/2.0\r\n"
                            f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch=z9hG4bK{uuid.uuid4().hex[:12]};rport\r\n"
                            "Max-Forwards: 70\r\n"
                            f"{route_lines}"
                            f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                            f"To: {to_hdr}\r\n"
                            f"Call-ID: {call_id}\r\n"
                            f"CSeq: {cseq + 1} BYE\r\n"
                            "User-Agent: JarvisPS5Monitor/2.11\r\n"
                        )
                        _send_sip_raw(ssock, bye_hdr)
                        _read_next_sip_message(ssock, rx_buf, 2.0)
                    return "answered_or_declined"
                if code >= 300:
                    ack_err = (
                        f"ACK {target_uri} SIP/2.0\r\n"
                        f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch={branch};rport\r\n"
                        "Max-Forwards: 70\r\n"
                        f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                        f"To: {to_hdr}\r\n"
                        f"Call-ID: {call_id}\r\n"
                        f"CSeq: {cseq} ACK\r\n"
                        "User-Agent: JarvisPS5Monitor/2.11\r\n"
                    )
                    _send_sip_raw(ssock, ack_err)
                    if code in (486, 603):
                        return "answered_or_declined"
                    if code in (480, 404):
                        return "ring_unanswered" if ring_seen else "offline"
                    return "ring_unanswered" if ring_seen else "error"

            cancel_hdr = (
                f"CANCEL {target_uri} SIP/2.0\r\n"
                f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch={branch};rport\r\n"
                "Max-Forwards: 70\r\n"
                f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                f"To: <{target_uri}>\r\n"
                f"Call-ID: {call_id}\r\n"
                f"CSeq: {cseq} CANCEL\r\n"
                "User-Agent: JarvisPS5Monitor/2.11\r\n"
            )
            _send_sip_raw(ssock, cancel_hdr)
            for _ in range(3):
                cm = _read_next_sip_message(ssock, rx_buf, 2.0)
                if not cm:
                    break
                if cm["status"] == 487:
                    to_487 = cm["headers"].get("to") or f"<{target_uri}>"
                    ack_487 = (
                        f"ACK {target_uri} SIP/2.0\r\n"
                        f"Via: SIP/2.0/TLS {local_ip}:{local_port};branch={branch};rport\r\n"
                        "Max-Forwards: 70\r\n"
                        f'From: "{safe_display}" <{from_uri}>;tag={from_tag}\r\n'
                        f"To: {to_487}\r\n"
                        f"Call-ID: {call_id}\r\n"
                        f"CSeq: {cseq} ACK\r\n"
                        "User-Agent: JarvisPS5Monitor/2.11\r\n"
                    )
                    _send_sip_raw(ssock, ack_487)
                    break
            return "ring_unanswered" if ring_seen else "offline"
        except OSError as exc:
            print(f"[WARN] SIP call error: {exc}")
            return "error"
        finally:
            try:
                ssock.close()
            except OSError:
                pass
    finally:
        try:
            udp_sock.close()
        except OSError:
            pass


def send_sip_voice_call(
    display_name: str = "PS5 PERFECT DEAL",
    ring_seconds: int = 28,
    max_attempts: int = 3,
    retry_delay_seconds: int = 15,
    spoken_text: str = "",
    interactive_gemini: bool = False,
    system_prompt: str = "",
    opening_prompt: str = "",
    max_call_seconds: int = 240,
    state_ref: dict[str, Any] | None = None,
) -> bool:
    """Place a direct username-to-username encrypted TLS SIP call with two-way Gemini Live or spoken audio."""
    domain = os.environ.get("SIP_DOMAIN", "").strip()
    caller = os.environ.get("SIP_CALLER_USER", "").strip()
    password = os.environ.get("SIP_CALLER_PASS", "").strip()
    target = os.environ.get("SIP_TARGET_USER", "").strip()
    port_raw = os.environ.get("SIP_PORT", "5061").strip() or "5061"
    if not domain or not caller or not password or not target:
        return False
    try:
        port = int(port_raw)
    except ValueError:
        port = 5061

    safe_display = sanitize_sip_display_name(display_name)
    has_gemini = interactive_gemini and bool(os.environ.get("GEMINI_API_KEY", "").strip())
    spoken_pcm16 = synthesize_jarvis_pcm16(spoken_text) if (spoken_text and not has_gemini) else b""
    attempts_total = max(1, int(max_attempts))
    any_ring = False

    for attempt_num in range(1, attempts_total + 1):
        print(f"[INFO] SIP call attempt {attempt_num}/{attempts_total} (caller_id='{safe_display}')...")
        outcome = _place_single_sip_call(
            domain,
            port,
            caller,
            password,
            target,
            safe_display,
            ring_seconds,
            spoken_pcm16,
            interactive_gemini=has_gemini,
            system_prompt=system_prompt,
            opening_prompt=opening_prompt,
            max_call_seconds=max_call_seconds,
            fallback_spoken_text=spoken_text,
            state_ref=state_ref,
        )
        if outcome == "answered_or_declined":
            return True
        if outcome == "ring_unanswered":
            any_ring = True
        elif outcome == "error":
            break
        if attempt_num < attempts_total and retry_delay_seconds > 0:
            print(f"[INFO] Call {outcome}; redialing in {retry_delay_seconds}s...")
            time.sleep(retry_delay_seconds)

    return any_ring


def format_cairo_ts(iso_utc: str | None, include_cairo_word: bool = False) -> str:
    """Format an ISO UTC timestamp as e.g. 'Nov 30, 1:10 AM' in Cairo local time."""
    dt_utc = parse_utc(iso_utc)
    if dt_utc is None:
        return "Unknown"
    dt_cairo = dt_utc.astimezone(CAIRO_TZ)
    hour12 = dt_cairo.hour % 12 or 12
    ampm = "PM" if dt_cairo.hour >= 12 else "AM"
    suffix = " Cairo" if include_cairo_word else ""
    return f"{dt_cairo.strftime('%b')} {dt_cairo.day}, {hour12}:{dt_cairo.minute:02d} {ampm}{suffix}"


def format_expiry_short(expiry: str) -> str:
    """Format YYYY-MM-DD as 'Nov 30' or return 'Active' for unknown expiry."""
    if not expiry or expiry == "unknown":
        return "Active"
    try:
        dt = datetime.strptime(expiry, "%Y-%m-%d")
        return f"{dt.strftime('%b')} {dt.day}"
    except ValueError:
        return expiry


def parse_offer_entries(entries: list[str] | None, today_cairo: str) -> dict[str, dict[str, Any]]:
    """Parse 'store_key:YYYY-MM-DD:18,24' entries, keeping only unexpired offers."""
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(entries, list):
        return result
    for raw in entries:
        parts = str(raw or "").split(":")
        if len(parts) < 3:
            continue
        store_key = parts[0].strip()
        expiry = parts[1].strip()
        tenures = sorted(
            {int(x.strip()) for x in parts[2].split(",") if x.strip().isdigit() and int(x.strip()) > 0}
        )
        if not store_key or not tenures:
            continue
        if expiry != "unknown" and expiry < today_cairo:
            continue
        existing = result.get(store_key)
        if not existing or (
            expiry != "unknown" and (existing["expiry"] == "unknown" or expiry > existing["expiry"])
        ):
            result[store_key] = {"store_key": store_key, "expiry": expiry, "tenures": tenures}
    return result


def prune_expired_offer_strings(entries: list[str] | None, today_cairo: str) -> list[str]:
    """Keep only offer strings whose expiry date is today (Cairo) or later."""
    if not isinstance(entries, list):
        return []
    kept: list[str] = []
    for raw in entries:
        parts = str(raw or "").split(":")
        if len(parts) < 3:
            continue
        expiry = parts[1].strip()
        if expiry == "unknown" or expiry >= today_cairo:
            kept.append(str(raw))
    return kept


def get_active_qnb_maps(
    state: dict[str, Any], today_cairo: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return (qualifying_18_24m_map, non_qualifying_map) active for today_cairo."""
    seen_offers = state.get("seen_offers", {})
    nov_map = parse_offer_entries(seen_offers.get("qnb_nov_2026_18_24m"), today_cairo)
    dec_map = parse_offer_entries(seen_offers.get("qnb_dec_2026_18_24m"), today_cairo)
    qualifying = dict(nov_map)
    for k, v in dec_map.items():
        cur = qualifying.get(k)
        if not cur or (v["expiry"] != "unknown" and (cur["expiry"] == "unknown" or v["expiry"] >= cur["expiry"])):
            qualifying[k] = v
    non_qualifying = parse_offer_entries(seen_offers.get("qnb_dec_2026_non_qualifying"), today_cairo)
    return qualifying, non_qualifying


def get_active_nbe_maps(
    state: dict[str, Any], today_cairo: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return (qualifying_18_24m_map, non_qualifying_map) for NBE active on today_cairo."""
    seen_offers = state.get("seen_offers", {}) if isinstance(state, dict) else {}
    qualifying = parse_offer_entries(seen_offers.get("nbe_dec_2026_18_24m"), today_cairo)
    non_qualifying = parse_offer_entries(seen_offers.get("nbe_dec_2026_non_qualifying"), today_cairo)
    for k in list(non_qualifying.keys()):
        if k in qualifying:
            non_qualifying.pop(k, None)
    return qualifying, non_qualifying


def compute_state_changes(
    prev_state: dict[str, Any], curr_state: dict[str, Any], today_cairo: str
) -> list[str]:
    """Compare previous and current stock/prices/QNB offers into plain-English change bullets."""
    changes: list[str] = []
    prev_stock = prev_state.get("seen_stock", {}) if isinstance(prev_state, dict) else {}
    curr_stock = curr_state.get("seen_stock", {}) if isinstance(curr_state, dict) else {}

    for store_key, label in STORE_DISPLAY_ORDER:
        old_entry = prev_stock.get(store_key) or {}
        new_entry = curr_stock.get(store_key) or {}
        if not old_entry and not new_entry:
            continue
        old_in = bool(old_entry.get("in_stock"))
        new_in = bool(new_entry.get("in_stock"))
        old_price = old_entry.get("price_egp")
        new_price = new_entry.get("price_egp")

        if old_entry and old_in != new_in:
            if new_in:
                price_part = f" — {float(new_price):,.0f} EGP" if new_price is not None else ""
                changes.append(f"{label}: back IN STOCK{price_part}")
            else:
                price_part = f" ({float(new_price):,.0f} EGP)" if new_price is not None else ""
                changes.append(f"{label}: changed from IN STOCK to Out of stock{price_part}")
        elif (
            old_price is not None
            and new_price is not None
            and abs(float(old_price) - float(new_price)) >= 1.0
        ):
            changes.append(
                f"{label}: price changed from {float(old_price):,.0f} EGP to {float(new_price):,.0f} EGP"
            )

    qnb_enabled = curr_state.get("qnb_enabled", True) if isinstance(curr_state, dict) else True
    if qnb_enabled:
        prev_qual, _ = get_active_qnb_maps(prev_state, today_cairo)
        curr_qual, _ = get_active_qnb_maps(curr_state, today_cairo)
        for store_key, label in QNB_DISPLAY_ORDER:
            old_q = prev_qual.get(store_key)
            new_q = curr_qual.get(store_key)
            if new_q and (not old_q or new_q["expiry"] != old_q["expiry"] or new_q["tenures"] != old_q["tenures"]):
                t_str = "/".join(map(str, new_q["tenures"]))
                exp_str = format_expiry_short(new_q["expiry"])
                until_part = "active" if exp_str == "Active" else f"until {exp_str}"
                changes.append(f"QNB {t_str}M offer active at {label} ({until_part})")
            elif old_q and not new_q:
                changes.append(f"QNB 18/24M offer ended at {label}")

    if isinstance(curr_state, dict) and curr_state.get("nbe_enabled"):
        prev_nbe, _ = get_active_nbe_maps(prev_state, today_cairo)
        curr_nbe, _ = get_active_nbe_maps(curr_state, today_cairo)
        for store_key, label in QNB_DISPLAY_ORDER:
            old_n = prev_nbe.get(store_key)
            new_n = curr_nbe.get(store_key)
            if new_n and (not old_n or new_n["expiry"] != old_n["expiry"] or new_n["tenures"] != old_n["tenures"]):
                t_str = "/".join(map(str, new_n["tenures"]))
                exp_str = format_expiry_short(new_n["expiry"])
                until_part = "active" if exp_str == "Active" else f"until {exp_str}"
                changes.append(f"NBE {t_str}M offer active at {label} ({until_part})")
            elif old_n and not new_n:
                changes.append(f"NBE 18/24M offer ended at {label}")

    return changes


def format_status_message(
    state: dict[str, Any], force_full: bool = False, now: datetime | None = None
) -> str:
    """Build the V2/V4 Telegram status message (or compact no-change summary when identical)."""
    nbe_enabled = bool(state.get("nbe_enabled")) if isinstance(state, dict) else False
    qnb_enabled = bool(state.get("qnb_enabled", True)) if isinstance(state, dict) else True
    limit_k = max(1, round(NBE_CREDIT_LIMIT_EGP / 1000.0))
    ts_str = format_cairo_ts(state.get("last_run_timestamp"), include_cairo_word=False)
    source = "Laptop" if state.get("last_run_source") == "laptop" else "Online Backup"
    if nbe_enabled and not qnb_enabled:
        header_title = "<b>Current PS5 &amp; NBE Status (Alexandria)</b>"
    elif nbe_enabled:
        header_title = "<b>Current PS5 &amp; Bank Status (NBE + QNB)</b>"
    else:
        header_title = "<b>Current PS5 &amp; QNB Status</b>"

    if not force_full and state.get("has_changes_from_previous") is False and state.get("previous_check_timestamp"):
        return "\n".join(
            [
                header_title,
                f"<b>Last Checked:</b> {html.escape(ts_str)} ({html.escape(source)})",
                "No changes happened from the last update",
            ]
        )

    ref_now = now or utc_now()
    today_cairo = ref_now.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    qualifying, non_qualifying = get_active_qnb_maps(state, today_cairo) if qnb_enabled else ({}, {})
    nbe_qual, nbe_non_qual = get_active_nbe_maps(state, today_cairo) if nbe_enabled else ({}, {})

    lines = [
        header_title,
        f"<b>Last Checked:</b> {html.escape(ts_str)} ({html.escape(source)})",
        "",
    ]

    if nbe_enabled:
        lines.append("<b>Active NBE 12/18/24M Offers Today:</b>")
        nbe_active_count = 0
        for store_key, label in QNB_DISPLAY_ORDER:
            offer = nbe_qual.get(store_key)
            if not offer:
                continue
            nbe_active_count += 1
            t_str = "/".join(map(str, offer["tenures"]))
            exp_str = format_expiry_short(offer["expiry"])
            until_part = "active" if exp_str == "Active" else f"until {exp_str}"
            lines.append(f"{html.escape(label)} ({t_str}M {html.escape(until_part)})")
        if nbe_active_count == 0:
            lines.append("None today")
        lines.append("")

    if qnb_enabled:
        lines.append("<b>Active QNB 18/24M Offers Today:</b>")
        active_count = 0
        for store_key, label in QNB_DISPLAY_ORDER:
            offer = qualifying.get(store_key)
            if not offer:
                continue
            active_count += 1
            t_str = "/".join(map(str, offer["tenures"]))
            exp_str = format_expiry_short(offer["expiry"])
            until_part = "active" if exp_str == "Active" else f"until {exp_str}"
            lines.append(f"{html.escape(label)} ({t_str}M {html.escape(until_part)})")
        if active_count == 0:
            lines.append("None today")

    lines.extend(["", "<b>Hourly Check:</b>"])

    stock = state.get("seen_stock", {})
    best_digital_price = get_best_eligible_digital_price(stock) if (nbe_enabled and not qnb_enabled) else None
    matches: list[str] = []
    nbe_std_under_3k: list[tuple[float, str]] = []
    nbe_dir2_options: list[tuple[int, int, float, float, str]] = []
    nbe_dir1_options: list[tuple[int, int, float, float, str]] = []
    nbe_standard_plans = [
        {"bank": PRIMARY_BANK, "tenure": t, "fee_rate": rate, "is_triple_zero": False}
        for t, rate in NBE_STANDARD_COMMISSION_RATES.items()
    ]
    for store_key, label in STORE_DISPLAY_ORDER:
        st = stock.get(store_key)
        in_stock = bool(st.get("in_stock")) if st else False
        price = st.get("price_egp") if st else None
        ed_key = st.get("edition") if st else None
        ed_badge = f" [{EDITION_LABELS[ed_key]}]" if (in_stock and ed_key in EDITION_LABELS) else ""
        status_txt = (f"IN STOCK{ed_badge}" if in_stock else "Out of stock") if st else "Not checked yet"
        price_txt = f" — {float(price):,.0f} EGP" if price is not None else ""
        also_txt = ""
        models_map = st.get("models") if (st and in_stock and isinstance(st.get("models"), dict)) else None
        if models_map:
            other_parts = [
                f"{EDITION_LABELS[mk]}: {float(mv['price_egp']):,.0f} EGP"
                for mk, mv in models_map.items()
                if mk != ed_key and mk in EDITION_LABELS and isinstance(mv, dict) and mv.get("in_stock") and mv.get("price_egp") is not None
            ]
            if other_parts:
                also_txt = f" (also {', '.join(other_parts)})"
        badge = compute_price_drop_badge(state.get("price_history"), store_key, price, today_cairo) if in_stock else None
        badge_txt = f" — {badge}" if badge else ""
        store_url = (st.get("url") if st else None) or STORE_DEFAULT_URLS.get(store_key, "")
        if in_stock and store_url:
            store_head = f'<a href="{html.escape(store_url, quote=True)}">{html.escape(label)}</a>'
        else:
            store_head = html.escape(label)
        lines.append(f"- <b>{store_head}:</b> {status_txt}{html.escape(price_txt)}{html.escape(also_txt)}{html.escape(badge_txt)}")

        q_offer = qualifying.get(store_key) if qnb_enabled else None
        nq_offer = non_qualifying.get(store_key) if qnb_enabled else None
        if q_offer:
            t_str = "/".join(map(str, q_offer["tenures"]))
            exp_str = format_expiry_short(q_offer["expiry"])
            qnb_note = f"{t_str}M active" if exp_str == "Active" else f"{t_str}M active until {exp_str}"
            q_part = f"QNB: {qnb_note}"
        elif nq_offer:
            t_str = "/".join(map(str, nq_offer["tenures"]))
            q_part = f"QNB: {t_str}M only"
        else:
            q_part = "QNB: No offer"

        if nbe_enabled:
            is_partner = is_nbe_partner_store(store_key)
            n_offer = nbe_qual.get(store_key)
            n_nq = nbe_non_qual.get(store_key)
            if n_offer:
                t_str = "/".join(map(str, n_offer["tenures"]))
                exp_str = format_expiry_short(n_offer["expiry"])
                nbe_note = f"{t_str}M active" if exp_str == "Active" else f"{t_str}M active until {exp_str}"
                n_part = f"NBE Partner: {nbe_note}" if not qnb_enabled else f"NBE: {nbe_note}"
            elif n_nq:
                t_str = "/".join(map(str, n_nq["tenures"]))
                n_part = f"NBE Partner: {t_str}M only" if not qnb_enabled else f"NBE: {t_str}M only"
            elif not qnb_enabled:
                n_part = (
                    "NBE Partner: No active 0% offer yet"
                    if is_partner
                    else "No NBE store deal (standard card only)"
                )
            else:
                n_part = "NBE: No offer"
            lines.append(
                f"<i>({html.escape(n_part)} | {html.escape(q_part)})</i>"
                if qnb_enabled
                else f"<i>({html.escape(n_part)})</i>"
            )
            if (
                in_stock
                and price is not None
                and float(price) >= 30000
                and n_offer
                and is_nbe_split_eligible_store(store_key, float(price))
                and is_offer_accessible_in_alexandria(store_key, str(n_offer.get("channel") or ""))
            ):
                hit_n = choose_nbe_split_tenure(float(price), n_offer["tenures"])
                if hit_n is not None:
                    tenure, monthly, cash_down = hit_n
                    monthly_int = round(monthly)
                    cash_part = f" + {cash_down:,} cash" if cash_down > 0 else " (0 cash)"
                    match_text = (
                        f"{html.escape(label)}{html.escape(ed_badge)} — {monthly_int:,} EGP/mo"
                        f" ({round(monthly_int / 2.0):,} each) on {limit_k}K NBE{cash_part} ({tenure}M)"
                    )
                    if store_url:
                        matches.append(f'<a href="{html.escape(store_url, quote=True)}">{match_text}</a> ✅')
                    else:
                        matches.append(f"{match_text} ✅")
            if not qnb_enabled and in_stock:
                model_items: list[tuple[str | None, float | None, str]] = []
                if models_map:
                    for mk in ("slim_digital_825gb", "slim_digital_825gb_2c", "slim_disc_1tb", "slim_disc_1tb_2c"):
                        mv = models_map.get(mk)
                        if isinstance(mv, dict) and mv.get("in_stock") and mv.get("price_egp") is not None:
                            model_items.append((mk, float(mv["price_egp"]), str(mv.get("url") or store_url)))
                if not model_items and price is not None:
                    model_items.append((ed_key, float(price), store_url))
                for m_ed, m_price, m_url in model_items:
                    if m_price is None or m_price < 30000:
                        continue
                    direction = classify_nbe_buy_direction(store_key, m_price)
                    if direction is None:
                        continue
                    m_cap = min(m_price, NBE_CREDIT_LIMIT_EGP)
                    std_hit = choose_under_3k_plan(m_cap, nbe_standard_plans)
                    if std_hit is None:
                        continue
                    std_t = std_hit["tenure"]
                    bd = calculate_nbe_split_breakdown(m_price, std_t)
                    m_ed_badge = f" [{EDITION_LABELS[m_ed]}]" if m_ed in EDITION_LABELS else ""
                    partner_tag = " [NBE Partner]" if is_partner else " (no NBE store deal)"
                    if m_ed == PRIMARY_PS5_EDITION:
                        ed_rank = 0
                        disc_tag = ""
                    elif m_ed == "slim_digital_825gb_2c":
                        ed_rank = 0
                        disc_tag = (
                            " 🔥[2-CONTROLLER STEAL!]"
                            if is_bundle_steal(m_price, best_digital_price, is_disc=False)
                            else ""
                        )
                    elif m_ed == "slim_disc_1tb_2c":
                        if is_bundle_steal(m_price, best_digital_price, is_disc=True):
                            ed_rank = 0
                            disc_tag = " 🔥[DISC + 2C STEAL!]"
                        else:
                            ed_rank = 1
                            disc_tag = " (Secondary — Disc)"
                    else:
                        disc_steal = m_ed == "slim_disc_1tb" and is_disc_steal(m_price, best_digital_price)
                        ed_rank = 0 if disc_steal else 1
                        disc_tag = (
                            " 🔥[DISC STEAL!]"
                            if disc_steal
                            else (" (Secondary — Disc)" if m_ed == "slim_disc_1tb" else "")
                        )
                    opt_txt = (
                        f"{html.escape(label)}{html.escape(m_ed_badge)}{partner_tag}{disc_tag} — {bd['cash_down_payment_egp']:,} cash + {limit_k}K NBE:"
                        f" {bd['monthly_total_egp']:,}/mo ({bd['monthly_per_person_egp']:,} each) x {std_t}M"
                        f" + {bd['upfront_fee_egp']:,} EGP Month-1 fee = Total {bd['total_paid_egp']:,} EGP"
                    )
                    if m_url:
                        opt_txt = f'<a href="{html.escape(m_url, quote=True)}">{opt_txt}</a>'
                    sort_key = (ed_rank, 0 if is_partner else 1, float(bd["cash_down_payment_egp"]), m_price, opt_txt)
                    if direction == "direction_2_card_only":
                        nbe_dir2_options.append(sort_key)
                    else:
                        nbe_dir1_options.append(sort_key)
            elif (
                in_stock
                and price is not None
                and float(price) >= 30000
                and is_nbe_split_eligible_store(store_key, float(price))
            ):
                financed_cap = min(float(price), NBE_CREDIT_LIMIT_EGP)
                std_hit = choose_under_3k_plan(financed_cap, nbe_standard_plans)
                if std_hit is not None:
                    std_t = std_hit["tenure"]
                    bd = calculate_nbe_split_breakdown(float(price), std_t)
                    std_txt = (
                        f"{html.escape(label)}{html.escape(ed_badge)} — {bd['cash_down_payment_egp']:,} cash + {limit_k}K NBE:"
                        f" {bd['monthly_total_egp']:,}/mo ({bd['monthly_per_person_egp']:,} each) x {std_t}M"
                        f" + {bd['upfront_fee_egp']:,} EGP Month-1 fee = Total {bd['total_paid_egp']:,} EGP"
                    )
                    if store_url:
                        std_txt = f'<a href="{html.escape(store_url, quote=True)}">{std_txt}</a>'
                    nbe_std_under_3k.append((float(bd["cash_down_payment_egp"]), std_txt))
        elif qnb_enabled:
            lines.append(f"<i>({html.escape(q_part)})</i>")

        if (
            qnb_enabled
            and in_stock
            and price is not None
            and float(price) >= 30000
            and q_offer
            and is_offer_accessible_in_alexandria(store_key, str(q_offer.get("channel") or ""))
        ):
            hit = choose_qualifying_tenure(float(price), q_offer["tenures"])
            if hit is not None:
                tenure, monthly = hit
                tag = f"QNB, {tenure}M" if nbe_enabled else f"{tenure}M"
                match_text = f"{html.escape(label)}{html.escape(ed_badge)} — {round(monthly):,} EGP/mo ({tag})"
                if store_url:
                    matches.append(f'<a href="{html.escape(store_url, quote=True)}">{match_text}</a> ✅')
                else:
                    matches.append(f"{match_text} ✅")

    lines.extend(["", "<b>Changes Since Previous Check</b>"])
    if state.get("previous_check_timestamp"):
        prev_str = format_cairo_ts(state.get("previous_check_timestamp"), include_cairo_word=True)
        lines.append(f"<b>({html.escape(prev_str)}):</b>")

    changes = state.get("last_changes") or []
    if changes:
        for ch in changes:
            lines.append(f"- {html.escape(str(ch))}")
    else:
        lines.append("- No changes happened from the last update")

    lines.extend(["", "<b>Full Deal Match:</b>"])
    if matches:
        for m in matches:
            lines.append(m)
    else:
        lines.append("Not yet❌")

    if nbe_enabled and not qnb_enabled:
        nbe_dir2_options.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        lines.extend(["", f"<b>Direction 2 — {int(NBE_CREDIT_LIMIT_EGP):,} EGP or Less (Full NBE Card, 0 Cash — Online or Alexandria Store):</b>"])
        if nbe_dir2_options:
            for _, _, _, _, opt_txt in nbe_dir2_options[:6]:
                lines.append(f"- {opt_txt}")
        else:
            lines.append("- None in stock under 50,000 EGP right now")

        nbe_dir1_options.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        lines.extend(["", f"<b>Direction 1 — Over {int(NBE_CREDIT_LIMIT_EGP):,} EGP ({limit_k}K NBE Card + Cash Upfront — Physical Alexandria Stores Only):</b>"])
        if nbe_dir1_options:
            for _, _, _, _, opt_txt in nbe_dir1_options[:6]:
                lines.append(f"- {opt_txt}")
        else:
            lines.append("- None in stock above 50,000 EGP at Alexandria branches right now")
    elif nbe_enabled and nbe_std_under_3k:
        nbe_std_under_3k.sort(key=lambda pair: pair[0])
        lines.extend(["", f"<b>Under 3,000 EGP/mo Options (NBE {limit_k}K Card + Cash in Alexandria):</b>"])
        for _, std_txt in nbe_std_under_3k[:5]:
            lines.append(f"- {std_txt}")

    extra_promos = (state.get("seen_offers") or {}).get("extra_egypt_promos") or []
    if extra_promos:
        lines.extend(["", "<b>Extra Egypt Promos (ValU / Sympl / Contact / Cashback):</b>"])
        for ep in extra_promos[:5]:
            if isinstance(ep, dict):
                prov = html.escape(str(ep.get("provider") or "Promo"))
                title = html.escape(str(ep.get("title") or ""))
                lines.append(f"- <b>{prov}:</b> {title}")

    last_audit = state.get("last_audit") if isinstance(state, dict) else None
    if isinstance(last_audit, dict) and last_audit.get("phase2_passed"):
        store_labels = dict(STORE_DISPLAY_ORDER)
        blocked_keys = [str(k) for k in (last_audit.get("blocked_stores") or []) if str(k)]
        if blocked_keys:
            blocked_names = [store_labels.get(k, k) for k in blocked_keys]
            lines.extend(
                [
                    "",
                    f"<i>Double-checked by Phase 2 (online blocked: {html.escape(', '.join(blocked_names))} — kept last confirmed status)</i>",
                ]
            )
        else:
            lines.extend(["", "<i>Double-checked by Phase 2 (all 26 stores verified)</i>"])

    return "\n".join(lines)


def process_telegram_commands(
    state: dict[str, Any],
    now: datetime,
    min_age_seconds: int = 0,
    defer_check_reply: bool = False,
) -> tuple[bool, bool]:
    """Handle Telegram commands; returns (state_changed, check_requested)."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False, False

    offset = int(state.get("telegram_last_update_id") or 0) + 1
    try:
        resp = requests.get(
            f"https://api.telegram.org/bot{token}/getUpdates",
            params={"offset": offset, "timeout": 0},
            timeout=10,
        )
        resp.raise_for_status()
        updates = resp.json().get("result", [])
    except Exception as exc:
        print(f"[WARN] Telegram getUpdates failed: {_sanitize_exception_text(exc)}")
        return False, False

    max_id = int(state.get("telegram_last_update_id") or 0)
    prev_max_id = max_id
    now_ts = now.timestamp()
    check_requested = False

    for upd in updates:
        uid = int(upd.get("update_id", 0))
        msg = upd.get("message") or {}
        msg_date = float(msg.get("date") or 0)
        if min_age_seconds > 0 and msg_date > 0 and (now_ts - msg_date) < min_age_seconds:
            # Leave very recent messages for the laptop listener to answer first.
            break

        if str(msg.get("chat", {}).get("id", "")) != chat_id:
            if uid > max_id:
                max_id = uid
            continue

        cmd = (msg.get("text") or "").strip().lower()
        if cmd in ("check", "/check") and defer_check_reply:
            check_requested = True
            break

        if uid > max_id:
            max_id = uid

        if cmd in ("status", "/status"):
            send_telegram_message(format_status_message(state, "Current PS5 & QNB Status (Online Backup)"))
        elif cmd in ("check", "/check"):
            send_telegram_message(format_status_message(state, "Fresh Check Finished (Online Backup)"))
        elif cmd in ("help", "/help", "/start"):
            send_telegram_message(
                "<b>PS5 &amp; QNB Watcher Commands</b>\n"
                "- Send <b>status</b> for the latest store prices and stock.\n"
                "- Send <b>check</b> to run a fresh check right now.\n"
                "- Send <b>help</b> to see this list."
            )

    state["telegram_last_update_id"] = max_id
    return (max_id != prev_max_id), check_requested


def has_tenure_mention(lower_text: str, months: int) -> bool:
    """Detect installment tenures in formats like '18 months', '18 or 24 months', or 'up to 24'."""
    return bool(
        re.search(
            rf"\b{months}\b(?:\s*(?:or|and|,|/|&|-|to)\s*\d+\b)*\s*(?:months?|monthly|mos?|m)\b|up to {months}\b",
            lower_text,
        )
    )


def parse_qnb_offer_text(text: str, merchant_key: str, merchant_name: str, url: str) -> dict[str, Any]:
    """Evaluate QNB merchant offer text against strict Triple Zero & tenure rules."""
    lower = re.sub(r"\s+", " ", text.lower())

    tenures = [t for t in (18, 24) if has_tenure_mention(lower, t)]
    all_tenures = list(tenures) + [t for t in (6, 12) if has_tenure_mention(lower, t)]

    has_zero_interest = bool(re.search(r"0%\s*(?:interest|profit)", lower))
    has_zero_admin = bool(
        re.search(r"0%\s*admin(?:istrative)?\s*fees?", lower)
        or "without admin fees" in lower
        or "no admin fees" in lower
    )
    has_non_zero_fee = bool(
        re.search(r"(?:[1-9]\d*(?:\.\d+)?%)\s*admin(?:istrative)?\s*fees?", lower)
    )
    fee_pct_match = re.search(r"([1-9]\d*(?:\.\d+)?)\s*%\s*admin(?:istrative)?\s*fees?", lower)
    fee_rate = (float(fee_pct_match.group(1)) / 100.0) if fee_pct_match else 0.0
    fee_tenures = [t for t in (18, 24, 30, 36) if has_tenure_mention(lower, t)]
    has_zero_down = (
        "0% down payment" in lower
        or "without down payment" in lower
        or "no down payment" in lower
        or "0% downpayment" in lower
    )
    visa_platinum_ok = (
        "platinum" in lower
        or "all qnb" in lower
        or "individual credit cards" in lower
    )

    is_dec_2026 = bool(
        re.search(
            r"(?:december|dec)\s*(?:31\s*,?\s*)?2026|"
            r"31[/\-.]12[/\-.]2026|"
            r"dec(?:ember)?\s*2026",
            lower,
        )
    )
    is_nov_2026 = bool(
        re.search(r"(?:november|nov)\s*(?:30\s*,?\s*)?2026|30[/\-.]11[/\-.]2026", lower)
    )

    expiry = "2026-12-31" if is_dec_2026 else ("2026-11-30" if is_nov_2026 else "unknown")
    activation = "SMS to 1177" if "1177" in lower else "POS / Online checkout"
    q_channel = (
        "Branches"
        if ("in store" in lower or "in-store" in lower or "branches only" in lower) and "online" not in lower
        else "Online / Branches"
    )

    strict_triple_zero = (
        has_zero_interest
        and has_zero_admin
        and not has_non_zero_fee
        and (has_zero_down or "free installment" in lower)
        and visa_platinum_ok
    )

    return {
        "merchant_key": merchant_key,
        "merchant_name": merchant_name,
        "url": url,
        "channel": q_channel,
        "tenures": sorted(set(tenures)),
        "all_tenures": sorted(set(all_tenures)),
        "fee_tenures": sorted(set(fee_tenures)),
        "fee_rate": fee_rate,
        "strict_triple_zero": strict_triple_zero,
        "is_dec_2026": is_dec_2026,
        "is_nov_2026": is_nov_2026,
        "expiry": expiry,
        "activation": activation,
        "qualifies_18_24": bool(tenures) and strict_triple_zero,
        "qualifies_under_3k_candidate": bool(tenures or fee_tenures),
    }


def _download_pdf_http_only(url: str) -> bytes | None:
    """Download valid PDF bytes over plain HTTP in a worker thread (retrying once on error stubs)."""
    sess = build_session()
    try:
        for attempt in range(2):
            resp = sess.get(url, timeout=20, allow_redirects=True)
            if resp.status_code in (403, 429, 500, 502, 503, 504):
                return None
            resp.raise_for_status()
            if _is_valid_pdf_bytes(resp.content):
                return resp.content
            if attempt == 0:
                time.sleep(1.2)
    except Exception:
        return None
    finally:
        try:
            sess.close()
        except Exception:
            pass
    return None


def check_qnb_offers(session: requests.Session, browser: BrowserFetcher, now: datetime) -> dict[str, Any]:
    """Check QNB Free Installment pages & PDFs for today's active and December 2026 offers."""
    nov_qualifying: list[dict[str, Any]] = []
    dec_qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []
    active_by_store: dict[str, dict[str, Any]] = {}
    fetched_merchants: set[str] = set()
    pdf_hashes: dict[str, str] = {}
    pdf_urls: dict[str, str] = {}
    all_doc_links: list[str] = []
    seen_doc_links: set[str] = set()

    checked_urls: set[str] = {
        QNB_SUMMARY_PDF_URL,
        QNB_PAYMOB_PDF_URL,
        "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enGeideaInstallments",
    }
    candidates = dict(QNB_MERCHANTS)

    _, soup = fetch_document(session, browser, QNB_PAGE_URL)
    qnb_fetched_any = soup is not None
    if soup is not None:
        for anchor in soup.find_all("a", href=True):
            href = urljoin(QNB_PAGE_URL, anchor["href"]).split("#")[0]
            label = anchor.get_text(" ", strip=True)
            lower_href = href.lower()
            if "/document/en/" in lower_href:
                if href not in seen_doc_links:
                    seen_doc_links.add(href)
                    all_doc_links.append(href)
                if any(
                    kw in (label + " " + lower_href).lower()
                    for kw in (
                        "vodaf",
                        "dubai",
                        "dream",
                        "2b",
                        "raya",
                        "btech",
                        "switch",
                        "mobilaty",
                        "tradeline",
                        "etisal",
                        "cairo",
                        "araby",
                        "amazon",
                        "noon",
                        "elghazawy",
                        "games2egypt",
                        "gamesworld",
                        "raneen",
                        "abdelaziz",
                        "paymo",
                        "miami",
                        "carrefour",
                        "geidea",
                    )
                ):
                    slug = re.sub(r"[^a-z0-9]+", "_", lower_href.rsplit("/", 1)[-1]).strip("_")
                    if slug not in candidates and href not in {
                        v["pdf_url"] for v in candidates.values()
                    }:
                        candidates[slug] = {"name": label or slug, "pdf_url": href}

    pdf_tasks: list[tuple[str, str, str, str]] = [
        ("enfreeinstallment", "enfreeinstallment", "Summary", QNB_SUMMARY_PDF_URL),
        ("enpaymo", "enpaymo", "Paymob", QNB_PAYMOB_PDF_URL),
        (
            "enGeideaInstallments",
            "enGeideaInstallments",
            "Geidea",
            "https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/enGeideaInstallments",
        ),
    ]
    for key, info in candidates.items():
        url = info["pdf_url"]
        if url in checked_urls:
            continue
        checked_urls.add(url)
        slug_key = url.rstrip("/").rsplit("/", 1)[-1]
        pdf_tasks.append((key, slug_key, info["name"], url))

    raw_pdf_map: dict[str, bytes | None] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        fut_map = {pool.submit(_download_pdf_http_only, u): u for _, _, _, u in pdf_tasks}
        for fut in as_completed(fut_map):
            u = fut_map[fut]
            try:
                raw_pdf_map[u] = fut.result()
            except Exception:
                raw_pdf_map[u] = None

    ocr_cache = _load_pdf_ocr_cache()
    ocr_before = len(ocr_cache)
    today_date = now.astimezone(CAIRO_TZ).date()

    for key, slug_key, merchant_name, url in pdf_tasks:
        raw = raw_pdf_map.get(url)
        if raw is None:
            fetched = browser.fetch_bytes(url)
            if fetched is not None and _is_valid_pdf_bytes(fetched[0]):
                raw = fetched[0]
        if raw is None:
            continue

        text, sha = _decode_pdf_bytes_with_ocr(raw, label=slug_key, ocr_cache=ocr_cache)
        if sha:
            pdf_hashes[slug_key] = sha
            pdf_urls[slug_key] = url

        if key == "enfreeinstallment":
            if text:
                qnb_fetched_any = True
                print(f"[INFO] Fetched QNB summary document ({len(text)} chars).")
            continue
        if key == "enpaymo":
            if text:
                qnb_fetched_any = True
                print(f"[INFO] Fetched QNB Paymob document ({len(text)} chars).")
            continue
        if key == "enGeideaInstallments":
            if text:
                qnb_fetched_any = True
                print(f"[INFO] Fetched QNB Geidea document ({len(text)} chars).")
            continue

        if not text:
            continue
        qnb_fetched_any = True
        fetched_merchants.add(key)
        parsed = parse_qnb_offer_text(text, key, merchant_name, url)

        expiry_date = None
        if parsed["expiry"] != "unknown":
            expiry_date = datetime.strptime(parsed["expiry"], "%Y-%m-%d").date()

        is_currently_valid = expiry_date is None or expiry_date >= today_date
        if not is_currently_valid:
            continue
        if parsed["qualifies_18_24"]:
            active_by_store[key] = parsed
            if parsed["is_dec_2026"]:
                dec_qualifying.append(parsed)
            else:
                nov_qualifying.append(parsed)
        elif parsed["all_tenures"]:
            non_qualifying.append(parsed)

    if len(ocr_cache) > ocr_before:
        _save_pdf_ocr_cache(ocr_cache)

    return {
        "nov_2026_qualifying": nov_qualifying,
        "dec_2026_qualifying": dec_qualifying,
        "non_qualifying": non_qualifying,
        "active_by_store": active_by_store,
        "fetched_merchants": fetched_merchants,
        "qnb_fetched_any": qnb_fetched_any,
        "pdf_hashes": pdf_hashes,
        "pdf_urls": pdf_urls,
        "all_doc_links": sorted(all_doc_links),
    }


def detect_qnb_flyer_and_partner_changes(
    prev_seen_offers: dict[str, Any],
    curr_pdf_hashes: dict[str, str],
    curr_doc_links: list[str],
    pdf_urls: dict[str, str] | None = None,
) -> tuple[list[dict[str, str]], list[str], dict[str, str], list[str]]:
    """Compare QNB PDF SHA256 hashes and page doc links against baseline; return alerts + updated baselines."""
    prev_hashes_raw = prev_seen_offers.get("qnb_pdf_hashes") if isinstance(prev_seen_offers, dict) else {}
    prev_hashes: dict[str, str] = (
        {str(k): str(v).upper() for k, v in prev_hashes_raw.items() if k and v}
        if isinstance(prev_hashes_raw, dict)
        else {}
    )
    changed_flyers: list[dict[str, str]] = []
    updated_hashes = dict(prev_hashes)
    seed_hashes = len(prev_hashes) == 0
    for k, raw_hash in (curr_pdf_hashes or {}).items():
        new_h = str(raw_hash or "").upper()
        if not new_h:
            continue
        if not seed_hashes and k in prev_hashes and prev_hashes[k] != new_h:
            default_u = f"https://www.qnb.com.eg/sites/qnb/qnbegypt/document/en/{k}"
            u = (pdf_urls or {}).get(k, default_u)
            changed_flyers.append(
                {
                    "key": k,
                    "name": QNB_PDF_LABELS.get(k, k),
                    "url": u,
                    "old_hash": prev_hashes[k],
                    "new_hash": new_h,
                }
            )
        updated_hashes[k] = new_h

    prev_links_raw = prev_seen_offers.get("qnb_known_doc_links") if isinstance(prev_seen_offers, dict) else []
    prev_links: set[str] = (
        {str(u).strip() for u in prev_links_raw if str(u).strip()}
        if isinstance(prev_links_raw, list)
        else set()
    )
    new_partner_links: list[str] = []
    updated_links = set(prev_links)
    seed_links = len(prev_links) == 0
    for u in (curr_doc_links or []):
        clean_u = str(u).strip()
        if not clean_u:
            continue
        if not seed_links and clean_u not in prev_links:
            new_partner_links.append(clean_u)
        updated_links.add(clean_u)

    return changed_flyers, new_partner_links, updated_hashes, sorted(updated_links)


def extract_qnb_context(page_text: str, window_chars: int = 450) -> str:
    """Return text snippets +/- window_chars around each 'QNB' mention so other banks don't leak in."""
    if not page_text:
        return ""
    lower = page_text.lower()
    snippets: list[str] = []
    idx = lower.find("qnb")
    last_end = -1
    while idx != -1:
        start = max(0, idx - window_chars)
        end = min(len(page_text), idx + window_chars)
        if start <= last_end and snippets:
            snippets[-1] = snippets[-1] + page_text[last_end:end]
        else:
            snippets.append(page_text[start:end])
        last_end = end
        idx = lower.find("qnb", idx + 3)
    return " ... ".join(snippets)


def check_store_qnb_pages(session: requests.Session, browser: BrowserFetcher, now: datetime) -> dict[str, Any]:
    """Check retailers' own bank-installment pages when QNB's site blocks overseas cloud IPs."""
    nov_qualifying: list[dict[str, Any]] = []
    dec_qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []
    active_by_store: dict[str, dict[str, Any]] = {}
    today_date = now.astimezone(CAIRO_TZ).date()
    http_cache = _prefetch_http_batch([cfg["url"] for cfg in STORE_QNB_OFFER_PAGES.values()], max_workers=6)

    for store_key, cfg in STORE_QNB_OFFER_PAGES.items():
        url = cfg["url"]
        text, _ = fetch_document(session, browser, url, http_cache=http_cache)
        if not text:
            continue
        qnb_snippet = extract_qnb_context(text)
        if not qnb_snippet:
            continue
        parsed = parse_qnb_offer_text(qnb_snippet, store_key, cfg["name"], url)
        expiry_date = None
        if parsed["expiry"] != "unknown":
            expiry_date = datetime.strptime(parsed["expiry"], "%Y-%m-%d").date()
        if expiry_date is not None and expiry_date < today_date:
            continue
        if parsed["qualifies_18_24"]:
            active_by_store[store_key] = parsed
            if parsed["is_dec_2026"]:
                dec_qualifying.append(parsed)
            else:
                nov_qualifying.append(parsed)
        elif parsed["all_tenures"]:
            non_qualifying.append(parsed)

    return {
        "nov_2026_qualifying": nov_qualifying,
        "dec_2026_qualifying": dec_qualifying,
        "non_qualifying": non_qualifying,
        "active_by_store": active_by_store,
    }


def check_qnb_news_announcements(session: requests.Session) -> list[dict[str, str]]:
    """Watch Google News RSS feeds for early QNB Egypt December 2026 installment announcements."""
    feeds = (
        "https://news.google.com/rss/search?q=QNB+Egypt+installment+December+2026+OR+0%25&hl=en-EG&gl=EG&ceid=EG:en",
        "https://news.google.com/rss/search?q=%D8%AA%D9%82%D8%B3%D9%8A%D8%B7+QNB+%D8%AF%D9%8A%D8%B3%D9%85%D8%A8%D8%B1+2026&hl=ar&gl=EG&ceid=EG:ar",
    )
    findings: list[dict[str, str]] = []
    seen_links: set[str] = set()
    installment_terms = ("installment", "تقسيط", "بدون فوائد", "triple zero", "free installment")
    zero_or_tenure_terms = ("0%", "zero", "بدون فوائد", "بدون مصاريف", "18", "24")
    store_terms = (
        "vodafone",
        "dubai phone",
        "2b",
        "dream 2000",
        "raya",
        "b.tech",
        "btech",
        "amazon",
        "noon",
        "cairo sales",
        "switch plus",
        "elghazawy",
        "games2egypt",
        "games world",
        "raneen",
        "miami center",
        "carrefour",
        "abdelaziz",
        "mobilaty",
    )

    for feed_url in feeds:
        try:
            resp = session.get(feed_url, timeout=6)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
        except Exception as exc:
            print(f"[INFO] News RSS fetch skipped for {feed_url}: {exc}")
            continue

        for item in root.findall(".//item")[:15]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            lower = title.lower()
            has_qnb = "qnb" in lower
            has_installment = any(t in lower for t in installment_terms)
            has_dec = any(t in lower for t in ("december", "dec", "ديسمبر")) or (
                "2026" in lower and has_installment
            )
            has_zero_or_store = any(t in lower for t in zero_or_tenure_terms) or any(
                t in lower for t in store_terms
            )
            if has_qnb and has_dec and has_installment and has_zero_or_store and link and link not in seen_links:
                seen_links.add(link)
                findings.append({"title": title, "link": link, "pub_date": pub_date})
    return findings


def resolve_nbe_merchant_key(raw_name: str) -> str | None:
    """Map an NBE offer table merchant name to our internal store key (rejecting false matches like Casio)."""
    if not raw_name:
        return None
    norm = re.sub(r"\s+", " ", raw_name.lower()).strip()
    if not norm or "cairo trading" in norm:
        return None
    if "dubai phone" in norm:
        return "dubai_phone"
    if "vodafone" in norm:
        return "vodafone_egypt"
    if norm == "2b" or "2b egypt" in norm or re.search(r"\b2b\b", norm):
        return "2b_egypt"
    if norm == "dream" or "dream 2000" in norm:
        return "dream_2000"
    if re.search(r"\bb[\s.\-]?tech\b", norm):
        return "btech"
    if norm == "raya" or "raya shop" in norm or re.search(r"\braya\b", norm):
        return "raya"
    if "amazon" in norm:
        return "amazon_eg"
    if norm == "noon" or re.search(r"\bnoon\b", norm):
        return "noon_eg"
    if "cairo sales" in norm:
        return "cairo_sales"
    if "games2egypt" in norm or "games 2 egypt" in norm:
        return "games2egypt"
    if "games world" in norm:
        return "games_world_eg"
    if "elghazawy" in norm or "el ghazawy" in norm or "ghazawy" in norm:
        return "elghazawy"
    if "raneen" in norm:
        return "raneen"
    if "miami center" in norm:
        return "miami_center"
    if "carrefour" in norm:
        return "carrefour_eg"
    if "switch plus" in norm:
        return "switch_plus"
    if "abdelaziz" in norm or "abdel aziz" in norm:
        return "abdelaziz_stores"
    if "mobilaty" in norm:
        return "mobilaty"
    if "el hoda" in norm or "el-hoda" in norm or "elhoda" in norm or "elhodatell" in norm:
        return "el_hoda_tel"
    if "rizkalla" in norm:
        return "rizkalla"
    if "sharaf dg" in norm:
        return "sharaf_dg"
    if "al sheikh" in norm or "alsheikh" in norm or "el shaer" in norm or "elshaer" in norm:
        return "al_sheikh"
    if "el araby" in norm or "elaraby" in norm:
        return "elaraby"
    if "cairo cart" in norm or "cairocart" in norm:
        return "cairo_cart"
    if "ehab center" in norm and "ehab group" not in norm:
        return "ehab_center"
    if re.search(r"\bxprs\b", norm) or "myxprs" in norm or "tradeline" in norm:
        return "xprs"
    if "shamy" in norm:
        return "shamy_stores"
    if "taha" in norm:
        return "taha_game_shop"
    if "kimo store" in norm or "kimostore" in norm:
        return "kimo_store"
    return None


def parse_nbe_expiry(text: str) -> str:
    """Parse NBE offer validity text into YYYY-MM-DD (e.g., 'until end of November 2026' -> '2026-11-30')."""
    if not text:
        return "unknown"
    lower = re.sub(r"\s+", " ", text.lower()).strip()
    month_map = {
        "jan": 1,
        "january": 1,
        "feb": 2,
        "february": 2,
        "mar": 3,
        "march": 3,
        "apr": 4,
        "april": 4,
        "may": 5,
        "jun": 6,
        "june": 6,
        "jul": 7,
        "july": 7,
        "aug": 8,
        "august": 8,
        "sep": 9,
        "sept": 9,
        "september": 9,
        "oct": 10,
        "october": 10,
        "nov": 11,
        "november": 11,
        "dec": 12,
        "december": 12,
    }

    m_range = re.search(
        r"(?:valid\s+)?\d{1,2}\s*[–\-]\s*(\d{1,2})\s+([a-z]+)\s*,?\s*(20\d{2})", lower
    )
    if m_range and m_range.group(2) in month_map:
        mo_n = month_map[m_range.group(2)]
        yr_n = int(m_range.group(3))
        max_d = calendar.monthrange(yr_n, mo_n)[1]
        day_n = min(int(m_range.group(1)), max_d)
        if day_n >= 1:
            return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    m_end = re.search(r"(?:until|to)\s+(?:the\s+)?end\s+of\s+([a-z]+)\s*,?\s*(20\d{2})", lower)
    if m_end and m_end.group(1) in month_map:
        mo = month_map[m_end.group(1)]
        yr = int(m_end.group(2))
        days = calendar.monthrange(yr, mo)[1]
        return f"{yr:04d}-{mo:02d}-{days:02d}"

    m_slash = re.search(r"(?:until|to)\s+(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2})", lower)
    if m_slash:
        day_n, mo_n, yr_n = int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3))
        if 1 <= mo_n <= 12 and 1 <= day_n <= 31:
            return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    m_day_mo = re.search(r"(?:until|to)\s+(?:the\s+)?(\d{1,2})\s+([a-z]+)\s*,?\s*(20\d{2})", lower)
    if m_day_mo and m_day_mo.group(2) in month_map:
        day_n, mo_n, yr_n = int(m_day_mo.group(1)), month_map[m_day_mo.group(2)], int(m_day_mo.group(3))
        if 1 <= day_n <= 31:
            return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    m_mo_day = re.search(r"(?:until|to)\s+([a-z]+)\s+(\d{1,2})\s*,?\s*(20\d{2})", lower)
    if m_mo_day and m_mo_day.group(1) in month_map:
        mo_n, day_n, yr_n = month_map[m_mo_day.group(1)], int(m_mo_day.group(2)), int(m_mo_day.group(3))
        if 1 <= day_n <= 31:
            return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    now_cairo = datetime.now(CAIRO_TZ).date()

    def _infer_year(mo_n: int) -> int:
        return now_cairo.year + 1 if mo_n < now_cairo.month else now_cairo.year

    m_end_noyr = re.search(r"(?:until|to|valid\s+through)\s+(?:the\s+)?end\s+of\s+([a-z]+)\b", lower)
    if m_end_noyr and m_end_noyr.group(1) in month_map:
        mo_n = month_map[m_end_noyr.group(1)]
        yr_n = _infer_year(mo_n)
        day_n = calendar.monthrange(yr_n, mo_n)[1]
        return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    m_mo_day_noyr = re.search(r"(?:until|to|valid\s+(?:through\s+)?)\s*([a-z]+)\s+(\d{1,2})\b", lower)
    if m_mo_day_noyr and m_mo_day_noyr.group(1) in month_map:
        mo_n = month_map[m_mo_day_noyr.group(1)]
        yr_n = _infer_year(mo_n)
        max_d = calendar.monthrange(yr_n, mo_n)[1]
        day_n = min(int(m_mo_day_noyr.group(2)), max_d)
        if day_n >= 1:
            return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    m_day_mo_noyr = re.search(r"(?:until|to|valid\s+(?:through\s+)?)\s*(?:the\s+)?(\d{1,2})\s+([a-z]+)\b", lower)
    if m_day_mo_noyr and m_day_mo_noyr.group(2) in month_map:
        mo_n = month_map[m_day_mo_noyr.group(2)]
        yr_n = _infer_year(mo_n)
        max_d = calendar.monthrange(yr_n, mo_n)[1]
        day_n = min(int(m_day_mo_noyr.group(1)), max_d)
        if day_n >= 1:
            return f"{yr_n:04d}-{mo_n:02d}-{day_n:02d}"

    return "unknown"


def parse_nbe_offer_text(
    text: str,
    merchant_key: str,
    merchant_name: str,
    url: str,
    eligible_cards: str = "",
    channel: str = "",
) -> dict[str, Any]:
    """Evaluate NBE merchant offer text against strict 18/24M Triple Zero & fee-disclaimer rules."""
    lower = re.sub(r"\s+", " ", (text or "").lower()).strip()
    cards_lower = re.sub(r"\s+", " ", (eligible_cards or "").lower()).strip() or lower

    tenures = [t for t in (12, 18, 24) if has_tenure_mention(lower, t)]
    all_tenures = list(tenures) + [t for t in (6,) if has_tenure_mention(lower, t)]

    has_zero_interest = bool(
        re.search(
            r"0%\s*(?:interest|profit)|zero\s+interest|no\s+interest|without\s+interest|بدون\s+فوائد",
            lower,
        )
    )
    has_zero_admin = bool(
        re.search(
            r"0%\s*admin(?:istrative)?\s*fees?|zero\s+interest\s*/\s*(?:zero\s+)?admin(?:istrative)?\s*fees?|"
            r"zero\s+admin(?:istrative)?\s*fees?|without\s+admin(?:istrative)?\s*fees?|"
            r"no\s+admin(?:istrative)?\s*fees?|0%\s*fees|بدون\s+مصاريف",
            lower,
        )
    )
    has_zero_down = bool(
        re.search(
            r"0%\s*down\s*payment|zero\s+interest\s*/\s*(?:zero\s+)?admin(?:istrative)?\s*fees?\s*/\s*(?:zero\s+)?down\s*payment|"
            r"zero\s+down\s*payment|without\s+down\s*payment|no\s+down\s*payment|0%\s*downpayment|بدون\s+مقدم",
            lower,
        )
    )
    has_applied_fee = bool(
        re.search(
            r"administrative fees are applied|admin fees are applied|admin fees apply|with admin(?:istrative)? fees|"
            r"(?:[1-9]\d*(?:\.\d+)?%)\s*admin(?:istrative)?\s*fees?",
            lower,
        )
    )
    fee_pct_match = re.search(r"([1-9]\d*(?:\.\d+)?)\s*%\s*admin(?:istrative)?\s*fees?", lower)
    fee_rate = (float(fee_pct_match.group(1)) / 100.0) if fee_pct_match else 0.0
    fee_tenures = [t for t in (12, 18, 24, 30, 36) if has_tenure_mention(lower, t)]

    has_split_6m_only = False
    split_match = re.search(r"(?:or\s+pay\s+in\s+installments\s+for\s+)?up\s+to\s+(?:12|18|24)\s+months?(.*)$", lower)
    if split_match and 6 in all_tenures:
        tail_clause = split_match.group(1)
        tail_has_zero_admin = bool(
            re.search(r"0%\s*(?:admin(?:istrative)?\s*)?fees?|zero\s+admin|without\s+admin|no\s+admin|triple\s*zero", tail_clause)
        )
        if not tail_has_zero_admin:
            has_split_6m_only = True

    only_points = ("nbe points" in cards_lower) and ("credit" not in cards_lower) and ("all nbe" not in cards_lower)
    only_debit = ("debit card" in cards_lower) and ("credit" not in cards_lower) and ("all nbe" not in cards_lower)
    credit_card_ok = (not only_points) and (not only_debit)

    expiry = parse_nbe_expiry(lower)
    strict_triple_zero = (
        has_zero_interest
        and has_zero_admin
        and (has_zero_down or "triple zero" in lower or "zero interest / admin" in lower)
        and not has_applied_fee
        and not has_split_6m_only
        and credit_card_ok
    )
    qualifies = bool(tenures) and strict_triple_zero

    if qualifies:
        non_qual_tenures: list[int] = []
    elif has_applied_fee or has_split_6m_only:
        non_qual_tenures = [6] if 6 in all_tenures else []
    else:
        non_qual_tenures = [t for t in all_tenures if t not in (12, 18, 24)]

    return {
        "merchant_key": merchant_key,
        "merchant_name": merchant_name,
        "url": url,
        "channel": channel,
        "tenures": sorted(set(tenures)),
        "all_tenures": sorted(set(all_tenures)),
        "non_qualifying_tenures": sorted(set(non_qual_tenures)),
        "fee_tenures": sorted(set(fee_tenures)),
        "fee_rate": fee_rate,
        "strict_triple_zero": strict_triple_zero,
        "expiry": expiry,
        "activation": "NBE Ahly Installments (Call 19623 to confirm if needed)",
        "qualifies_18_24": qualifies,
        "qualifies_under_3k_candidate": bool(tenures or (credit_card_ok and fee_tenures)),
    }


def extract_nbe_context(page_text: str, window_chars: int = 1600) -> str:
    """Return text snippets around NBE / البنك الأهلي mentions so QNB/other banks don't leak in."""
    if not page_text:
        return ""
    snippets: list[str] = []
    last_end = -1
    for m in re.finditer(r"(?i)\b(?:nbe|national bank of egypt)\b|ahly|الأهلي", page_text):
        start = max(0, m.start() - window_chars)
        end = min(len(page_text), m.end() + window_chars)
        if start <= last_end and snippets:
            snippets[-1] = snippets[-1] + page_text[last_end:end]
        else:
            snippets.append(page_text[start:end])
        last_end = end
        if len(snippets) >= 6:
            break
    return " ... ".join(snippets)


def parse_nbe_portal_table_html(
    html_text: str, source_url: str, today_date: date
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    """Parse NBE Merchant Offer table rows for tracked electronics stores and compute a stable hash."""
    if not html_text:
        return [], [], ""
    soup = BeautifulSoup(html_text, "html.parser")
    target_rows: list[str] = []
    qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []

    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        cells = [
            re.sub(r"\s+", " ", td.get_text(" ", strip=True)).replace("|", "/").strip()
            for td in tds
        ]
        m_key = resolve_nbe_merchant_key(cells[0])
        if not m_key:
            continue
        row_sig = " | ".join(cells)
        target_rows.append(row_sig)
        details = cells[1] if len(cells) >= 2 else ""
        cards = cells[2] if len(cells) >= 3 else ""
        validity = cells[3] if len(cells) >= 4 else ""
        channel = cells[4] if len(cells) >= 5 else ""
        m_name = NBE_MERCHANT_NAMES.get(m_key, cells[0])
        parsed = parse_nbe_offer_text(
            f"{details} {validity}",
            merchant_key=m_key,
            merchant_name=m_name,
            url=source_url,
            eligible_cards=cards,
            channel=channel,
        )
        expiry_date = None
        if parsed["expiry"] != "unknown":
            try:
                expiry_date = datetime.strptime(parsed["expiry"], "%Y-%m-%d").date()
            except ValueError:
                expiry_date = None
        if expiry_date is not None and expiry_date < today_date:
            continue
        if parsed["qualifies_18_24"]:
            qualifying.append(parsed)
        elif parsed["non_qualifying_tenures"]:
            non_qualifying.append(parsed)

    sorted_rows = sorted(set(target_rows))
    if not sorted_rows:
        return qualifying, non_qualifying, ""
    rows_hash = hashlib.sha256("\n".join(sorted_rows).encode("utf-8")).hexdigest().upper()
    return qualifying, non_qualifying, rows_hash


def check_nbe_offers(
    session: requests.Session, browser: BrowserFetcher, now: datetime
) -> dict[str, Any]:
    """Check official NBE installment portal tables (Monthly + Seasonal) for 18/24M Triple Zero offers."""
    today_date = now.astimezone(CAIRO_TZ).date()
    qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []
    active_by_store: dict[str, dict[str, Any]] = {}
    page_hashes: dict[str, str] = {}
    fetched_any = False

    for page_key, cfg in NBE_PORTAL_PAGES.items():
        url = cfg["url"]
        raw_html = browser.fetch_html(url, slow_site=True, wait_selector="table tr")
        if not raw_html:
            continue
        fetched_any = True
        q_list, nq_list, rows_hash = parse_nbe_portal_table_html(raw_html, url, today_date)
        if rows_hash:
            page_hashes[page_key] = rows_hash
        for item in q_list:
            qualifying.append(item)
            active_by_store[item["merchant_key"]] = item
        for item in nq_list:
            if item["merchant_key"] not in active_by_store:
                non_qualifying.append(item)

    return {
        "qualifying": qualifying,
        "non_qualifying": non_qualifying,
        "active_by_store": active_by_store,
        "page_hashes": page_hashes,
        "nbe_fetched_any": fetched_any,
    }


def parse_xprs_easypay_nbe(soup: BeautifulSoup | None, url: str) -> dict[str, Any] | None:
    """Parse ONLY the NBE bank card (<article class='xeo-card'> with alt='NBE') on XPRS EasyPay."""
    if soup is None:
        return None
    full_txt = soup.get_text(" ", strip=True)
    expiry = parse_nbe_expiry(full_txt)
    nbe_card = None
    for card in soup.select("article.xeo-card"):
        for img in card.find_all("img"):
            blob = f"{img.get('alt') or ''} {img.get('src') or ''}".lower()
            if re.search(r"\bnbe\b|national\s*bank|ahly|nbe_logo|nbe_f3d7|الأهلي", blob):
                nbe_card = card
                break
        if nbe_card is not None:
            break
    if nbe_card is None:
        return None

    plan_nodes = nbe_card.select("li.xeo-plan") or [nbe_card]
    qual_tenures: list[int] = []
    all_tenures: list[int] = []
    non_qual_tenures: list[int] = []
    fee_tenures: list[int] = []
    min_fee_rate = 0.0

    for node in plan_nodes:
        node_copy = BeautifulSoup(str(node), "html.parser")
        for ar_span in node_copy.select("span.ar"):
            ar_span.decompose()
        row_txt = re.sub(r"\s+", " ", node_copy.get_text(" ", strip=True)).lower()
        m_mo = re.search(r"\b(\d{1,2})\s*(?:mo|months?|أشهر|شهر)\b", row_txt, re.IGNORECASE)
        if not m_mo:
            continue
        months = int(m_mo.group(1))
        if months <= 0 or months > 60:
            continue
        all_tenures.append(months)
        m_fee = re.search(r"([1-9]\d*(?:\.\d+)?)\s*%\s*(?:admin(?:istrative)?\s*)?fees?", row_txt, re.IGNORECASE)
        fee_pct = float(m_fee.group(1)) if m_fee else 0.0
        has_interest = bool(re.search(r"\bwith\s+interest\b|بفوائد", row_txt, re.IGNORECASE))
        has_zero_fee = bool(
            re.search(r"0%\s*(?:admin(?:istrative)?\s*)?fees?|0%-0%-0%|no\s*fee|بدون\s*مصاريف|0%\s*مصاريف", row_txt, re.IGNORECASE)
        )
        if months in (12, 18, 24) and fee_pct == 0.0 and not has_interest and has_zero_fee:
            qual_tenures.append(months)
        elif months in (12, 18, 24, 30, 36) and fee_pct > 0.0:
            fee_tenures.append(months)
            rate = fee_pct / 100.0
            if min_fee_rate == 0.0 or rate < min_fee_rate:
                min_fee_rate = rate
        else:
            non_qual_tenures.append(months)

    if not all_tenures:
        return None
    qual_sorted = sorted(set(qual_tenures))
    return {
        "merchant_key": "xprs",
        "merchant_name": "XPRS",
        "url": url,
        "channel": "Online / Delivery to Alexandria",
        "tenures": qual_sorted,
        "all_tenures": sorted(set(all_tenures)),
        "non_qualifying_tenures": sorted(set(non_qual_tenures)),
        "has_zero_interest": True,
        "has_zero_admin": bool(qual_sorted),
        "has_zero_down": bool(qual_sorted),
        "has_applied_fee": bool(fee_tenures),
        "fee_rate": min_fee_rate,
        "fee_tenures": sorted(set(fee_tenures)),
        "strict_triple_zero": bool(qual_sorted),
        "qualifies_18_24": bool(qual_sorted),
        "expiry": expiry,
        "activation": "XPRS EasyPay NBE Installments",
    }


def check_store_nbe_pages(
    session: requests.Session, browser: BrowserFetcher, now: datetime
) -> dict[str, Any]:
    """Check retailers' own NBE installment pages."""
    today_date = now.astimezone(CAIRO_TZ).date()
    qualifying: list[dict[str, Any]] = []
    non_qualifying: list[dict[str, Any]] = []
    active_by_store: dict[str, dict[str, Any]] = {}
    fetched_any = False
    http_cache = _prefetch_http_batch([cfg["url"] for cfg in STORE_NBE_OFFER_PAGES.values()], max_workers=6)

    for store_key, cfg in STORE_NBE_OFFER_PAGES.items():
        url = cfg["url"]
        text, soup = fetch_document(session, browser, url, http_cache=http_cache)
        if not text:
            continue
        fetched_any = True
        if store_key == "xprs":
            parsed = parse_xprs_easypay_nbe(soup, url)
            if parsed is None:
                continue
        else:
            nbe_snippet = extract_nbe_context(text)
            if not nbe_snippet:
                continue
            parsed = parse_nbe_offer_text(nbe_snippet, store_key, cfg["name"], url)
        expiry_date = None
        if parsed["expiry"] != "unknown":
            try:
                expiry_date = datetime.strptime(parsed["expiry"], "%Y-%m-%d").date()
            except ValueError:
                expiry_date = None
        if expiry_date is not None and expiry_date < today_date:
            continue
        if parsed["qualifies_18_24"]:
            active_by_store[store_key] = parsed
            qualifying.append(parsed)
        elif parsed["non_qualifying_tenures"]:
            non_qualifying.append(parsed)

    return {
        "qualifying": qualifying,
        "non_qualifying": non_qualifying,
        "active_by_store": active_by_store,
        "nbe_fetched_any": fetched_any,
    }


_EMPTY_SHA256 = "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855"


OOS_NBE_OFFER_MAX_PER_DAY = 3
OOS_NBE_OFFER_MIN_GAP_HOURS = 5.0


def should_send_oos_nbe_offer_alert(
    seen_offers: dict[str, Any],
    offer_key: str,
    now_utc: datetime,
    today_cairo: str,
    max_per_day: int = OOS_NBE_OFFER_MAX_PER_DAY,
    min_gap_hours: float = OOS_NBE_OFFER_MIN_GAP_HOURS,
) -> tuple[bool, int]:
    """Allow at most max_per_day reminders (spaced >= min_gap_hours apart) for an active NBE offer with no stock."""
    pings_raw = seen_offers.get("nbe_offer_daily_pings")
    pings: dict[str, dict[str, Any]] = {}
    if isinstance(pings_raw, dict):
        for k, v in pings_raw.items():
            if isinstance(v, dict) and v.get("date") == today_cairo:
                pings[str(k)] = {"date": today_cairo, "count": int(v.get("count") or 0), "last_ts": str(v.get("last_ts") or "")}
    seen_offers["nbe_offer_daily_pings"] = pings

    rec = pings.get(offer_key)
    cur_count = int(rec["count"]) if rec else 0
    if cur_count >= max_per_day:
        return False, cur_count
    if rec and rec.get("last_ts"):
        try:
            last_dt = datetime.fromisoformat(rec["last_ts"].replace("Z", "+00:00"))
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            now_cmp = now_utc if now_utc.tzinfo is not None else now_utc.replace(tzinfo=timezone.utc)
            elapsed_hours = (now_cmp.astimezone(timezone.utc) - last_dt.astimezone(timezone.utc)).total_seconds() / 3600.0
            if elapsed_hours < min_gap_hours:
                return False, cur_count
        except Exception:
            pass
    new_count = cur_count + 1
    now_iso = (now_utc if now_utc.tzinfo is not None else now_utc.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pings[offer_key] = {"date": today_cairo, "count": new_count, "last_ts": now_iso}
    return True, new_count


def detect_nbe_page_changes(
    prev_seen_offers: dict[str, Any],
    curr_page_hashes: dict[str, str],
) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Compare NBE table hashes against baseline; seed silently on first run and alert on changes."""
    prev_raw = prev_seen_offers.get("nbe_page_hashes") if isinstance(prev_seen_offers, dict) else {}
    prev_hashes: dict[str, str] = (
        {
            str(k): str(v).upper()
            for k, v in prev_raw.items()
            if k and v and k in NBE_PORTAL_PAGES and str(v).upper() != _EMPTY_SHA256
        }
        if isinstance(prev_raw, dict)
        else {}
    )
    changed_pages: list[dict[str, str]] = []
    updated_hashes = dict(prev_hashes)
    seed_first = len(prev_hashes) == 0
    for pk, raw_hash in (curr_page_hashes or {}).items():
        new_h = str(raw_hash or "").upper()
        if not new_h:
            continue
        if not seed_first and pk in prev_hashes and prev_hashes[pk] != new_h:
            cfg = NBE_PORTAL_PAGES.get(pk, {})
            changed_pages.append(
                {
                    "key": pk,
                    "name": cfg.get("name", pk),
                    "url": cfg.get("url", NBE_PORTAL_PAGES["nbe_monthly"]["url"]),
                }
            )
        updated_hashes[pk] = new_h
    return changed_pages, updated_hashes


def check_nbe_news_announcements(session: requests.Session) -> list[dict[str, str]]:
    """Watch Google News RSS feeds for active & upcoming NBE Egypt installment announcements."""
    now_cairo = datetime.now(CAIRO_TZ).date()
    en_months = (
        "", "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    )
    ar_months = (
        "", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
        "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
    )
    periods: list[tuple[int, int]] = [(now_cairo.year, now_cairo.month)]
    if now_cairo.day >= 25:
        next_y = now_cairo.year + 1 if now_cairo.month == 12 else now_cairo.year
        next_m = 1 if now_cairo.month == 12 else now_cairo.month + 1
        periods.append((next_y, next_m))

    feeds: list[str] = []
    period_tokens: set[str] = set()
    active_years: set[str] = set()
    for yr, mo in periods:
        m_en = en_months[mo]
        m_ar = ar_months[mo]
        active_years.add(str(yr))
        period_tokens.update({m_en.lower(), m_en[:3].lower(), m_ar})
        q_en = urlencode({
            "q": f'"National Bank of Egypt" OR NBE installment 0% {m_en} {yr}',
            "hl": "en-EG",
            "gl": "EG",
            "ceid": "EG:en",
        })
        q_ar = urlencode({
            "q": f'تقسيط "البنك الأهلي" {m_ar} {yr}',
            "hl": "ar",
            "gl": "EG",
            "ceid": "EG:ar",
        })
        feeds.append(f"https://news.google.com/rss/search?{q_en}")
        feeds.append(f"https://news.google.com/rss/search?{q_ar}")

    findings: list[dict[str, str]] = []
    seen_links: set[str] = set()
    installment_terms = ("installment", "تقسيط", "بدون فوائد", "triple zero", "ahly installments")
    zero_or_tenure_terms = ("0%", "zero", "بدون فوائد", "بدون مصاريف", "12", "18", "24")
    store_terms = (
        "vodafone",
        "dubai phone",
        "2b",
        "dream 2000",
        "raya",
        "b.tech",
        "btech",
        "amazon",
        "noon",
        "cairo sales",
        "switch plus",
        "elghazawy",
        "games2egypt",
        "games world",
        "raneen",
        "miami center",
        "carrefour",
        "abdelaziz",
        "mobilaty",
        "xprs",
        "shamy",
        "al sheikh",
        "taha",
        "kimo",
        "ehab",
    )

    for feed_url in feeds:
        try:
            resp = session.get(feed_url, timeout=6)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
        except Exception as exc:
            print(f"[INFO] NBE News RSS fetch skipped for {feed_url}: {exc}")
            continue

        for item in root.findall(".//item")[:15]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            lower = title.lower()
            has_nbe = bool(re.search(r"\b(?:nbe|national bank of egypt)\b", lower)) or "الأهلي" in lower
            has_inst = any(t in lower for t in installment_terms)
            has_target_period = any(t in lower for t in period_tokens) or (
                any(yr_s in lower for yr_s in active_years) and has_inst
            )
            has_zero_or_store = any(t in lower for t in zero_or_tenure_terms) or any(
                t in lower for t in store_terms
            )
            if has_nbe and has_target_period and has_inst and has_zero_or_store and link and link not in seen_links:
                seen_links.add(link)
                findings.append({"title": title, "link": link, "pub_date": pub_date})
    return findings


def is_valid_ps5_slim_disc_1tb(
    title_and_specs: str, is_verified_direct: bool = False, store_key: str = ""
) -> bool:
    """Enforce brand-new PS5 Slim Disc (CD) Edition 1TB (standalone or brand-new 1TB Disc bundle)."""
    lower = title_and_specs.lower()
    has_ps5 = (
        "playstation 5" in lower
        or "ps5" in lower
        or "بلايستيشن 5" in lower
        or "بلاي ستيشن 5" in lower
    )
    has_slim = "slim" in lower or "cfi-2" in lower or "cfi2" in lower or "سليم" in lower
    has_1tb = bool(
        re.search(r"\b1\s*(?:tb|terabyte)\b", lower)
        or "1تيرا" in lower
        or "1 تيرا" in lower
    )
    has_disc = any(
        word in lower
        for word in (
            "disc",
            "disk",
            "cd",
            "standard",
            "cfi-2000a",
            "cfi-2016a",
            "cfi-2116",
            "مع مشغل اقراص",
            "اصدار الاقراص",
            "نسخة الاقراص",
            "الاقراص",
            "الأقراص",
            "أقراص",
        )
    )

    rejected_terms = (
        "digital edition",
        "digital version",
        "slim digital",
        "ps5 digital",
        "playstation 5 digital",
        "بدون اقراص",
        "بدون أقراص",
        "825gb",
        "825 gb",
        "refurbished",
        "pre-owned",
        "used",
        "outlet",
        "open box",
        "open sealed",
        "open-sealed",
        "opensealed",
        "open-box",
        "display unit",
        "display-unit",
        "demo unit",
        "demo-unit",
        "floor model",
        "pre owned",
        "preowned",
        "like new",
        "second hand",
        "secondhand",
        "ps5 pro",
        "playstation 5 pro",
        "portable ssd",
        "external ssd",
        "sandisk",
        "headset",
        "charging station",
        "charging dock only",
        "faceplate",
        "console cover",
        "carrying bag",
        "controller for playstation",
        "wireless controller for",
        "gift card",
        "voucher only",
        "مستعمل",
        "ديجيتال",
        "نسخة رقمية",
        "مفتوح",
        "جهاز عرض",
        "قطعة عرض",
        "كسر زيرو",
    )
    has_rejected = any(term in lower for term in rejected_terms) or ("ps4" in lower and not has_ps5)
    if is_verified_direct:
        return has_ps5 and not has_rejected
    if store_key == "noon_eg" and has_ps5 and has_slim and has_disc and not has_rejected:
        return True
    return has_ps5 and has_slim and has_1tb and has_disc and not has_rejected


def is_valid_ps5_slim_digital_825gb(
    title_and_specs: str, is_verified_direct: bool = False, store_key: str = ""
) -> bool:
    """Enforce brand-new newer PS5 Slim Digital Edition 825GB (CFI-2100B/2116B only; rejects 2020 Fat/Pro/1TB/Disc)."""
    lower = title_and_specs.lower()
    has_ps5 = (
        "playstation 5" in lower
        or "ps5" in lower
        or "بلايستيشن 5" in lower
        or "بلاي ستيشن 5" in lower
    )
    has_slim = "slim" in lower or "cfi-2" in lower or "cfi2" in lower or "سليم" in lower
    has_digital = any(
        w in lower
        for w in (
            "digital",
            "ديجيتال",
            "بدون اقراص",
            "بدون أقراص",
            "نسخة رقمية",
            "cfi-2100b",
            "cfi-2116b",
            "cfi-2000b",
        )
    )
    has_825gb = bool(
        re.search(r"\b825\s*(?:gb|gigabyte|جيجا)?\b", lower)
        or "825gb" in lower
        or "825-gb" in lower
        or "cfi-2100b" in lower
        or "cfi-2116b" in lower
        or "cfi-2100" in lower
        or "cfi-2116" in lower
    )
    has_wrong_cap = bool(
        re.search(r"\b[12]\s*(?:tb|terabyte)\b", lower)
        or "1tb" in lower
        or "1-tb" in lower
        or "2tb" in lower
        or "1تيرا" in lower
        or "1 تيرا" in lower
    )
    rejected_terms = (
        "disc edition",
        "disc version",
        "disc console",
        "with disc",
        "disk edition",
        "disk version",
        "blu-ray",
        "bluray",
        "cd edition",
        "cd version",
        "standard edition",
        "مع مشغل اقراص",
        "اصدار الاقراص",
        "نسخة الاقراص",
        "refurbished",
        "pre-owned",
        "used",
        "outlet",
        "open box",
        "open sealed",
        "open-sealed",
        "opensealed",
        "open-box",
        "display unit",
        "display-unit",
        "demo unit",
        "demo-unit",
        "floor model",
        "pre owned",
        "preowned",
        "like new",
        "second hand",
        "secondhand",
        "ps5 pro",
        "playstation 5 pro",
        "portable ssd",
        "external ssd",
        "sandisk",
        "headset",
        "charging station",
        "charging dock only",
        "faceplate",
        "console cover",
        "carrying bag",
        "controller for playstation",
        "wireless controller for",
        "gift card",
        "voucher only",
        "مستعمل",
        "مفتوح",
        "جهاز عرض",
        "قطعة عرض",
        "كسر زيرو",
    )
    has_rejected = (
        has_wrong_cap
        or any(term in lower for term in rejected_terms)
        or ("ps4" in lower and not has_ps5)
    )
    if is_verified_direct:
        return has_ps5 and has_slim and has_digital and not has_rejected
    if store_key and store_key in TARGET_STORES:
        return has_ps5 and has_slim and has_digital and not has_rejected
    return has_ps5 and has_slim and has_digital and has_825gb and not has_rejected


def classify_ps5_target_model(
    title_and_specs: str, is_verified_direct: bool = False, store_key: str = ""
) -> str | None:
    """Return 'slim_disc_1tb', 'slim_digital_825gb' (or '_2c' 2-controller variant), or None."""
    two_c = has_two_controllers(title_and_specs)
    if is_valid_ps5_slim_disc_1tb(
        title_and_specs, is_verified_direct=is_verified_direct, store_key=store_key
    ):
        return "slim_disc_1tb_2c" if two_c else "slim_disc_1tb"
    if is_valid_ps5_slim_digital_825gb(
        title_and_specs, is_verified_direct=is_verified_direct, store_key=store_key
    ):
        return "slim_digital_825gb_2c" if two_c else "slim_digital_825gb"
    return None


def _collect_json_ld_nodes(node: Any, out: list[dict[str, Any]]) -> None:
    """Recursively collect dict nodes from parsed JSON-LD payloads."""
    if isinstance(node, list):
        for item in node:
            _collect_json_ld_nodes(item, out)
    elif isinstance(node, dict):
        out.append(node)
        if "@graph" in node:
            _collect_json_ld_nodes(node["@graph"], out)


def extract_json_ld_products(soup: BeautifulSoup) -> list[dict[str, Any]]:
    """Extract schema.org Product entries from JSON-LD script blocks."""
    products: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        nodes: list[dict[str, Any]] = []
        _collect_json_ld_nodes(payload, nodes)
        for item in nodes:
            t_val = item.get("@type")
            types = t_val if isinstance(t_val, list) else [t_val]
            if "Product" in types:
                products.append(item)
    return products


def extract_json_ld_itemlist_urls(soup: BeautifulSoup, base_url: str) -> list[tuple[str, str]]:
    """Extract (label, absolute_url) pairs from schema.org ItemList and Product JSON-LD blocks."""
    results: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        nodes: list[dict[str, Any]] = []
        _collect_json_ld_nodes(payload, nodes)
        for node in nodes:
            t_val = node.get("@type")
            types = t_val if isinstance(t_val, list) else [t_val]
            if "ItemList" in types and isinstance(node.get("itemListElement"), list):
                for elem in node["itemListElement"]:
                    if not isinstance(elem, dict):
                        continue
                    item_obj = elem.get("item") if isinstance(elem.get("item"), dict) else elem
                    raw_url = item_obj.get("url") or elem.get("url")
                    if not raw_url or not isinstance(raw_url, str):
                        continue
                    abs_url = urljoin(base_url, raw_url).split("#")[0]
                    if not abs_url.startswith("http") or abs_url in seen_urls:
                        continue
                    label = str(item_obj.get("name") or elem.get("name") or "").strip()
                    seen_urls.add(abs_url)
                    results.append((label, abs_url))
            elif "Product" in types:
                raw_url = node.get("url")
                if raw_url and isinstance(raw_url, str):
                    abs_url = urljoin(base_url, raw_url).split("#")[0]
                    if abs_url.startswith("http") and abs_url not in seen_urls:
                        seen_urls.add(abs_url)
                        results.append((str(node.get("name") or "").strip(), abs_url))
    return results


_AMAZON_RESALE_CONDITION_RE = re.compile(
    r"(?:\bamazon\s+(?:resale|warehouse)\b"
    r"|\bcondition\s*:\s*used\b"
    r"|\bused\s*[:\-–]\s*(?:egp|le|like\s*new|very\s*good|good|acceptable|mint)\b"
    r"|\bsold\s+by\s+amazon\s+(?:resale|warehouse)\b)",
    re.IGNORECASE,
)
_AMAZON_USED_FALLBACK_RE = re.compile(
    r"(?:\b(?:pre-?owned|refurbished|renewed|second\s*hand|open\s*box)\b"
    r"|(?:مستعمل|مجدد|شراء\s+مستعمل|كسر\s+زيرو))",
    re.IGNORECASE,
)


def is_amazon_used_buybox(soup: BeautifulSoup | None) -> bool:
    """Return True if Amazon's primary Buy Box is a Used / Resale / Warehouse / Renewed offer."""
    if soup is None:
        return False
    has_active_new_box = bool(soup.select_one("#newBuyBoxPrice, #buyNewSection"))
    if soup.select_one("#usedOnlyBuybox") and not has_active_new_box:
        return True
    if soup.select_one("#usedBuySection") and not has_active_new_box:
        return True
    if soup.select_one("#usedAccordionRow_0.a-accordion-active, #usedAccordionRow.a-accordion-active"):
        return True

    used_active = bool(
        soup.select_one("#usedAccordionRow_0.a-accordion-active, #usedAccordionRow.a-accordion-active")
    )
    bb_parts: list[str] = []
    bb = soup.select_one("#desktop_buybox") or soup.select_one("#buybox") or soup.select_one("#buybox_feature_div")
    if bb is not None:
        bb_copy = BeautifulSoup(str(bb), "html.parser")
        strip_selectors = [
            "#olpLinkWidget_feature_div",
            "#moreBuyingChoices_feature_div",
            "#all-offers-display",
            "#aod-container",
        ]
        if used_active:
            strip_selectors.append("#newAccordionRow_0")
        for sel in strip_selectors:
            for node in bb_copy.select(sel):
                node.decompose()
        bb_parts.append(bb_copy.get_text(" ", strip=True))
    for sel in ("#merchant-info", "#sellerProfileTriggerId", "#tabular-buybox"):
        el = soup.select_one(sel)
        if el is not None:
            bb_parts.append(el.get_text(" ", strip=True))

    bb_text = " ".join(bb_parts).lower()
    if not bb_text:
        return False
    if _AMAZON_RESALE_CONDITION_RE.search(bb_text):
        return True
    if not has_active_new_box and _AMAZON_USED_FALLBACK_RE.search(bb_text):
        return True
    return False


def extract_price_sources(
    soup: BeautifulSoup, page_text: str, products: list[dict[str, Any]], store_key: str = ""
) -> dict[str, float | None]:
    """Extract realistic EGP price independently from JSON-LD, meta tags, and visible DOM text."""
    if store_key == "amazon_eg" and is_amazon_used_buybox(soup):
        return {"json_ld": None, "meta": None, "dom": None}
    json_ld_price: float | None = None
    for prod in products:
        offers = prod.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        for offer in offer_list:
            price = offer.get("price")
            if price is not None:
                try:
                    val = float(str(price).replace(",", ""))
                    if 20000 <= val <= 120000:
                        json_ld_price = val
                        break
                except ValueError:
                    pass
        if json_ld_price is not None:
            break

    meta_price: float | None = None
    for meta_prop in ("product:price:amount", "og:price:amount"):
        tag = soup.find("meta", attrs={"property": meta_prop}) or soup.find("meta", attrs={"name": meta_prop})
        if tag and tag.get("content"):
            try:
                val = float(str(tag["content"]).replace(",", ""))
                if 20000 <= val <= 120000:
                    meta_price = val
                    break
            except ValueError:
                pass

    dom_price: float | None = None
    if store_key == "amazon_eg":
        dom_chunks: list[str] = []
        for sel in (
            "#apex_desktop",
            "#corePriceDisplay_desktop_feature_div",
            "#corePrice_feature_div",
            "#desktop_buybox",
            "#price_inside_buybox",
            "#newBuyBoxPrice",
        ):
            el = soup.select_one(sel)
            if el:
                dom_chunks.append(el.get_text(" ", strip=True))
        dom_text_target = " ".join(dom_chunks)
    else:
        dom_text_target = page_text
    matches = re.findall(
        r"(?:egp|le)\s*([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)|([0-9]{2},[0-9]{3}(?:\.[0-9]{1,2})?)\s*(?:egp|le)",
        dom_text_target,
        flags=re.IGNORECASE,
    )
    for m1, m2 in matches:
        raw = m1 or m2
        try:
            val = float(raw.replace(",", ""))
            if 25000 <= val <= 90000:
                dom_price = val
                break
        except ValueError:
            pass

    return {"json_ld": json_ld_price, "meta": meta_price, "dom": dom_price}


def extract_price_egp(
    soup: BeautifulSoup, page_text: str, products: list[dict[str, Any]], store_key: str = ""
) -> float | None:
    """Extract realistic EGP price for a PS5 console from JSON-LD, meta tags, or text."""
    sources = extract_price_sources(soup, page_text, products, store_key=store_key)
    for key in ("json_ld", "meta", "dom"):
        if sources[key] is not None:
            return sources[key]
    return None


def detect_in_stock(store_key: str, soup: BeautifulSoup, page_text: str, products: list[dict[str, Any]]) -> bool:
    """Determine if a product page indicates live online or Alexandria stock."""
    if store_key == "amazon_eg":
        if is_amazon_used_buybox(soup):
            return False
        buybox_el = soup.select_one("#buybox") or soup.select_one("#desktop_buybox")
        if soup.select_one("#add-to-cart-button") or soup.select_one("#buy-now-button"):
            return True
        if buybox_el is not None:
            bb_lower = buybox_el.get_text(" ", strip=True).lower()
            if "see all buying options" in bb_lower or "currently unavailable" in bb_lower:
                return False

    lower = page_text.lower()
    strict_oos_phrases = (
        "quantity not available",
        "this device is out of stock",
        "currently unavailable",
        "no stores available",
        "notify me when available",
    )
    if any(phrase in lower for phrase in strict_oos_phrases):
        if store_key == "2b_egypt" and "alexandria" in lower and "portsaid" not in lower:
            return True
        return False

    for prod in products:
        offers = prod.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        for offer in offer_list:
            avail = str(offer.get("availability", "")).lower()
            if "outofstock" in avail or "soldout" in avail:
                return False
            if "instock" in avail:
                return True

    fallback_oos_phrases = (
        "out of stock",
        "sold out",
        "notify when available",
        "notify me",
        "نفدت الكمية",
        "نفد من المخزون",
        "غير متوفر حاليا",
    )
    if any(phrase in lower for phrase in fallback_oos_phrases):
        if store_key == "2b_egypt" and "alexandria" in lower and "portsaid" not in lower:
            return True
        return False

    add_to_cart = soup.find(
        string=re.compile(r"\badd to cart\b|\bbuy now\b", re.IGNORECASE)
    )
    return bool(add_to_cart)


def _extract_main_body_text(page_text: str, soup: BeautifulSoup | None) -> str:
    """Extract page text with header/nav/footer removed when BeautifulSoup is provided."""
    if soup is None:
        return page_text
    try:
        soup_copy = BeautifulSoup(str(soup), "html.parser")
        for tag in soup_copy.find_all(["footer", "header", "nav"]):
            tag.decompose()
        cleaned = soup_copy.get_text(" ", strip=True)
        return cleaned if len(cleaned) >= 20 else page_text
    except Exception:
        return page_text


def detect_alexandria_branch_pickup(page_text: str, soup: BeautifulSoup | None = None) -> bool:
    """Detect whether non-footer page text indicates an Alexandria store branch has live pickup stock."""
    body_text = _extract_main_body_text(page_text, soup)
    lower = re.sub(r"\s+", " ", body_text.lower())
    positive_phrases = (
        "in stock",
        "available now",
        "available for pickup",
        "available at",
        "ready for pick up",
        "ready for pickup",
        "متاح في",
        "متوفر في",
        "متاح للاستلام",
    )
    negations = (
        "no stores available",
        "not available",
        "out of stock",
        "unavailable",
        "our stores",
        "all stores",
        "store locator",
        "call directions",
        "hotline",
        "whatsapp",
        "غير متاح",
        "نفد",
        "نفذ",
    )
    for kw in ALEXANDRIA_BRANCH_KEYWORDS:
        idx = lower.find(kw)
        while idx != -1:
            window = lower[max(0, idx - 80):min(len(lower), idx + 120)]
            if (
                any(pos in window for pos in positive_phrases)
                and not any(neg in window for neg in negations)
            ):
                return True
            idx = lower.find(kw, idx + len(kw))
    return False


def _has_explicit_out_of_stock_metadata_and_notify(page_text: str, products: list[dict[str, Any]]) -> bool:
    """Return True if page explicitly declares OutOfStock in JSON-LD AND shows notify/quantity OOS copy."""
    lower = page_text.lower()
    has_oos_notify = any(
        phrase in lower
        for phrase in ("notify me when available", "notify me", "quantity not available")
    )
    if not has_oos_notify:
        return False
    for prod in products:
        offers = prod.get("offers")
        offer_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
        for offer in offer_list:
            avail = str(offer.get("availability", "")).lower()
            if "outofstock" in avail or "soldout" in avail:
                return True
    return False


def inspect_product_url(
    session: requests.Session,
    browser: BrowserFetcher,
    store_key: str,
    store_name: str,
    url: str,
    slow_site: bool = False,
    is_verified_direct: bool = False,
    http_cache: dict[str, tuple[str, BeautifulSoup | None, str]] | None = None,
) -> dict[str, Any]:
    """Inspect a single product URL for valid PS5 Slim Disc 1TB model, price, and stock."""
    page_text, soup, fetch_status = fetch_document_with_status(
        session, browser, url, slow_site=slow_site, http_cache=http_cache
    )
    if fetch_status == "not_found":
        return {
            "store_name": store_name,
            "url": url,
            "reachable": True,
            "fetch_status": "ok",
            "model": "Listing removed (Product Not Found)",
            "edition": None,
            "valid_model": False,
            "in_stock": False,
            "stock_channel": "Out of stock",
            "price_egp": None,
            "price_sources": {"json_ld": None, "meta": None, "dom": None},
            "is_new_ad": False,
            "evidence_note": "product_not_found",
        }
    if soup is None or not page_text or fetch_status != "ok":
        return {
            "store_name": store_name,
            "url": url,
            "reachable": False,
            "fetch_status": "blocked" if fetch_status == "blocked" else "error",
            "edition": None,
            "valid_model": False,
            "in_stock": False,
            "stock_channel": "Out of stock",
            "price_egp": None,
            "price_sources": {"json_ld": None, "meta": None, "dom": None},
            "is_new_ad": False,
            "evidence_note": f"fetch_{fetch_status}",
        }

    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1 = soup.find("h1")
    h1_text = h1.get_text(" ", strip=True) if h1 else ""
    model_label = h1_text or title or store_name

    products = extract_json_ld_products(soup)
    price_sources = extract_price_sources(soup, page_text, products, store_key=store_key)
    price_egp = extract_price_egp(soup, page_text, products, store_key=store_key)
    # Only render again in Chromium if price was missing on a plain-HTTP hit (don't double-render pages already rendered by BrowserFetcher).
    if price_egp is None and (http_cache is None or (url in http_cache and http_cache[url][2] == "ok")):
        html_doc = browser.fetch_html(url, slow_site=slow_site)
        if html_doc:
            soup = BeautifulSoup(html_doc, "html.parser")
            page_text = soup.get_text(" ", strip=True)
            if _is_removed_product_page(html_doc, page_text):
                return {
                    "store_name": store_name,
                    "url": url,
                    "reachable": True,
                    "fetch_status": "ok",
                    "model": "Listing removed (Product Not Found)",
                    "edition": None,
                    "valid_model": False,
                    "in_stock": False,
                    "stock_channel": "Out of stock",
                    "price_egp": None,
                    "price_sources": {"json_ld": None, "meta": None, "dom": None},
                    "is_new_ad": False,
                    "evidence_note": "product_not_found",
                }
            title = soup.title.get_text(" ", strip=True) if soup.title else title
            h1 = soup.find("h1")
            h1_text = h1.get_text(" ", strip=True) if h1 else h1_text
            model_label = h1_text or title or store_name
            products = extract_json_ld_products(soup)
            price_sources = extract_price_sources(soup, page_text, products, store_key=store_key)
            price_egp = extract_price_egp(soup, page_text, products, store_key=store_key)

    if store_key == "amazon_eg" and is_amazon_used_buybox(soup):
        return {
            "store_name": store_name,
            "url": url,
            "reachable": True,
            "fetch_status": "ok",
            "model": model_label,
            "edition": None,
            "valid_model": False,
            "in_stock": False,
            "stock_channel": "Out of stock",
            "price_egp": None,
            "price_sources": {"json_ld": None, "meta": None, "dom": None},
            "is_new_ad": False,
            "evidence_note": "amazon_used_buybox_rejected",
        }

    ld_names = " ".join(str(p.get("name", "")) for p in products)
    identity_blob = f"{title} {h1_text} {ld_names}".strip() or page_text[:1500]
    edition = classify_ps5_target_model(
        identity_blob, is_verified_direct=is_verified_direct, store_key=store_key
    )
    valid_model = edition is not None
    if price_egp is not None and price_egp < 30000:
        valid_model = False
        edition = None

    online_in_stock = detect_in_stock(store_key, soup, page_text, products) if valid_model else False
    skip_branch_pickup = (
        store_key != "2b_egypt" and _has_explicit_out_of_stock_metadata_and_notify(page_text, products)
    )
    branch_pickup = (
        detect_alexandria_branch_pickup(page_text, soup=soup)
        if (valid_model and not online_in_stock and not skip_branch_pickup)
        else False
    )
    in_stock = online_in_stock or branch_pickup
    stock_channel = (
        "Online / Alexandria Delivery"
        if online_in_stock
        else ("Alexandria Branch Pickup" if branch_pickup else "Out of stock")
    )

    return {
        "store_name": store_name,
        "url": url,
        "reachable": True,
        "fetch_status": "ok",
        "model": model_label,
        "edition": edition,
        "valid_model": valid_model,
        "in_stock": in_stock,
        "stock_channel": stock_channel,
        "price_egp": price_egp,
        "price_sources": price_sources,
        "is_new_ad": False,
        "evidence_note": f"price_sources={price_sources}",
    }


def _score_search_candidate(combined_text: str, url: str) -> tuple[bool, int]:
    """Determine if a search/category candidate could be a new PS5 Slim Disc 1TB or Slim Digital 825GB listing."""
    lower_url = url.lower()
    lower = f"{combined_text} {unquote(urlparse(url).path).replace('-', ' ').replace('_', ' ')}".lower()

    junk_url_parts = (
        "ap/signin",
        "ap/register",
        "#customerreviews",
        "/ar/",
        "members/login",
        "rh=",
        "ordered=",
        "sort=",
        "search?page=",
        "javascript:",
        "mailto:",
        "/category/",
        "/sub-category/",
        "/collections/",
        "/product-category/",
        "$store",
        "typedqueryurl",
        "/ps5-games",
        "/ps5-used-games",
        "/digital-card/",
        "/wp-content/uploads/",
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".gif",
        ".svg",
        ".pdf",
    )
    if any(part in lower_url for part in junk_url_parts):
        return False, -1

    has_ps5 = any(k in lower for k in ("playstation 5", "playstation-5", "ps5", "بلايستيشن 5", "بلاي ستيشن 5"))
    if not has_ps5:
        return False, -1

    hard_rejects = (
        "ps5 pro",
        "ps5-pro",
        "playstation 5 pro",
        "playstation-5-pro",
        "playstation 4",
        "playstation-4",
        "playstation4",
        "play-station-4",
        "play station 4",
        "refurbished",
        "pre-owned",
        "used",
        "outlet",
        "open box",
        "open sealed",
        "open-sealed",
        "opensealed",
        "open-box",
        "display unit",
        "display-unit",
        "demo unit",
        "demo-unit",
        "floor model",
        "pre owned",
        "preowned",
        "like new",
        "second hand",
        "secondhand",
        "controller for",
        "controller-for",
        "charging",
        "cooling",
        "plate",
        "cover",
        "headset",
        "portable ssd",
        "portable-ssd",
        "external ssd",
        "external-ssd",
        "sandisk",
        "vr2",
        "ps-vr2",
        "portal",
        "psn",
        "gift card",
        "gift-card",
        "lunchbox",
        "fc-27",
        "fc24",
        "fifa",
        "fifa-",
        "call-of-duty",
        "wolverine",
        "onimusha",
        "control-resonant",
        "gran-turismo",
        "sackboy",
        "uncharted",
        "ratchet",
        "xbox",
        "nintendo",
        "switch-oled",
        "meta-quest",
        "مستعمل",
        "مفتوح",
        "جهاز عرض",
        "قطعة عرض",
        "كسر زيرو",
    )
    if any(bad in lower for bad in hard_rejects) or re.search(r"\bstand\b", lower):
        return False, -1

    is_digital_or_825 = any(
        w in lower
        for w in (
            "digital",
            "بدون اقراص",
            "بدون أقراص",
            "ديجيتال",
            "نسخة رقمية",
            "825gb",
            "825-gb",
            "825 gb",
        )
    )
    has_slim_marker = "slim" in lower or "cfi-2" in lower or "cfi2" in lower or "سليم" in lower
    has_1tb_marker = bool(re.search(r"\b1\s*(?:tb|terabyte)\b", lower) or "1tb" in lower or "1-tb" in lower)
    if is_digital_or_825:
        has_825_or_cfi21 = bool(
            re.search(r"\b825\s*(?:gb|gigabyte)?\b", lower)
            or "825gb" in lower
            or "825-gb" in lower
            or "cfi-21" in lower
            or "cfi21" in lower
        )
        # Newer Slim Digital 825GB only — reject old 2020 Fat PS5 and reject Slim Digital 1TB
        if not (has_slim_marker and has_825_or_cfi21) or has_1tb_marker:
            return False, -1

    has_console_context = any(
        w in lower
        for w in (
            "console",
            "slim",
            "cfi-2",
            "cfi2",
            "1tb",
            "1 tb",
            "1-tb",
            "825gb",
            "825 gb",
            "825-gb",
            "standard",
            "disc",
            "digital",
            "cd",
            "جهاز",
            "سليم",
            "1 تيرا",
            "1تيرا",
            "الاقراص",
            "أقراص",
            "ديجيتال",
        )
    )
    if "dualsense" in lower and not has_console_context:
        return False, -1
    if not has_console_context:
        return False, -1

    score = 1
    if classify_ps5_target_model(combined_text) or classify_ps5_target_model(lower):
        score += 10
    if has_slim_marker:
        score += 3
    if has_1tb_marker:
        score += 3
    if any(w in lower for w in ("disc", "disk", "cd", "standard")):
        score += 3
    if is_digital_or_825 and has_slim_marker:
        score += 10
    if has_two_controllers(lower):
        score += 2
    if "console" in lower:
        score += 2
    return True, score


def discover_search_candidates_with_status(
    session: requests.Session,
    browser: BrowserFetcher,
    search_url: str,
    exclude_urls: set[str],
    slow_site: bool = False,
    max_candidates: int = 8,
    http_cache: dict[str, tuple[str, BeautifulSoup | None, str]] | None = None,
) -> tuple[bool, list[str], str]:
    """Fetch a store search/catalog page and return (reachable, scored candidate URLs, fetch_status)."""
    page_text, soup, fetch_status = fetch_document_with_status(
        session, browser, search_url, slow_site=slow_site, http_cache=http_cache
    )
    if soup is None or not page_text or fetch_status not in ("ok", "not_found"):
        return False, [], fetch_status
    if fetch_status == "not_found":
        return True, [], "ok"

    seen: set[str] = {u.split("#")[0] for u in exclude_urls}
    scored: list[tuple[int, str]] = []

    for ld_label, ld_url in extract_json_ld_itemlist_urls(soup, search_url):
        if ld_url in seen:
            continue
        ok, score = _score_search_candidate(ld_label, ld_url)
        if ok:
            seen.add(ld_url)
            scored.append((score + 2, ld_url))

    for anchor in soup.find_all("a", href=True):
        href = urljoin(search_url, anchor["href"]).split("#")[0]
        if not href.startswith("http") or href in seen:
            continue
        link_text = anchor.get_text(" ", strip=True)
        title_attr = str(anchor.get("title") or "")
        aria_attr = str(anchor.get("aria-label") or "")
        img_alts = " ".join(str(img.get("alt") or "") for img in anchor.find_all("img"))
        parent_text = anchor.parent.get_text(" ", strip=True) if anchor.parent else ""
        combined = " ".join(
            part for part in (link_text, title_attr, aria_attr, img_alts, parent_text[:280]) if part
        )
        ok, score = _score_search_candidate(combined, href)
        if ok:
            seen.add(href)
            scored.append((score, href))

    scored.sort(key=lambda item: item[0], reverse=True)
    return True, [url for _, url in scored[:max_candidates]], "ok"


def discover_search_candidates(
    session: requests.Session,
    browser: BrowserFetcher,
    search_url: str,
    exclude_urls: set[str],
    slow_site: bool = False,
    max_candidates: int = 8,
) -> tuple[bool, list[str]]:
    """Fetch a store search/catalog page and return candidate PS5 Slim Disc 1TB product URLs."""
    reachable, candidates, _ = discover_search_candidates_with_status(
        session,
        browser,
        search_url,
        exclude_urls=exclude_urls,
        slow_site=slow_site,
        max_candidates=max_candidates,
    )
    return reachable, candidates


def parse_shopify_suggest_products(
    payload: dict[str, Any],
    store_key: str,
    store_name: str,
    base_url: str,
    direct_urls: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Parse a Shopify /search/suggest.json response into standard store stock/edition results."""
    products = (
        payload.get("resources", {}).get("results", {}).get("products", [])
        if isinstance(payload, dict)
        else []
    )
    if not isinstance(products, list):
        products = []

    direct_norm = {u.split("#")[0].split("?")[0] for u in direct_urls if u}
    reject_title_terms = (
        "disc drive",
        "faceplate",
        "console cover",
        "dualsense",
        "headset",
        "portal",
        "charging station",
        "vertical stand",
        "ps5 pro",
        "playstation 5 pro",
        "ps4",
    )

    inspected: list[dict[str, Any]] = []
    for item in products:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        title_lower = title.lower()
        if any(bad in title_lower for bad in reject_title_terms):
            continue

        raw_rel_url = str(item.get("url") or "").split("?")[0].split("#")[0].strip()
        prod_url = urljoin(base_url, raw_rel_url) if raw_rel_url else base_url
        is_verified = prod_url.split("#")[0].split("?")[0] in direct_norm

        edition = classify_ps5_target_model(
            f"{title} {prod_url}",
            is_verified_direct=is_verified,
            store_key=store_key,
        )
        if edition is None:
            continue

        price_val: float | None = None
        raw_price = item.get("price")
        if raw_price is not None:
            try:
                parsed = float(str(raw_price).replace(",", "").strip())
                if 30000 <= parsed <= 120000:
                    price_val = round(parsed, 2)
            except ValueError:
                price_val = None
        if price_val is None:
            continue

        in_stock = bool(item.get("available"))
        stock_channel = "Online / Alexandria Delivery" if in_stock else "Out of stock"
        inspected.append(
            {
                "store_name": store_name,
                "url": prod_url,
                "reachable": True,
                "fetch_status": "ok",
                "model": title,
                "edition": edition,
                "valid_model": True,
                "in_stock": in_stock,
                "stock_channel": stock_channel,
                "price_egp": price_val,
                "price_sources": {"json_ld": price_val, "meta": None, "dom": None},
                "is_new_ad": False,
                "evidence_note": f"shopify_suggest_json={len(products)}",
            }
        )

    edition_priority = {
        "slim_digital_825gb": 0,
        "slim_digital_825gb_2c": 1,
        "slim_disc_1tb": 2,
        "slim_disc_1tb_2c": 3,
    }
    valid_in_stock = [x for x in inspected if x.get("in_stock")]
    if valid_in_stock:
        models_map: dict[str, dict[str, Any]] = {}
        for item in valid_in_stock:
            ed = item.get("edition")
            if not ed:
                continue
            p_val = item["price_egp"] if item.get("price_egp") is not None else 999999.0
            cur_best = models_map.get(ed)
            if cur_best is None or p_val < (cur_best["price_egp"] if cur_best.get("price_egp") is not None else 999999.0):
                models_map[ed] = {
                    "model": item.get("model"),
                    "price_egp": item.get("price_egp"),
                    "url": item.get("url"),
                    "in_stock": True,
                    "stock_channel": item.get("stock_channel"),
                }
        best = copy.deepcopy(
            min(
                valid_in_stock,
                key=lambda x: (
                    edition_priority.get(x.get("edition") or "", 9),
                    x["price_egp"] if x["price_egp"] is not None else 999999.0,
                ),
            )
        )
        if models_map:
            best["models"] = models_map
        return best

    if inspected:
        return copy.deepcopy(
            min(
                inspected,
                key=lambda x: (
                    edition_priority.get(x.get("edition") or "", 9),
                    x["price_egp"] if x["price_egp"] is not None else 999999.0,
                ),
            )
        )

    return {
        "store_name": store_name,
        "url": next((u for u in direct_urls if u), base_url),
        "reachable": True,
        "fetch_status": "ok",
        "model": "No PS5 Slim Disc 1TB / Digital 825GB listed",
        "edition": None,
        "valid_model": False,
        "in_stock": False,
        "stock_channel": "Out of stock",
        "price_egp": None,
        "price_sources": {"json_ld": None, "meta": None, "dom": None},
        "is_new_ad": False,
        "evidence_note": f"shopify_suggest_json={len(products)}",
    }


def inspect_shopify_suggest_store(
    session: requests.Session,
    store_key: str,
    store_name: str,
    suggest_url: str,
    direct_urls: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Fetch a single Shopify /search/suggest.json request with rate-limit retry to avoid 429 blocks."""
    parsed_u = urlparse(suggest_url)
    base_url = f"{parsed_u.scheme}://{parsed_u.netloc}" if parsed_u.scheme and parsed_u.netloc else suggest_url
    fallback_url = next((u for u in direct_urls if u), base_url)
    headers = {
        "Accept": "application/json,text/javascript,*/*;q=0.1",
        "Referer": base_url + "/",
    }
    last_status = 0
    for attempt in range(2):
        if attempt > 0:
            time.sleep(1.5)
        try:
            resp = session.get(suggest_url, headers=headers, timeout=10)
            last_status = resp.status_code
            if resp.status_code == 429:
                continue
            resp.raise_for_status()
            payload = resp.json()
            return parse_shopify_suggest_products(
                payload,
                store_key=store_key,
                store_name=store_name,
                base_url=base_url,
                direct_urls=direct_urls,
            )
        except Exception:
            if last_status == 429 and attempt == 0:
                continue
            break

    return {
        "store_name": store_name,
        "url": fallback_url,
        "reachable": False,
        "fetch_status": "blocked" if last_status in (403, 429) else "error",
        "model": None,
        "edition": None,
        "valid_model": False,
        "in_stock": False,
        "stock_channel": "Out of stock",
        "price_egp": None,
        "price_sources": {"json_ld": None, "meta": None, "dom": None},
        "is_new_ad": False,
        "evidence_note": f"shopify_suggest_http_{last_status or 'error'}",
    }


def parse_wc_store_products(
    products: list[dict[str, Any]],
    store_key: str,
    store_name: str,
    direct_urls: tuple[str, ...] = (),
    fallback_url: str = "",
) -> dict[str, Any]:
    """Parse a WooCommerce Store API /wp-json/wc/store/v1/products response into store stock/edition results."""
    if not isinstance(products, list):
        products = []

    direct_norm = {u.split("#")[0].split("?")[0].rstrip("/") for u in direct_urls if u}
    reject_terms = (
        "used",
        "pre-owned",
        "pre owned",
        "مستعمل",
        "disc drive",
        "faceplate",
        "console cover",
        "dualsense",
        "headset",
        "portal",
        "charging station",
        "vertical stand",
        "ps5 pro",
        "playstation 5 pro",
        "ps4",
    )

    inspected: list[dict[str, Any]] = []
    for item in products:
        if not isinstance(item, dict):
            continue
        title = str(item.get("name") or "").strip()
        if not title:
            continue
        title_lower = title.lower()
        if any(bad in title_lower for bad in reject_terms):
            continue

        prod_url = str(item.get("permalink") or "").split("#")[0].split("?")[0].strip() or fallback_url
        is_verified = prod_url.rstrip("/") in direct_norm

        edition = classify_ps5_target_model(
            f"{title} {prod_url}",
            is_verified_direct=is_verified,
            store_key=store_key,
        )
        if edition is None:
            continue

        prices = item.get("prices") if isinstance(item.get("prices"), dict) else {}
        raw_price = prices.get("price")
        minor_unit = int(prices.get("currency_minor_unit") or 0)
        price_val: float | None = None
        if raw_price is not None:
            try:
                parsed = float(str(raw_price).replace(",", "").strip()) / (10 ** minor_unit)
                if 30000 <= parsed <= 120000:
                    price_val = round(parsed, 2)
            except ValueError:
                price_val = None
        if price_val is None:
            continue

        in_stock = bool(item.get("is_in_stock"))
        stock_channel = "Online / Alexandria Delivery" if in_stock else "Out of stock"
        inspected.append(
            {
                "store_name": store_name,
                "url": prod_url,
                "reachable": True,
                "fetch_status": "ok",
                "model": title,
                "edition": edition,
                "valid_model": True,
                "in_stock": in_stock,
                "stock_channel": stock_channel,
                "price_egp": price_val,
                "price_sources": {"json_ld": price_val, "meta": None, "dom": None},
                "is_new_ad": False,
                "_is_verified": is_verified,
                "evidence_note": f"wc_store_api={len(products)}",
            }
        )

    edition_priority = {
        "slim_digital_825gb": 0,
        "slim_digital_825gb_2c": 1,
        "slim_disc_1tb": 2,
        "slim_disc_1tb_2c": 3,
    }

    def _rank_key(x: dict[str, Any]) -> tuple[int, float, int]:
        return (
            edition_priority.get(x.get("edition") or "", 9),
            x["price_egp"] if x["price_egp"] is not None else 999999.0,
            0 if x.get("_is_verified") else 1,
        )

    valid_in_stock = [x for x in inspected if x.get("in_stock")]
    if valid_in_stock:
        models_map: dict[str, dict[str, Any]] = {}
        for item in sorted(valid_in_stock, key=_rank_key):
            ed = item.get("edition")
            if not ed or ed in models_map:
                continue
            models_map[ed] = {
                "model": item.get("model"),
                "price_egp": item.get("price_egp"),
                "url": item.get("url"),
                "in_stock": True,
                "stock_channel": item.get("stock_channel"),
            }
        best = copy.deepcopy(min(valid_in_stock, key=_rank_key))
        best.pop("_is_verified", None)
        if models_map:
            best["models"] = models_map
        return best

    if inspected:
        best_oos = copy.deepcopy(min(inspected, key=_rank_key))
        best_oos.pop("_is_verified", None)
        return best_oos

    return {
        "store_name": store_name,
        "url": fallback_url or next((u for u in direct_urls if u), ""),
        "reachable": True,
        "fetch_status": "ok",
        "model": "No PS5 Slim Disc 1TB / Digital 825GB listed",
        "edition": None,
        "valid_model": False,
        "in_stock": False,
        "stock_channel": "Out of stock",
        "price_egp": None,
        "price_sources": {"json_ld": None, "meta": None, "dom": None},
        "is_new_ad": False,
        "evidence_note": f"wc_store_api={len(products)}",
    }


def inspect_wc_store_api(
    session: requests.Session,
    store_key: str,
    store_name: str,
    api_url: str,
    direct_urls: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Fetch a single WooCommerce Store API products endpoint to extract console stock and pricing cleanly."""
    parsed_u = urlparse(api_url)
    base_url = f"{parsed_u.scheme}://{parsed_u.netloc}" if parsed_u.scheme and parsed_u.netloc else api_url
    fallback_url = next((u for u in direct_urls if u), base_url)
    headers = {"Accept": "application/json,*/*;q=0.1", "Referer": base_url + "/"}
    last_status = 0
    for attempt in range(2):
        if attempt > 0:
            time.sleep(1.5)
        try:
            resp = session.get(api_url, headers=headers, timeout=12)
            last_status = resp.status_code
            if resp.status_code == 429:
                continue
            resp.raise_for_status()
            payload = resp.json()
            return parse_wc_store_products(
                payload,
                store_key=store_key,
                store_name=store_name,
                direct_urls=direct_urls,
                fallback_url=fallback_url,
            )
        except Exception:
            if last_status == 429 and attempt == 0:
                continue
            break

    return {
        "store_name": store_name,
        "url": fallback_url,
        "reachable": False,
        "fetch_status": "blocked" if last_status in (403, 429) else "error",
        "model": None,
        "edition": None,
        "valid_model": False,
        "in_stock": False,
        "stock_channel": "Out of stock",
        "price_egp": None,
        "price_sources": {"json_ld": None, "meta": None, "dom": None},
        "is_new_ad": False,
        "evidence_note": f"wc_store_api_http_{last_status or 'error'}",
    }


def check_stores(
    session: requests.Session,
    browser: BrowserFetcher,
    prev_stock: dict[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Inspect every target store via direct product URL, saved URL, and live store search/category pages."""
    results: dict[str, dict[str, Any]] = {}
    prev_stock = prev_stock or {}

    initial_urls: list[str] = []
    for store_key, cfg in TARGET_STORES.items():
        if cfg.get("shopify_suggest_only") or cfg.get("wc_store_api_only"):
            continue
        search_urls_cfg = list(cfg.get("search_urls") or ([cfg["search_url"]] if cfg.get("search_url") else []))
        search_norm_cfg = {u.split("#")[0] for u in search_urls_cfg}
        if cfg.get("direct_url"):
            initial_urls.append(cfg["direct_url"])
        if cfg.get("direct_digital_url"):
            initial_urls.append(cfg["direct_digital_url"])
        saved_url = (prev_stock.get(store_key) or {}).get("url")
        if saved_url and saved_url.split("#")[0] not in search_norm_cfg:
            initial_urls.append(saved_url)
        for s_url in search_urls_cfg:
            initial_urls.append(s_url)
    http_cache = _prefetch_http_batch(initial_urls, max_workers=10, timeout_sec=7)
    http_ok_count = sum(1 for _, _, st in http_cache.values() if st in ("ok", "not_found"))
    print(f"[INFO] Parallel HTTP prefetch succeeded for {http_ok_count}/{len(set(initial_urls))} store URLs.")

    for store_key, cfg in TARGET_STORES.items():
        if cfg.get("shopify_suggest_only"):
            suggest_url = cfg.get("search_url") or ""
            direct_refs = tuple(u for u in (cfg.get("direct_digital_url"), cfg.get("direct_url")) if u)
            results[store_key] = inspect_shopify_suggest_store(
                session,
                store_key,
                cfg["name"],
                suggest_url,
                direct_urls=direct_refs,
            )
            continue
        if cfg.get("wc_store_api_only"):
            api_url = cfg.get("search_url") or ""
            direct_refs = tuple(u for u in (cfg.get("direct_digital_url"), cfg.get("direct_url")) if u)
            results[store_key] = inspect_wc_store_api(
                session,
                store_key,
                cfg["name"],
                api_url,
                direct_urls=direct_refs,
            )
            continue
        slow_site = bool(cfg.get("slow_site"))
        direct_url = cfg.get("direct_url")
        direct_digital_url = cfg.get("direct_digital_url")
        search_urls = list(cfg.get("search_urls") or ([cfg["search_url"]] if cfg.get("search_url") else []))
        search_norm_set = {u.split("#")[0] for u in search_urls}
        saved_url = (prev_stock.get(store_key) or {}).get("url")

        inspected: list[dict[str, Any]] = []
        exclude: set[str] = set()
        if direct_url:
            exclude.add(direct_url.split("#")[0])
            inspected.append(
                inspect_product_url(
                    session,
                    browser,
                    store_key,
                    cfg["name"],
                    direct_url,
                    slow_site=slow_site,
                    is_verified_direct=True,
                    http_cache=http_cache,
                )
            )
        if direct_digital_url and direct_digital_url.split("#")[0] not in exclude:
            exclude.add(direct_digital_url.split("#")[0])
            inspected.append(
                inspect_product_url(
                    session,
                    browser,
                    store_key,
                    cfg["name"],
                    direct_digital_url,
                    slow_site=slow_site,
                    is_verified_direct=True,
                    http_cache=http_cache,
                )
            )

        direct_in_stock = any(
            item.get("valid_model") and item.get("in_stock") and item.get("price_egp") is not None
            for item in inspected
        )
        if saved_url and saved_url.split("#")[0] not in exclude and saved_url.split("#")[0] not in search_norm_set:
            exclude.add(saved_url.split("#")[0])
            if (not direct_in_stock) or (http_cache.get(saved_url, ("", None, ""))[2] in ("ok", "not_found")):
                item = inspect_product_url(
                    session,
                    browser,
                    store_key,
                    cfg["name"],
                    saved_url,
                    slow_site=slow_site,
                    is_verified_direct=False,
                    http_cache=http_cache,
                )
                inspected.append(item)

        already_in_stock = any(
            item.get("valid_model") and item.get("in_stock") and item.get("price_egp") is not None
            for item in inspected
        )

        search_reachable = False
        saw_search_block = False
        candidate_urls: list[str] = []
        for s_url in search_urls:
            if already_in_stock and (http_cache.get(s_url, ("", None, ""))[2] != "ok"):
                continue
            s_ok, extra_urls, s_status = discover_search_candidates_with_status(
                session,
                browser,
                s_url,
                exclude_urls=exclude,
                slow_site=slow_site,
                max_candidates=8,
                http_cache=http_cache,
            )
            if s_ok:
                search_reachable = True
            elif s_status == "blocked":
                saw_search_block = True
            for u in extra_urls:
                clean_u = u.split("#")[0]
                if clean_u not in exclude:
                    exclude.add(clean_u)
                    candidate_urls.append(u)

        cand_subset = candidate_urls[:5]
        if cand_subset:
            cand_http_cache = _prefetch_http_batch(cand_subset, max_workers=6, timeout_sec=7)
            http_cache.update(cand_http_cache)

        for candidate_url in cand_subset:
            if already_in_stock and (http_cache.get(candidate_url, ("", None, ""))[2] not in ("ok", "not_found")):
                continue
            cand_item = inspect_product_url(
                session,
                browser,
                store_key,
                cfg["name"],
                candidate_url,
                slow_site=slow_site,
                http_cache=http_cache,
            )
            is_diff_from_direct = (
                candidate_url.split("#")[0] not in {u.split("#")[0] for u in (direct_url, direct_digital_url) if u}
            )
            is_diff_from_saved = (not saved_url) or (candidate_url.split("#")[0] != saved_url.split("#")[0])
            if cand_item.get("valid_model") and (is_diff_from_direct or not direct_url) and is_diff_from_saved:
                cand_item["is_new_ad"] = True
            inspected.append(cand_item)

        valid_in_stock = [
            item for item in inspected
            if item.get("valid_model") and item.get("in_stock")
        ]
        if valid_in_stock:
            models_map: dict[str, dict[str, Any]] = {}
            for item in valid_in_stock:
                ed = item.get("edition")
                if not ed:
                    continue
                p_val = item["price_egp"] if item.get("price_egp") is not None else 999999.0
                cur_best = models_map.get(ed)
                if cur_best is None or p_val < (cur_best["price_egp"] if cur_best.get("price_egp") is not None else 999999.0):
                    models_map[ed] = {
                        "model": item.get("model"),
                        "price_egp": item.get("price_egp"),
                        "url": item.get("url"),
                        "in_stock": True,
                        "stock_channel": item.get("stock_channel"),
                    }
            edition_priority = {
                "slim_digital_825gb": 0,
                "slim_digital_825gb_2c": 1,
                "slim_disc_1tb": 2,
                "slim_disc_1tb_2c": 3,
            }
            best = copy.deepcopy(
                min(
                    valid_in_stock,
                    key=lambda x: (
                        edition_priority.get(x.get("edition") or "", 9),
                        x["price_egp"] if x["price_egp"] is not None else 999999.0,
                    ),
                )
            )
            if models_map:
                best["models"] = models_map
            results[store_key] = best
            continue

        valid_any = [item for item in inspected if item.get("valid_model")]
        if valid_any:
            results[store_key] = valid_any[0]
            continue

        reachable_any = [item for item in inspected if item.get("reachable")]
        if reachable_any:
            results[store_key] = reachable_any[0]
        else:
            any_blocked = saw_search_block or any(item.get("fetch_status") == "blocked" for item in inspected)
            results[store_key] = {
                "store_name": cfg["name"],
                "url": direct_url or direct_digital_url or (search_urls[0] if search_urls else ""),
                "reachable": search_reachable,
                "fetch_status": "ok" if search_reachable else ("blocked" if any_blocked else "error"),
                "model": "No PS5 Slim Disc 1TB / Digital 825GB listed" if search_reachable else None,
                "edition": None,
                "valid_model": False,
                "in_stock": False,
                "stock_channel": "Out of stock",
                "price_egp": None,
                "is_new_ad": False,
            }
    return results


def run_phase2_audit(
    phase1_stores: dict[str, dict[str, Any]],
    phase1_qnb: dict[str, Any],
    prev_state: dict[str, Any],
    today_cairo: str,
    recheck_fn: Callable[[str, str, str, bool, bool], dict[str, Any]] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Independently re-verify Phase 1 findings using a separate session/browser and strict guards."""
    audited_stores: dict[str, dict[str, Any]] = copy.deepcopy(phase1_stores)
    audited_qnb: dict[str, Any] = copy.deepcopy(phase1_qnb)
    prev_stock = prev_state.get("seen_stock", {}) if isinstance(prev_state, dict) else {}

    rechecked_stores: list[str] = []
    corrections_made: list[str] = []
    blocked_stores: list[str] = []
    new_ads_found: list[str] = []

    active_by_store = audited_qnb.get("active_by_store") or {}
    audited_nov: list[dict[str, Any]] = []
    audited_dec: list[dict[str, Any]] = []
    clean_active_by_store: dict[str, dict[str, Any]] = {}

    for m_key, offer in list(active_by_store.items()):
        exp = str(offer.get("expiry") or "unknown")
        tenures = [int(t) for t in (offer.get("tenures") or []) if int(t) in (18, 24)]
        strict_ok = offer.get("strict_triple_zero", True)
        if not tenures or not strict_ok or (exp != "unknown" and exp < today_cairo):
            corrections_made.append(f"Removed invalid/expired QNB offer for {m_key} ({exp}, {tenures})")
            continue
        clean_offer = dict(offer)
        clean_offer["tenures"] = sorted(set(tenures))
        clean_active_by_store[m_key] = clean_offer
        if clean_offer.get("is_dec_2026"):
            audited_dec.append(clean_offer)
        else:
            audited_nov.append(clean_offer)

    audited_qnb["active_by_store"] = clean_active_by_store
    audited_qnb["nov_2026_qualifying"] = audited_nov
    audited_qnb["dec_2026_qualifying"] = audited_dec

    session2: requests.Session | None = None
    browser2: BrowserFetcher | None = None
    try:
        if recheck_fn is None:
            session2 = build_session()
            browser2 = BrowserFetcher()

            def _default_recheck(
                s_key: str, s_name: str, s_url: str, slow: bool, verified_direct: bool
            ) -> dict[str, Any]:
                assert session2 is not None and browser2 is not None
                s_cfg = TARGET_STORES.get(s_key, {})
                if s_cfg.get("shopify_suggest_only"):
                    time.sleep(1.5)
                    direct_refs = tuple(
                        u for u in (s_cfg.get("direct_digital_url"), s_cfg.get("direct_url")) if u
                    )
                    return inspect_shopify_suggest_store(
                        session2,
                        s_key,
                        s_name,
                        s_cfg.get("search_url") or s_url,
                        direct_urls=direct_refs,
                    )
                if s_cfg.get("wc_store_api_only"):
                    direct_refs = tuple(
                        u for u in (s_cfg.get("direct_digital_url"), s_cfg.get("direct_url")) if u
                    )
                    return inspect_wc_store_api(
                        session2,
                        s_key,
                        s_name,
                        s_cfg.get("search_url") or s_url,
                        direct_urls=direct_refs,
                    )
                return inspect_product_url(
                    session2,
                    browser2,
                    s_key,
                    s_name,
                    s_url,
                    slow_site=slow,
                    is_verified_direct=verified_direct,
                )

            verifier = _default_recheck
        else:
            verifier = recheck_fn

        for store_key, st in list(audited_stores.items()):
            prev_entry = prev_stock.get(store_key) or {}
            cfg = TARGET_STORES.get(store_key, {})
            store_name = st.get("store_name") or cfg.get("name") or store_key

            if st.get("fetch_status") == "blocked" or not st.get("reachable"):
                blocked_stores.append(store_key)
                if prev_entry:
                    if bool(prev_entry.get("in_stock")) != bool(st.get("in_stock")):
                        corrections_made.append(
                            f"{store_name}: prevented false flip on blocked/failed fetch (kept {'IN STOCK' if prev_entry.get('in_stock') else 'Out of stock'})"
                        )
                    st["in_stock"] = bool(prev_entry.get("in_stock"))
                    st["price_egp"] = prev_entry.get("price_egp")
                    st["model"] = prev_entry.get("model") or st.get("model")
                    st["edition"] = prev_entry.get("edition") or st.get("edition")
                    if prev_entry.get("models"):
                        st["models"] = prev_entry.get("models")
                    st["url"] = prev_entry.get("url") or st.get("url")
                continue

            old_in = bool(prev_entry.get("in_stock")) if prev_entry else False
            new_in = bool(st.get("in_stock"))
            old_price = prev_entry.get("price_egp")
            new_price = st.get("price_egp")
            price_changed = (
                old_price is not None
                and new_price is not None
                and abs(float(old_price) - float(new_price)) >= 1.0
            )
            stock_flipped = bool(prev_entry) and (old_in != new_in)
            is_new_ad = bool(st.get("is_new_ad"))
            has_qnb_18_24 = store_key in clean_active_by_store

            needs_recheck = bool(
                new_in or stock_flipped or price_changed or is_new_ad or (has_qnb_18_24 and st.get("valid_model"))
            )
            target_url = st.get("url")
            if not needs_recheck or not target_url:
                continue

            rechecked_stores.append(store_key)
            direct_url = cfg.get("direct_url")
            direct_digital_url = cfg.get("direct_digital_url")
            verified_direct = bool(
                (direct_url and target_url.split("#")[0] == direct_url.split("#")[0])
                or (direct_digital_url and target_url.split("#")[0] == direct_digital_url.split("#")[0])
            )
            p2 = verifier(store_key, store_name, target_url, bool(cfg.get("slow_site")), verified_direct)

            if not p2.get("reachable") or p2.get("fetch_status") == "blocked":
                blocked_stores.append(store_key)
                if prev_entry and (stock_flipped or price_changed):
                    corrections_made.append(
                        f"{store_name}: Phase 2 hit block during re-verify; kept previous verified status"
                    )
                    st["in_stock"] = bool(prev_entry.get("in_stock"))
                    st["price_egp"] = prev_entry.get("price_egp")
                    st["model"] = prev_entry.get("model") or st.get("model")
                    st["edition"] = prev_entry.get("edition") or st.get("edition")
                    if prev_entry.get("models"):
                        st["models"] = prev_entry.get("models")
                    st["url"] = prev_entry.get("url") or st.get("url")
                st["fetch_status"] = "blocked"
                st["reachable"] = False
                continue

            p2_price = p2.get("price_egp")
            p2_valid = bool(p2.get("valid_model"))
            p2_in_stock = bool(p2.get("in_stock"))
            if p2.get("edition"):
                st["edition"] = p2.get("edition")

            if p2_in_stock and (not p2_valid or p2_price is None or float(p2_price) < 30000 or float(p2_price) > 120000):
                p2_in_stock = False
                corrections_made.append(
                    f"{store_name}: rejected invalid model/price ({p2_price}) claimed in stock"
                )

            if st.get("stock_channel") == "Alexandria Branch Pickup" and not p2_in_stock:
                corrections_made.append(
                    f"{store_name}: rejected false Alexandria branch pickup (page shows OutOfStock / Notify me)"
                )
            elif bool(st.get("in_stock")) != p2_in_stock:
                corrections_made.append(
                    f"{store_name}: Phase 2 corrected stock from {'IN STOCK' if st.get('in_stock') else 'Out of stock'} to {'IN STOCK' if p2_in_stock else 'Out of stock'}"
                )
            st["in_stock"] = p2_in_stock
            st["stock_channel"] = p2.get("stock_channel") or ("Online / Alexandria Delivery" if p2_in_stock else "Out of stock")

            if (
                p2_price is not None
                and 30000 <= float(p2_price) <= 120000
                and (st.get("price_egp") is None or abs(float(st["price_egp"]) - float(p2_price)) >= 1.0)
            ):
                corrections_made.append(
                    f"{store_name}: Phase 2 corrected price from {st.get('price_egp')} to {p2_price}"
                )
                st["price_egp"] = p2_price

            st["valid_model"] = p2_valid
            if p2.get("model"):
                st["model"] = p2["model"]
            if p2.get("models"):
                st["models"] = p2["models"]

            if is_new_ad and st.get("valid_model"):
                new_ads_found.append(f"{store_name}: {target_url}")

            qnb_offer = clean_active_by_store.get(store_key)
            if st.get("in_stock") and st.get("price_egp") and qnb_offer:
                match = choose_qualifying_tenure(float(st["price_egp"]), qnb_offer["tenures"])
                if match is not None:
                    tenure, monthly = match
                    if abs((float(st["price_egp"]) / tenure) - monthly) > 0.05 or monthly >= MAX_MONTHLY_EGP:
                        corrections_made.append(f"{store_name}: rejected QNB installment math failure ({monthly})")
    finally:
        if browser2 is not None:
            browser2.close()

    audit_report = {
        "phase2_passed": True,
        "audited_at_utc": format_utc(utc_now()),
        "stores_rechecked": sorted(set(rechecked_stores)),
        "corrections_made": corrections_made,
        "blocked_stores": sorted(set(blocked_stores)),
        "new_ads_found": new_ads_found,
    }
    return audited_stores, audited_qnb, audit_report


def choose_qualifying_tenure(price_egp: float | None, tenures: list[int]) -> tuple[int, float] | None:
    """Pick the longest qualifying tenure (24 then 18) strictly under 3,000 EGP/month."""
    if price_egp is None:
        return None
    for tenure in sorted(tenures, reverse=True):
        if tenure in (18, 24):
            monthly = price_egp / tenure
            if monthly < MAX_MONTHLY_EGP:
                return tenure, round(monthly, 2)
    return None


def calculate_effective_monthly(
    price_egp: float, tenure_months: int, total_fee_rate: float = 0.0
) -> float:
    """Return monthly installment including any bank commission or admin fee."""
    return round(
        (float(price_egp) * (1.0 + max(0.0, float(total_fee_rate)))) / float(tenure_months),
        2,
    )


def choose_under_3k_plan(
    price_egp: float | None, plans: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Pick best plan strictly under MAX_MONTHLY_EGP (3,000 EGP/mo); Triple Zero preferred as bonus."""
    if price_egp is None or float(price_egp) <= 0:
        return None
    valid: list[dict[str, Any]] = []
    for plan in plans:
        try:
            tenure = int(plan["tenure"])
        except (KeyError, TypeError, ValueError):
            continue
        if tenure <= 0:
            continue
        fee_rate = float(plan.get("fee_rate", 0.0) or 0.0)
        monthly = calculate_effective_monthly(float(price_egp), tenure, fee_rate)
        if monthly < MAX_MONTHLY_EGP:
            valid.append(
                {
                    "bank": str(plan.get("bank") or PRIMARY_BANK),
                    "tenure": tenure,
                    "fee_rate": fee_rate,
                    "monthly": monthly,
                    "is_triple_zero": bool(plan.get("is_triple_zero")),
                    "label": str(plan.get("label") or ""),
                }
            )
    if not valid:
        return None
    valid.sort(key=lambda p: (0 if p["is_triple_zero"] else 1, p["tenure"], p["monthly"]))
    return valid[0]


def calculate_nbe_standard_breakdown(price_egp: float, tenure_months: int) -> dict[str, Any]:
    """Compute NBE standard Loan-on-Phone upfront Month-1 fee, monthly principal, and credit limits."""
    price = float(price_egp)
    fee_rate = float(NBE_STANDARD_COMMISSION_RATES.get(int(tenure_months), 0.0))
    upfront_fee = round(price * fee_rate)
    monthly_inst = round(price / float(tenure_months))
    return {
        "tenure": int(tenure_months),
        "fee_rate": fee_rate,
        "upfront_fee_egp": upfront_fee,
        "monthly_installment_egp": monthly_inst,
        "effective_avg_monthly_egp": calculate_effective_monthly(price, int(tenure_months), fee_rate),
        "min_limit_egp": round(price),
        "comfortable_limit_egp": round(price * (1.0 + fee_rate)),
    }


def is_nbe_split_eligible_store(store_key: str, price_egp: float | None = None) -> bool:
    """Return True if a store can accept NBE 50K card + in-store cash down payment in Alexandria."""
    if price_egp is not None and float(price_egp) <= NBE_CREDIT_LIMIT_EGP:
        return is_offer_accessible_in_alexandria(store_key, "online")
    return bool(STORE_ALEXANDRIA_INFO.get(store_key, {}).get("has_alexandria_branch"))


def calculate_nbe_split_breakdown(
    price_egp: float,
    tenure_months: int,
    card_limit_egp: float = NBE_CREDIT_LIMIT_EGP,
    fee_rate: float | None = None,
) -> dict[str, Any]:
    """Compute cash down payment above card limit, financed amount, Month-1 fee, and 50/50 split monthly."""
    price = float(price_egp)
    financed = min(price, float(card_limit_egp))
    cash_down = max(0, round(price - financed))
    rate = (
        float(NBE_STANDARD_COMMISSION_RATES.get(int(tenure_months), 0.0))
        if fee_rate is None
        else max(0.0, float(fee_rate))
    )
    upfront_fee = round(financed * rate)
    monthly_total = round(financed / float(tenure_months))
    monthly_each = round(monthly_total / 2.0)
    return {
        "tenure": int(tenure_months),
        "financed_egp": round(financed),
        "cash_down_payment_egp": cash_down,
        "fee_rate": rate,
        "upfront_fee_egp": upfront_fee,
        "total_paid_egp": round(cash_down + round(financed) + upfront_fee),
        "monthly_total_egp": monthly_total,
        "monthly_per_person_egp": monthly_each,
        "effective_avg_monthly_egp": calculate_effective_monthly(financed, int(tenure_months), rate),
    }


def choose_nbe_split_tenure(
    price_egp: float | None,
    tenures: list[int],
    card_limit_egp: float = NBE_CREDIT_LIMIT_EGP,
) -> tuple[int, float, int] | None:
    """Pick longest qualifying NBE tenure (24/18/12M) under 3K/mo on NBE card + return cash down payment."""
    if price_egp is None or float(price_egp) <= 0:
        return None
    financed = min(float(price_egp), float(card_limit_egp))
    cash_down = max(0, round(float(price_egp) - financed))
    for tenure in sorted(tenures, reverse=True):
        if tenure in (12, 18, 24):
            monthly = financed / float(tenure)
            if monthly < MAX_MONTHLY_EGP:
                return tenure, round(monthly, 2), cash_down
    return None


def build_daily_checkin_message(state: dict[str, Any], now: datetime) -> str:
    """Build the 9:00 AM Cairo morning check-in using the full V2 status layout."""
    return "<b>Good Morning — Daily 9:00 AM Check-In</b>\n\n" + format_status_message(
        state, force_full=True, now=now
    )


def maybe_send_daily_checkin(
    state: dict[str, Any],
    now: datetime,
    alerts_sent_today: bool,
) -> None:
    """Send one daily morning check-in in V2 format on Telegram after 9:00 AM Cairo time."""
    cairo_now = now.astimezone(CAIRO_TZ)
    cairo_today = cairo_now.strftime("%Y-%m-%d")
    if state.get("last_daily_ping_date") == cairo_today or cairo_now.hour < 9:
        return

    if alerts_sent_today:
        state["last_daily_ping_date"] = cairo_today
        return

    msg = build_daily_checkin_message(state, now)
    if send_update_notification(msg):
        state["last_daily_ping_date"] = cairo_today
        print("[INFO] Sent daily 9:00 AM Cairo check-in message (V2).")


def merge_stock_entry(
    prev_entry: dict[str, Any],
    st: dict[str, Any],
    new_lowest: float | None,
    last_drop_alerted: Any,
    last_alerted_key: Any,
    early_alerted_key: Any,
    nbe_last_alerted_key: Any = None,
) -> dict[str, Any]:
    """Preserve prior valid PS5 model/price/url when a non-PS5, blocked, or fallback page is fetched."""
    resolved_nbe_alert = (
        nbe_last_alerted_key if nbe_last_alerted_key is not None else prev_entry.get("nbe_last_alerted_key")
    )
    if st.get("fetch_status") == "blocked" or not st.get("reachable"):
        return {
            "model": prev_entry.get("model") or st.get("model"),
            "edition": prev_entry.get("edition") or st.get("edition"),
            "models": prev_entry.get("models") or st.get("models") or {},
            "price_egp": prev_entry.get("price_egp"),
            "url": prev_entry.get("url") or st.get("url"),
            "lowest_seen_price_egp": prev_entry.get("lowest_seen_price_egp"),
            "last_price_drop_alerted_egp": last_drop_alerted,
            "in_stock": bool(prev_entry.get("in_stock")),
            "last_alerted_key": last_alerted_key,
            "nbe_last_alerted_key": resolved_nbe_alert,
            "early_stock_alerted_key": early_alerted_key,
        }
    if st.get("valid_model"):
        current_price = st.get("price_egp")
        return {
            "model": st.get("model") or prev_entry.get("model"),
            "edition": st.get("edition") or prev_entry.get("edition"),
            "models": st.get("models") or {},
            "price_egp": current_price if current_price is not None else prev_entry.get("price_egp"),
            "url": st.get("url") or prev_entry.get("url"),
            "lowest_seen_price_egp": new_lowest,
            "last_price_drop_alerted_egp": last_drop_alerted,
            "in_stock": bool(st.get("in_stock")),
            "last_alerted_key": last_alerted_key,
            "nbe_last_alerted_key": resolved_nbe_alert,
            "early_stock_alerted_key": early_alerted_key,
        }
    return {
        "model": prev_entry.get("model") or st.get("model"),
        "edition": prev_entry.get("edition") if not st.get("reachable") else None,
        "models": (prev_entry.get("models") or {}) if not st.get("reachable") else {},
        "price_egp": prev_entry.get("price_egp"),
        "url": prev_entry.get("url"),
        "lowest_seen_price_egp": prev_entry.get("lowest_seen_price_egp"),
        "last_price_drop_alerted_egp": last_drop_alerted,
        "in_stock": False if st.get("reachable") else bool(prev_entry.get("in_stock")),
        "last_alerted_key": last_alerted_key,
        "nbe_last_alerted_key": resolved_nbe_alert,
        "early_stock_alerted_key": early_alerted_key,
    }


CLOUD_BOT_BLOCKED_STORES = frozenset(
    {"dubai_phone", "noon_eg", "games_world_eg", "carrefour_eg", "amazon_eg"}
)


def update_store_failure_watchdog(
    state: dict[str, Any],
    blocked_store_keys: list[str] | set[str],
    today_cairo: str,
    ignore_cloud_blocked: bool = False,
) -> list[str]:
    """Track per-store consecutive failure streaks and warn once per day at >=3 strikes."""
    blocked_set = {str(k) for k in (blocked_store_keys or []) if str(k)}
    counts = state.get("consecutive_store_failures")
    if not isinstance(counts, dict):
        counts = {}
    alert_dates = state.get("store_failure_alerted_date")
    if not isinstance(alert_dates, dict):
        alert_dates = {}

    warnings: list[str] = []
    for store_key, label in STORE_DISPLAY_ORDER:
        if ignore_cloud_blocked and store_key in CLOUD_BOT_BLOCKED_STORES:
            continue
        if store_key in blocked_set:
            new_count = int(counts.get(store_key) or 0) + 1
            counts[store_key] = new_count
            if new_count >= 3 and alert_dates.get(store_key) != today_cairo:
                alert_dates[store_key] = today_cairo
                warnings.append(
                    f"- {label} could not be checked {new_count} times in a row "
                    "(the store may have changed its website or temporarily blocked automated checks)."
                )
        else:
            counts[store_key] = 0

    state["consecutive_store_failures"] = counts
    state["store_failure_alerted_date"] = alert_dates
    return warnings


def run_health_watchdog(state: dict[str, Any], stores: dict[str, dict[str, Any]], now: datetime) -> None:
    """Alert the user on Telegram if checks missed >4 hours or stores repeatedly fail to load."""
    cairo_today = now.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    prev_run = parse_utc(state.get("last_run_timestamp"))
    reachable_count = sum(1 for st in stores.values() if st.get("reachable"))
    half_stores = max(1, len(stores) // 2)

    if reachable_count < half_stores:
        state["consecutive_degraded_runs"] = int(state.get("consecutive_degraded_runs") or 0) + 1
    else:
        state["consecutive_degraded_runs"] = 0

    warnings: list[str] = []
    if prev_run is not None and (now - prev_run) > HEALTH_GAP_MAX:
        hours_gap = (now - prev_run).total_seconds() / 3600.0
        warnings.append(
            f"No check ran for {hours_gap:.1f} hours before this run (both laptop and online backup missed earlier slots)."
        )
    if int(state.get("consecutive_degraded_runs") or 0) >= 3:
        warnings.append(
            f"Only {reachable_count} of {len(stores)} stores loaded cleanly on the last {state['consecutive_degraded_runs']} checks."
        )

    if warnings and state.get("last_health_alert_date") != cairo_today:
        msg = "<b>PS5 Watcher Health Heads-Up</b>\n" + "\n".join(warnings)
        if send_update_notification(msg):
            state["last_health_alert_date"] = cairo_today
            print("[WARN] Sent health watchdog alert.")


def main() -> int:
    """Run the unified monitor (--local on laptop with full access, or cloud fallback)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    load_dotenv(REPO_ROOT / ".env")

    parser = argparse.ArgumentParser(description="PS5 Slim & QNB Hybrid Monitor")
    parser.add_argument("--local", action="store_true", help="Run as primary local laptop check (updates laptop heartbeat and enforces all store watchdogs)")
    parser.add_argument("--force", action="store_true", help="Ignore 70-minute laptop heartbeat skip")
    parser.add_argument("--notify-status", action="store_true", help="Send a fresh status summary to Telegram after checking")
    parser.add_argument("--test-telegram", action="store_true", help="Send a Telegram connection test ping")
    parser.add_argument("--test-whatsapp", action="store_true", help="Send a WhatsApp connection test ping via CallMeBot")
    parser.add_argument("--send-update", action="store_true", help="Read an HTML update from stdin and deliver via WhatsApp (Telegram fallback)")
    parser.add_argument("--test-call", action="store_true", help="Place a live test call to the user's iPhone via Linphone")
    parser.add_argument("--talk", action="store_true", help="Call the user's iPhone for a live two-way Jarvis conversation")
    parser.add_argument("--morning-briefing", action="store_true", help="Place a live morning briefing call to Sir")
    args = parser.parse_args()

    if args.test_telegram:
        ok = send_telegram_message("<b>PS5 Monitor Connected!</b>\nYour Telegram alert channel is ready.")
        return 0 if ok else 1

    if args.send_update:
        stdin_msg = sys.stdin.read().strip()
        if not stdin_msg:
            return 1
        ok = send_update_notification(stdin_msg)
        return 0 if ok else 1

    if args.test_whatsapp:
        if not is_whatsapp_configured():
            print("[WARN] WhatsApp credentials missing (set META_WA_* or WHATSAPP_*); WhatsApp test not sent.")
            return 1
        ok = send_whatsapp_alert(
            "<b>PS5 Monitor Connected!</b>\nAll automatic PS5 deals, price drops, daily check-ins, and storage updates now go straight to WhatsApp. Telegram stays your command center."
        )
        return 0 if ok else 1

    if args.morning_briefing:
        now_m = utc_now()
        today_m = now_m.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
        state = load_state()
        state["last_morning_briefing_date"] = today_m
        save_state(state)
        weather_parts: list[str] = []
        usd_egp_line = ""
        try:
            sess_m = build_session()
            for city in ("Cairo", "Alexandria"):
                try:
                    rw = sess_m.get(f"https://wttr.in/{city}?format=3&m", timeout=5)
                    if rw.ok and rw.text.strip():
                        weather_parts.append(rw.text.strip())
                except Exception:
                    pass
            try:
                rfx = sess_m.get("https://open.er-api.com/v6/latest/USD", timeout=5)
                if rfx.ok:
                    egp = (rfx.json().get("rates") or {}).get("EGP")
                    if isinstance(egp, (int, float)):
                        usd_egp_line = f"USD/EGP ~{float(egp):.2f} EGP"
            except Exception:
                pass
        except Exception:
            pass
        morning_bits = [f"Today is {now_m.astimezone(CAIRO_TZ).strftime('%A, %d %B %Y')} (Cairo)."]
        if weather_parts:
            morning_bits.append("Weather (Celsius): " + "; ".join(weather_parts))
        if usd_egp_line:
            morning_bits.append(usd_egp_line)
        morning_ctx = " | ".join(morning_bits)
        ok = send_sip_voice_call(
            display_name="Jarvis Morning",
            ring_seconds=35,
            max_attempts=1,
            spoken_text="Good morning, Sir. This is Jarvis with your morning briefing.",
            interactive_gemini=True,
            state_ref=state,
            system_prompt=build_jarvis_system_prompt(state, morning_context=morning_ctx),
            opening_prompt=(
                "Give Sir a crisp, warm 20-second British J.A.R.V.I.S. morning briefing (always call him Sir, never Aly): "
                "say Good morning, Sir, share today's Cairo weather in Celsius and USD-to-EGP rate if available, "
                "summarize whether any PlayStation 5 Slim Disc 1TB or Slim Digital 825GB is in stock in Alexandria with its lowest price or NBE deal, "
                "and ask how you may assist him today."
            ),
            max_call_seconds=300,
        )
        if not ok:
            send_telegram_message(
                "<b>Jarvis Morning Briefing Could Not Reach Your iPhone</b>\n"
                "Open the Linphone app on your iPhone, make sure the status dot is green, or call Jarvis from Contacts."
            )
        return 0

    if args.talk:
        state = load_state()
        ok = send_sip_voice_call(
            display_name="Jarvis Live",
            ring_seconds=35,
            max_attempts=1,
            spoken_text="Good day, Sir. This is Jarvis calling from your online backup. Ask me anything in Telegram anytime.",
            interactive_gemini=True,
            state_ref=state,
            system_prompt=build_jarvis_system_prompt(state),
            opening_prompt=(
                "Greet Sir warmly in one crisp British sentence as J.A.R.V.I.S. (always call him Sir, never Aly), "
                "briefly mention the cheapest current in-stock PlayStation 5 price if one is in stock, and ask how you may assist him."
            ),
            max_call_seconds=480,
        )
        if not ok:
            send_telegram_message(
                "<b>Jarvis Call Could Not Reach Your iPhone</b>\n"
                "Open the Linphone app on your iPhone, make sure the status dot is green, and try /talk again."
            )
        return 0

    if args.test_call:
        state = load_state()
        test_speech = (
            "Good day, Sir. This is Jarvis calling from your online backup. "
            "Your PlayStation 5 voice call alarm is working loud and clear. "
            "I will call you like this whenever a perfect deal goes live."
        )
        ok = send_sip_voice_call(
            display_name="PS5 Cloud Test",
            ring_seconds=22,
            max_attempts=1,
            spoken_text=test_speech,
            interactive_gemini=True,
            state_ref=state,
            system_prompt=build_jarvis_system_prompt(state),
            opening_prompt=(
                "Greet Sir briefly as J.A.R.V.I.S. (always call him Sir, never Aly) calling from his online backup, "
                "confirm that his two-way PlayStation 5 voice alarm is working clearly, and invite him to say something back."
            ),
            max_call_seconds=120,
        )
        if ok:
            send_telegram_message("<b>Test Call Complete!</b>\nYour online backup just rang your iPhone cleanly.")
        else:
            send_telegram_message(
                "<b>Test Call Could Not Reach Your iPhone</b>\n"
                "Open the Linphone app on your iPhone, make sure the status dot is green, and try /testcall again."
            )
        return 0

    run_started_mono = time.monotonic()
    now = utc_now()
    today_cairo = now.astimezone(CAIRO_TZ).strftime("%Y-%m-%d")
    state = load_state()

    last_hb = parse_utc(state.get("last_laptop_heartbeat"))
    if not args.force and not args.local and last_hb is not None and (now - last_hb) < HEARTBEAT_MAX_AGE:
        print("Laptop is active, skipping cloud check")
        return 0

    prev_state = copy.deepcopy(state)
    nbe_enabled = is_nbe_enabled()
    qnb_enabled = is_qnb_enabled()
    state["nbe_enabled"] = nbe_enabled
    state["qnb_enabled"] = qnb_enabled

    session = build_session()
    browser = BrowserFetcher()
    qnb: dict[str, Any] = {
        "nov_2026_qualifying": [],
        "dec_2026_qualifying": [],
        "non_qualifying": [],
        "active_by_store": {},
        "pdf_hashes": {},
        "pdf_urls": {},
        "all_doc_links": [],
        "fetched_merchants": set(),
        "qnb_fetched_any": False,
    }
    store_qnb: dict[str, Any] = {"qualifying": [], "non_qualifying": [], "active_by_store": {}}
    qnb_news: list[dict[str, str]] = []
    nbe_data: dict[str, Any] = {"qualifying": [], "non_qualifying": [], "active_by_store": {}, "page_hashes": {}, "nbe_fetched_any": False}
    store_nbe: dict[str, Any] = {"qualifying": [], "non_qualifying": [], "active_by_store": {}, "nbe_fetched_any": False}
    nbe_news: list[dict[str, str]] = []
    try:
        if qnb_enabled:
            print("[STEP] Checking QNB bank flyers & partner pages...")
            qnb = check_qnb_offers(session, browser, now)
            store_qnb = check_store_qnb_pages(session, browser, now)
            qnb_news = check_qnb_news_announcements(session)
        if nbe_enabled:
            print("[STEP] Checking NBE bank offers & partner pages...")
            nbe_data = check_nbe_offers(session, browser, now)
            store_nbe = check_store_nbe_pages(session, browser, now)
            nbe_news = check_nbe_news_announcements(session)
        print("[STEP] Checking all 26 target stores...")
        stores = check_stores(session, browser, prev_stock=prev_state.get("seen_stock"))
    finally:
        browser.close()

    if qnb_enabled:
        for m_key, s_offer in store_qnb["active_by_store"].items():
            if m_key not in qnb["active_by_store"]:
                qnb["active_by_store"][m_key] = s_offer
                if s_offer["is_dec_2026"]:
                    qnb["dec_2026_qualifying"].append(s_offer)
                else:
                    qnb["nov_2026_qualifying"].append(s_offer)
        for nq_offer in store_qnb["non_qualifying"]:
            if nq_offer["merchant_key"] not in qnb["active_by_store"] and all(
                x["merchant_key"] != nq_offer["merchant_key"] for x in qnb["non_qualifying"]
            ):
                qnb["non_qualifying"].append(nq_offer)

    # Phase 2: Independent re-check of flagged stores, blocks, and offers/math
    print("[STEP] Running Phase 2 independent verification audit...")
    stores, qnb, audit_report = run_phase2_audit(stores, qnb, prev_state, today_cairo)
    state["last_audit"] = audit_report
    update_price_history(state, stores, today_cairo)
    extra_promos = check_egypt_extra_promos(session, today_cairo)
    if extra_promos:
        state["seen_offers"]["extra_egypt_promos"] = extra_promos
    print(
        f"[AUDIT] Phase 2 complete: rechecked={len(audit_report['stores_rechecked'])}, "
        f"corrections={len(audit_report['corrections_made'])}, "
        f"blocked={audit_report['blocked_stores']}, "
        f"new_ads={len(audit_report['new_ads_found'])}"
    )

    alerts_to_send: list[str] = []
    photo_alerts_to_send: list[dict[str, str]] = []
    alert_summaries: list[str] = []
    perfect_deal_call_items: list[str] = []
    perfect_deal_call_store = ""
    perfect_deal_caller_id = ""
    real_deal_alerted = False

    if qnb_enabled:
        changed_flyers, new_partner_links, updated_pdf_hashes, updated_doc_links = detect_qnb_flyer_and_partner_changes(
            prev_seen_offers=state["seen_offers"],
            curr_pdf_hashes=qnb.get("pdf_hashes") or {},
            curr_doc_links=qnb.get("all_doc_links") or [],
            pdf_urls=qnb.get("pdf_urls") or {},
        )
        state["seen_offers"]["qnb_pdf_hashes"] = updated_pdf_hashes
        state["seen_offers"]["qnb_known_doc_links"] = updated_doc_links
        for cf in changed_flyers:
            alerts_to_send.append(
                "\n".join(
                    [
                        "<b>QNB BANK FLYER UPDATED!</b>",
                        f"<b>Flyer:</b> {html.escape(cf['name'])}",
                        "QNB just replaced this official installment flyer on their website. Tap the link below to check if new 18/24-month 0% offers are live (even if the flyer is a scanned image).",
                        f"<b>Direct QNB Link:</b> {cf['url']}",
                    ]
                )
            )
            alert_summaries.append(f"QNB flyer updated: {cf['name']}")
        for npl in new_partner_links:
            alerts_to_send.append(
                "\n".join(
                    [
                        "<b>NEW QNB INSTALLMENT PARTNER LINK ADDED!</b>",
                        "QNB just added a new flyer link to their Free Installments page. Tap below to see if it's a new store with 18/24-month 0% plans:",
                        f"<b>Link:</b> {npl}",
                    ]
                )
            )
            alert_summaries.append(f"New QNB partner link: {npl}")

        seen_news = set(state["seen_offers"].get("qnb_news_alerts", []))
        for article in qnb_news:
            news_key = article["link"] or article["title"].lower()
            if news_key not in seen_news:
                seen_news.add(news_key)
                alerts_to_send.append(
                    "\n".join(
                        [
                            "<b>QNB DECEMBER OFFER NEWS HEADS-UP</b>",
                            f"<b>Headline:</b> {html.escape(article['title'])}",
                            f"<b>Published:</b> {html.escape(article['pub_date'] or 'Recent')}",
                            f"<b>Link:</b> {article['link']}",
                        ]
                    )
                )
                alert_summaries.append(f"QNB news: {article['title'][:80]}")
        state["seen_offers"]["qnb_news_alerts"] = sorted(seen_news)

        prev_dec = set(prune_expired_offer_strings(state["seen_offers"].get("qnb_dec_2026_18_24m"), today_cairo))
        prev_nov = set(prune_expired_offer_strings(state["seen_offers"].get("qnb_nov_2026_18_24m"), today_cairo))
        prev_nq = set(prune_expired_offer_strings(state["seen_offers"].get("qnb_dec_2026_non_qualifying"), today_cairo))

        fetched_merchants = qnb.get("fetched_merchants", set())
        if qnb.get("qnb_fetched_any"):
            kept_dec = {k for k in prev_dec if k.split(":")[0] not in fetched_merchants}
            kept_nov = {k for k in prev_nov if k.split(":")[0] not in fetched_merchants}
            kept_nq = {k for k in prev_nq if k.split(":")[0] not in fetched_merchants}
        else:
            kept_dec = set(prev_dec)
            kept_nov = set(prev_nov)
            kept_nq = set(prev_nq)

        for offer in qnb["nov_2026_qualifying"]:
            offer_key = f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, offer['tenures']))}"
            kept_nov.add(offer_key)

        for offer in qnb["dec_2026_qualifying"]:
            offer_key = f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, offer['tenures']))}"
            kept_dec.add(offer_key)
            if offer_key not in prev_dec:
                tenures_str = "/".join(f"{t}M" for t in offer["tenures"])
                alerts_to_send.append(
                    "\n".join(
                        [
                            "<b>NEW QNB DEC 2026 TRIPLE ZERO OFFER</b>",
                            f"<b>Store:</b> {html.escape(offer['merchant_name'])}",
                            f"<b>Tenure:</b> {tenures_str} (0% Interest, 0% Admin Fee, 0% Down)",
                            f"<b>Expiry:</b> {offer['expiry']}",
                            f"<b>Activation:</b> {html.escape(offer['activation'])}",
                            f"<b>Offer URL:</b> {offer['url']}",
                        ]
                    )
                )
                alert_summaries.append(f"New Dec 2026 QNB offer at {offer['merchant_name']} ({tenures_str})")
                real_deal_alerted = True

        for offer in qnb["non_qualifying"]:
            nq_tenures = [t for t in offer["all_tenures"] if t not in (18, 24)]
            if nq_tenures:
                kept_nq.add(f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, nq_tenures))}")

        state["seen_offers"]["qnb_dec_2026_18_24m"] = sorted(kept_dec)
        state["seen_offers"]["qnb_nov_2026_18_24m"] = sorted(kept_nov)
        state["seen_offers"]["qnb_dec_2026_non_qualifying"] = sorted(kept_nq)

    nbe_active_by_store: dict[str, dict[str, Any]] = {}
    if nbe_enabled:
        for m_key, s_offer in store_nbe["active_by_store"].items():
            if m_key not in nbe_data["active_by_store"]:
                nbe_data["active_by_store"][m_key] = s_offer
                nbe_data["qualifying"].append(s_offer)
        for nq_offer in store_nbe["non_qualifying"]:
            if nq_offer["merchant_key"] not in nbe_data["active_by_store"] and all(
                x["merchant_key"] != nq_offer["merchant_key"] for x in nbe_data["non_qualifying"]
            ):
                nbe_data["non_qualifying"].append(nq_offer)

        changed_nbe_pages, updated_nbe_hashes = detect_nbe_page_changes(
            prev_seen_offers=state["seen_offers"],
            curr_page_hashes=nbe_data.get("page_hashes") or {},
        )
        state["seen_offers"]["nbe_page_hashes"] = updated_nbe_hashes
        for npg in changed_nbe_pages:
            alerts_to_send.append(
                "\n".join(
                    [
                        "<b>NBE BANK OFFERS PAGE UPDATED!</b>",
                        f"<b>Page:</b> {html.escape(npg['name'])}",
                        "National Bank of Egypt just updated its tracked merchant table. Tap below to check the latest 18/24-month 0% offers:",
                        f"<b>Direct NBE Link:</b> {npg['url']}",
                    ]
                )
            )
            alert_summaries.append(f"NBE page updated: {npg['name']}")

        seen_nbe_news = set(state["seen_offers"].get("nbe_news_alerts", []))
        for article in nbe_news:
            n_key = article["link"] or article["title"].lower()
            if n_key not in seen_nbe_news:
                seen_nbe_news.add(n_key)
                alerts_to_send.append(
                    "\n".join(
                        [
                            "<b>NBE DECEMBER OFFER NEWS HEADS-UP</b>",
                            f"<b>Headline:</b> {html.escape(article['title'])}",
                            f"<b>Published:</b> {html.escape(article['pub_date'] or 'Recent')}",
                            f"<b>Link:</b> {article['link']}",
                        ]
                    )
                )
                alert_summaries.append(f"NBE news: {article['title'][:80]}")
        state["seen_offers"]["nbe_news_alerts"] = sorted(seen_nbe_news)

        prev_nbe_dec = set(
            prune_expired_offer_strings(state["seen_offers"].get("nbe_dec_2026_18_24m"), today_cairo)
        )
        prev_nbe_nq = set(
            prune_expired_offer_strings(state["seen_offers"].get("nbe_dec_2026_non_qualifying"), today_cairo)
        )
        if nbe_data.get("nbe_fetched_any") and bool(nbe_data.get("page_hashes")):
            kept_nbe_dec: set[str] = set()
            kept_nbe_nq: set[str] = set()
        else:
            kept_nbe_dec = set(prev_nbe_dec)
            kept_nbe_nq = set(prev_nbe_nq)

        digital_only_focus = is_digital_only_focus()
        for offer in nbe_data["qualifying"]:
            exp = offer["expiry"]
            tens = [t for t in offer["tenures"] if t in (12, 18, 24)]
            if not tens or (exp != "unknown" and exp < today_cairo):
                continue
            offer_key = f"{offer['merchant_key']}:{exp}:{','.join(map(str, tens))}"
            kept_nbe_dec.add(offer_key)
            nbe_active_by_store[offer["merchant_key"]] = offer
            store_obj = stores.get(offer["merchant_key"]) or {}
            store_has_target_stock = bool(
                store_obj.get("valid_model")
                and store_obj.get("in_stock")
                and (
                    not digital_only_focus
                    or is_digital_edition(store_obj.get("edition"))
                    or any(
                        isinstance((store_obj.get("models") or {}).get(dk), dict)
                        and (store_obj.get("models") or {}).get(dk, {}).get("in_stock")
                        for dk in ("slim_digital_825gb", "slim_digital_825gb_2c")
                    )
                )
            )
            if not store_has_target_stock:
                allow_ping, ping_num = should_send_oos_nbe_offer_alert(
                    state["seen_offers"], offer_key, now, today_cairo
                )
                if allow_ping:
                    tenures_str = "/".join(f"{t}M" for t in tens)
                    note_line = (
                        f"(Update {ping_num}/{OOS_NBE_OFFER_MAX_PER_DAY} today — no target stock right now; I'll alert & ring you immediately when stock appears.)"
                    )
                    alerts_to_send.append(
                        "\n".join(
                            [
                                "<b>NBE TRIPLE ZERO OFFER UPDATE</b>",
                                f"<b>Store:</b> {html.escape(offer['merchant_name'])}",
                                f"<b>Tenure:</b> {tenures_str} (0% Interest, 0% Admin Fee, 0% Down)",
                                f"<b>Expiry:</b> {exp}",
                                f"<b>Activation:</b> {html.escape(offer['activation'])}",
                                f"<b>Offer URL:</b> {offer['url']}",
                                f"<i>{html.escape(note_line)}</i>",
                            ]
                        )
                    )
                    alert_summaries.append(
                        f"NBE offer at {offer['merchant_name']} ({tenures_str}, no stock yet — update {ping_num}/{OOS_NBE_OFFER_MAX_PER_DAY})"
                    )

        for offer in nbe_data["non_qualifying"]:
            if offer["merchant_key"] in nbe_active_by_store:
                continue
            nq_tens = offer.get("non_qualifying_tenures") or [
                t for t in offer.get("all_tenures", []) if t not in (12, 18, 24)
            ]
            if nq_tens and (offer["expiry"] == "unknown" or offer["expiry"] >= today_cairo):
                kept_nbe_nq.add(f"{offer['merchant_key']}:{offer['expiry']}:{','.join(map(str, nq_tens))}")

        state["seen_offers"]["nbe_dec_2026_18_24m"] = sorted(kept_nbe_dec)
        state["seen_offers"]["nbe_dec_2026_non_qualifying"] = sorted(kept_nbe_nq)

        saved_nbe_qual, _ = get_active_nbe_maps(state, today_cairo)
        for m_key, saved_offer in saved_nbe_qual.items():
            if m_key not in nbe_active_by_store:
                nbe_active_by_store[m_key] = {
                    "merchant_key": m_key,
                    "merchant_name": NBE_MERCHANT_NAMES.get(m_key, m_key),
                    "url": NBE_PORTAL_PAGES["nbe_monthly"]["url"],
                    "channel": "",
                    "tenures": saved_offer["tenures"],
                    "expiry": saved_offer["expiry"],
                    "activation": "NBE Ahly Installments (Call 19623 to confirm if needed)",
                }

    active_by_store: dict[str, dict[str, Any]] = {}
    if qnb_enabled:
        active_by_store = dict(qnb["active_by_store"])
        saved_qualifying, _ = get_active_qnb_maps(state, today_cairo)
        for m_key, saved_offer in saved_qualifying.items():
            if m_key not in active_by_store:
                merchant_cfg = QNB_MERCHANTS.get(m_key, {})
                active_by_store[m_key] = {
                    "merchant_key": m_key,
                    "merchant_name": merchant_cfg.get("name", m_key),
                    "url": merchant_cfg.get("pdf_url", QNB_PAGE_URL),
                    "tenures": saved_offer["tenures"],
                    "expiry": saved_offer["expiry"],
                    "activation": "QNB verified offer",
                }
    fee_offers_by_store: dict[str, list[dict[str, Any]]] = {}
    if nbe_enabled:
        for nq_o in nbe_data.get("non_qualifying") or []:
            if float(nq_o.get("fee_rate") or 0) > 0 and nq_o.get("fee_tenures"):
                fee_offers_by_store.setdefault(nq_o["merchant_key"], []).append({**nq_o, "bank": PRIMARY_BANK})
    if qnb_enabled:
        for q_nq_o in qnb.get("non_qualifying") or []:
            if float(q_nq_o.get("fee_rate") or 0) > 0 and q_nq_o.get("fee_tenures"):
                fee_offers_by_store.setdefault(q_nq_o["merchant_key"], []).append({**q_nq_o, "bank": "QNB"})
    seen_fee_alert_keys = set(state["seen_offers"].get("fee_offer_alerted_keys") or [])
    best_digital_price = get_best_eligible_digital_price(stores) if (nbe_enabled and not qnb_enabled) else None
    digital_only_focus = is_digital_only_focus()

    for store_key, st in stores.items():
        prev_entry = state["seen_stock"].get(store_key, {})
        last_alerted_key = prev_entry.get("last_alerted_key")
        nbe_last_alerted_key = prev_entry.get("nbe_last_alerted_key")
        early_alerted_key = prev_entry.get("early_stock_alerted_key")
        prev_lowest = prev_entry.get("lowest_seen_price_egp")
        last_drop_alerted = prev_entry.get("last_price_drop_alerted_egp")
        channel = st.get("stock_channel") or "Online / Alexandria Delivery"

        st_alert = st
        skip_non_digital_alerts = False
        if digital_only_focus and st.get("valid_model") and not is_digital_edition(st.get("edition")):
            models_map = st.get("models") if isinstance(st.get("models"), dict) else {}
            dig_match = None
            for dk in ("slim_digital_825gb", "slim_digital_825gb_2c"):
                cand = models_map.get(dk)
                if isinstance(cand, dict) and cand.get("in_stock") and cand.get("price_egp") is not None:
                    dig_match = (dk, cand)
                    break
            if dig_match is not None:
                dk, cand = dig_match
                st_alert = {
                    **st,
                    "edition": dk,
                    "model": cand.get("model") or st.get("model"),
                    "price_egp": cand.get("price_egp"),
                    "url": cand.get("url") or st.get("url"),
                    "stock_channel": cand.get("stock_channel") or channel,
                }
                channel = st_alert["stock_channel"]
            else:
                skip_non_digital_alerts = True

        nbe_offer = nbe_active_by_store.get(store_key) if nbe_enabled else None
        nbe_qualifying = None
        if (
            nbe_enabled
            and not skip_non_digital_alerts
            and st_alert["valid_model"]
            and st_alert["in_stock"]
            and nbe_offer
            and is_nbe_split_eligible_store(store_key, st_alert["price_egp"])
            and is_offer_accessible_in_alexandria(store_key, str(nbe_offer.get("channel") or ""))
        ):
            nbe_qualifying = choose_nbe_split_tenure(st_alert["price_egp"], nbe_offer["tenures"])

        offer = active_by_store.get(store_key)
        qualifying = None
        if (
            not skip_non_digital_alerts
            and st_alert["valid_model"]
            and st_alert["in_stock"]
            and offer
            and is_offer_accessible_in_alexandria(store_key, str(offer.get("channel") or ""))
        ):
            qualifying = choose_qualifying_tenure(st_alert["price_egp"], offer["tenures"])

        if nbe_qualifying is not None:
            nbe_tenure, nbe_monthly, nbe_cash_down = nbe_qualifying
            nbe_financed = min(round(st_alert["price_egp"]), int(NBE_CREDIT_LIMIT_EGP))
            ed_key_cur = st_alert.get("edition") or ""
            ed_label = EDITION_LABELS.get(ed_key_cur, "Slim Digital 825GB")
            ed_upper = ed_label.upper()
            disc_tag_line = []
            if ed_key_cur == "slim_digital_825gb_2c":
                if is_bundle_steal(st_alert.get("price_egp"), best_digital_price, is_disc=False):
                    disc_tag_line = ["<b>Focus Note:</b> 🔥 2-CONTROLLER STEAL (great value for 2 players!)"]
            elif ed_key_cur == "slim_disc_1tb":
                if is_disc_steal(st_alert.get("price_egp"), best_digital_price):
                    disc_tag_line = ["<b>Focus Note:</b> 🔥 DISC STEAL (within 2,000 EGP of Digital price!)"]
                else:
                    disc_tag_line = ["<b>Focus Note:</b> Secondary Disc option (Digital 825GB is primary focus)"]
            elif ed_key_cur == "slim_disc_1tb_2c":
                if is_bundle_steal(st_alert.get("price_egp"), best_digital_price, is_disc=True):
                    disc_tag_line = ["<b>Focus Note:</b> 🔥 DISC + 2-CONTROLLER STEAL!"]
                else:
                    disc_tag_line = ["<b>Focus Note:</b> Secondary Disc + 2 Controllers option"]
            nbe_alert_key = f"nbe:{store_key}:{int(st_alert['price_egp'])}:{nbe_tenure}"
            if nbe_alert_key != nbe_last_alerted_key:
                nbe_last_alerted_key = nbe_alert_key
                nbe_chan = str(nbe_offer.get("channel") or "")
                nbe_branch_note = (
                    ["4. Branch reminder: NBE lists this offer for branches only — call the store to confirm Alexandria branch stock first."]
                    if ("branch" in nbe_chan.lower() and "online" not in nbe_chan.lower())
                    else []
                )
                pay_step = (
                    f"2. Swipe {nbe_financed:,} EGP on your NBE credit card (0 cash down needed)."
                    if nbe_cash_down <= 0
                    else f"2. Pay {nbe_cash_down:,} EGP cash in Alexandria store + swipe {nbe_financed:,} EGP on NBE credit card."
                )
                nbe_caption = "\n".join(
                    [
                        f"<b>PS5 {html.escape(ed_upper)} IN STOCK + NBE TRIPLE ZERO</b>",
                        *disc_tag_line,
                        f"<b>Store:</b> {html.escape(st_alert['store_name'])}",
                        f"<b>Availability:</b> {html.escape(channel)}",
                        f"<b>Model:</b> {html.escape(st_alert['model'])}",
                        f"<b>Total Price:</b> {st_alert['price_egp']:,.0f} EGP",
                        f"<b>Cash Down Payment (In-Store):</b> {nbe_cash_down:,} EGP",
                        f"<b>On NBE Card:</b> {nbe_financed:,} EGP (fits {int(NBE_CREDIT_LIMIT_EGP):,} EGP limit, 0 upfront fee)",
                        f"<b>NBE Tenure:</b> {nbe_tenure} months (0% Interest, 0% Admin Fee)",
                        f"<b>Monthly Payment:</b> {round(nbe_monthly):,} EGP/month total (~{round(round(nbe_monthly) / 2.0):,} EGP each)",
                        f"<b>Offer Expiry:</b> {nbe_offer['expiry']} ({html.escape(nbe_offer['activation'])})",
                        f"<b>Product URL:</b> {st_alert['url']}",
                        f"<b>NBE Offer URL:</b> {nbe_offer['url']}",
                        "",
                        "<b>Quick Buy Checklist:</b>",
                        f"1. Confirm the box says brand-new PS5 {html.escape(ed_label)} (not old fat model or PS5 Pro).",
                        pay_step,
                        "3. Ask for NBE Ahly Installments (0% interest &amp; 0% admin fee) before paying (or verify via 19623).",
                        *nbe_branch_note,
                    ]
                )
                photo_alerts_to_send.append(
                    {
                        "store_key": store_key,
                        "store_name": st_alert["store_name"],
                        "url": st_alert.get("url") or "",
                        "caption": nbe_caption,
                    }
                )
                alert_summaries.append(
                    f"{st_alert['store_name']} (NBE Option 1) in stock: {nbe_cash_down:,} cash + {nbe_monthly:,.0f}/mo x {nbe_tenure}M"
                )
                perfect_deal_call_items.append(
                    f"{st_alert['store_name']} at {int(st_alert['price_egp'])} pounds, {nbe_cash_down} cash down, NBE {nbe_tenure} months zero fees, {round(nbe_monthly)} pounds per month"
                )
                if not perfect_deal_call_store:
                    perfect_deal_call_store = st_alert["store_name"]
                if not perfect_deal_caller_id:
                    perfect_deal_caller_id = format_sip_deal_caller_id(st_alert["store_name"], st_alert["price_egp"], "NBE", nbe_tenure)
                real_deal_alerted = True

        if qualifying is not None and qnb_enabled:
            tenure, monthly = qualifying
            alert_key = f"{store_key}:{int(st['price_egp'])}:{tenure}"
            if alert_key != last_alerted_key:
                last_alerted_key = alert_key
                full_caption = "\n".join(
                    [
                        "<b>PS5 SLIM DISC 1TB IN STOCK + QNB TRIPLE ZERO (SECONDARY)</b>",
                        f"<b>Store:</b> {html.escape(st['store_name'])}",
                        f"<b>Availability:</b> {html.escape(channel)}",
                        f"<b>Model:</b> {html.escape(st['model'])}",
                        f"<b>Price:</b> {st['price_egp']:,.0f} EGP",
                        f"<b>QNB Tenure:</b> {tenure} months (0% Interest, 0% Admin Fee, 0% Down)",
                        f"<b>Monthly Payment:</b> {monthly:,.2f} EGP/month",
                        f"<b>Credit Limit Needed:</b> ~{round(st['price_egp']):,} EGP (0 upfront fee)",
                        f"<b>Offer Expiry:</b> {offer['expiry']} ({html.escape(offer['activation'])})",
                        f"<b>Product URL:</b> {st['url']}",
                        f"<b>QNB Offer URL:</b> {offer['url']}",
                        "",
                        "<b>Quick Buy Checklist:</b>",
                        "1. Confirm the box says brand-new PS5 Slim Disc (CD) 1TB (not Digital or 825GB).",
                        "2. Pay with your QNB Visa Platinum (QNB First) credit card.",
                        "3. Confirm 0% interest &amp; 0% admin fee at checkout (or send the SMS code to 1177 if required).",
                        *(
                            [
                                "4. Dubai Phone reminder: 18/24M QNB works in branches only (online is 6M max) — call 15254 to confirm Alexandria branch stock first."
                            ]
                            if store_key == "dubai_phone"
                            else (
                                [
                                    "4. Raneen reminder: QNB 18M works in branches only — call 16113 to confirm Alexandria branch stock first."
                                ]
                                if store_key == "raneen"
                                else []
                            )
                        ),
                    ]
                )
                photo_alerts_to_send.append(
                    {
                        "store_key": store_key,
                        "store_name": st["store_name"],
                        "url": st.get("url") or "",
                        "caption": full_caption,
                    }
                )
                alert_summaries.append(
                    f"{st['store_name']} (QNB) in stock at {st['price_egp']:,.0f} EGP ({monthly:,.2f} EGP/mo x {tenure}M)"
                )
                perfect_deal_call_items.append(
                    f"{st['store_name']} at {int(st['price_egp'])} pounds with QNB {tenure} months zero fees, {round(monthly)} pounds per month"
                )
                if not perfect_deal_call_store:
                    perfect_deal_call_store = st["store_name"]
                if not perfect_deal_caller_id:
                    perfect_deal_caller_id = format_sip_deal_caller_id(st["store_name"], st["price_egp"], "QNB", tenure)
                real_deal_alerted = True

        if (
            qualifying is None
            and nbe_qualifying is None
            and st["valid_model"]
            and st["in_stock"]
            and st["price_egp"] is not None
            and store_key in fee_offers_by_store
        ):
            accessible_fee_plans: list[dict[str, Any]] = []
            for f_off in fee_offers_by_store[store_key]:
                if not is_offer_accessible_in_alexandria(store_key, str(f_off.get("channel") or "")):
                    continue
                if f_off["bank"] == PRIMARY_BANK and not is_nbe_split_eligible_store(store_key, st["price_egp"]):
                    continue
                for ft in f_off.get("fee_tenures") or []:
                    accessible_fee_plans.append(
                        {
                            "bank": f_off["bank"],
                            "tenure": ft,
                            "fee_rate": float(f_off["fee_rate"]),
                            "is_triple_zero": False,
                            "label": f_off.get("url") or "",
                        }
                    )
            financed_for_fee = min(float(st["price_egp"]), NBE_CREDIT_LIMIT_EGP)
            fee_hit = choose_under_3k_plan(financed_for_fee, accessible_fee_plans)
            if fee_hit is not None:
                f_bank = fee_hit["bank"]
                f_ten = int(fee_hit["tenure"])
                f_rate = float(fee_hit["fee_rate"])
                f_key = f"fee:{f_bank.lower()}:{store_key}:{int(st['price_egp'])}:{f_ten}:{round(f_rate * 1000)}"
                if f_key not in seen_fee_alert_keys:
                    seen_fee_alert_keys.add(f_key)
                    bd_f = calculate_nbe_split_breakdown(
                        float(st["price_egp"]),
                        f_ten,
                        card_limit_egp=(NBE_CREDIT_LIMIT_EGP if f_bank == PRIMARY_BANK else float(st["price_egp"])),
                        fee_rate=f_rate,
                    )
                    alex_note = STORE_ALEXANDRIA_INFO.get(store_key, {}).get("note", channel)
                    alerts_to_send.append(
                        "\n".join(
                            [
                                f"<b>PARTNER OPTION-1 UNDER-3K PLAN ({html.escape(f_bank)} — {round(f_rate * 100, 1)}% Fee)</b>",
                                f"<b>Store:</b> {html.escape(st['store_name'])} ({html.escape(alex_note)})",
                                f"<b>Model:</b> {html.escape(st['model'])}",
                                f"<b>Cash Price:</b> {st['price_egp']:,.0f} EGP ({bd_f['cash_down_payment_egp']:,} cash down + {bd_f['financed_egp']:,} on card)",
                                f"<b>Plan:</b> {f_ten} months — {bd_f['monthly_total_egp']:,} EGP/mo ({bd_f['monthly_per_person_egp']:,} each) + {bd_f['upfront_fee_egp']:,} EGP Month-1 fee (Total: {bd_f['total_paid_egp']:,} EGP)",
                                f"<b>Product URL:</b> {st['url']}",
                            ]
                        )
                    )
                    alert_summaries.append(
                        f"{st['store_name']} ({f_bank} Option 1 fee plan): {bd_f['cash_down_payment_egp']:,} cash + {bd_f['monthly_total_egp']:,}/mo"
                    )

        if (
            qualifying is None
            and nbe_qualifying is None
            and not skip_non_digital_alerts
            and st_alert["valid_model"]
            and st_alert["in_stock"]
            and st_alert["price_egp"] is not None
            and st_alert["price_egp"] < EARLY_STOCK_MAX_EGP
            and is_offer_accessible_in_alexandria(store_key, "online")
            and (
                not (nbe_enabled and not qnb_enabled)
                or (
                    is_nbe_partner_store(store_key)
                    and classify_nbe_buy_direction(store_key, st_alert["price_egp"]) is not None
                    and (
                        is_digital_edition(st_alert.get("edition"))
                        or (
                            not digital_only_focus
                            and (
                                (st_alert.get("edition") == "slim_disc_1tb" and is_disc_steal(st_alert.get("price_egp"), best_digital_price))
                                or (st_alert.get("edition") == "slim_disc_1tb_2c" and is_bundle_steal(st_alert.get("price_egp"), best_digital_price, is_disc=True))
                            )
                        )
                    )
                )
            )
        ):
            early_key = f"{store_key}:{int(st_alert['price_egp'])}"
            if early_key != early_alerted_key:
                early_alerted_key = early_key
                est_18 = st_alert["price_egp"] / 18.0
                est_24 = st_alert["price_egp"] / 24.0
                bank_tag = (
                    "NBE"
                    if (nbe_enabled and not qnb_enabled)
                    else ("QNB/NBE" if nbe_enabled else "QNB")
                )
                early_ed = st_alert.get("edition") or ""
                early_hdr = (
                    f"<b>EARLY DISC STEAL HEADS-UP (Pending {bank_tag} 18/24M Offer)</b>"
                    if (nbe_enabled and not qnb_enabled and early_ed in ("slim_disc_1tb", "slim_disc_1tb_2c"))
                    else (
                        f"<b>EARLY 2-CONTROLLER BUNDLE HEADS-UP (Pending {bank_tag} 18/24M Offer)</b>"
                        if (nbe_enabled and not qnb_enabled and early_ed == "slim_digital_825gb_2c")
                        else f"<b>EARLY STOCK HEADS-UP (Pending {bank_tag} 18/24M Offer)</b>"
                    )
                )
                alerts_to_send.append(
                    "\n".join(
                        [
                            early_hdr,
                            f"<b>Store:</b> {html.escape(st_alert['store_name'])}",
                            f"<b>Availability:</b> {html.escape(channel)}",
                            f"<b>Model:</b> {html.escape(st_alert['model'])}",
                            f"<b>Price:</b> {st_alert['price_egp']:,.0f} EGP (under 54,000 EGP)",
                            f"<b>If {bank_tag} adds 18M/24M:</b> {est_18:,.0f} EGP/mo (18M) or {est_24:,.0f} EGP/mo (24M)",
                            f"<b>Product URL:</b> {st_alert['url']}",
                        ]
                    )
                )
                alert_summaries.append(
                    f"Early stock at {st_alert['store_name']} ({st_alert['price_egp']:,.0f} EGP, waiting for {bank_tag} 18/24M)"
                )

        current_price = st_alert["price_egp"]
        if (
            not skip_non_digital_alerts
            and st_alert["valid_model"]
            and st_alert["in_stock"]
            and current_price is not None
            and current_price >= 30000
        ):
            if (
                prev_lowest is not None
                and (float(prev_lowest) - float(current_price)) >= PRICE_DROP_THRESHOLD_EGP
                and last_drop_alerted != int(current_price)
            ):
                savings = float(prev_lowest) - float(current_price)
                last_drop_alerted = int(current_price)
                drop_caption = "\n".join(
                    [
                        f"<b>BIG PRICE DROP ALERT (-{savings:,.0f} EGP)</b>",
                        f"<b>Store:</b> {html.escape(st_alert['store_name'])}",
                        f"<b>Availability:</b> {html.escape(channel)}",
                        f"<b>Model:</b> {html.escape(st_alert['model'])}",
                        f"<b>Previous Lowest:</b> {float(prev_lowest):,.0f} EGP",
                        f"<b>New Price:</b> {current_price:,.0f} EGP",
                        f"<b>Product URL:</b> {st_alert['url']}",
                    ]
                )
                photo_alerts_to_send.append(
                    {
                        "store_key": store_key,
                        "store_name": st_alert["store_name"],
                        "url": st_alert.get("url") or "",
                        "caption": drop_caption,
                    }
                )
                alert_summaries.append(
                    f"Price drop at {st_alert['store_name']}: {current_price:,.0f} EGP (-{savings:,.0f} EGP)"
                )
            new_lowest = min(float(prev_lowest), float(current_price)) if prev_lowest is not None else float(current_price)
        else:
            new_lowest = prev_lowest

        state["seen_stock"][store_key] = merge_stock_entry(
            prev_entry=prev_entry,
            st=st,
            new_lowest=new_lowest,
            last_drop_alerted=last_drop_alerted,
            last_alerted_key=last_alerted_key,
            early_alerted_key=early_alerted_key,
            nbe_last_alerted_key=nbe_last_alerted_key,
        )

    state["seen_offers"]["fee_offer_alerted_keys"] = sorted(seen_fee_alert_keys)

    store_failure_warnings = update_store_failure_watchdog(
        state,
        audit_report.get("blocked_stores") or [],
        today_cairo,
        ignore_cloud_blocked=(not args.local),
    )
    if store_failure_warnings:
        alerts_to_send.append(
            "<b>Store Website Check Warning</b>\n"
            + "\n".join(store_failure_warnings)
            + "\nI'll keep retrying automatically and keeping the last confirmed status safe until it loads normally again."
        )

    wa_active = is_whatsapp_configured()
    photo_sent_any = False
    failed_photo_alerts: list[dict[str, str]] = []
    if photo_alerts_to_send:
        if wa_active:
            for idx, pa in enumerate(photo_alerts_to_send):
                if idx > 0:
                    time.sleep(1.5)
                if send_whatsapp_alert(pa["caption"]):
                    photo_sent_any = True
                else:
                    failed_photo_alerts.append(pa)
            if failed_photo_alerts:
                print(f"[WARN] {len(failed_photo_alerts)} photo alert(s) failed on WhatsApp; falling back to Telegram.")
        else:
            failed_photo_alerts = list(photo_alerts_to_send)

    if failed_photo_alerts:
        shot_browser = BrowserFetcher()
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                for idx, pa in enumerate(failed_photo_alerts):
                    shot_path = Path(tmp_dir) / f"proof_{idx}_{pa['store_key']}.png"
                    slow = bool(TARGET_STORES.get(pa["store_key"], {}).get("slow_site"))
                    captured = bool(pa["url"]) and shot_browser.capture_screenshot(pa["url"], shot_path, slow_site=slow)
                    if captured:
                        ok_photo = send_telegram_photo(shot_path, pa["caption"], store_name=pa["store_name"])
                    else:
                        ok_photo = send_telegram_message(pa["caption"])
                    photo_sent_any = photo_sent_any or ok_photo
        finally:
            shot_browser.close()

    if alerts_to_send:
        if wa_active:
            wa_text_sent = 0
            failed_text_alerts: list[str] = []
            for idx, alert_msg in enumerate(alerts_to_send):
                if idx > 0 or photo_alerts_to_send:
                    time.sleep(1.5)
                if send_whatsapp_alert(alert_msg):
                    wa_text_sent += 1
                else:
                    failed_text_alerts.append(alert_msg)
            tg_fallback_sent = False
            if failed_text_alerts:
                print(f"[WARN] {len(failed_text_alerts)} alert(s) failed on WhatsApp; falling back to Telegram.")
                tg_fallback_sent = send_telegram_message("\n\n---\n\n".join(failed_text_alerts))
            if real_deal_alerted:
                state["pending_github_alert"] = True
                state["last_github_alert_summary"] = "; ".join(alert_summaries)
            print(
                f"[ALERT] Triggered {len(alerts_to_send)} alert(s) "
                f"(whatsapp_sent={wa_text_sent}/{len(alerts_to_send)}, telegram_fallback={tg_fallback_sent})."
            )
        else:
            combined = "\n\n---\n\n".join(alerts_to_send)
            sent = send_telegram_message(combined)
            if real_deal_alerted:
                state["pending_github_alert"] = True
                state["last_github_alert_summary"] = "; ".join(alert_summaries)
            print(f"[ALERT] Triggered {len(alerts_to_send)} alert(s) (telegram_sent={sent}).")
    elif photo_alerts_to_send:
        if real_deal_alerted:
            state["pending_github_alert"] = True
            state["last_github_alert_summary"] = "; ".join(alert_summaries)
        print(f"[ALERT] Triggered {len(photo_alerts_to_send)} photo alert(s) (delivered={photo_sent_any}).")
    else:
        print("[INFO] No new qualifying PS5 Slim Disc 1TB stock or December QNB Triple Zero offers found.")

    if perfect_deal_call_items:
        if is_call_alerts_muted(state, now):
            print("[INFO] Deal call alerts muted; skipping phone call.")
        else:
            call_text = (
                "Perfect PlayStation 5 deal found! "
                + ". Also ".join(perfect_deal_call_items)
                + ". Open your Telegram chat now."
            )
            sip_label = (
                perfect_deal_caller_id
                or (f"PS5 DEAL - {perfect_deal_call_store}" if perfect_deal_call_store else "PS5 PERFECT DEAL")
            )
            sip_ok = send_sip_voice_call(
                display_name=sip_label,
                ring_seconds=28,
                max_attempts=3,
                retry_delay_seconds=15,
                spoken_text="Good day, Sir. This is Jarvis. " + call_text,
                interactive_gemini=True,
                state_ref=state,
                system_prompt=build_jarvis_system_prompt(state, deal_context=call_text),
                opening_prompt=(
                    "Greet Sir briefly as J.A.R.V.I.S. (always call him Sir, never Aly) and announce this confirmed "
                    f"PlayStation 5 deal clearly, then ask if he would like more details or the link on Telegram: {call_text}"
                ),
                max_call_seconds=240,
            )
            if not sip_ok:
                send_callmebot_voice_alert(call_text)

    run_health_watchdog(state, stores, now)

    changes = compute_state_changes(prev_state, state, today_cairo)
    state["previous_check_timestamp"] = prev_state.get("last_run_timestamp")
    state["last_changes"] = changes
    state["has_changes_from_previous"] = bool(changes)
    state["last_run_source"] = "laptop" if args.local else "github"
    if args.local:
        state["last_laptop_heartbeat"] = format_utc(now)
    state["last_run_timestamp"] = format_utc(now)
    maybe_send_daily_checkin(state, now, alerts_sent_today=bool(alerts_to_send or photo_alerts_to_send))
    print("[STEP] Saving state.json and sending alerts if needed...")
    save_state(state)
    elapsed_sec = time.monotonic() - run_started_mono
    in_stock_count = sum(1 for v in stores.values() if isinstance(v, dict) and v.get("in_stock"))
    print(
        f"[DONE] source={state['last_run_source']} elapsed={elapsed_sec:.1f}s "
        f"in_stock={in_stock_count}/{len(stores)} qnb_pdfs={len(qnb.get('pdf_hashes') or {})} "
        f"nbe_hashes={len(nbe_data.get('page_hashes') or {})}"
    )
    if args.notify_status:
        send_telegram_message(format_status_message(state, force_full=False, now=now))
    return 0


if __name__ == "__main__":
    sys.exit(main())
