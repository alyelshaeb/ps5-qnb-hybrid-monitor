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
];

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

async function sendTelegram(env, text) {
  const resp = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      chat_id: env.TELEGRAM_CHAT_ID,
      text,
      parse_mode: "HTML",
      disable_web_page_preview: true,
    }),
  });
  return resp.ok;
}

async function dispatchGitHubWorkflow(env, { force = false, notifyStatus = false } = {}) {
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
        },
      }),
    }
  );
  return { ok: resp.ok, status: resp.status };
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

function formatCairoTimestamp(isoUtc) {
  if (!isoUtc) return "Unknown";
  const ms = Date.parse(isoUtc);
  if (Number.isNaN(ms)) return "Unknown";
  const cairoDate = new Date(ms + 2 * 60 * 60 * 1000);
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const month = months[cairoDate.getUTCMonth()];
  const day = cairoDate.getUTCDate();
  let hours = cairoDate.getUTCHours();
  const minutes = String(cairoDate.getUTCMinutes()).padStart(2, "0");
  const ampm = hours >= 12 ? "PM" : "AM";
  hours = hours % 12 || 12;
  return `${month} ${day}, ${hours}:${minutes} ${ampm} Cairo`;
}

function formatStatusHtml(state, heading = "Current PS5 & QNB Status") {
  const lastTimeText = formatCairoTimestamp(state?.last_run_timestamp);
  const sourceText = state?.last_run_source === "laptop" ? "Laptop" : "Online Backup";
  const decOffers = Array.isArray(state?.seen_offers?.qnb_dec_2026_18_24m)
    ? state.seen_offers.qnb_dec_2026_18_24m
    : [];
  const offerLine =
    decOffers.length > 0
      ? decOffers.join(", ")
      : "None yet (waiting for QNB December 18/24M update)";

  const lines = [
    `<b>${escapeHtml(heading)}</b>`,
    `<b>Last Checked:</b> ${escapeHtml(lastTimeText)} (${escapeHtml(sourceText)})`,
    `<b>QNB Dec 18/24M Offers:</b> ${escapeHtml(offerLine)}`,
    "",
    "<b>Store Stock &amp; Prices (1TB Disc):</b>",
  ];

  const stock = state?.seen_stock || {};
  for (const [key, label] of STORE_ORDER) {
    const entry = stock[key];
    if (entry) {
      const stockStr = entry.in_stock ? "IN STOCK" : "Out of stock";
      const priceStr =
        entry.price_egp !== null && entry.price_egp !== undefined
          ? ` — ${Math.round(Number(entry.price_egp)).toLocaleString("en-US")} EGP`
          : "";
      lines.push(`- ${escapeHtml(label)}: ${stockStr}${escapeHtml(priceStr)}`);
    } else {
      lines.push(`- ${escapeHtml(label)}: Not checked yet`);
    }
  }

  return lines.join("\n");
}

async function handleTelegramCommand(env, cmd) {
  if (cmd === "status" || cmd === "/status") {
    try {
      const state = await fetchLiveState(env);
      await sendTelegram(env, formatStatusHtml(state, "Current PS5 & QNB Status"));
    } catch (err) {
      console.log(JSON.stringify({ event: "status_fetch_error", error: String(err) }));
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
      "Got it! Starting a fresh online check of all 9 stores and QNB Egypt right now — I'll message you back as soon as it finishes (usually 2–4 minutes)."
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

  if (cmd === "help" || cmd === "/help" || cmd === "/start") {
    await sendTelegram(
      env,
      "<b>PS5 &amp; QNB Watcher Commands</b>\n- Send <b>status</b> for the latest prices and stock across all 9 stores.\n- Send <b>check</b> to run a fresh live check right now.\n- Send <b>help</b> to see this menu."
    );
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/health") {
      return Response.json({ ok: true, service: "ps5-qnb-monitor-worker" });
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

      const msg = update?.message;
      if (!msg) {
        return new Response("OK", { status: 200 });
      }

      if (String(msg.chat?.id ?? "") !== String(env.TELEGRAM_CHAT_ID ?? "")) {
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
    console.log(
      JSON.stringify({
        event: "cron_fired",
        cron: controller.cron,
        scheduledTime: controller.scheduledTime,
      })
    );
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
  },
};
