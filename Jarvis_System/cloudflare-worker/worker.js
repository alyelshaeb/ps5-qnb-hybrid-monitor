const STORE_ORDER = [
  ["btech", "B.TECH"],
  ["amazon_eg", "Amazon Egypt"],
  ["noon_eg", "Noon Egypt"],
  ["dubai_phone", "Dubai Phone"],
  ["vodafone_egypt", "Vodafone Egypt"],
  ["2b_egypt", "2B Egypt"],
  ["dream_2000", "Dream 2000"],
  ["raya", "Raya Shop"],
  ["cairo_sales", "Cairo Sales"],
  ["games2egypt", "Games2Egypt"],
  ["games_world_eg", "Games World Egypt"],
  ["elghazawy", "Elghazawy"],
  ["raneen", "Raneen"],
  ["miami_center", "Miami Center"],
  ["carrefour_eg", "Carrefour Egypt"],
  ["el_hoda_tel", "El-Hoda Tel"],
  ["rizkalla", "Rizkalla"],
  ["sharaf_dg", "Sharaf DG Egypt"],
  ["al_sheikh", "Al Sheikh Stores"],
  ["elaraby", "El Araby Group"],
  ["cairo_cart", "Cairo Cart"],
  ["ehab_center", "Ehab Center"],
  ["shamy_stores", "Shamy Stores"],
  ["taha_game_shop", "Taha Game Shop"],
  ["xprs", "XPRS"],
  ["kimo_store", "Kimo Store"],
];

const QNB_DISPLAY_ORDER = [
  ["dubai_phone", "Dubai Phone"],
  ["vodafone_egypt", "Vodafone Egypt"],
  ["2b_egypt", "2B Egypt"],
  ["dream_2000", "Dream 2000"],
  ["btech", "B.TECH"],
  ["amazon_eg", "Amazon Egypt"],
  ["noon_eg", "Noon Egypt"],
  ["raya", "Raya Shop"],
  ["cairo_sales", "Cairo Sales"],
  ["games2egypt", "Games2Egypt"],
  ["games_world_eg", "Games World Egypt"],
  ["elghazawy", "Elghazawy"],
  ["switch_plus", "Switch Plus"],
  ["raneen", "Raneen"],
  ["miami_center", "Miami Center"],
  ["carrefour_eg", "Carrefour Egypt"],
  ["abdelaziz_stores", "Abdelaziz Stores"],
  ["mobilaty", "Mobilaty"],
  ["el_hoda_tel", "El-Hoda Tel"],
  ["rizkalla", "Rizkalla"],
  ["sharaf_dg", "Sharaf DG Egypt"],
  ["al_sheikh", "Al Sheikh Stores"],
  ["elaraby", "El Araby Group"],
  ["cairo_cart", "Cairo Cart"],
  ["ehab_center", "Ehab Center"],
  ["shamy_stores", "Shamy Stores"],
  ["taha_game_shop", "Taha Game Shop"],
  ["xprs", "XPRS"],
  ["kimo_store", "Kimo Store"],
];

const STORE_DEFAULT_URLS = {
  btech: "https://btech.com/en/p/sony-playstation-5-slim-1tb-ssd-with-dualsense-wireless-controller-white",
  amazon_eg: "https://www.amazon.eg/-/en/Sony-PlayStation-SLIM-Disc-Model/dp/B0CKYM15RJ",
  noon_eg: "https://www.noon.com/egypt-en/playstation-5-slim-console-international-version-disc-version-with-controller-new-model-2023/N70022609V/p/?o=fe603ba873644aab",
  dubai_phone: "https://www.dubaiphone.net/en/shop/sony-playstation-5-slim-standard-edition-1tb-with-wireless-controller-(ibs)",
  vodafone_egypt: "https://eshop.vodafone.com.eg/en/prod/play-station-5-slim-edition-console-1-years-official-warranty",
  "2b_egypt": "https://2b.com.eg/en/sony-playstation-5-standard-slim.html",
  dream_2000: "https://dream2000.com/en/products/sony-playstation-5-slim-edition-console-1tb-hard-disk-cd-version",
  raya: "https://www.rayashop.com/en/game-consoles",
  cairo_sales: "https://cairosales.com/en/find?search_query=PlayStation+5&orderby=quantity&orderway=desc",
  games2egypt: "https://www.games2egypt.com/Product/35796/sony-playstation-5-slim-console-disc-edition-1tb-1y-warranty",
  games_world_eg: "https://www.gamesworldegypt.com/devices-accessories/ps/playstation-console/sony-playstation-5-slim-console-(disc-edition)-1tb-ibs-1y-warranty",
  elghazawy: "https://elghazawy.com/en/product/38074270287171/Sony+Playstation+5+PS5+Slim+%2C+1TB+SSD+Storage+%2C+4K+120Hz+TVs+%2C+8K+TVs+%2C+%28+International+Warranty%29+%2C+White+%2C+CFI-2000+A01",
  raneen: "https://www.raneen.com/en/sony-playstation-5-slim-disc-edition-console-with-controller-1tb-ssd-uae-version-cfi-2000-white",
  miami_center: "https://miamicenters.com/product-category/gameconsoles/playstation/",
  carrefour_eg: "https://www.carrefouregypt.com/mafegy/en/v4/search?keyword=playstation%205%20slim",
  el_hoda_tel: "https://elhodatell.com/product/sony-playstation-5-cd-edition-%d8%af%d9%88%d9%84%d9%8a/",
  rizkalla: "https://riz.shop/en/search?q=playstation+5",
  sharaf_dg: "https://egypt.sharafdg.com/product/sony-playstation-5-slim-console-blu-ray-edition-1tp-white/",
  al_sheikh: "https://alsheikhstores.com/products/sony-playstation-5-storage-1tb-with-cd-slim-standard-edition",
  elaraby: "https://www.elarabygroup.com/en/sony-playstation-ps5tm-slim-edition-white-color-cfi-2016",
  cairo_cart: "https://cairocart.com/en/catalogsearch/result/?q=playstation+5",
  ehab_center: "https://ehabcenter.com/ar/product/%D8%B3%D9%88%D9%86%D9%8A-%D8%A8%D9%84%D8%A7%D9%8A%D8%B3%D8%AA%D9%8A%D8%B4%D9%86-5-%D8%A5%D8%B5%D8%AF%D8%A7%D8%B1-%D8%B3%D9%84%D9%8A%D9%85-%D9%85%D8%B9-%D8%B6%D9%85%D8%A7%D9%86-12-%D8%B4%D9%87%D8%B1-i/",
  shamy_stores: "https://shamystores.com/products/ps5-slim-digital-825gb",
  taha_game_shop: "https://tahagame.com/product/playstation-5-slim-console-digital-edition-825gb-3-months-warranty/",
  xprs: "https://myxprs.com/products/sony-playstation-5-slim-digital-edition-1year-warranty",
  kimo_store: "https://kimostore.net/products/sony-playstation-5-console-cfi-2116-slim-edition-1tb-ssd-6-months",
};

const NBE_CREDIT_LIMIT_EGP = 50000;
const PRIMARY_PS5_EDITION = "slim_digital_825gb";
const DISC_STEAL_MAX_DIFF_EGP = 2000;
const BUNDLE_STEAL_MAX_EXTRA_EGP = 3500;

const EDITION_LABELS = {
  slim_disc_1tb: "Slim Disc 1TB",
  slim_digital_825gb: "Slim Digital 825GB",
  slim_digital_825gb_2c: "Slim Digital 825GB + 2 Controllers",
  slim_disc_1tb_2c: "Slim Disc 1TB + 2 Controllers",
};

const NBE_STANDARD_COMMISSION_RATES = [
  [12, 0.1495],
  [18, 0.2083],
  [24, 0.2616],
  [30, 0.31],
  [36, 0.354],
];

const ALEXANDRIA_BRANCH_STORES = new Set([
  "btech",
  "dubai_phone",
  "vodafone_egypt",
  "2b_egypt",
  "dream_2000",
  "raya",
  "cairo_sales",
  "games2egypt",
  "raneen",
  "miami_center",
  "carrefour_eg",
  "rizkalla",
  "elaraby",
  "ehab_center",
  "shamy_stores",
  "taha_game_shop",
  "kimo_store",
]);

const NO_ONLINE_NO_ALEX_STORES = new Set(["el_hoda_tel"]);

const NBE_PARTNER_STORES = new Set([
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
  "el_hoda_tel",
  "xprs",
]);

function classifyNbeDirection(storeKey, price) {
  if (price === null || price === undefined || !Number.isFinite(Number(price)) || Number(price) <= 0) {
    return null;
  }
  if (NO_ONLINE_NO_ALEX_STORES.has(storeKey)) {
    return null;
  }
  if (Number(price) > NBE_CREDIT_LIMIT_EGP) {
    return ALEXANDRIA_BRANCH_STORES.has(storeKey) ? "direction_1_physical_alex" : null;
  }
  return "direction_2_card_only";
}

function isDiscSteal(discPrice, bestDigitalPrice) {
  if (discPrice === null || discPrice === undefined || Number(discPrice) < 30000) {
    return false;
  }
  const refDigital =
    bestDigitalPrice !== null && bestDigitalPrice !== undefined && Number(bestDigitalPrice) >= 30000
      ? Number(bestDigitalPrice)
      : 47899;
  return Number(discPrice) <= refDigital + DISC_STEAL_MAX_DIFF_EGP;
}

function isBundleSteal(bundlePrice, bestDigitalPrice, isDisc = false) {
  if (bundlePrice === null || bundlePrice === undefined || Number(bundlePrice) < 30000) {
    return false;
  }
  const refDigital =
    bestDigitalPrice !== null && bestDigitalPrice !== undefined && Number(bestDigitalPrice) >= 30000
      ? Number(bestDigitalPrice)
      : 47899;
  const maxPrice = refDigital + BUNDLE_STEAL_MAX_EXTRA_EGP + (isDisc ? DISC_STEAL_MAX_DIFF_EGP : 0);
  return Number(bundlePrice) <= maxPrice;
}

function getBestEligibleDigitalPrice(seenStock) {
  const prices = [];
  for (const [storeKey, st] of Object.entries(seenStock || {})) {
    if (!st || typeof st !== "object" || !st.in_stock) continue;
    if (NO_ONLINE_NO_ALEX_STORES.has(storeKey)) continue;
    if (st.models && typeof st.models === "object") {
      const dig = st.models[PRIMARY_PS5_EDITION];
      if (dig?.in_stock && dig?.price_egp != null) {
        const p = Number(dig.price_egp);
        if (Number.isFinite(p) && p >= 30000 && classifyNbeDirection(storeKey, p) !== null) {
          prices.push(p);
        }
      }
    }
    if (st.edition === PRIMARY_PS5_EDITION && st.price_egp != null) {
      const p = Number(st.price_egp);
      if (Number.isFinite(p) && p >= 30000 && classifyNbeDirection(storeKey, p) !== null) {
        prices.push(p);
      }
    }
  }
  return prices.length > 0 ? Math.min(...prices) : null;
}

const INLINE_BUTTONS = {
  inline_keyboard: [
    [
      { text: "Status", callback_data: "cmd_status" },
      { text: "Full Report", callback_data: "cmd_full" },
      { text: "Check Now", callback_data: "cmd_check" },
    ],
  ],
};

const POWER_BUTTONS = {
  inline_keyboard: [
    [
      { text: "🟢 Turn ON", callback_data: "cmd_power_on" },
      { text: "🔴 Turn OFF", callback_data: "cmd_power_off" },
    ],
  ],
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function timingSafeSecretMatch(provided, expected) {
  if (typeof provided !== "string" || typeof expected !== "string" || !provided || !expected) {
    return false;
  }
  const encoder = new TextEncoder();
  const key = await crypto.subtle.generateKey(
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"]
  );
  const expectedMac = await crypto.subtle.sign("HMAC", key, encoder.encode(expected));
  return crypto.subtle.verify("HMAC", key, expectedMac, encoder.encode(provided));
}

async function sendTelegram(env, text, withButtons = false) {
  const payload = {
    chat_id: env.TELEGRAM_CHAT_ID,
    text,
    parse_mode: "HTML",
    disable_web_page_preview: true,
  };
  if (withButtons === true) {
    payload.reply_markup = INLINE_BUTTONS;
  } else if (withButtons && typeof withButtons === "object") {
    payload.reply_markup = withButtons;
  }
  const resp = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return resp.ok;
}

async function answerCallbackQuery(env, callbackQueryId) {
  if (!callbackQueryId) return;
  try {
    await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/answerCallbackQuery`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ callback_query_id: callbackQueryId }),
    });
  } catch {}
}

async function dispatchGitHubWorkflow(
  env,
  { force = false, notifyStatus = false, testCall = false, talkCall = false, morningBriefing = false } = {}
) {
  const resp = await fetch(
    "https://api.github.com/repos/alyelshaeb/ps5-qnb-hybrid-monitor/actions/workflows/ps5_monitor.yml/dispatches",
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "ps5-qnb-monitor-worker",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        ref: "main",
        inputs: {
          force: String(Boolean(force)),
          notify_status: String(Boolean(notifyStatus)),
          test_call: String(Boolean(testCall)),
          talk_call: String(Boolean(talkCall)),
          morning_briefing: String(Boolean(morningBriefing)),
        },
      }),
    }
  );
  return { ok: resp.ok, status: resp.status };
}

async function getSystemPowerState(env) {
  try {
    if (!env.POWER_KV) {
      return { ok: false, isOn: true, state: "no_kv", status: 500 };
    }
    const raw = await env.POWER_KV.get("power");
    const state = raw === "OFF" ? "OFF" : "ON";
    return { ok: true, isOn: state === "ON", state, status: 200 };
  } catch {
    return { ok: false, isOn: true, state: "error", status: 0 };
  }
}

async function setSystemPowerState(env, turnOn) {
  try {
    if (!env.POWER_KV) {
      return { ok: false, status: 500 };
    }
    await env.POWER_KV.put("power", turnOn ? "ON" : "OFF");
    return { ok: true, status: 200 };
  } catch {
    return { ok: false, status: 0 };
  }
}

function formatPowerCard(isOn, note = "") {
  const statusLine = isOn
    ? "<b>Current State:</b> 🟢 <b>ON (Running)</b>"
    : "<b>Current State:</b> 🔴 <b>OFF (Paused)</b>";
  const detailLine = isOn
    ? "All watchers, Jarvis alerts, and online backup checks are active."
    : "All laptop watchers, online backup checks, and automatic alerts are paused.";
  const lines = ["<b>⚡ JARVIS Master Power Switch</b>", statusLine, detailLine];
  if (note) {
    lines.push("", escapeHtml(note));
  }
  lines.push("", "<i>Tap a button below anytime to switch ON or OFF from your phone.</i>");
  return lines.join("\n");
}

async function fetchLiveState(env) {
  const resp = await fetch(
    "https://api.github.com/repos/alyelshaeb/ps5-qnb-hybrid-monitor/contents/state.json?ref=main",
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github.raw+json",
        "User-Agent": "ps5-qnb-monitor-worker",
        "Cache-Control": "no-cache",
      },
    }
  );
  if (!resp.ok) {
    throw new Error(`GitHub state fetch failed with status ${resp.status}`);
  }
  const raw = await resp.text();
  const cleaned = raw.replace(/^\uFEFF/, "");
  return JSON.parse(cleaned);
}

function getTodayCairoDate(nowMs = Date.now()) {
  const cairoDate = new Date(nowMs + 2 * 60 * 60 * 1000);
  return cairoDate.toISOString().slice(0, 10);
}

function formatCairoTimestamp(isoUtc, includeCairoWord = false) {
  if (!isoUtc) return "Unknown";
  const ms = Date.parse(isoUtc);
  if (Number.isNaN(ms)) return "Unknown";
  const cairoDate = new Date(ms + 2 * 60 * 60 * 1000);
  const month = MONTHS[cairoDate.getUTCMonth()];
  const day = cairoDate.getUTCDate();
  let hours = cairoDate.getUTCHours();
  const minutes = String(cairoDate.getUTCMinutes()).padStart(2, "0");
  const ampm = hours >= 12 ? "PM" : "AM";
  hours = hours % 12 || 12;
  const suffix = includeCairoWord ? " Cairo" : "";
  return `${month} ${day}, ${hours}:${minutes} ${ampm}${suffix}`;
}

function formatExpiryShort(expiry) {
  if (!expiry || expiry === "unknown") return "Active";
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(expiry);
  if (!m) return expiry;
  const monthIdx = parseInt(m[2], 10) - 1;
  const dayNum = parseInt(m[3], 10);
  const monthName = MONTHS[monthIdx] || m[2];
  return `${monthName} ${dayNum}`;
}

function parseOfferEntries(entries, todayCairo) {
  const map = new Map();
  if (!Array.isArray(entries)) return map;
  for (const raw of entries) {
    const parts = String(raw || "").split(":");
    if (parts.length < 3) continue;
    const storeKey = parts[0].trim();
    const expiry = parts[1].trim();
    const tenures = parts[2]
      .split(",")
      .map((s) => parseInt(s.trim(), 10))
      .filter((n) => !Number.isNaN(n) && n > 0)
      .sort((a, b) => a - b);
    if (!storeKey || tenures.length === 0) continue;
    if (expiry !== "unknown" && expiry < todayCairo) continue;
    const existing = map.get(storeKey);
    if (!existing || (expiry !== "unknown" && (existing.expiry === "unknown" || expiry > existing.expiry))) {
      map.set(storeKey, { storeKey, expiry, tenures });
    }
  }
  return map;
}

function getActiveQnbMaps(state, todayCairo) {
  const novMap = parseOfferEntries(state?.seen_offers?.qnb_nov_2026_18_24m, todayCairo);
  const decMap = parseOfferEntries(state?.seen_offers?.qnb_dec_2026_18_24m, todayCairo);
  const qualifying = new Map(novMap);
  for (const [k, v] of decMap.entries()) {
    const cur = qualifying.get(k);
    if (!cur || (v.expiry !== "unknown" && (cur.expiry === "unknown" || v.expiry >= cur.expiry))) {
      qualifying.set(k, v);
    }
  }
  const nonQualifying = parseOfferEntries(state?.seen_offers?.qnb_dec_2026_non_qualifying, todayCairo);
  return { qualifying, nonQualifying };
}

function getActiveNbeMaps(state, todayCairo) {
  const qualifying = parseOfferEntries(state?.seen_offers?.nbe_dec_2026_18_24m, todayCairo);
  const nonQualifying = parseOfferEntries(state?.seen_offers?.nbe_dec_2026_non_qualifying, todayCairo);
  for (const k of qualifying.keys()) {
    nonQualifying.delete(k);
  }
  return { qualifying, nonQualifying };
}

function formatShortNoChangeHtml(state) {
  const nbeEnabled = Boolean(state?.nbe_enabled);
  const qnbEnabled = state?.qnb_enabled !== false;
  const lastTimeText = formatCairoTimestamp(state?.last_run_timestamp, false);
  const sourceText = state?.last_run_source === "laptop" ? "Laptop" : "Online Backup";
  const title =
    nbeEnabled && !qnbEnabled
      ? "<b>Current PS5 &amp; NBE Status (Alexandria)</b>"
      : nbeEnabled
      ? "<b>Current PS5 &amp; Bank Status (NBE + QNB)</b>"
      : "<b>Current PS5 &amp; QNB Status</b>";
  return [
    title,
    `<b>Last Checked:</b> ${escapeHtml(lastTimeText)} (${escapeHtml(sourceText)})`,
    "No changes happened from the last update",
  ].join("\n");
}

function formatFullStatusV2Html(state, nowMs = Date.now()) {
  const nbeEnabled = Boolean(state?.nbe_enabled);
  const qnbEnabled = state?.qnb_enabled !== false;
  const limitK = Math.max(1, Math.round(NBE_CREDIT_LIMIT_EGP / 1000));
  const todayCairo = getTodayCairoDate(nowMs);
  const lastTimeText = formatCairoTimestamp(state?.last_run_timestamp, false);
  const sourceText = state?.last_run_source === "laptop" ? "Laptop" : "Online Backup";
  const { qualifying, nonQualifying } = qnbEnabled
    ? getActiveQnbMaps(state, todayCairo)
    : { qualifying: new Map(), nonQualifying: new Map() };
  const nbeMaps = nbeEnabled
    ? getActiveNbeMaps(state, todayCairo)
    : { qualifying: new Map(), nonQualifying: new Map() };

  const headerTitle =
    nbeEnabled && !qnbEnabled
      ? "<b>Current PS5 &amp; NBE Status (Alexandria)</b>"
      : nbeEnabled
      ? "<b>Current PS5 &amp; Bank Status (NBE + QNB)</b>"
      : "<b>Current PS5 &amp; QNB Status</b>";

  const lines = [
    headerTitle,
    `<b>Last Checked:</b> ${escapeHtml(lastTimeText)} (${escapeHtml(sourceText)})`,
    "",
  ];

  if (nbeEnabled) {
    lines.push("<b>Active NBE 12/18/24M Offers Today:</b>");
    let nbeActiveCount = 0;
    for (const [key, label] of QNB_DISPLAY_ORDER) {
      const offer = nbeMaps.qualifying.get(key);
      if (!offer) continue;
      nbeActiveCount += 1;
      const tenuresStr = offer.tenures.join("/");
      const expStr = formatExpiryShort(offer.expiry);
      const untilPart = expStr === "Active" ? "active" : `until ${expStr}`;
      lines.push(`${escapeHtml(label)} (${tenuresStr}M ${escapeHtml(untilPart)})`);
    }
    if (nbeActiveCount === 0) {
      lines.push("None today");
    }
    lines.push("");
  }

  if (qnbEnabled) {
    lines.push("<b>Active QNB 18/24M Offers Today:</b>");
    let activeCount = 0;
    for (const [key, label] of QNB_DISPLAY_ORDER) {
      const offer = qualifying.get(key);
      if (!offer) continue;
      activeCount += 1;
      const tenuresStr = offer.tenures.join("/");
      const expStr = formatExpiryShort(offer.expiry);
      const untilPart = expStr === "Active" ? "active" : `until ${expStr}`;
      lines.push(`${escapeHtml(label)} (${tenuresStr}M ${escapeHtml(untilPart)})`);
    }
    if (activeCount === 0) {
      lines.push("None today");
    }
  }

  lines.push("");
  lines.push("<b>Hourly Check:</b>");

  const stock = state?.seen_stock || {};
  const bestDigitalPrice = nbeEnabled && !qnbEnabled ? getBestEligibleDigitalPrice(stock) : null;
  const matches = [];
  const nbeStdUnder3k = [];
  const nbeDir2Options = [];
  const nbeDir1Options = [];
  const cairoBadgeFmt = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo" });
  const todayBadge = cairoBadgeFmt.format(new Date());
  const cutoffBadge = cairoBadgeFmt.format(new Date(Date.now() - 30 * 86400000));

  for (const [key, label] of STORE_ORDER) {
    const entry = stock[key];
    const inStock = Boolean(entry?.in_stock);
    const price = entry?.price_egp;
    const edKey = entry?.edition;
    const edBadge = inStock && edKey && EDITION_LABELS[edKey] ? ` [${EDITION_LABELS[edKey]}]` : "";
    const stockStr = entry ? (inStock ? `IN STOCK${edBadge}` : "Out of stock") : "Not checked yet";
    const priceStr =
      price !== null && price !== undefined
        ? ` — ${Math.round(Number(price)).toLocaleString("en-US")} EGP`
        : "";
    let alsoStr = "";
    if (inStock && entry?.models && typeof entry.models === "object") {
      const otherBits = [];
      for (const mk of ["slim_digital_825gb", "slim_digital_825gb_2c", "slim_disc_1tb", "slim_disc_1tb_2c"]) {
        if (mk !== edKey && entry.models[mk]?.in_stock && entry.models[mk]?.price_egp != null) {
          const op = Math.round(Number(entry.models[mk].price_egp)).toLocaleString("en-US");
          otherBits.push(`${EDITION_LABELS[mk]}: ${op} EGP`);
        }
      }
      if (otherBits.length > 0) {
        alsoStr = ` (also ${otherBits.join(", ")})`;
      }
    }
    let badgeStr = "";
    if (inStock && price !== null && price !== undefined && Number(price) >= 30000) {
      const rawHist = Array.isArray(state?.price_history?.[key]) ? state.price_history[key] : [];
      const prior = rawHist
        .filter((e) => e && typeof e.date === "string" && e.date >= cutoffBadge && e.date < todayBadge && Number.isFinite(Number(e.price_egp)))
        .sort((a, b) => a.date.localeCompare(b.date));
      if (prior.length > 0) {
        const currP = Math.round(Number(price));
        const min30 = Math.min(...prior.map((e) => Number(e.price_egp)));
        const lastP = Number(prior[prior.length - 1].price_egp);
        if (currP < min30) {
          const dv = Math.max(lastP - currP, min30 - currP);
          badgeStr = dv >= 100 ? ` — Lowest this month (dropped ${dv.toLocaleString("en-US")} EGP!)` : " — Lowest this month!";
        } else if (lastP - currP >= 500) {
          badgeStr = ` — Dropped ${(lastP - currP).toLocaleString("en-US")} EGP`;
        }
      }
    }
    const storeUrl = entry?.url || STORE_DEFAULT_URLS[key] || "";
    const storeHead =
      inStock && storeUrl
        ? `<a href="${escapeHtml(storeUrl)}">${escapeHtml(label)}</a>`
        : escapeHtml(label);

    lines.push(`- <b>${storeHead}:</b> ${stockStr}${escapeHtml(priceStr)}${escapeHtml(alsoStr)}${escapeHtml(badgeStr)}`);

    const qOffer = qnbEnabled ? qualifying.get(key) : null;
    const nqOffer = qnbEnabled ? nonQualifying.get(key) : null;
    let qPart = "QNB: No offer";
    if (qOffer) {
      const tenuresStr = qOffer.tenures.join("/");
      const expStr = formatExpiryShort(qOffer.expiry);
      const qnbNote = expStr === "Active" ? `${tenuresStr}M active` : `${tenuresStr}M active until ${expStr}`;
      qPart = `QNB: ${qnbNote}`;
    } else if (nqOffer) {
      qPart = `QNB: ${nqOffer.tenures.join("/")}M only`;
    }

    if (nbeEnabled) {
      const isPartner = NBE_PARTNER_STORES.has(key);
      const nOffer = nbeMaps.qualifying.get(key);
      const nNqOffer = nbeMaps.nonQualifying.get(key);
      let nPart = qnbEnabled
        ? "NBE: No offer"
        : isPartner
        ? "NBE Partner: No active 0% offer yet"
        : "No NBE store deal (standard card only)";
      if (nOffer) {
        const tenuresStr = nOffer.tenures.join("/");
        const expStr = formatExpiryShort(nOffer.expiry);
        const nbeNote = expStr === "Active" ? `${tenuresStr}M active` : `${tenuresStr}M active until ${expStr}`;
        nPart = qnbEnabled ? `NBE: ${nbeNote}` : `NBE Partner: ${nbeNote}`;
      } else if (nNqOffer) {
        nPart = qnbEnabled ? `NBE: ${nNqOffer.tenures.join("/")}M only` : `NBE Partner: ${nNqOffer.tenures.join("/")}M only`;
      }
      lines.push(
        qnbEnabled
          ? `<i>(${escapeHtml(nPart)} | ${escapeHtml(qPart)})</i>`
          : `<i>(${escapeHtml(nPart)})</i>`
      );

      if (
        inStock &&
        price !== null &&
        price !== undefined &&
        Number(price) >= 30000 &&
        nOffer &&
        (Number(price) <= NBE_CREDIT_LIMIT_EGP || ALEXANDRIA_BRANCH_STORES.has(key))
      ) {
        const numericPrice = Number(price);
        const financed = Math.min(numericPrice, NBE_CREDIT_LIMIT_EGP);
        const cashDown = Math.max(0, Math.round(numericPrice - financed));
        for (const tenure of [24, 18, 12]) {
          if (nOffer.tenures.includes(tenure) && financed / tenure < 3000) {
            const monthlyNum = Math.round(financed / tenure);
            const monthly = monthlyNum.toLocaleString("en-US");
            const eachStr = Math.round(monthlyNum / 2).toLocaleString("en-US");
            const cashStr = cashDown.toLocaleString("en-US");
            const cashPart = cashDown > 0 ? ` + ${escapeHtml(cashStr)} cash` : " (0 cash)";
            const matchText = `${escapeHtml(label)}${escapeHtml(edBadge)} — ${escapeHtml(monthly)} EGP/mo (${escapeHtml(eachStr)} each) on ${limitK}K NBE${cashPart} (${tenure}M)`;
            matches.push(
              storeUrl
                ? `<a href="${escapeHtml(storeUrl)}">${matchText}</a> ✅`
                : `${matchText} ✅`
            );
            break;
          }
        }
      }
      if (!qnbEnabled && inStock) {
        const modelItems = [];
        if (entry?.models && typeof entry.models === "object") {
          for (const mk of ["slim_digital_825gb", "slim_digital_825gb_2c", "slim_disc_1tb", "slim_disc_1tb_2c"]) {
            const mv = entry.models[mk];
            if (mv?.in_stock && mv?.price_egp != null) {
              modelItems.push({ ed: mk, price: Number(mv.price_egp), url: mv.url || storeUrl });
            }
          }
        }
        if (modelItems.length === 0 && price !== null && price !== undefined) {
          modelItems.push({ ed: edKey, price: Number(price), url: storeUrl });
        }
        for (const mItem of modelItems) {
          if (!Number.isFinite(mItem.price) || mItem.price < 30000) continue;
          const direction = classifyNbeDirection(key, mItem.price);
          if (!direction) continue;
          const financed = Math.min(mItem.price, NBE_CREDIT_LIMIT_EGP);
          const cashDown = Math.max(0, Math.round(mItem.price - financed));
          const cashStr = cashDown.toLocaleString("en-US");
          for (const [tenure, feeRate] of NBE_STANDARD_COMMISSION_RATES) {
            const eff = (financed * (1 + feeRate)) / tenure;
            if (eff < 3000) {
              const monthlyNum = Math.round(financed / tenure);
              const monthlyInstStr = monthlyNum.toLocaleString("en-US");
              const eachStr = Math.round(monthlyNum / 2).toLocaleString("en-US");
              const upfrontFeeNum = Math.round(financed * feeRate);
              const upfrontFeeStr = upfrontFeeNum.toLocaleString("en-US");
              const totalPaidStr = Math.round(cashDown + Math.round(financed) + upfrontFeeNum).toLocaleString("en-US");
              const mEdBadge = mItem.ed && EDITION_LABELS[mItem.ed] ? ` [${EDITION_LABELS[mItem.ed]}]` : "";
              const partnerTag = isPartner ? " [NBE Partner]" : " (no NBE store deal)";
              let edRank = 1;
              let discTag = "";
              if (mItem.ed === PRIMARY_PS5_EDITION) {
                edRank = 0;
              } else if (mItem.ed === "slim_digital_825gb_2c") {
                edRank = 0;
                if (isBundleSteal(mItem.price, bestDigitalPrice, false)) {
                  discTag = " 🔥[2-CONTROLLER STEAL!]";
                }
              } else if (mItem.ed === "slim_disc_1tb_2c") {
                if (isBundleSteal(mItem.price, bestDigitalPrice, true)) {
                  edRank = 0;
                  discTag = " 🔥[DISC + 2C STEAL!]";
                } else {
                  edRank = 1;
                  discTag = " (Secondary — Disc)";
                }
              } else {
                const discSteal = mItem.ed === "slim_disc_1tb" && isDiscSteal(mItem.price, bestDigitalPrice);
                edRank = discSteal ? 0 : 1;
                discTag = discSteal
                  ? " 🔥[DISC STEAL!]"
                  : mItem.ed === "slim_disc_1tb"
                  ? " (Secondary — Disc)"
                  : "";
              }
              const optTxtRaw = `${escapeHtml(label)}${escapeHtml(mEdBadge)}${partnerTag}${discTag} — ${escapeHtml(cashStr)} cash + ${limitK}K NBE: ${escapeHtml(monthlyInstStr)}/mo (${escapeHtml(eachStr)} each) x ${tenure}M + ${escapeHtml(upfrontFeeStr)} EGP Month-1 fee = Total ${escapeHtml(totalPaidStr)} EGP`;
              const optTxt = mItem.url ? `<a href="${escapeHtml(mItem.url)}">${optTxtRaw}</a>` : optTxtRaw;
              const entryObj = {
                edRank,
                partnerRank: isPartner ? 0 : 1,
                cashDown,
                price: mItem.price,
                text: optTxt,
              };
              if (direction === "direction_2_card_only") {
                nbeDir2Options.push(entryObj);
              } else {
                nbeDir1Options.push(entryObj);
              }
              break;
            }
          }
        }
      } else if (
        inStock &&
        price !== null &&
        price !== undefined &&
        Number(price) >= 30000 &&
        (Number(price) <= NBE_CREDIT_LIMIT_EGP || ALEXANDRIA_BRANCH_STORES.has(key))
      ) {
        const numericPrice = Number(price);
        const financed = Math.min(numericPrice, NBE_CREDIT_LIMIT_EGP);
        const cashDown = Math.max(0, Math.round(numericPrice - financed));
        const cashStr = cashDown.toLocaleString("en-US");
        for (const [tenure, feeRate] of NBE_STANDARD_COMMISSION_RATES) {
          const eff = (financed * (1 + feeRate)) / tenure;
          if (eff < 3000) {
            const monthlyNum = Math.round(financed / tenure);
            const monthlyInstStr = monthlyNum.toLocaleString("en-US");
            const eachStr = Math.round(monthlyNum / 2).toLocaleString("en-US");
            const upfrontFeeNum = Math.round(financed * feeRate);
            const upfrontFeeStr = upfrontFeeNum.toLocaleString("en-US");
            const totalPaidStr = Math.round(cashDown + Math.round(financed) + upfrontFeeNum).toLocaleString("en-US");
            const stdTxt = `${escapeHtml(label)}${escapeHtml(edBadge)} — ${escapeHtml(cashStr)} cash + ${limitK}K NBE: ${escapeHtml(monthlyInstStr)}/mo (${escapeHtml(eachStr)} each) x ${tenure}M + ${escapeHtml(upfrontFeeStr)} EGP Month-1 fee = Total ${escapeHtml(totalPaidStr)} EGP`;
            nbeStdUnder3k.push([
              cashDown,
              storeUrl ? `<a href="${escapeHtml(storeUrl)}">${stdTxt}</a>` : stdTxt,
            ]);
            break;
          }
        }
      }
    } else if (qnbEnabled) {
      lines.push(`<i>(${escapeHtml(qPart)})</i>`);
    }

    if (qnbEnabled && inStock && price !== null && price !== undefined && Number(price) >= 30000 && qOffer) {
      const numericPrice = Number(price);
      for (const tenure of [24, 18]) {
        if (qOffer.tenures.includes(tenure) && numericPrice / tenure < 3000) {
          const monthly = Math.round(numericPrice / tenure).toLocaleString("en-US");
          const tag = nbeEnabled ? `QNB, ${tenure}M` : `${tenure}M`;
          const matchText = `${escapeHtml(label)}${escapeHtml(edBadge)} — ${escapeHtml(monthly)} EGP/mo (${tag})`;
          matches.push(
            storeUrl
              ? `<a href="${escapeHtml(storeUrl)}">${matchText}</a> ✅`
              : `${matchText} ✅`
          );
          break;
        }
      }
    }
  }

  lines.push("");
  lines.push("<b>Changes Since Previous Check</b>");
  if (state?.previous_check_timestamp) {
    const prevText = formatCairoTimestamp(state.previous_check_timestamp, true);
    lines.push(`<b>(${escapeHtml(prevText)}):</b>`);
  }
  const changes = Array.isArray(state?.last_changes) ? state.last_changes : [];
  if (changes.length > 0) {
    for (const ch of changes) {
      lines.push(`- ${escapeHtml(ch)}`);
    }
  } else {
    lines.push("- No changes happened from the last update");
  }

  lines.push("");
  lines.push("<b>Full Deal Match:</b>");
  if (matches.length > 0) {
    for (const m of matches) {
      lines.push(m);
    }
  } else {
    lines.push("Not yet❌");
  }

  if (nbeEnabled && !qnbEnabled) {
    const sortDir = (a, b) => a.edRank - b.edRank || a.partnerRank - b.partnerRank || a.cashDown - b.cashDown || a.price - b.price;
    nbeDir2Options.sort(sortDir);
    lines.push("");
    lines.push(
      `<b>Direction 2 — ${NBE_CREDIT_LIMIT_EGP.toLocaleString("en-US")} EGP or Less (Full NBE Card, 0 Cash — Online or Alexandria Store):</b>`
    );
    if (nbeDir2Options.length > 0) {
      for (const item of nbeDir2Options.slice(0, 6)) {
        lines.push(`- ${item.text}`);
      }
    } else {
      lines.push("- None in stock under 50,000 EGP right now");
    }

    nbeDir1Options.sort(sortDir);
    lines.push("");
    lines.push(
      `<b>Direction 1 — Over ${NBE_CREDIT_LIMIT_EGP.toLocaleString("en-US")} EGP (${limitK}K NBE Card + Cash Upfront — Physical Alexandria Stores Only):</b>`
    );
    if (nbeDir1Options.length > 0) {
      for (const item of nbeDir1Options.slice(0, 6)) {
        lines.push(`- ${item.text}`);
      }
    } else {
      lines.push("- None in stock above 50,000 EGP at Alexandria branches right now");
    }
  } else if (nbeEnabled && nbeStdUnder3k.length > 0) {
    nbeStdUnder3k.sort((a, b) => a[0] - b[0]);
    lines.push("");
    lines.push(`<b>Under 3,000 EGP/mo Options (NBE ${limitK}K Card + Cash in Alexandria):</b>`);
    for (const [, stdTxt] of nbeStdUnder3k.slice(0, 5)) {
      lines.push(`- ${stdTxt}`);
    }
  }

  const extraPromos = Array.isArray(state?.seen_offers?.extra_egypt_promos)
    ? state.seen_offers.extra_egypt_promos
    : [];
  if (extraPromos.length > 0) {
    lines.push("");
    lines.push("<b>Extra Egypt Promos (ValU / Sympl / Contact / Cashback):</b>");
    for (const ep of extraPromos.slice(0, 5)) {
      if (ep && typeof ep === "object") {
        lines.push(`- <b>${escapeHtml(ep.provider || "Promo")}:</b> ${escapeHtml(ep.title || "")}`);
      }
    }
  }

  if (state?.last_audit?.phase2_passed === true) {
    const storeLabels = Object.fromEntries(STORE_ORDER);
    const blockedKeys = Array.isArray(state.last_audit.blocked_stores)
      ? state.last_audit.blocked_stores.filter(Boolean)
      : [];
    lines.push("");
    if (blockedKeys.length > 0) {
      const blockedNames = blockedKeys.map((k) => storeLabels[k] || k);
      lines.push(
        `<i>Double-checked by Phase 2 (online blocked: ${escapeHtml(blockedNames.join(", "))} — kept last confirmed status)</i>`
      );
    } else {
      lines.push("<i>Double-checked by Phase 2 (all 26 stores verified)</i>");
    }
  }

  return lines.join("\n");
}

function formatStatusV2Auto(state, nowMs = Date.now()) {
  if (state?.has_changes_from_previous === false && state?.previous_check_timestamp) {
    return formatShortNoChangeHtml(state);
  }
  return formatFullStatusV2Html(state, nowMs);
}

async function handleTelegramCommand(env, cmd) {
  if (cmd === "power" || cmd === "/power") {
    const pwr = await getSystemPowerState(env);
    await sendTelegram(env, formatPowerCard(pwr.isOn), POWER_BUTTONS);
    return;
  }

  if (cmd === "power_on" || cmd === "on" || cmd === "/on" || cmd === "resume" || cmd === "/resume") {
    const res = await setSystemPowerState(env, true);
    if (res.ok) {
      await sendTelegram(
        env,
        formatPowerCard(true, "Turned ON! Laptop checks and online backup will resume on schedule (you can also tap Check Now for an instant scan)."),
        POWER_BUTTONS
      );
    } else {
      await sendTelegram(env, `Sorry, could not turn systems ON right now (code ${res.status}).`, POWER_BUTTONS);
    }
    return;
  }

  if (cmd === "power_off" || cmd === "off" || cmd === "/off" || cmd === "pause" || cmd === "/pause") {
    const res = await setSystemPowerState(env, false);
    if (res.ok) {
      await sendTelegram(
        env,
        formatPowerCard(false, "Turned OFF! Everything on your laptop and online backup is now paused until you tap Turn ON."),
        POWER_BUTTONS
      );
    } else {
      await sendTelegram(env, `Sorry, could not turn systems OFF right now (code ${res.status}).`, POWER_BUTTONS);
    }
    return;
  }

  if (cmd === "status" || cmd === "/status") {
    try {
      const [state, pwr] = await Promise.all([fetchLiveState(env), getSystemPowerState(env)]);
      const statusHtml = formatStatusV2Auto(state, Date.now());
      const prefix =
        pwr.ok && !pwr.isOn
          ? "<i>⏸ System is currently PAUSED (OFF). Tap /power anytime to turn it back ON.</i>\n\n"
          : "";
      await sendTelegram(env, prefix + statusHtml);
    } catch (err) {
      console.log(JSON.stringify({ event: "status_fetch_error", error: String(err) }));
      await sendTelegram(
        env,
        "Could not read the latest saved report right now. Please try again in a few seconds."
      );
    }
    return;
  }

  if (cmd === "full" || cmd === "/full") {
    try {
      const state = await fetchLiveState(env);
      await sendTelegram(env, formatFullStatusV2Html(state, Date.now()));
    } catch (err) {
      console.log(JSON.stringify({ event: "full_fetch_error", error: String(err) }));
      await sendTelegram(
        env,
        "Could not read the latest saved report right now. Please try again in a few seconds."
      );
    }
    return;
  }

  if (cmd === "check" || cmd === "/check") {
    await sendTelegram(
      env,
      "Got it! Starting a fresh online check of all 26 stores and bank offers right now — I'll message you back as soon as it finishes (usually 2–4 minutes)."
    );
    const res = await dispatchGitHubWorkflow(env, { force: true, notifyStatus: true });
    if (!res.ok) {
      console.log(JSON.stringify({ event: "manual_dispatch_failed", status: res.status }));
      await sendTelegram(
        env,
        `Sorry, I could not start the online check right now (code ${res.status}). Please try again in a minute.`
      );
    }
    return;
  }

  if (cmd === "talk" || cmd === "/talk") {
    await sendTelegram(
      env,
      "Calling your iPhone now so you can talk live with Jarvis — answer in about 15–20 seconds!"
    );
    const res = await dispatchGitHubWorkflow(env, { talkCall: true });
    if (!res.ok) {
      console.log(JSON.stringify({ event: "manual_talk_dispatch_failed", status: res.status }));
      await sendTelegram(
        env,
        `Sorry, I could not start the live talk call right now (code ${res.status}). Please try again in a minute.`
      );
    }
    return;
  }

  if (cmd === "testcall" || cmd === "/testcall") {
    await sendTelegram(
      env,
      "Dialing your iPhone from the online backup right now — your phone should ring in about 15–20 seconds!"
    );
    const res = await dispatchGitHubWorkflow(env, { force: false, notifyStatus: false, testCall: true });
    if (!res.ok) {
      console.log(JSON.stringify({ event: "manual_testcall_dispatch_failed", status: res.status }));
      await sendTelegram(
        env,
        `Sorry, I could not start the test call right now (code ${res.status}). Please try again in a minute.`
      );
    }
    return;
  }

  if (cmd === "help" || cmd === "/help" || cmd === "/start") {
    await sendTelegram(
      env,
      [
        "<b>PS5 &amp; NBE Watcher Commands</b>",
        "- Send <b>/power</b> for the 1-tap ON / OFF switch.",
        "- Send <b>/talk</b> to start a live two-way voice conversation with Jarvis.",
        "- Send <b>/status</b> for the latest update (short summary if nothing changed).",
        "- Send <b>/full</b> for the full store-by-store table anytime.",
        "- Send <b>/check</b> to run a fresh live check right now.",
        "- Send <b>/testcall</b> to ring your iPhone anytime to test the alarm.",
        "- Send <b>/help</b> to see this menu.",
      ].join("\n")
    );
  }
}

const WA_AI_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast";
const WA_HISTORY_KEY = "wa_history:main";
const WA_HISTORY_MAX_ITEMS = 12;

function normalizePhoneDigits(value) {
  return String(value || "").replace(/\D/g, "");
}

function htmlToWhatsAppText(html) {
  return String(html || "")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<a\s+[^>]*href=["']([^"']+)["'][^>]*>([\s\S]*?)<\/a>/gi, (_, href, label) => {
      const cleanLabel = String(label || "").replace(/<[^>]+>/g, "").trim();
      const cleanHref = String(href || "").trim();
      return cleanHref ? `${cleanLabel} (${cleanHref})` : cleanLabel;
    })
    .replace(/<\s*(?:b|strong)\s*>/gi, "*")
    .replace(/<\s*\/\s*(?:b|strong)\s*>/gi, "*")
    .replace(/<\s*(?:i|em)\s*>/gi, "_")
    .replace(/<\s*\/\s*(?:i|em)\s*>/gi, "_")
    .replace(/<[^>]+>/g, "")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/g, " ")
    .replace(/\r\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function splitWhatsAppChunks(text, maxLen = 3800) {
  const clean = String(text || "").trim();
  if (!clean) return [];
  if (clean.length <= maxLen) return [clean];
  const chunks = [];
  let remaining = clean;
  while (remaining.length > maxLen) {
    let splitAt = remaining.lastIndexOf("\n", maxLen);
    if (splitAt < Math.floor(maxLen * 0.4)) {
      splitAt = remaining.lastIndexOf(" ", maxLen);
    }
    if (splitAt < 1) {
      splitAt = maxLen;
    }
    chunks.push(remaining.slice(0, splitAt).trim());
    remaining = remaining.slice(splitAt).trim();
  }
  if (remaining) {
    chunks.push(remaining);
  }
  return chunks.filter(Boolean);
}

async function logWhatsAppOutgoingMessage(env, wamid, text) {
  if (!env.POWER_KV || !text) return;
  const clean = String(text).trim().slice(0, 1000);
  if (!clean) return;
  const payload = JSON.stringify({ text: clean, ts: new Date().toISOString() });
  try {
    if (wamid) {
      await env.POWER_KV.put(`wa_alert:${String(wamid).trim()}`, payload, { expirationTtl: 604800 });
    }
    await env.POWER_KV.put("wa_last_alert", payload, { expirationTtl: 604800 });
  } catch {}
}

async function sendWhatsAppText(env, text) {
  const token = String(env.META_WA_TOKEN || "").trim();
  const phoneId = String(env.META_WA_PHONE_NUMBER_ID || "").trim();
  const toDigits = normalizePhoneDigits(env.META_WA_TO || "");
  const ver = String(env.META_WA_API_VERSION || "v22.0").trim();
  if (!token || !phoneId || !toDigits) {
    console.log(JSON.stringify({ event: "wa_send_missing_config" }));
    return false;
  }
  const chunks = splitWhatsAppChunks(text, 3800);
  if (chunks.length === 0) return false;
  let allOk = true;
  for (const chunk of chunks) {
    try {
      const resp = await fetch(`https://graph.facebook.com/${ver}/${phoneId}/messages`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          messaging_product: "whatsapp",
          recipient_type: "individual",
          to: toDigits,
          type: "text",
          text: {
            preview_url: false,
            body: chunk,
          },
        }),
      });
      if (!resp.ok) {
        allOk = false;
        console.log(JSON.stringify({ event: "wa_send_failed", status: resp.status }));
      } else {
        const data = await resp.json().catch(() => null);
        const wamid = data?.messages?.[0]?.id || "";
        await logWhatsAppOutgoingMessage(env, wamid, chunk);
      }
    } catch (err) {
      allOk = false;
      console.log(JSON.stringify({ event: "wa_send_error", error: String(err) }));
    }
  }
  return allOk;
}

async function markWhatsAppRead(env, messageId) {
  const token = String(env.META_WA_TOKEN || "").trim();
  const phoneId = String(env.META_WA_PHONE_NUMBER_ID || "").trim();
  const ver = String(env.META_WA_API_VERSION || "v22.0").trim();
  if (!token || !phoneId || !messageId) return;
  try {
    await fetch(`https://graph.facebook.com/${ver}/${phoneId}/messages`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        messaging_product: "whatsapp",
        status: "read",
        message_id: String(messageId),
      }),
    });
  } catch {}
}

async function verifyMetaHubSignature(rawBody, signatureHeader, appSecret) {
  if (!signatureHeader || !appSecret) return false;
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    encoder.encode(appSecret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = await crypto.subtle.sign("HMAC", key, encoder.encode(rawBody));
  const hex = Array.from(new Uint8Array(sig))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
  return timingSafeSecretMatch(String(signatureHeader).trim(), `sha256=${hex}`);
}

function buildWhatsAppAiContext(state, pwr, nowMs = Date.now()) {
  const todayCairo = getTodayCairoDate(nowMs);
  const nowCairo = formatCairoTimestamp(new Date(nowMs).toISOString(), true);
  const lines = [
    `Current Cairo time: ${nowCairo}`,
    `Watcher power state: ${pwr?.isOn === false ? "OFF (Paused)" : "ON (Running)"}`,
  ];
  if (!state) {
    lines.push("Live store snapshot: temporarily unavailable.");
    return lines.join("\n");
  }
  const lastChecked = formatCairoTimestamp(state?.last_run_timestamp, true);
  const sourceText = state?.last_run_source === "laptop" ? "Laptop" : "Online Backup";
  lines.push(`Last checked: ${lastChecked} (${sourceText})`);

  const labels = Object.fromEntries(STORE_ORDER);
  const inStockRows = [];
  for (const [key, entry] of Object.entries(state?.seen_stock || {})) {
    if (!entry || !entry.in_stock || entry.price_egp == null) continue;
    const price = Math.round(Number(entry.price_egp));
    if (!Number.isFinite(price) || price <= 0) continue;
    const edLabel = EDITION_LABELS[entry.edition] || entry.edition || "";
    const altParts = [];
    if (entry.models && typeof entry.models === "object") {
      for (const [mk, mv] of Object.entries(entry.models)) {
        if (mk !== entry.edition && mv?.in_stock && mv?.price_egp != null) {
          altParts.push(`${EDITION_LABELS[mk] || mk}: ${Math.round(Number(mv.price_egp)).toLocaleString("en-US")} EGP`);
        }
      }
    }
    const altStr = altParts.length > 0 ? ` (also ${altParts.join(", ")})` : "";
    const alexTag = ALEXANDRIA_BRANCH_STORES.has(key) ? " [Alexandria branch]" : " [Online]";
    inStockRows.push({
      price,
      line: `- ${labels[key] || key}: ${price.toLocaleString("en-US")} EGP${edLabel ? ` [${edLabel}]` : ""}${alexTag}${altStr}`,
    });
  }
  inStockRows.sort((a, b) => a.price - b.price);
  lines.push("In-stock PS5 stores (cheapest first):");
  if (inStockRows.length > 0) {
    for (const row of inStockRows) {
      lines.push(row.line);
    }
  } else {
    lines.push("- None in stock in the latest saved check.");
  }

  const nbeMaps = getActiveNbeMaps(state, todayCairo);
  const activeNbe = [];
  for (const [key, label] of QNB_DISPLAY_ORDER) {
    const offer = nbeMaps.qualifying.get(key);
    if (!offer) continue;
    const expStr = formatExpiryShort(offer.expiry);
    activeNbe.push(`${label} (${offer.tenures.join("/")} months${expStr === "Active" ? "" : ` until ${expStr}`})`);
  }
  lines.push("Active National Bank of Egypt offers:");
  lines.push(activeNbe.length > 0 ? activeNbe.join("; ") : "None listed in the latest saved check.");

  const changes = Array.isArray(state?.last_changes) ? state.last_changes : [];
  if (changes.length > 0) {
    lines.push("Recent changes from previous check:");
    for (const ch of changes.slice(0, 6)) {
      lines.push(`- ${ch}`);
    }
  }
  return lines.join("\n");
}

const WA_MISSIONS_KEY = "shopping_list:v1";
const WA_MISSIONS_STATE_KEY = "missions_state:v1";
const WA_HISTORY_LEDGER_KEY = "price_history:v1";
const MAX_MISSIONS = 15;

const STORE_LABELS_WA = {
  compumarts: "CompuMarts Egypt",
  xprs: "XPRS",
  shamy_stores: "Shamy Stores",
  kimo_store: "Kimo Store",
  elbadr: "El Badr Group",
  elnekhely: "El Nekhely Technology",
  maximum: "Maximum Hardware",
  ehab_center: "Ehab Center",
  miami_center: "Miami Center",
  taha_game_shop: "Taha Game Shop",
  "2b_egypt": "2B Egypt",
  raneen: "Raneen",
  dubai_phone: "Dubai Phone",
  amazon_eg: "Amazon Egypt",
  btech: "B.TECH",
  noon_eg: "Noon Egypt",
  c4storeeg: "C4 Store",
  breakers: "Breakers' Store",
  shikogamestore: "Shiko Game Store",
  playpack: "Play Pack Store",
};

const CATEGORY_META_WA = {
  digital_games: {
    label: "Digital Games",
    stores: ["c4storeeg", "breakers", "shikogamestore", "playpack"],
    keywords: [
      "gta", "fc 26", "fc 27", "fifa", "primary account", "digital game", "psn",
      "call of duty", "spider-man", "god of war", "elden ring", "red dead",
      "جاتا", "برايمري",
    ],
  },
  laptops_pc: {
    label: "Laptops & PC",
    stores: ["compumarts", "elbadr", "elnekhely", "maximum", "2b_egypt", "xprs", "amazon_eg"],
    keywords: [
      "laptop", "macbook", "notebook", "legion", "ideapad", "thinkpad", "victus",
      "tuf", "rog", "pavilion", "zenbook", "vivobook", "inspiron", "xps", "latitude",
      "acer", "msi", "gpu", "rtx", "rx ", "cpu", "ryzen", "intel", "monitor", "ssd",
      "nvme", "ram", "motherboard", "pc", "لابتوب", "لاب توب", "كمبيوتر", "شاشة كمبيوتر",
    ],
  },
  phones_tablets: {
    label: "Phones & Tablets",
    stores: ["xprs", "2b_egypt", "ehab_center", "miami_center", "kimo_store", "amazon_eg"],
    keywords: [
      "iphone", "samsung", "galaxy", "s24", "s25", "s26", "xiaomi", "redmi", "poco",
      "oppo", "realme", "pixel", "ipad", "tablet", "apple watch", "smart watch",
      "phone", "mobile", "موبايل", "تليفون", "ايفون", "تابلت",
    ],
  },
  gaming_consoles: {
    label: "Gaming & Consoles",
    stores: ["xprs", "shamy_stores", "taha_game_shop", "kimo_store", "miami_center", "2b_egypt"],
    keywords: [
      "ps5", "ps4", "playstation", "xbox", "nintendo", "switch", "dualsense",
      "controller", "steam deck", "rog ally", "psvr", "بلايستيشن", "دراع",
    ],
  },
  tv_appliances: {
    label: "TVs & Home Appliances",
    stores: ["ehab_center", "2b_egypt", "xprs", "miami_center", "amazon_eg"],
    keywords: [
      "tv", "oled", "qled", "smart tv", "fridge", "refrigerator", "freezer",
      "washing machine", "washer", "dryer", "air conditioner", "ac ", "microwave",
      "oven", "vacuum", "air fryer", "coffee", "espresso", "تلفزيون", "شاشة",
      "ثلاجة", "غسالة", "تكييف", "مكنسة",
    ],
  },
  audio_accessories: {
    label: "Audio & Accessories",
    stores: ["xprs", "2b_egypt", "compumarts", "elbadr", "ehab_center", "kimo_store", "amazon_eg"],
    keywords: [
      "airpods", "headphones", "earbuds", "sony wh", "bose", "jbl", "speaker",
      "soundbar", "powerbank", "charger", "router", "camera", "gopro",
      "سماعة", "سماعات", "سبيكر",
    ],
  },
  general: {
    label: "General Electronics",
    stores: ["xprs", "2b_egypt", "ehab_center", "compumarts", "miami_center", "amazon_eg"],
    keywords: [],
  },
};

const CATEGORY_ORDER_WA = [
  "digital_games",
  "audio_accessories",
  "laptops_pc",
  "phones_tablets",
  "gaming_consoles",
  "tv_appliances",
];

function classifyCategoryWa(name, notes = "", queries = []) {
  const qText = Array.isArray(queries) ? queries.join(" ") : String(queries || "");
  const hay = ` ${name || ""} ${qText} ${notes || ""} `.toLowerCase();
  for (const key of CATEGORY_ORDER_WA) {
    const meta = CATEGORY_META_WA[key];
    for (const kw of meta.keywords) {
      const k = String(kw).toLowerCase();
      if (k.length <= 3 && /^[a-z0-9 ]+$/.test(k)) {
        const re = new RegExp(`(?<![a-z0-9])${k.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![a-z0-9])`);
        if (re.test(hay)) return { key, ...meta };
      } else if (hay.includes(k)) {
        return { key, ...meta };
      }
    }
  }
  return { key: "general", ...CATEGORY_META_WA.general };
}

function storeNamesListWa(storeKeys) {
  return (Array.isArray(storeKeys) ? storeKeys : []).map((k) => STORE_LABELS_WA[k] || k).join(", ");
}

function recomputeMissionHistoryWa(entry) {
  const dailyRaw = Array.isArray(entry?.daily) ? entry.daily : [];
  const byDate = {};
  for (const row of dailyRaw) {
    if (!row || !row.date || row.best_egp == null) continue;
    const p = Math.round(Number(row.best_egp));
    if (!Number.isFinite(p) || p <= 0) continue;
    const d = String(row.date);
    if (!byDate[d] || p < byDate[d].best_egp) {
      byDate[d] = {
        date: d,
        best_egp: p,
        store: String(row.store || byDate[d]?.store || ""),
        median_egp: row.median_egp != null ? Math.round(Number(row.median_egp)) : p,
        store_count: Number(row.store_count || 1),
      };
    }
  }
  const daily = Object.keys(byDate).sort().slice(-730).map((d) => byDate[d]);
  const out = { daily, by_store: entry?.by_store && typeof entry.by_store === "object" ? entry.by_store : {} };
  if (daily.length > 0) {
    const first = daily[0];
    let low = first;
    let high = first;
    for (const r of daily) {
      if (r.best_egp < low.best_egp) low = r;
      if (r.best_egp > high.best_egp) high = r;
    }
    out.started_date = first.date;
    out.started_price_egp = first.best_egp;
    out.started_store = first.store || "";
    out.lowest_ever_egp = low.best_egp;
    out.lowest_ever_date = low.date;
    out.lowest_ever_store = low.store || "";
    out.highest_ever_egp = high.best_egp;
    out.highest_ever_date = high.date;
    out.highest_ever_store = high.store || "";
  }
  return out;
}

async function getPriceHistory(env) {
  try {
    if (env.POWER_KV) {
      const cached = await env.POWER_KV.get(WA_HISTORY_LEDGER_KEY, "json");
      if (cached && typeof cached.missions === "object" && cached.missions !== null) {
        return cached;
      }
    }
  } catch {}
  try {
    const ghHist = await fetchGitHubJson(env, "price_history.json");
    if (ghHist && typeof ghHist.missions === "object" && ghHist.missions !== null) {
      if (env.POWER_KV) {
        await env.POWER_KV.put(WA_HISTORY_LEDGER_KEY, JSON.stringify(ghHist));
      }
      return ghHist;
    }
  } catch {}
  return { updated_at: new Date().toISOString(), missions: {} };
}

async function mergePriceHistory(env, incomingObj) {
  const current = await getPriceHistory(env);
  const curMap = current.missions || {};
  const incMap = incomingObj && typeof incomingObj.missions === "object" ? incomingObj.missions : {};
  const outMap = {};
  const allKeys = new Set([...Object.keys(curMap), ...Object.keys(incMap)]);
  for (const mid of allKeys) {
    const le = curMap[mid] && typeof curMap[mid] === "object" ? curMap[mid] : {};
    const re = incMap[mid] && typeof incMap[mid] === "object" ? incMap[mid] : {};
    const daily = [...(Array.isArray(le.daily) ? le.daily : []), ...(Array.isArray(re.daily) ? re.daily : [])];
    const byStore = {};
    const lb = le.by_store && typeof le.by_store === "object" ? le.by_store : {};
    const rb = re.by_store && typeof re.by_store === "object" ? re.by_store : {};
    for (const sk of new Set([...Object.keys(lb), ...Object.keys(rb)])) {
      const ls = lb[sk];
      const rs = rb[sk];
      if (ls && !rs) byStore[sk] = ls;
      else if (rs && !ls) byStore[sk] = rs;
      else if (ls && rs) {
        const firstSrc = String(ls.first_date || "9999") <= String(rs.first_date || "9999") ? ls : rs;
        const lastSrc = String(ls.last_date || "") >= String(rs.last_date || "") ? ls : rs;
        const mins = [ls.min_egp, rs.min_egp].filter((x) => x != null).map(Number);
        const maxs = [ls.max_egp, rs.max_egp].filter((x) => x != null).map(Number);
        byStore[sk] = {
          name: ls.name || rs.name || STORE_LABELS_WA[sk] || sk,
          first_date: firstSrc.first_date || "",
          first_egp: firstSrc.first_egp,
          last_date: lastSrc.last_date || "",
          last_egp: lastSrc.last_egp,
          min_egp: mins.length ? Math.min(...mins) : null,
          max_egp: maxs.length ? Math.max(...maxs) : null,
        };
      }
    }
    outMap[mid] = recomputeMissionHistoryWa({ daily, by_store: byStore });
  }
  const out = { updated_at: new Date().toISOString(), missions: outMap };
  if (env.POWER_KV) {
    await env.POWER_KV.put(WA_HISTORY_LEDGER_KEY, JSON.stringify(out));
  }
  return out;
}

function summarizeHistoryEntryWa(entry) {
  const daily = Array.isArray(entry?.daily) ? entry.daily : [];
  if (daily.length === 0) return null;
  const first = daily[0];
  const latest = daily[daily.length - 1];
  const delta = Math.round(Number(latest.best_egp)) - Math.round(Number(first.best_egp));
  const pct = Number(first.best_egp) > 0 ? ((delta / Number(first.best_egp)) * 100).toFixed(1) : "0.0";
  const storeDeltas = [];
  for (const [sk, s] of Object.entries(entry.by_store || {})) {
    if (!s || s.first_egp == null || s.last_egp == null || s.first_date === s.last_date) continue;
    storeDeltas.push({
      name: s.name || STORE_LABELS_WA[sk] || sk,
      first: Math.round(Number(s.first_egp)),
      last: Math.round(Number(s.last_egp)),
      diff: Math.round(Number(s.last_egp)) - Math.round(Number(s.first_egp)),
    });
  }
  storeDeltas.sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff));
  return {
    days: daily.length,
    startDate: first.date,
    startPrice: Math.round(Number(first.best_egp)),
    startStore: first.store || "",
    latestDate: latest.date,
    latestPrice: Math.round(Number(latest.best_egp)),
    latestStore: latest.store || "",
    delta,
    pct,
    lowPrice: entry.lowest_ever_egp,
    lowDate: entry.lowest_ever_date,
    lowStore: entry.lowest_ever_store,
    highPrice: entry.highest_ever_egp,
    highDate: entry.highest_ever_date,
    highStore: entry.highest_ever_store,
    storeDeltas: storeDeltas.slice(0, 5),
  };
}

function formatPriceHistoryWhatsApp(listObj, historyObj, targetNeedle = null) {
  const missions = sortMissionsWa(listObj?.missions || []);
  const targets = targetNeedle
    ? [findMissionWa(missions, targetNeedle)].filter(Boolean)
    : missions;
  if (targets.length === 0) {
    return "I couldn't find that item on your shopping list — send *list* to check the names.";
  }
  const lines = ["*Price History & Trends*", ""];
  for (const m of targets) {
    const sum = summarizeHistoryEntryWa((historyObj?.missions || {})[m.id]);
    if (!sum) {
      lines.push(`*${m.name}*: Tracking just started — no older prices saved yet.`);
      lines.push("");
      continue;
    }
    const sign = sum.delta > 0 ? "+" : "";
    const arrow = sum.delta > 0 ? "📈" : sum.delta < 0 ? "📉" : "➡️";
    lines.push(`*${m.name}* (${sum.days} day${sum.days === 1 ? "" : "s"} tracked)`);
    lines.push(`• Started (${sum.startDate}): ${sum.startPrice.toLocaleString("en-US")} EGP${sum.startStore ? ` (${sum.startStore})` : ""}`);
    lines.push(`• Latest (${sum.latestDate}): ${sum.latestPrice.toLocaleString("en-US")} EGP${sum.latestStore ? ` (${sum.latestStore})` : ""}`);
    lines.push(`• Change: ${arrow} *${sign}${sum.delta.toLocaleString("en-US")} EGP (${sign}${sum.pct}%)*`);
    if (sum.lowPrice != null) {
      lines.push(`• Lowest ever: ${Number(sum.lowPrice).toLocaleString("en-US")} EGP (${sum.lowDate}${sum.lowStore ? `, ${sum.lowStore}` : ""})`);
    }
    if (sum.highPrice != null && sum.highPrice !== sum.lowPrice) {
      lines.push(`• Highest ever: ${Number(sum.highPrice).toLocaleString("en-US")} EGP (${sum.highDate}${sum.highStore ? `, ${sum.highStore}` : ""})`);
    }
    if (sum.storeDeltas.length > 0) {
      lines.push("• Biggest store moves:");
      for (const sd of sum.storeDeltas) {
        const ds = sd.diff > 0 ? "+" : "";
        lines.push(`  - ${sd.name}: ${sd.first.toLocaleString("en-US")} → ${sd.last.toLocaleString("en-US")} EGP (${ds}${sd.diff.toLocaleString("en-US")})`);
      }
    }
    lines.push("");
  }
  lines.push("You can also ask me naturally like: *How much did the PS5 go up since we started?*");
  return lines.join("\n").trim();
}

const PRIORITY_META_WA = {
  high: { label: "High", emoji: "🔴", interval_minutes: 60, short: "1h", allow_voice_call: true, rank: 1 },
  medium: { label: "Medium", emoji: "🟡", interval_minutes: 240, short: "4h", allow_voice_call: false, rank: 2 },
  low: { label: "Low", emoji: "🟢", interval_minutes: 720, short: "12h", allow_voice_call: false, rank: 3 },
};

function normalizePriorityWa(raw) {
  const s = String(raw || "").trim().toLowerCase();
  if (["high", "h", "urgent", "top", "1", "عالي", "عالية"].includes(s)) return "high";
  if (["low", "l", "calm", "quiet", "3", "منخفض", "منخفضة", "قليل"].includes(s)) return "low";
  if (["medium", "med", "m", "normal", "2", "متوسط", "متوسطة"].includes(s)) return "medium";
  return null;
}

function getPriorityInfoWa(priority) {
  const key = String(priority || "medium").trim().toLowerCase();
  return PRIORITY_META_WA[key] || PRIORITY_META_WA.medium;
}

function sortMissionsWa(missions) {
  return [...(Array.isArray(missions) ? missions : [])].sort((a, b) => {
    const enA = a?.enabled !== false ? 0 : 1;
    const enB = b?.enabled !== false ? 0 : 1;
    if (enA !== enB) return enA - enB;
    const rA = getPriorityInfoWa(a?.priority).rank;
    const rB = getPriorityInfoWa(b?.priority).rank;
    if (rA !== rB) return rA - rB;
    return String(a?.name || a?.id || "").localeCompare(String(b?.name || b?.id || ""));
  });
}

function slugifyMissionIdWa(name) {
  return String(name || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 32) || "item";
}

function findMissionWa(missions, needleRaw) {
  const needle = String(needleRaw || "").trim().toLowerCase();
  if (!needle || !Array.isArray(missions)) return null;
  for (const m of missions) {
    if (String(m?.id || "").trim().toLowerCase() === needle) return m;
  }
  for (const m of missions) {
    const id = String(m?.id || "").trim().toLowerCase();
    const name = String(m?.name || "").trim().toLowerCase();
    if (id.includes(needle) || name.includes(needle)) return m;
  }
  if (needle.includes("playstation") || needle === "ps") {
    return missions.find((m) => String(m?.id || "").toLowerCase() === "ps5") || null;
  }
  if (needle.includes("gta") || needle.includes("grand theft")) {
    return missions.find((m) => String(m?.id || "").toLowerCase() === "gta6") || null;
  }
  if (needle.includes("storage") || needle.includes("nvme") || needle.includes("hard")) {
    return missions.find((m) => String(m?.id || "").toLowerCase() === "ssd") || null;
  }
  return null;
}

function utf8ToBase64(text) {
  const bytes = new TextEncoder().encode(String(text || ""));
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

async function fetchGitHubJson(env, repoPath) {
  const resp = await fetch(
    `https://api.github.com/repos/alyelshaeb/ps5-qnb-hybrid-monitor/contents/${repoPath}?ref=main`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github.raw+json",
        "User-Agent": "ps5-qnb-monitor-worker",
        "Cache-Control": "no-cache",
      },
    }
  );
  if (!resp.ok) {
    throw new Error(`GitHub fetch ${repoPath} failed: ${resp.status}`);
  }
  const raw = (await resp.text()).replace(/^\uFEFF/, "");
  return JSON.parse(raw);
}

async function syncShoppingListToGitHub(env, listObj) {
  if (!env.GITHUB_TOKEN) return false;
  const endpoint = "https://api.github.com/repos/alyelshaeb/ps5-qnb-hybrid-monitor/contents/shopping_list.json";
  const headers = {
    Authorization: `Bearer ${env.GITHUB_TOKEN}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "ps5-qnb-monitor-worker",
    "X-GitHub-Api-Version": "2022-11-28",
    "Content-Type": "application/json",
  };
  const contentB64 = utf8ToBase64(JSON.stringify(listObj, null, 2) + "\n");
  for (let attempt = 0; attempt < 2; attempt++) {
    let sha = undefined;
    try {
      const getResp = await fetch(`${endpoint}?ref=main`, { method: "GET", headers });
      if (getResp.ok) {
        const meta = await getResp.json();
        sha = meta?.sha;
      }
    } catch {}
    const body = {
      message: `chore: sync shopping_list.json (${listObj.updated_by || "whatsapp"})`,
      content: contentB64,
      branch: "main",
    };
    if (sha) body.sha = sha;
    try {
      const putResp = await fetch(endpoint, { method: "PUT", headers, body: JSON.stringify(body) });
      if (putResp.ok) return true;
      if (putResp.status !== 409) {
        console.log(JSON.stringify({ event: "gh_shopping_sync_failed", status: putResp.status }));
        return false;
      }
    } catch (err) {
      console.log(JSON.stringify({ event: "gh_shopping_sync_error", error: String(err) }));
      return false;
    }
  }
  return false;
}

async function getShoppingList(env) {
  try {
    if (env.POWER_KV) {
      const cached = await env.POWER_KV.get(WA_MISSIONS_KEY, "json");
      if (cached && Array.isArray(cached.missions)) {
        return cached;
      }
    }
  } catch {}
  try {
    const ghList = await fetchGitHubJson(env, "shopping_list.json");
    if (ghList && Array.isArray(ghList.missions)) {
      if (env.POWER_KV) {
        await env.POWER_KV.put(WA_MISSIONS_KEY, JSON.stringify(ghList));
      }
      return ghList;
    }
  } catch {}
  return {
    version: 1,
    updated_at: new Date().toISOString(),
    updated_by: "default",
    priority_rules: PRIORITY_META_WA,
    missions: [],
  };
}

async function saveShoppingList(env, listObj, updatedBy = "whatsapp", ctx = null, mirrorGitHub = true) {
  const out = {
    version: listObj?.version || 1,
    updated_at: new Date().toISOString(),
    updated_by: updatedBy,
    priority_rules: PRIORITY_META_WA,
    missions: Array.isArray(listObj?.missions) ? listObj.missions : [],
  };
  if (env.POWER_KV) {
    await env.POWER_KV.put(WA_MISSIONS_KEY, JSON.stringify(out));
  }
  if (mirrorGitHub) {
    const p = syncShoppingListToGitHub(env, out);
    if (ctx && typeof ctx.waitUntil === "function") {
      ctx.waitUntil(p);
    } else {
      await p;
    }
  }
  return out;
}

async function getMissionsState(env) {
  try {
    if (env.POWER_KV) {
      const cached = await env.POWER_KV.get(WA_MISSIONS_STATE_KEY, "json");
      if (cached && typeof cached.missions === "object" && cached.missions !== null) {
        return cached;
      }
    }
  } catch {}
  try {
    const ghState = await fetchGitHubJson(env, "missions_state.json");
    if (ghState && typeof ghState.missions === "object" && ghState.missions !== null) {
      if (env.POWER_KV) {
        await env.POWER_KV.put(WA_MISSIONS_STATE_KEY, JSON.stringify(ghState));
      }
      return ghState;
    }
  } catch {}
  return { updated_at: new Date().toISOString(), missions: {} };
}

async function mergeMissionsState(env, incomingObj) {
  const current = await getMissionsState(env);
  const merged = { ...(current.missions || {}) };
  const incMap = incomingObj && typeof incomingObj.missions === "object" ? incomingObj.missions : {};
  for (const [mid, snap] of Object.entries(incMap)) {
    if (!snap || typeof snap !== "object") continue;
    const prev = merged[mid];
    const prevMs = prev?.last_checked_utc ? Date.parse(prev.last_checked_utc) : NaN;
    const incMs = snap?.last_checked_utc ? Date.parse(snap.last_checked_utc) : NaN;
    if (!prev || Number.isNaN(prevMs) || (!Number.isNaN(incMs) && incMs >= prevMs)) {
      merged[mid] = snap;
    }
  }
  const out = { updated_at: new Date().toISOString(), missions: merged };
  if (env.POWER_KV) {
    await env.POWER_KV.put(WA_MISSIONS_STATE_KEY, JSON.stringify(out));
  }
  return out;
}

async function applyMissionAction(env, action, ctx = null) {
  if (!action || typeof action !== "object") {
    return { ok: false, message: "Invalid action." };
  }
  const type = String(action.type || "").trim();
  const listObj = await getShoppingList(env);
  const missions = Array.isArray(listObj.missions) ? listObj.missions : [];

  if (type === "set_priority") {
    const mission = findMissionWa(missions, action.id || action.item || action.name);
    const prio = normalizePriorityWa(action.priority);
    if (!mission) return { ok: false, message: "I couldn't find that item on your shopping list." };
    if (!prio) return { ok: false, message: "Choose *high*, *medium*, or *low* priority." };
    mission.priority = prio;
    await saveShoppingList(env, listObj, "whatsapp", ctx, true);
    const pi = getPriorityInfoWa(prio);
    return {
      ok: true,
      mission,
      message: `${pi.emoji} *${mission.name}* is now *${pi.label} priority* (checks every ${pi.short}). Synced everywhere!`,
    };
  }

  if (type === "toggle_mission") {
    const mission = findMissionWa(missions, action.id || action.item || action.name);
    if (!mission) return { ok: false, message: "I couldn't find that item on your shopping list." };
    const nextEnabled =
      typeof action.enabled === "boolean" ? action.enabled : !(mission.enabled !== false);
    mission.enabled = nextEnabled;
    await saveShoppingList(env, listObj, "whatsapp", ctx, true);
    return {
      ok: true,
      mission,
      message: nextEnabled
        ? `▶️ *${mission.name}* is now *ON* again. Synced everywhere!`
        : `⏸ *${mission.name}* is now *PAUSED*. Synced everywhere!`,
    };
  }

  if (type === "set_target") {
    const mission = findMissionWa(missions, action.id || action.item || action.name);
    const target = Math.round(Number(action.target_price_egp));
    if (!mission) return { ok: false, message: "I couldn't find that item on your shopping list." };
    if (!Number.isFinite(target) || target <= 0) {
      return { ok: false, message: "Please give a valid price in EGP." };
    }
    mission.target_price_egp = target;
    await saveShoppingList(env, listObj, "whatsapp", ctx, true);
    return {
      ok: true,
      mission,
      message: `🎯 *${mission.name}* target updated to *${target.toLocaleString("en-US")} EGP*. Synced everywhere!`,
    };
  }

  if (type === "add_mission") {
    if (missions.length >= MAX_MISSIONS) {
      return { ok: false, message: `Your shopping list is full (${MAX_MISSIONS} items max). Remove one first!` };
    }
    const cleanName = String(action.name || "").trim();
    const target = Math.round(Number(action.target_price_egp));
    if (!cleanName || !Number.isFinite(target) || target <= 0) {
      return { ok: false, message: "Please tell me the item name and target price in EGP." };
    }
    const prio = normalizePriorityWa(action.priority) || "medium";
    const baseSlug = slugifyMissionIdWa(cleanName);
    const usedIds = new Set(missions.map((m) => String(m?.id || "").toLowerCase()));
    let finalId = baseSlug;
    let idx = 2;
    while (usedIds.has(finalId)) {
      finalId = `${baseSlug}_${idx}`;
      idx += 1;
    }
    const queries = Array.isArray(action.queries) && action.queries.length > 0
      ? action.queries.map((q) => String(q || "").trim()).filter(Boolean)
      : [cleanName];
    const rejectWords = Array.isArray(action.reject_words) && action.reject_words.length > 0
      ? action.reject_words.map((w) => String(w || "").trim().toLowerCase()).filter(Boolean)
      : ["used", "refurbished", "open box", "broken", "case", "cover"];
    const cat = classifyCategoryWa(cleanName, action.notes || "", queries);
    const stores = Array.isArray(action.stores) && action.stores.length > 0
      ? action.stores.map((s) => String(s || "").trim()).filter((s) => STORE_LABELS_WA[s])
      : cat.stores;
    const finalStores = stores.length > 0 ? stores : cat.stores;

    const newMission = {
      id: finalId,
      name: cleanName,
      engine: "generic",
      category: cat.key,
      category_label: cat.label,
      stores: finalStores,
      enabled: true,
      priority: prio,
      target_price_egp: target,
      min_price_egp: Math.max(50, Math.round(target * 0.25)),
      max_price_egp: Math.round(target * 2.2),
      min_drop_egp: Math.max(100, Math.round(target * 0.05)),
      payment_mode: "cash",
      city: "Alexandria",
      must_include: [],
      reject_words: rejectWords,
      queries,
      custom_urls: [],
      blocked_domains: [],
      notes: String(action.notes || "").trim(),
    };
    missions.push(newMission);
    listObj.missions = missions;
    await saveShoppingList(env, listObj, "whatsapp", ctx, true);
    const pi = getPriorityInfoWa(prio);
    return {
      ok: true,
      mission: newMission,
      message: `Added *${cleanName}* (${pi.emoji} ${pi.label}, target *${target.toLocaleString("en-US")} EGP*).\nCategory: *${cat.label}*\nStores I'll check: ${storeNamesListWa(finalStores)}. Synced everywhere!`,
    };
  }

  if (type === "set_stores") {
    const mission = findMissionWa(missions, action.id || action.item || action.name);
    if (!mission) return { ok: false, message: "I couldn't find that item on your shopping list." };
    const cleanStores = Array.isArray(action.stores)
      ? action.stores.map((s) => String(s || "").trim()).filter((s) => STORE_LABELS_WA[s])
      : [];
    if (cleanStores.length === 0) return { ok: false, message: "I didn't recognize any valid store names." };
    mission.stores = cleanStores;
    await saveShoppingList(env, listObj, "whatsapp", ctx, true);
    return {
      ok: true,
      mission,
      message: `Updated *${mission.name}* stores to: ${storeNamesListWa(cleanStores)}. Synced everywhere!`,
    };
  }

  if (type === "remove_mission") {
    const mission = findMissionWa(missions, action.id || action.item || action.name);
    if (!mission) return { ok: false, message: "I couldn't find that item on your shopping list." };
    listObj.missions = missions.filter((m) => m.id !== mission.id);
    await saveShoppingList(env, listObj, "whatsapp", ctx, true);
    return {
      ok: true,
      mission,
      message: `Removed *${mission.name}* from your shopping list. Synced everywhere!`,
    };
  }

  if (type === "run_check") {
    const res = await dispatchGitHubWorkflow(env, { force: true, notifyStatus: true });
    return {
      ok: res.ok,
      message: res.ok
        ? "Started a fresh check of all active items — updates arrive in 2–4 minutes!"
        : "Couldn't start the fresh check right now. Please try again in a minute.",
    };
  }

  return { ok: false, message: "Unsupported action." };
}

function formatUnifiedStatusWhatsApp(listObj, mState, pwr, ps5State = null) {
  const sorted = sortMissionsWa(listObj?.missions || []);
  const stateMap = mState?.missions || {};
  const lines = [];
  if (pwr && pwr.ok && !pwr.isOn) {
    lines.push("_System is currently PAUSED (OFF). Tap *Power Switch* or text *power on* to resume._", "");
  }
  lines.push("*Unified Shopping List Status*");
  if (ps5State?.last_run_timestamp) {
    const src = ps5State.last_run_source === "laptop" ? "Laptop" : "Online Backup";
    lines.push(`Last full check: ${formatCairoTimestamp(ps5State.last_run_timestamp, false)} (${src})`);
  }
  lines.push("");
  if (sorted.length === 0) {
    lines.push("Your shopping list is empty. Text *add <item> under <price>* anytime!");
    return lines.join("\n");
  }
  for (const m of sorted) {
    const pi = getPriorityInfoWa(m.priority);
    const onTag = m.enabled !== false ? "ON" : "PAUSED";
    const targetStr = Number.isFinite(Number(m.target_price_egp))
      ? `${Math.round(Number(m.target_price_egp)).toLocaleString("en-US")} EGP`
      : "—";
    const snap = stateMap[m.id];
    const summary = snap?.summary || "Waiting for first check";
    lines.push(`${pi.emoji} *${m.name}* (${onTag} • ${pi.label} ${pi.short})`);
    lines.push(`   Target: ${targetStr} | ${summary}`);
  }
  lines.push("", "Text *list* to manage items, *priority* to change speed, or *check* to scan now.");
  return lines.join("\n");
}

function extractHiddenAction(replyRaw) {
  const raw = String(replyRaw || "").trim();
  const match = raw.match(/\[\[ACTION:(\{[\s\S]*?\})\]\]\s*$/);
  if (!match) {
    return { cleanText: raw, action: null };
  }
  const cleanText = raw.slice(0, match.index).trim();
  try {
    const parsed = JSON.parse(match[1]);
    return { cleanText, action: parsed && typeof parsed === "object" ? parsed : null };
  } catch {
    return { cleanText, action: null };
  }
}

function formatMarkdownForWhatsApp(text) {
  return String(text || "")
    .replace(/\r\n/g, "\n")
    .replace(/^\s*#{1,4}\s+(.+?)\s*$/gm, "*$1*")
    .replace(/\*\*([^\n*]+?)\*\*/g, "*$1*")
    .replace(/__([^\n_]+?)__/g, "*$1*")
    .trim();
}

async function handleWhatsAppAiChat(env, userText, ctx = null, replyToText = "") {
  let state = null;
  try {
    state = await fetchLiveState(env);
  } catch (err) {
    console.log(JSON.stringify({ event: "wa_ai_state_error", error: String(err) }));
  }
  const [pwr, listObj, mState, priceHist, xprsSnap] = await Promise.all([
    getSystemPowerState(env),
    getShoppingList(env),
    getMissionsState(env),
    getPriceHistory(env),
    env.POWER_KV ? env.POWER_KV.get(XPRS_SNIPER_KV_KEY, "json").catch(() => null) : Promise.resolve(null),
  ]);

  let history = [];
  try {
    if (env.POWER_KV) {
      const saved = await env.POWER_KV.get(WA_HISTORY_KEY, "json");
      if (Array.isArray(saved)) {
        history = saved
          .filter((m) => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
          .slice(-WA_HISTORY_MAX_ITEMS);
      }
    }
  } catch {}

  const sortedMissions = sortMissionsWa(listObj?.missions || []);
  const missionLines = sortedMissions.map((m) => {
    const pi = getPriorityInfoWa(m.priority);
    const snap = (mState?.missions || {})[m.id] || {};
    const status = m.enabled !== false ? "ON" : "PAUSED";
    const notePart = m.notes ? ` | Notes: ${m.notes}` : "";
    const catPart = m.category_label ? ` | Category: ${m.category_label}` : "";
    const storesPart = Array.isArray(m.stores) && m.stores.length > 0 ? ` | Stores: ${storeNamesListWa(m.stores)}` : "";
    return `- id="${m.id}" | ${m.name} | ${status} | ${pi.emoji} ${pi.label} (${pi.short}) | Target: ${m.target_price_egp} EGP | Live: ${snap.summary || "not checked yet"}${catPart}${storesPart}${notePart}`;
  });

  const histLines = [];
  for (const m of sortedMissions) {
    const hs = summarizeHistoryEntryWa((priceHist?.missions || {})[m.id]);
    if (!hs) continue;
    const sign = hs.delta > 0 ? "+" : "";
    const sMoves = hs.storeDeltas.slice(0, 4).map((sd) => `${sd.name} ${sd.first}->${sd.last} (${sd.diff > 0 ? "+" : ""}${sd.diff})`).join("; ");
    histLines.push(
      `- ${m.name}: started ${hs.startDate} at ${hs.startPrice} EGP (${hs.startStore}), latest ${hs.latestDate} at ${hs.latestPrice} EGP (${hs.latestStore}), change ${sign}${hs.delta} EGP (${sign}${hs.pct}%), lowest ever ${hs.lowPrice} (${hs.lowDate}, ${hs.lowStore}), highest ever ${hs.highPrice} (${hs.highDate}, ${hs.highStore})${sMoves ? ` | Store moves: ${sMoves}` : ""}`
    );
  }

  const xprsLine = xprsSnap && xprsSnap.ok
    ? `Dates: ${xprsSnap.validity || "Unknown"} | NBE box: ${xprsSnap.nbeCardText || "Unknown"} | 1-yr Digital (50,555): ${xprsSnap.ps5_1yr?.available ? "In stock" : "Out of stock"} | 2-yr Digital (52,555): ${xprsSnap.ps5_2yr?.available ? "In stock" : "Out of stock"}`
    : "No snapshot yet.";

  const liveContext = buildWhatsAppAiContext(state, pwr, Date.now());
  const systemPrompt = [
    "You are Antigravity, Aly's personal shopping and watcher assistant replying directly on WhatsApp.",
    "STRICT STYLE RULES:",
    "- Always speak in simple, warm, everyday English — OR natural Egyptian Arabic if Aly writes to you in Arabic.",
    "- Assume Aly is not a developer or coder. Never use technical jargon, acronyms, or programming words.",
    "- Keep replies concise, clear, and easy to read on a phone screen. Always format bold with SINGLE asterisks (*word*), NEVER double asterisks (**word**). Never output HTML tags.",
    "- Speak in present tense about Aly's active plan and orders (do not say 'you had a plan' when the item is still active).",
    "- ANTI-HALLUCINATION RULE: Never blindly agree with or repeat a false assumption. All items on Aly's shopping list are for BRAND-NEW sealed products (XPRS Order #30280 is brand-new sealed with a 1-year warranty; the watcher rejects used/open-box items). If Aly sends a short or ambiguous message like 'it is used', politely clarify the true fact and ask which store or listing he means. If Aly replies directly to an earlier store alert saying an item is used, wrong, or out of stock, thank him for catching it, acknowledge the exact store and price from the quoted alert, confirm we only track brand-new sealed items, and tell him the real cheapest brand-new option from the Live Snapshot.",
    "- When Aly asks for his plan, briefly cover all active pieces from the list (XPRS Order #30280 + 50,000/675 split + Thndr 25,635 EGP + brother's 9,737.50 EGP + GTA 6 from GameHost 2,700 EGP).",
    "",
    "CURRENT SHOPPING LIST (LIVE — ALWAYS USE THIS AS SOURCE OF TRUTH):",
    missionLines.length > 0 ? missionLines.join("\n") : "- Empty shopping list right now.",
    "",
    "PRIORITY LEVELS:",
    "- high (🔴 checks every 1 hour + voice call alarms allowed)",
    "- medium (🟡 checks every 4 hours + WhatsApp alerts)",
    "- low (🟢 checks every 12 hours + quiet WhatsApp alerts)",
    "",
    "ACTION CONTROL (ONLY when Aly clearly asks you to change the list or start a scan):",
    "Append ONE marker on the very last line of your reply (hidden from Aly):",
    '- Change priority: [[ACTION:{"type":"set_priority","id":"<id>","priority":"high|medium|low"}]]',
    '- Pause/resume item: [[ACTION:{"type":"toggle_mission","id":"<id>","enabled":false|true}]]',
    '- Change target price: [[ACTION:{"type":"set_target","id":"<id>","target_price_egp":<number>}]]',
    '- Add new item: [[ACTION:{"type":"add_mission","name":"<Item Name>","target_price_egp":<number>,"priority":"high|medium|low","notes":"<optional>"}]]',
    '- Remove item: [[ACTION:{"type":"remove_mission","id":"<id>"}]]',
    '- Start fresh check now: [[ACTION:{"type":"run_check"}]]',
    "Do NOT output [[ACTION:...]] when Aly is just asking a question or chatting.",
    "",
    "QUICK SHORTCUTS ALY CAN USE:",
    "menu, list, history, priority, xprs, status, full, check, power, power on, power off, talk, testcall, reset.",
    "",
    "LIVE XPRS 5-MINUTE SNIPER:",
    xprsLine,
    "",
    "PRICE HISTORY & TRENDS (EXACT SAVED DATA):",
    histLines.length > 0 ? histLines.join("\n") : "- No older price history yet.",
    "",
    "GROUNDING RULE:",
    "- Never invent or guess store prices or stock. Use only the Shopping List, Price History, and Live Snapshot above.",
    "",
    "LIVE PS5 SNAPSHOT:",
    liveContext,
  ].join("\n");

  const aiUserContent = replyToText
    ? `[Aly is replying directly to this earlier message we sent him:\n"${String(replyToText).slice(0, 700)}"\n]\n\nAly's reply: ${userText}`
    : userText;

  let rawReply = "";
  try {
    if (!env.AI) {
      throw new Error("AI binding missing");
    }
    const aiRes = await env.AI.run(WA_AI_MODEL, {
      messages: [
        { role: "system", content: systemPrompt },
        ...history,
        { role: "user", content: aiUserContent },
      ],
      max_tokens: 600,
      temperature: 0.4,
    });
    rawReply = String(aiRes?.response || aiRes?.choices?.[0]?.message?.content || "").trim();
  } catch (err) {
    console.log(JSON.stringify({ event: "wa_ai_error", error: String(err) }));
  }

  const { cleanText, action } = extractHiddenAction(rawReply);
  let reply = cleanText;
  if (action) {
    const actRes = await applyMissionAction(env, action, ctx);
    const badge = actRes.ok ? `✅ ${actRes.message}` : `⚠️ ${actRes.message}`;
    reply = reply ? `${reply}\n\n${badge}` : badge;
  }

  reply = formatMarkdownForWhatsApp(reply);

  if (!reply) {
    reply = "Sorry, I had a quick hiccup thinking through that — could you send that again?";
  }

  try {
    if (env.POWER_KV) {
      const savedUserText = replyToText
        ? `(replying to: "${String(replyToText).replace(/\s+/g, " ").slice(0, 140)}") ${userText}`
        : userText;
      const updated = [
        ...history,
        { role: "user", content: savedUserText },
        { role: "assistant", content: reply },
      ].slice(-WA_HISTORY_MAX_ITEMS);
      await env.POWER_KV.put(WA_HISTORY_KEY, JSON.stringify(updated), { expirationTtl: 604800 });
    }
  } catch {}

  await sendWhatsAppText(env, reply);
}

const WA_INTERACTIVE_MAP = {
  cmd_list: "list",
  cmd_history: "history",
  cmd_priority: "priority",
  cmd_status: "status",
  cmd_full: "full",
  cmd_check: "check",
  cmd_power: "power",
  cmd_power_on: "power on",
  cmd_power_off: "power off",
  cmd_talk: "talk",
  cmd_testcall: "testcall",
  cmd_reset: "reset",
};

async function sendWhatsAppInteractive(env, interactiveObj, fallbackText = "") {
  const token = String(env.META_WA_TOKEN || "").trim();
  const phoneId = String(env.META_WA_PHONE_NUMBER_ID || "").trim();
  const toDigits = normalizePhoneDigits(env.META_WA_TO || "");
  const ver = String(env.META_WA_API_VERSION || "v22.0").trim();
  if (!token || !phoneId || !toDigits) {
    console.log(JSON.stringify({ event: "wa_interactive_missing_config" }));
    return false;
  }
  try {
    const resp = await fetch(`https://graph.facebook.com/${ver}/${phoneId}/messages`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        messaging_product: "whatsapp",
        recipient_type: "individual",
        to: toDigits,
        type: "interactive",
        interactive: interactiveObj,
      }),
    });
    if (resp.ok) {
      return true;
    }
    console.log(JSON.stringify({ event: "wa_interactive_failed", status: resp.status }));
  } catch (err) {
    console.log(JSON.stringify({ event: "wa_interactive_error", error: String(err) }));
  }
  if (fallbackText) {
    return sendWhatsAppText(env, fallbackText);
  }
  return false;
}

async function sendWhatsAppCommandMenu(env) {
  const fallbackText = [
    "*Antigravity Menu*",
    "- *list* — View & manage your shopping list",
    "- *history* — See price rises, drops & all-time lows",
    "- *priority* — Change any item's check speed",
    "- *status* — Quick status across all items",
    "- *full* — Full store-by-store report",
    "- *check* — Start a fresh live check of all items",
    "- *power* — Turn all watchers ON or OFF",
    "- *talk* — Have Jarvis call your phone",
    "- *testcall* — Test the phone alarm",
    "- *reset* — Start a fresh chat memory",
    "",
    "Type */* anytime, or just ask in plain English or Arabic!",
  ].join("\n");

  return sendWhatsAppInteractive(
    env,
    {
      type: "list",
      header: { type: "text", text: "Antigravity Menu" },
      body: {
        text: "Tap *Open Menu* below to manage your shopping list, change priorities, check live deals — or just text me normally!",
      },
      footer: { text: "Synced 24/7 with laptop & cloud" },
      action: {
        button: "Open Menu",
        sections: [
          {
            title: "Shopping Missions",
            rows: [
              { id: "cmd_list", title: "Shopping List", description: "Manage items, targets & pause/resume" },
              { id: "cmd_status", title: "Quick Status", description: "Live summary across all active items" },
              { id: "cmd_history", title: "Price History", description: "See price rises, drops & all-time lows" },
              { id: "cmd_full", title: "Full Report", description: "All 26 stores + GTA 6 + SSD" },
              { id: "cmd_check", title: "Check Now", description: "Run a fresh live check (2-4 min)" },
            ],
          },
          {
            title: "Controls & Calls",
            rows: [
              { id: "cmd_priority", title: "Change Priority", description: "Set High (1h), Med (4h) or Low (12h)" },
              { id: "cmd_power", title: "Power Switch", description: "Turn all watchers ON or OFF" },
              { id: "cmd_talk", title: "Call Jarvis", description: "Start a live voice call on your phone" },
              { id: "cmd_testcall", title: "Test Alarm Call", description: "Ring your phone to test alerts" },
              { id: "cmd_reset", title: "Fresh Chat", description: "Clear WhatsApp chat memory" },
            ],
          },
        ],
      },
    },
    fallbackText
  );
}

async function sendWhatsAppShoppingList(env) {
  const [listObj, mState] = await Promise.all([getShoppingList(env), getMissionsState(env)]);
  const sorted = sortMissionsWa(listObj?.missions || []);
  const stateMap = mState?.missions || {};
  if (sorted.length === 0) {
    return sendWhatsAppText(
      env,
      "Your shopping list is empty right now. Text something like *add iPhone 17 Pro under 55000 high* to start watching!"
    );
  }
  const bodyLines = sorted.map((m) => {
    const pi = getPriorityInfoWa(m.priority);
    const onTag = m.enabled !== false ? "ON" : "PAUSED";
    const tStr = Number(m.target_price_egp || 0).toLocaleString("en-US");
    const snap = stateMap[m.id];
    const bestPart = snap?.best_price_egp != null ? `Best ${Number(snap.best_price_egp).toLocaleString("en-US")}` : "No price yet";
    return `${pi.emoji} *${m.name}* (${onTag})\n   ${pi.label} ${pi.short} • Target ${tStr} • ${bestPart}`;
  });
  const bodyText = bodyLines.join("\n").slice(0, 950);
  const rows = sorted.slice(0, 10).map((m) => {
    const pi = getPriorityInfoWa(m.priority);
    const onTag = m.enabled !== false ? "ON" : "PAUSED";
    return {
      id: `m_open:${m.id}`,
      title: String(m.name || m.id).slice(0, 24),
      description: `${pi.emoji} ${pi.label} (${pi.short}) • ${onTag} • Target ${Math.round(Number(m.target_price_egp || 0)).toLocaleString("en-US")} EGP`.slice(0, 72),
    };
  });
  return sendWhatsAppInteractive(
    env,
    {
      type: "list",
      header: { type: "text", text: "Your Shopping List" },
      body: { text: bodyText },
      footer: { text: "Tap Manage Item to pause or reprioritize" },
      action: {
        button: "Manage Item",
        sections: [{ title: "Active & Paused Items", rows }],
      },
    },
    `*Your Shopping List*\n${bodyLines.join("\n")}`
  );
}

async function sendWhatsAppPriorityList(env) {
  const listObj = await getShoppingList(env);
  const sorted = sortMissionsWa(listObj?.missions || []);
  if (sorted.length === 0) {
    return sendWhatsAppText(env, "Your shopping list is empty right now.");
  }
  const rows = sorted.slice(0, 10).map((m) => {
    const pi = getPriorityInfoWa(m.priority);
    return {
      id: `m_prio_pick:${m.id}`,
      title: String(m.name || m.id).slice(0, 24),
      description: `Now: ${pi.emoji} ${pi.label} (checks every ${pi.short})`.slice(0, 72),
    };
  });
  return sendWhatsAppInteractive(
    env,
    {
      type: "list",
      header: { type: "text", text: "Change Priority" },
      body: { text: "Pick an item to change how often I check it:\n🔴 High = every 1h + call alarms\n🟡 Medium = every 4h\n🟢 Low = every 12h" },
      action: {
        button: "Pick Item",
        sections: [{ title: "Shopping List", rows }],
      },
    },
    "Text *priority <item> <high|medium|low>* to update any item's check speed."
  );
}

async function sendWhatsAppMissionCard(env, mission, mState) {
  const pi = getPriorityInfoWa(mission.priority);
  const isOn = mission.enabled !== false;
  const snap = (mState?.missions || {})[mission.id] || {};
  const lines = [
    `*${mission.name}*`,
    `Status: ${isOn ? "🟢 *ON*" : "⏸ *PAUSED*"}`,
    `Priority: ${pi.emoji} *${pi.label}* (checks every ${pi.short})`,
    `Target: *${Math.round(Number(mission.target_price_egp || 0)).toLocaleString("en-US")} EGP*`,
    `Latest: ${snap.summary || "Not checked yet"}`,
  ];
  if (mission.category_label) {
    lines.push(`Category: ${mission.category_label}`);
  }
  if (Array.isArray(mission.stores) && mission.stores.length > 0) {
    lines.push(`Stores: ${storeNamesListWa(mission.stores)}`);
  }
  if (mission.notes) {
    lines.push("", `_${String(mission.notes).slice(0, 320)}_`);
  }
  const bodyText = lines.join("\n").slice(0, 950);
  return sendWhatsAppInteractive(
    env,
    {
      type: "button",
      body: { text: bodyText },
      action: {
        buttons: [
          { type: "reply", reply: { id: `m_toggle:${mission.id}`, title: isOn ? "⏸ Pause Item" : "▶️ Resume Item" } },
          { type: "reply", reply: { id: `m_prio_pick:${mission.id}`, title: "⚡ Set Priority" } },
          { type: "reply", reply: { id: "cmd_list", title: "📋 Back to List" } },
        ],
      },
    },
    bodyText
  );
}

async function sendWhatsAppPriorityPicker(env, mission) {
  const pi = getPriorityInfoWa(mission.priority);
  const bodyText = `*Set Priority: ${mission.name}*\nCurrently: ${pi.emoji} *${pi.label}* (every ${pi.short})\n\nChoose a new check speed:`;
  return sendWhatsAppInteractive(
    env,
    {
      type: "button",
      body: { text: bodyText },
      action: {
        buttons: [
          { type: "reply", reply: { id: `m_prio:${mission.id}:high`, title: "🔴 High (1h)" } },
          { type: "reply", reply: { id: `m_prio:${mission.id}:medium`, title: "🟡 Medium (4h)" } },
          { type: "reply", reply: { id: `m_prio:${mission.id}:low`, title: "🟢 Low (12h)" } },
        ],
      },
    },
    bodyText
  );
}

async function sendWhatsAppPowerButtons(env, isOn, note = "") {
  const statusLine = isOn
    ? "Current state: 🟢 *ON (Running)*"
    : "Current state: 🔴 *OFF (Paused)*";
  const bodyLines = ["*Master Power Switch*", statusLine];
  if (note) {
    bodyLines.push("", note);
  }
  bodyLines.push("", "Tap a button below anytime to switch.");
  const bodyText = bodyLines.join("\n");

  return sendWhatsAppInteractive(
    env,
    {
      type: "button",
      body: { text: bodyText },
      action: {
        buttons: [
          { type: "reply", reply: { id: "cmd_power_on", title: "🟢 Turn ON" } },
          { type: "reply", reply: { id: "cmd_power_off", title: "🔴 Turn OFF" } },
        ],
      },
    },
    bodyText
  );
}

function normalizeArabicDigits(value) {
  return String(value || "")
    .replace(/[\u0660-\u0669]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[\u06F0-\u06F9]/g, (d) => String(d.charCodeAt(0) - 0x06F0));
}

async function handleWhatsAppMessage(env, rawText, ctx = null, replyToText = "") {
  const text = normalizeArabicDigits(rawText).trim();
  if (!text) return;
  const cmd = text.toLowerCase();

  if (
    cmd === "help" ||
    cmd === "/help" ||
    cmd === "menu" ||
    cmd === "/menu" ||
    cmd === "commands" ||
    cmd === "show me the command menu"
  ) {
    await sendWhatsAppCommandMenu(env);
    return;
  }

  if (
    cmd === "list" ||
    cmd === "/list" ||
    cmd === "missions" ||
    cmd === "/missions" ||
    cmd === "shopping list" ||
    cmd === "show my shopping list"
  ) {
    await sendWhatsAppShoppingList(env);
    return;
  }

  if (cmd === "priority" || cmd === "/priority" || cmd === "priorities") {
    await sendWhatsAppPriorityList(env);
    return;
  }

  if (cmd === "xprs" || cmd === "/xprs" || cmd === "check xprs") {
    const snap = await fetchXprsLiveSnapshot();
    if (!snap.ok) {
      await sendWhatsAppText(env, "I couldn't reach XPRS's bank offers page right now — please try again in a minute.");
      return;
    }
    if (env.POWER_KV) {
      try {
        await env.POWER_KV.put(XPRS_SNIPER_KV_KEY, JSON.stringify(snap));
      } catch {}
    }
    await sendWhatsAppText(env, formatXprsStatusWhatsApp(snap));
    return;
  }

  if (cmd === "history" || cmd === "/history" || cmd === "trends" || cmd === "price history") {
    const [listObj, histObj] = await Promise.all([getShoppingList(env), getPriceHistory(env)]);
    await sendWhatsAppText(env, formatPriceHistoryWhatsApp(listObj, histObj, null));
    return;
  }

  const histItemMatch = text.match(/^\/?(?:history|trends?)\s+(.+)$/i);
  if (histItemMatch) {
    const [listObj, histObj] = await Promise.all([getShoppingList(env), getPriceHistory(env)]);
    await sendWhatsAppText(env, formatPriceHistoryWhatsApp(listObj, histObj, histItemMatch[1].trim()));
    return;
  }

  const prioMatch = text.match(/^\/?priority\s+(.+?)\s+(high|medium|med|low|urgent|normal|quiet)\s*$/i);
  if (prioMatch) {
    const res = await applyMissionAction(
      env,
      { type: "set_priority", item: prioMatch[1].trim(), priority: prioMatch[2].trim() },
      ctx
    );
    await sendWhatsAppText(env, res.ok ? `✅ ${res.message}` : `⚠️ ${res.message}`);
    return;
  }

  const itemToggleMatch = text.match(/^\/?(pause|disable|resume|enable)\s+(.+)$/i);
  if (itemToggleMatch) {
    const verb = itemToggleMatch[1].toLowerCase();
    const targetName = itemToggleMatch[2].trim();
    const enableFlag = verb === "resume" || verb === "enable";
    const res = await applyMissionAction(
      env,
      { type: "toggle_mission", item: targetName, enabled: enableFlag },
      ctx
    );
    await sendWhatsAppText(env, res.ok ? `✅ ${res.message}` : `⚠️ ${res.message}`);
    return;
  }

  const targetMatch = text.match(/^\/?target\s+(.+?)\s+([0-9][0-9,\.]*)\s*(?:egp|le)?\s*$/i);
  if (targetMatch) {
    const num = Number(targetMatch[2].replace(/,/g, ""));
    const res = await applyMissionAction(
      env,
      { type: "set_target", item: targetMatch[1].trim(), target_price_egp: num },
      ctx
    );
    await sendWhatsAppText(env, res.ok ? `✅ ${res.message}` : `⚠️ ${res.message}`);
    return;
  }

  const removeMatch = text.match(/^\/?(remove|delete)\s+(.+)$/i);
  if (removeMatch) {
    const res = await applyMissionAction(
      env,
      { type: "remove_mission", item: removeMatch[2].trim() },
      ctx
    );
    await sendWhatsAppText(env, res.ok ? `✅ ${res.message}` : `⚠️ ${res.message}`);
    return;
  }

  const quickAddMatch = text.match(/^\/?add\s+(.+?)\s+(?:under|target|below|max)\s+([0-9][0-9,\.]*)(?:\s+(high|medium|med|low))?\s*$/i);
  if (quickAddMatch) {
    const res = await applyMissionAction(
      env,
      {
        type: "add_mission",
        name: quickAddMatch[1].trim(),
        target_price_egp: Number(quickAddMatch[2].replace(/,/g, "")),
        priority: quickAddMatch[3] || "medium",
      },
      ctx
    );
    await sendWhatsAppText(env, res.ok ? `✅ ${res.message}` : `⚠️ ${res.message}`);
    return;
  }

  if (cmd === "reset" || cmd === "/reset" || cmd === "new chat" || cmd === "clear") {
    try {
      if (env.POWER_KV) {
        await env.POWER_KV.delete(WA_HISTORY_KEY);
      }
    } catch {}
    await sendWhatsAppText(env, "Fresh start! Memory cleared — what's on your mind?");
    return;
  }

  if (cmd === "power" || cmd === "/power" || cmd === "turn watchers on or off") {
    const pwr = await getSystemPowerState(env);
    await sendWhatsAppPowerButtons(env, pwr.isOn);
    return;
  }

  if (
    cmd === "power on" ||
    cmd === "power_on" ||
    cmd === "turn on" ||
    cmd === "on" ||
    cmd === "/on" ||
    cmd === "resume" ||
    cmd === "/resume"
  ) {
    const res = await setSystemPowerState(env, true);
    if (res.ok) {
      await sendWhatsAppPowerButtons(
        env,
        true,
        "All watchers and alerts are active again! Tap Check Now from the menu anytime for an instant scan."
      );
    } else {
      await sendWhatsAppText(env, "Sorry, I couldn't turn the watchers ON right now. Please try again in a moment.");
    }
    return;
  }

  if (
    cmd === "power off" ||
    cmd === "power_off" ||
    cmd === "turn off" ||
    cmd === "off" ||
    cmd === "/off" ||
    cmd === "pause" ||
    cmd === "/pause"
  ) {
    const res = await setSystemPowerState(env, false);
    if (res.ok) {
      await sendWhatsAppPowerButtons(
        env,
        false,
        "All watchers and automatic alerts are paused until you tap Turn ON."
      );
    } else {
      await sendWhatsAppText(env, "Sorry, I couldn't pause the watchers right now. Please try again in a moment.");
    }
    return;
  }

  if (cmd === "status" || cmd === "/status" || cmd === "what is the best deal right now?") {
    try {
      const [listObj, mState, pwr, ps5State] = await Promise.all([
        getShoppingList(env),
        getMissionsState(env),
        getSystemPowerState(env),
        fetchLiveState(env).catch(() => null),
      ]);
      await sendWhatsAppText(env, formatUnifiedStatusWhatsApp(listObj, mState, pwr, ps5State));
    } catch (err) {
      console.log(JSON.stringify({ event: "wa_status_fetch_error", error: String(err) }));
      await sendWhatsAppText(
        env,
        "I couldn't read the latest saved report right now. Please try again in a few seconds."
      );
    }
    return;
  }

  if (cmd === "full" || cmd === "/full" || cmd === "report" || cmd === "full report") {
    try {
      const [ps5State, listObj, mState, pwr] = await Promise.all([
        fetchLiveState(env),
        getShoppingList(env),
        getMissionsState(env),
        getSystemPowerState(env),
      ]);
      const unified = formatUnifiedStatusWhatsApp(listObj, mState, pwr, ps5State);
      const ps5Full = htmlToWhatsAppText(formatFullStatusV2Html(ps5State, Date.now()));
      await sendWhatsAppText(env, `${unified}\n\n${ps5Full}`);
    } catch (err) {
      console.log(JSON.stringify({ event: "wa_full_fetch_error", error: String(err) }));
      await sendWhatsAppText(
        env,
        "I couldn't read the latest full report right now. Please try again in a few seconds."
      );
    }
    return;
  }

  if (
    cmd === "check" ||
    cmd === "/check" ||
    cmd === "scan" ||
    cmd === "check now" ||
    cmd === "check all 26 stores now" ||
    cmd === "check all active items now"
  ) {
    await sendWhatsAppText(
      env,
      "Got it! Starting a fresh check of all active items on your shopping list right now — I'll send you updates here in about 2–4 minutes."
    );
    const res = await dispatchGitHubWorkflow(env, { force: true, notifyStatus: true });
    if (!res.ok) {
      console.log(JSON.stringify({ event: "wa_check_dispatch_failed", status: res.status }));
      await sendWhatsAppText(
        env,
        "Sorry, I couldn't start the fresh check right now. Please try again in a minute."
      );
    }
    return;
  }

  if (cmd === "talk" || cmd === "/talk" || cmd === "call me") {
    await sendWhatsAppText(
      env,
      "Calling your phone now so you can talk live with Jarvis — answer in about 15–20 seconds!"
    );
    const res = await dispatchGitHubWorkflow(env, { talkCall: true });
    if (!res.ok) {
      console.log(JSON.stringify({ event: "wa_talk_dispatch_failed", status: res.status }));
      await sendWhatsAppText(
        env,
        "Sorry, I couldn't start the call right now. Please try again in a minute."
      );
    }
    return;
  }

  if (cmd === "testcall" || cmd === "/testcall" || cmd === "test call") {
    await sendWhatsAppText(
      env,
      "Dialing your phone to test the alarm — it should ring in about 15–20 seconds!"
    );
    const res = await dispatchGitHubWorkflow(env, { force: false, notifyStatus: false, testCall: true });
    if (!res.ok) {
      console.log(JSON.stringify({ event: "wa_testcall_dispatch_failed", status: res.status }));
      await sendWhatsAppText(
        env,
        "Sorry, I couldn't start the test call right now. Please try again in a minute."
      );
    }
    return;
  }

  await handleWhatsAppAiChat(env, text, ctx, replyToText);
}

const XPRS_SNIPER_KV_KEY = "xprs_nbe_sniper:v1";
const XPRS_EASYPAY_URL = "https://myxprs.com/pages/easypayoffers";
const XPRS_PS5_1YR_JS = "https://myxprs.com/products/sony-playstation-5-slim-digital-edition-1year-warranty.js";
const XPRS_PS5_2YR_JS = "https://myxprs.com/products/sony-playstation-5-slim-digital-edition-2-year-warranty.js";

function stripHtmlCompact(htmlStr) {
  return String(htmlStr || "")
    .replace(/<script[\s\S]*?<\/script>/gi, " ")
    .replace(/<style[\s\S]*?<\/style>/gi, " ")
    .replace(/<span[^>]*class=["'][^"']*\bar\b[^"']*["'][^>]*>[\s\S]*?<\/span>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&nbsp;/g, " ")
    .replace(/&#39;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&ndash;/g, "–")
    .replace(/&mdash;/g, "—")
    .replace(/\s+/g, " ")
    .trim();
}

function parseXprsEasyPayHtml(htmlText) {
  const raw = String(htmlText || "");
  if (!raw) {
    return {
      ok: false,
      validity: "",
      nbeCardText: "",
      nbeMonths: [],
      plans: [],
      zeroFee12PlusMonths: [],
      has12Plus: false,
      hasZeroFee12Plus: false,
      heroText: "",
    };
  }
  const cleanAll = stripHtmlCompact(raw);
  const validMatch =
    cleanAll.match(/Valid\s+\d{1,2}\s*[–\-]\s*\d{1,2}\s+[A-Za-z]+\s*20\d{2}/i) ||
    cleanAll.match(/January\s+2027|December\s+2026/i);
  const validity = validMatch ? validMatch[0].trim() : "";

  const heroMatch = raw.match(/<div[^>]*class=["'][^"']*xeo-hl[^"']*["'][^>]*>[\s\S]*?<\/div>\s*<\/div>/i);
  const heroText = heroMatch ? stripHtmlCompact(heroMatch[0]).slice(0, 200) : "";

  let nbeCardHtml = "";
  let nbeCardText = "";
  const cards = raw.match(/<article[^>]*class=["'][^"']*xeo-card[^"']*["'][^>]*>[\s\S]*?<\/article>/gi) || [];
  for (const card of cards) {
    if (/alt=["'][^"']*(?:nbe|national\s*bank|ahly|الأهلي)[^"']*["']|NBE_logo|NBE_f3d7/i.test(card)) {
      nbeCardHtml = card;
      nbeCardText = stripHtmlCompact(card).slice(0, 320);
      break;
    }
  }

  const plans = [];
  const nbeMonthsSet = new Set();
  const zeroFee12PlusSet = new Set();
  if (nbeCardHtml) {
    const liMatches = nbeCardHtml.match(/<li[^>]*class=["'][^"']*xeo-plan[^"']*["'][^>]*>[\s\S]*?<\/li>/gi) || [nbeCardHtml];
    for (const liHtml of liMatches) {
      const rowText = stripHtmlCompact(liHtml);
      const moMatch = rowText.match(/(?:^|[^0-9])(\d{1,2})\s*(?:mo|months?|أشهر|شهر)(?![a-z\u0600-\u06ff])/i);
      if (!moMatch) continue;
      const months = Number(moMatch[1]);
      if (!Number.isFinite(months) || months <= 0 || months > 60) continue;
      nbeMonthsSet.add(months);
      const feeMatch = rowText.match(/([1-9]\d*(?:\.\d+)?)\s*%\s*(?:admin(?:istrative)?\s*)?fees?/i);
      const hasInterest = /\bwith\s+interest\b|بفوائد/i.test(rowText);
      const feePct = feeMatch ? Number(feeMatch[1]) : (hasInterest ? 99 : 0);
      const isZeroFee =
        feePct === 0 &&
        !hasInterest &&
        /(?:0%\s*(?:admin(?:istrative)?\s*)?fees?|0%-0%-0%|no\s*fee|بدون\s*مصاريف|0%\s*مصاريف)/i.test(rowText);
      plans.push({ months, feePct, isZeroFee, text: rowText.slice(0, 140) });
      if (months >= 12 && isZeroFee) {
        zeroFee12PlusSet.add(months);
      }
    }
  }

  const nbeMonths = Array.from(nbeMonthsSet).sort((a, b) => a - b);
  const zeroFee12PlusMonths = Array.from(zeroFee12PlusSet).sort((a, b) => a - b);
  const has12Plus = nbeMonths.some((m) => m >= 12);
  const hasZeroFee12Plus = zeroFee12PlusMonths.length > 0;

  return {
    ok: Boolean(nbeCardText || validity),
    validity,
    nbeCardText,
    nbeMonths,
    plans,
    zeroFee12PlusMonths,
    has12Plus,
    hasZeroFee12Plus,
    heroText,
  };
}

async function fetchXprsProductJs(url, hdrs) {
  try {
    const resp = await fetch(url, { headers: hdrs });
    if (!resp.ok) return { available: null, priceEgp: null };
    const j = await resp.json();
    const rawP = Number(j?.price);
    const priceEgp = Number.isFinite(rawP) && rawP > 0 ? Math.round(rawP >= 100000 ? rawP / 100 : rawP) : null;
    return { available: Boolean(j?.available), priceEgp };
  } catch {
    return { available: null, priceEgp: null };
  }
}

async function fetchXprsLiveSnapshot() {
  const hdrs = {
    "User-Agent":
      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
  };
  let htmlText = "";
  try {
    const r = await fetch(XPRS_EASYPAY_URL, { headers: hdrs });
    if (r.ok) {
      htmlText = await r.text();
    }
  } catch {}
  const parsed = parseXprsEasyPayHtml(htmlText);
  const [p1, p2] = await Promise.all([
    fetchXprsProductJs(XPRS_PS5_1YR_JS, hdrs),
    fetchXprsProductJs(XPRS_PS5_2YR_JS, hdrs),
  ]);
  return {
    ok: parsed.ok,
    checkedUtc: new Date().toISOString(),
    validity: parsed.validity,
    nbeCardText: parsed.nbeCardText,
    nbeMonths: parsed.nbeMonths,
    plans: parsed.plans,
    zeroFee12PlusMonths: parsed.zeroFee12PlusMonths,
    has12Plus: parsed.has12Plus,
    hasZeroFee12Plus: parsed.hasZeroFee12Plus,
    heroText: parsed.heroText,
    ps5_1yr: p1,
    ps5_2yr: p2,
  };
}

function formatXprsStatusWhatsApp(snap) {
  const badge = snap.hasZeroFee12Plus
    ? "🚨 *12+ MONTHS 0% DETECTED!*"
    : snap.has12Plus
    ? "⚠️ 12+ months listed WITH FEES — check exact details below"
    : "⏳ Still showing 6 months — checking automatically every 5 minutes";
  const fmtProd = (label, p) => {
    if (!p || p.priceEgp == null) return `• ${label}: unavailable right now`;
    return `• ${label}: *${p.priceEgp.toLocaleString("en-US")} EGP* (${p.available ? "In stock" : "Out of stock"})`;
  };
  return [
    "*XPRS Live Bank Offer Check*",
    badge,
    "",
    `Offer dates: *${snap.validity || "Unknown"}*`,
    `National Bank of Egypt: ${snap.nbeCardText || "Not listed"}`,
    "",
    "*PS5 Slim Digital Stock:*",
    fmtProd("1-Year Warranty", snap.ps5_1yr),
    fmtProd("2-Year Warranty", snap.ps5_2yr),
    "",
    XPRS_EASYPAY_URL,
  ].join("\n");
}

async function runXprsNbeSniper(env, { notifyOnChange = true } = {}) {
  const snap = await fetchXprsLiveSnapshot();
  if (!snap.ok) {
    console.log(JSON.stringify({ event: "xprs_sniper_fetch_skip" }));
    return { ok: false, changed: false, jackpot: false, snap };
  }
  let prev = null;
  if (env.POWER_KV) {
    try {
      prev = await env.POWER_KV.get(XPRS_SNIPER_KV_KEY, "json");
    } catch {}
    try {
      await env.POWER_KV.put(XPRS_SNIPER_KV_KEY, JSON.stringify(snap));
    } catch {}
  }
  if (!prev) {
    console.log(JSON.stringify({ event: "xprs_sniper_seeded", validity: snap.validity, nbeMonths: snap.nbeMonths }));
    return { ok: true, seeded: true, changed: false, jackpot: false, snap };
  }

  const jackpot = Boolean(snap.hasZeroFee12Plus && !prev.hasZeroFee12Plus);
  const pageChanged = Boolean(
    (snap.validity && snap.validity !== prev.validity) ||
      (snap.nbeCardText && snap.nbeCardText !== prev.nbeCardText)
  );
  const restocked1yr = Boolean(snap.ps5_1yr?.available && prev.ps5_1yr?.available === false);

  if (notifyOnChange) {
    if (jackpot) {
      const msg = [
        "🚨 *XPRS 12-MONTH BANK OFFER JUST WENT LIVE!*",
        "",
        `Offer dates: *${snap.validity || "Updated"}*`,
        `National Bank of Egypt: *${snap.nbeCardText}*`,
        "",
        `• PS5 Digital 1-Year: ${snap.ps5_1yr?.priceEgp ? `${snap.ps5_1yr.priceEgp.toLocaleString("en-US")} EGP (${snap.ps5_1yr.available ? "In stock" : "Out of stock"})` : "Check page"}`,
        `• PS5 Digital 2-Year: ${snap.ps5_2yr?.priceEgp ? `${snap.ps5_2yr.priceEgp.toLocaleString("en-US")} EGP (${snap.ps5_2yr.available ? "In stock" : "Out of stock"})` : "Check page"}`,
        "",
        "Call XPRS / Taher right now before he even checks his inbox!",
        XPRS_EASYPAY_URL,
      ].join("\n");
      await Promise.all([
        sendWhatsAppText(env, msg),
        sendTelegram(env, `<b>🚨 XPRS 12-MONTH BANK OFFER JUST WENT LIVE!</b>\n${escapeHtml(snap.nbeCardText)}\n${XPRS_EASYPAY_URL}`).catch(() => {}),
        dispatchGitHubWorkflow(env, { talkCall: true }).catch(() => {}),
      ]);
    } else if (pageChanged) {
      const msg = [
        "👀 *XPRS JUST UPDATED THEIR BANK OFFERS PAGE!*",
        "",
        `• Dates: ${prev.validity || "?"} → *${snap.validity || "?"}*`,
        `• Before: ${prev.nbeCardText || "none"}`,
        `• Now: *${snap.nbeCardText || "none"}*`,
        "",
        XPRS_EASYPAY_URL,
      ].join("\n");
      await sendWhatsAppText(env, msg);
    } else if (restocked1yr) {
      const priceTxt = snap.ps5_1yr?.priceEgp ? `${snap.ps5_1yr.priceEgp.toLocaleString("en-US")} EGP` : "check price";
      await sendWhatsAppText(
        env,
        `📦 *XPRS PS5 Slim Digital (1-Year Warranty) JUST RESTOCKED!*\nPrice: *${priceTxt}*\n${XPRS_EASYPAY_URL}`
      );
    }
  }

  return { ok: true, seeded: false, changed: pageChanged || restocked1yr, jackpot, snap };
}

function evaluateStaleWatchdog(state, nowMs = Date.now()) {
  const iso = state?.last_run_timestamp;
  const lastMs = iso ? Date.parse(iso) : NaN;
  if (Number.isNaN(lastMs)) {
    return { isStale: false, ageMinutes: null, shouldAlert: false, message: null };
  }
  const ageMinutes = Math.floor((nowMs - lastMs) / 60000);
  if (ageMinutes < 120) {
    return { isStale: false, ageMinutes, shouldAlert: false, message: null };
  }
  const slot = Math.floor(ageMinutes / 30);
  const shouldAlert = slot === 4 || (slot >= 12 && slot % 8 === 4);
  if (!shouldAlert) {
    return { isStale: true, ageMinutes, shouldAlert: false, message: null };
  }

  const hours = Math.floor(ageMinutes / 60);
  const mins = ageMinutes % 60;
  const elapsedLabel = hours > 0 ? `${hours}h ${mins}m` : `${mins} minutes`;
  const lastLabel = formatCairoTimestamp(iso, true);
  const sourceLabel = state?.last_run_source === "laptop" ? "Laptop" : "Online Backup";
  const message = [
    "<b>PS5 Watcher Silent-Failure Alert</b>",
    `No new store check has saved a report in <b>${escapeHtml(elapsedLabel)}</b> (since ${escapeHtml(lastLabel)} from ${escapeHtml(sourceLabel)}).`,
    "Both your laptop check and the hourly online backup seem delayed. Tap <b>/check</b> in the Menu to force a fresh online check right away.",
  ].join("\n");

  return { isStale: true, ageMinutes, shouldAlert: true, message };
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/health") {
      return Response.json({
        ok: true,
        service: "ps5-qnb-monitor-worker",
        version: "v3.6",
        focus: "unified-shopping-missions+xprs-5m-sniper",
      });
    }

    if (request.method === "GET" && url.pathname === "/xprs-sniper") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validS = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validS) {
        return new Response("Forbidden", { status: 403 });
      }
      const res = await runXprsNbeSniper(env, { notifyOnChange: url.searchParams.get("notify") === "1" });
      return Response.json(res, { status: res.ok ? 200 : 502, headers: { "Cache-Control": "no-store" } });
    }

    if (request.method === "POST" && url.pathname === "/wa-alert-log") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validLog = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validLog) {
        return new Response("Forbidden", { status: 403 });
      }
      let body;
      try {
        body = await request.json();
      } catch {
        return Response.json({ ok: false, error: "Invalid JSON" }, { status: 400 });
      }
      if (!body || typeof body.text !== "string" || !body.text.trim()) {
        return Response.json({ ok: false, error: "Missing text" }, { status: 400 });
      }
      await logWhatsAppOutgoingMessage(env, String(body.wamid || "").trim(), body.text);
      return Response.json({ ok: true });
    }

    if (url.pathname === "/price-history") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validH = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validH) {
        return new Response("Forbidden", { status: 403 });
      }
      if (request.method === "GET") {
        const histObj = await getPriceHistory(env);
        return Response.json(histObj, { status: 200, headers: { "Cache-Control": "no-store" } });
      }
      if (request.method === "POST") {
        let incoming;
        try {
          incoming = await request.json();
        } catch {
          return Response.json({ ok: false, error: "Invalid JSON" }, { status: 400 });
        }
        if (url.searchParams.get("replace") === "1" && incoming && typeof incoming.missions === "object" && incoming.missions !== null) {
          const replaced = { updated_at: new Date().toISOString(), missions: incoming.missions };
          if (env.POWER_KV) {
            await env.POWER_KV.put(WA_HISTORY_LEDGER_KEY, JSON.stringify(replaced));
          }
          return Response.json({
            ok: true,
            replaced: true,
            updated_at: replaced.updated_at,
            count: Object.keys(replaced.missions || {}).length,
          });
        }
        const merged = await mergePriceHistory(env, incoming);
        return Response.json({
          ok: true,
          updated_at: merged.updated_at,
          count: Object.keys(merged.missions || {}).length,
        });
      }
      return new Response("Method Not Allowed", { status: 405 });
    }

    if (url.pathname === "/missions") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validM = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validM) {
        return new Response("Forbidden", { status: 403 });
      }
      if (request.method === "GET") {
        const listObj = await getShoppingList(env);
        return Response.json(listObj, { status: 200, headers: { "Cache-Control": "no-store" } });
      }
      if (request.method === "POST") {
        let incoming;
        try {
          incoming = await request.json();
        } catch {
          return Response.json({ ok: false, error: "Invalid JSON" }, { status: 400 });
        }
        if (!incoming || !Array.isArray(incoming.missions) || incoming.missions.length > MAX_MISSIONS) {
          return Response.json({ ok: false, error: "Invalid missions list" }, { status: 400 });
        }
        const forceOverwrite = url.searchParams.get("force") === "1";
        const current = await getShoppingList(env);
        const curMs = current?.updated_at ? Date.parse(current.updated_at) : NaN;
        const incMs = incoming?.updated_at ? Date.parse(incoming.updated_at) : NaN;
        if (!forceOverwrite && current.missions.length > 0 && !Number.isNaN(curMs) && !Number.isNaN(incMs) && incMs < curMs) {
          return Response.json({
            ok: true,
            kept_remote: true,
            updated_at: current.updated_at,
            count: current.missions.length,
          });
        }
        const saved = {
          version: incoming.version || 1,
          updated_at: incoming.updated_at || new Date().toISOString(),
          updated_by: incoming.updated_by || "sync",
          priority_rules: PRIORITY_META_WA,
          missions: incoming.missions,
        };
        if (env.POWER_KV) {
          await env.POWER_KV.put(WA_MISSIONS_KEY, JSON.stringify(saved));
        }
        return Response.json({ ok: true, updated_at: saved.updated_at, count: saved.missions.length });
      }
      return new Response("Method Not Allowed", { status: 405 });
    }

    if (url.pathname === "/missions-state") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validMS = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validMS) {
        return new Response("Forbidden", { status: 403 });
      }
      if (request.method === "GET") {
        const mState = await getMissionsState(env);
        return Response.json(mState, { status: 200, headers: { "Cache-Control": "no-store" } });
      }
      if (request.method === "POST") {
        let incoming;
        try {
          incoming = await request.json();
        } catch {
          return Response.json({ ok: false, error: "Invalid JSON" }, { status: 400 });
        }
        if (url.searchParams.get("replace") === "1" && incoming && typeof incoming.missions === "object" && incoming.missions !== null) {
          const replaced = { updated_at: new Date().toISOString(), missions: incoming.missions };
          if (env.POWER_KV) {
            await env.POWER_KV.put(WA_MISSIONS_STATE_KEY, JSON.stringify(replaced));
          }
          return Response.json({
            ok: true,
            replaced: true,
            updated_at: replaced.updated_at,
            count: Object.keys(replaced.missions || {}).length,
          });
        }
        const merged = await mergeMissionsState(env, incoming);
        return Response.json({
          ok: true,
          updated_at: merged.updated_at,
          count: Object.keys(merged.missions || {}).length,
        });
      }
      return new Response("Method Not Allowed", { status: 405 });
    }

    if (request.method === "GET" && url.pathname === "/power-status") {
      const pwr = await getSystemPowerState(env);
      return Response.json(
        { ok: pwr.ok, power: pwr.isOn ? "ON" : "OFF" },
        { status: pwr.ok ? 200 : 500, headers: { "Cache-Control": "no-store" } }
      );
    }

    if (request.method === "POST" && url.pathname === "/power-status") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validPower = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validPower) {
        return new Response("Forbidden", { status: 403 });
      }
      const nextState = String(url.searchParams.get("state") || "").toUpperCase();
      if (nextState !== "ON" && nextState !== "OFF") {
        return Response.json({ ok: false, error: "Expected state=ON or state=OFF" }, { status: 400 });
      }
      const setRes = await setSystemPowerState(env, nextState === "ON");
      return Response.json({ ok: setRes.ok, power: nextState }, { status: setRes.ok ? 200 : 500 });
    }

    if ((request.method === "GET" || request.method === "POST") && url.pathname === "/morning-briefing") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validMorning = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validMorning) {
        return new Response("Forbidden", { status: 403 });
      }
      const parts = Object.fromEntries(
        new Intl.DateTimeFormat("en-GB", {
          timeZone: "Africa/Cairo",
          year: "numeric",
          month: "2-digit",
          day: "2-digit",
          hour: "2-digit",
          hour12: false,
        })
          .formatToParts(new Date())
          .map((p) => [p.type, p.value])
      );
      const todayCairo = `${parts.year}-${parts.month}-${parts.day}`;
      const cairoHour = Number(parts.hour);
      if (!(cairoHour >= 5 && cairoHour <= 13)) {
        return Response.json({ ok: true, skipped: true, reason: "outside_morning_window", cairoHour });
      }
      let liveState = null;
      try {
        liveState = await fetchLiveState(env);
      } catch {
        liveState = null;
      }
      if (liveState?.last_morning_briefing_date === todayCairo) {
        return Response.json({ ok: true, skipped: true, reason: "already_sent_today", date: todayCairo });
      }
      const pwrMorning = await getSystemPowerState(env);
      if (pwrMorning.ok && !pwrMorning.isOn) {
        return Response.json({ ok: true, skipped: true, reason: "system_paused" });
      }
      const res = await dispatchGitHubWorkflow(env, { morningBriefing: true });
      return Response.json(
        {
          ok: res.ok,
          message: res.ok
            ? "Good morning, Sir. J.A.R.V.I.S. is calling with your morning briefing."
            : "Could not start morning briefing call.",
        },
        { status: res.ok ? 200 : 502 }
      );
    }

    if ((request.method === "GET" || request.method === "POST") && url.pathname === "/call-jarvis") {
      const providedToken = url.searchParams.get("token") || request.headers.get("X-Jarvis-Token") || "";
      const validCall = await timingSafeSecretMatch(providedToken, env.CALL_TRIGGER_TOKEN || "");
      if (!validCall) {
        return new Response("Forbidden", { status: 403 });
      }
      const res = await dispatchGitHubWorkflow(env, { talkCall: true });
      const accept = request.headers.get("Accept") || "";
      if (accept.includes("text/html")) {
        const page = res.ok
          ? "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>J.A.R.V.I.S.</title></head><body style='margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0d1117;color:#f0f6fc;font-family:-apple-system,system-ui,sans-serif;text-align:center;padding:24px'><div><h1 style='font-size:24px;margin:0 0 12px'>J.A.R.V.I.S. is calling you now, Sir.</h1><p style='color:#8b949e;font-size:16px;margin:0'>Your iPhone will ring in about 15&ndash;20 seconds.</p></div></body></html>"
          : "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'><title>J.A.R.V.I.S.</title></head><body style='margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0d1117;color:#f0f6fc;font-family:-apple-system,system-ui,sans-serif;text-align:center;padding:24px'><div><h1 style='font-size:22px;margin:0 0 12px'>Could not reach J.A.R.V.I.S. right now, Sir.</h1><p style='color:#8b949e;font-size:15px;margin:0'>Please try again in a few seconds.</p></div></body></html>";
        return new Response(page, { status: res.ok ? 200 : 502, headers: { "Content-Type": "text/html; charset=utf-8" } });
      }
      return Response.json(
        { ok: res.ok, message: res.ok ? "J.A.R.V.I.S. is calling you now, Sir." : "Could not start call." },
        { status: res.ok ? 200 : 502 }
      );
    }

    if (url.pathname === "/whatsapp" || url.pathname.startsWith("/whatsapp/")) {
      const providedPathSecret = url.pathname.startsWith("/whatsapp/")
        ? url.pathname.slice("/whatsapp/".length)
        : "";
      const pathOk = await timingSafeSecretMatch(providedPathSecret, env.META_WA_WEBHOOK_SECRET || "");
      if (!pathOk) {
        return new Response("Forbidden", { status: 403 });
      }

      if (request.method === "GET") {
        const mode = url.searchParams.get("hub.mode") || "";
        const verifyTok = url.searchParams.get("hub.verify_token") || "";
        const challenge = url.searchParams.get("hub.challenge") || "";
        const tokenOk = await timingSafeSecretMatch(verifyTok, env.META_WA_VERIFY_TOKEN || "");
        if (mode === "subscribe" && tokenOk) {
          return new Response(challenge, { status: 200, headers: { "Content-Type": "text/plain" } });
        }
        return new Response("Forbidden", { status: 403 });
      }

      if (request.method === "POST") {
        const rawBody = await request.text();
        if (env.META_APP_SECRET) {
          const sigHeader = request.headers.get("X-Hub-Signature-256") || "";
          const sigOk = await verifyMetaHubSignature(rawBody, sigHeader, env.META_APP_SECRET);
          if (!sigOk) {
            return new Response("Forbidden", { status: 403 });
          }
        }
        let payload;
        try {
          payload = JSON.parse(rawBody);
        } catch {
          return new Response("Bad Request", { status: 400 });
        }

        ctx.waitUntil(
          (async () => {
            const expectedPhoneId = String(env.META_WA_PHONE_NUMBER_ID || "").trim();
            const allowedDigits = normalizePhoneDigits(env.META_WA_TO || "");
            const entries = Array.isArray(payload?.entry) ? payload.entry : [];
            for (const entry of entries) {
              const changes = Array.isArray(entry?.changes) ? entry.changes : [];
              for (const change of changes) {
                const value = change?.value || {};
                const metaPhoneId = String(value?.metadata?.phone_number_id || "").trim();
                if (expectedPhoneId && metaPhoneId && metaPhoneId !== expectedPhoneId) {
                  continue;
                }
                const messages = Array.isArray(value?.messages) ? value.messages : [];
                for (const msg of messages) {
                  const fromDigits = normalizePhoneDigits(msg?.from || "");
                  if (!allowedDigits || fromDigits !== allowedDigits) {
                    continue;
                  }
                  const msgId = String(msg?.id || "").trim();
                  if (msgId && env.POWER_KV) {
                    const seenKey = `wa_seen:${msgId}`;
                    const already = await env.POWER_KV.get(seenKey);
                    if (already) continue;
                    await env.POWER_KV.put(seenKey, "1", { expirationTtl: 3600 });
                  }
                  await markWhatsAppRead(env, msgId);
                  const msgType = String(msg?.type || "");
                  console.log(JSON.stringify({ event: "wa_inbound", type: msgType }));
                  if (msgType === "interactive") {
                    const interactiveId = String(
                      msg?.interactive?.list_reply?.id || msg?.interactive?.button_reply?.id || ""
                    ).trim();
                    const interactiveTitle = String(
                      msg?.interactive?.list_reply?.title || msg?.interactive?.button_reply?.title || ""
                    ).trim();
                    if (interactiveId.startsWith("m_open:")) {
                      const mid = interactiveId.slice("m_open:".length);
                      const [listObj, mState] = await Promise.all([getShoppingList(env), getMissionsState(env)]);
                      const mission = findMissionWa(listObj?.missions, mid);
                      if (mission) {
                        await sendWhatsAppMissionCard(env, mission, mState);
                      } else {
                        await sendWhatsAppText(env, "I couldn't find that item — send *list* to refresh.");
                      }
                      continue;
                    }
                    if (interactiveId.startsWith("m_toggle:")) {
                      const mid = interactiveId.slice("m_toggle:".length);
                      const res = await applyMissionAction(env, { type: "toggle_mission", id: mid }, ctx);
                      if (res.ok && res.mission) {
                        const mState = await getMissionsState(env);
                        await sendWhatsAppMissionCard(env, res.mission, mState);
                      } else {
                        await sendWhatsAppText(env, `⚠️ ${res.message}`);
                      }
                      continue;
                    }
                    if (interactiveId.startsWith("m_prio_pick:")) {
                      const mid = interactiveId.slice("m_prio_pick:".length);
                      const listObj = await getShoppingList(env);
                      const mission = findMissionWa(listObj?.missions, mid);
                      if (mission) {
                        await sendWhatsAppPriorityPicker(env, mission);
                      } else {
                        await sendWhatsAppText(env, "I couldn't find that item — send *list* to refresh.");
                      }
                      continue;
                    }
                    if (interactiveId.startsWith("m_prio:")) {
                      const parts = interactiveId.split(":");
                      const mid = parts[1] || "";
                      const lvl = parts[2] || "";
                      const res = await applyMissionAction(
                        env,
                        { type: "set_priority", id: mid, priority: lvl },
                        ctx
                      );
                      await sendWhatsAppText(env, res.ok ? `✅ ${res.message}` : `⚠️ ${res.message}`);
                      continue;
                    }
                    const mapped = WA_INTERACTIVE_MAP[interactiveId] || interactiveTitle;
                    if (mapped) {
                      await handleWhatsAppMessage(env, mapped, ctx);
                    }
                    continue;
                  }
                  if (msgType !== "text") {
                    await sendWhatsAppText(
                      env,
                      "I can only read text messages on WhatsApp right now — send me a quick text and I'll jump right on it!"
                    );
                    continue;
                  }
                  let replyToText = "";
                  const replyContextId = String(msg?.context?.id || "").trim();
                  if (replyContextId && env.POWER_KV) {
                    try {
                      const exact = await env.POWER_KV.get(`wa_alert:${replyContextId}`, "json");
                      if (exact?.text) {
                        replyToText = String(exact.text);
                      } else {
                        const lastAlert = await env.POWER_KV.get("wa_last_alert", "json");
                        if (lastAlert?.text) {
                          replyToText = `(most recent alert) ${String(lastAlert.text)}`;
                        }
                      }
                    } catch {}
                  }
                  await handleWhatsAppMessage(env, String(msg?.text?.body || "").trim(), ctx, replyToText);
                }
              }
            }
          })()
        );
        return new Response("OK", { status: 200 });
      }

      return new Response("Method Not Allowed", { status: 405 });
    }

    if (request.method === "POST" && url.pathname === "/telegram") {
      const secretHeader = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
      const valid = await timingSafeSecretMatch(secretHeader, env.TELEGRAM_WEBHOOK_SECRET || "");
      if (!valid) {
        return new Response("Forbidden", { status: 403 });
      }

      let update;
      try {
        update = await request.json();
      } catch {
        return new Response("Bad Request", { status: 400 });
      }

      const cb = update?.callback_query;
      if (cb) {
        const cbChatId = String(cb.message?.chat?.id ?? cb.from?.id ?? "");
        if (!env.TELEGRAM_CHAT_ID || cbChatId !== String(env.TELEGRAM_CHAT_ID)) {
          return new Response("OK", { status: 200 });
        }
        const cbMap = {
          cmd_status: "status",
          cmd_full: "full",
          cmd_check: "check",
          cmd_power_on: "power_on",
          cmd_power_off: "power_off",
        };
        const mappedCmd = cbMap[String(cb.data || "").trim()];
        ctx.waitUntil(
          (async () => {
            await answerCallbackQuery(env, cb.id);
            if (mappedCmd) {
              console.log(JSON.stringify({ event: "telegram_button", cmd: mappedCmd }));
              await handleTelegramCommand(env, mappedCmd);
            }
          })()
        );
        return new Response("OK", { status: 200 });
      }

      const msg = update?.message;
      if (!msg) {
        return new Response("OK", { status: 200 });
      }

      if (!env.TELEGRAM_CHAT_ID || String(msg.chat?.id ?? "") !== String(env.TELEGRAM_CHAT_ID)) {
        return new Response("OK", { status: 200 });
      }

      const cmd = String(msg.text || "").trim().toLowerCase();
      if (cmd) {
        console.log(JSON.stringify({ event: "telegram_command", cmd }));
        ctx.waitUntil(handleTelegramCommand(env, cmd));
      }
      return new Response("OK", { status: 200 });
    }

    return new Response("Not Found", { status: 404 });
  },

  async scheduled(controller, env, ctx) {
    const schedDate = new Date(controller.scheduledTime || Date.now());
    const schedMin = schedDate.getUTCMinutes();
    console.log(
      JSON.stringify({
        event: "cron_fired",
        cron: controller.cron,
        scheduledTime: controller.scheduledTime,
        schedMin,
      })
    );
    try {
      const pwr = await getSystemPowerState(env);
      if (pwr.ok && !pwr.isOn) {
        console.log(JSON.stringify({ event: "cron_skipped_paused", workflowState: pwr.state }));
        return;
      }
    } catch {}

    let ps5Enabled = true;
    try {
      const shoppingList = await getShoppingList(env);
      const ps5Mission = findMissionWa(shoppingList?.missions, "ps5");
      if (ps5Mission && ps5Mission.enabled === false) {
        ps5Enabled = false;
      }
    } catch {}

    // Run 5-minute XPRS 12-month NBE sniper on every cron tick (only when PS5 mission is active)
    if (ps5Enabled) {
      try {
        const snRes = await runXprsNbeSniper(env, { notifyOnChange: true });
        console.log(
          JSON.stringify({
            event: "xprs_sniper_tick",
            ok: snRes.ok,
            changed: snRes.changed,
            jackpot: snRes.jackpot,
            nbeMonths: snRes.snap?.nbeMonths || [],
          })
        );
      } catch (err) {
        console.log(JSON.stringify({ event: "xprs_sniper_error", error: String(err) }));
      }
    } else {
      console.log(JSON.stringify({ event: "xprs_sniper_skipped_ps5_paused" }));
    }

    // Keep GitHub backup & stale watchdog on the original 30-minute schedule (:20 and :50)
    if (schedMin === 20 || schedMin === 50) {
      const res = await dispatchGitHubWorkflow(env, { force: false, notifyStatus: false });
      if (!res.ok) {
        console.log(JSON.stringify({ event: "cron_dispatch_failed", status: res.status }));
        await sendTelegram(
          env,
          `<b>PS5 Watcher Health Alert</b>\nThe 30-minute online alarm clock could not start GitHub's backup check (code ${res.status}).`
        );
      } else {
        console.log(JSON.stringify({ event: "cron_dispatch_ok", status: res.status }));
      }

      if (ps5Enabled) {
        try {
          const state = await fetchLiveState(env);
          const watchdog = evaluateStaleWatchdog(state, Date.now());
          console.log(
            JSON.stringify({
              event: "watchdog_check",
              ageMinutes: watchdog.ageMinutes,
              isStale: watchdog.isStale,
              shouldAlert: watchdog.shouldAlert,
            })
          );
          if (watchdog.shouldAlert && watchdog.message) {
            await sendTelegram(env, watchdog.message);
          }
        } catch (err) {
          console.log(JSON.stringify({ event: "watchdog_error", error: String(err) }));
        }
      } else {
        console.log(JSON.stringify({ event: "watchdog_skipped_ps5_paused" }));
      }
    }
  },
};
