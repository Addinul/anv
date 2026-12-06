/* "Runs on ILMU" panel (§8.8, F12): the ai_calls log, read-only.
   Every number shown was written to the database by the ilmu wrapper. */

import { api } from "./api.js";
import { loader } from "./loading.js";

const TZ = "Asia/Kuala_Lumpur";
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function fmtTime(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ, day: "numeric", month: "short",
    hour: "2-digit", minute: "2-digit", hour12: false,
  }).formatToParts(d);
  const get = (t) => (parts.find((p) => p.type === t) || {}).value || "";
  return `${get("month")} ${get("day")} ${get("hour")}:${get("minute")}`;
}

function rm(v) {
  if (v === null || v === undefined) return "";
  return Number(v).toFixed(4);
}

function num(v) {
  if (v === null || v === undefined) return "—";   // e.g. embeddings: no output tokens
  return Number(v).toLocaleString("en-MY");
}

export async function renderIlmu(screen) {
  screen.innerHTML = `
    <h1>Runs on ILMU</h1>
    <div id="panel">${loader("Loading the call log…")}</div>`;
  const panel = screen.querySelector("#panel");
  try {
    const data = await api("/ai-calls");
    panel.innerHTML = renderPanel(data);
  } catch (err) {
    panel.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
}

function renderPanel(data) {
  const region = data.host_region;
  const hosting = !region ? "" :
    region.toLowerCase().includes("malaysia")
      ? `<p class="sub">App hosted in Azure Malaysia West.</p>`
      : `<p class="sub">App hosted in: ${esc(region)}</p>`;
  const overall = data.overall || { calls: 0, est_rm: null };

  if (!overall.calls) {
    return `
      <p class="sub">AI processing: ILMU API, in Malaysia. Content storage:
        off for every request (X-ILMU-No-Capture).</p>
      ${hosting}
      <div class="empty">No AI calls yet in this workspace.</div>`;
  }

  const models = (data.totals || []).map((m) => `
    <tr>
      <td>${esc(m.model)}</td>
      <td class="num">${num(m.calls)}</td>
      <td class="num">${num(m.prompt_tokens)}</td>
      <td class="num">${num(m.completion_tokens)}</td>
      <td class="num">${rm(m.est_rm)}</td>
    </tr>`).join("");

  const calls = (data.calls || []).map((c) => `
    <tr class="${c.ok ? "" : "failed"}">
      <td>${esc(fmtTime(c.at))}</td>
      <td>${esc(c.feature)}</td>
      <td>${esc(c.model)}</td>
      <td class="num">${num(c.prompt_tokens)} / ${num(c.completion_tokens)}</td>
      <td class="num">${rm(c.est_rm)}</td>
      <td class="num">${num(c.latency_ms)}</td>
      <td>${c.no_capture ? "✓ not stored" : ""}${c.ok ? "" : " failed"}</td>
    </tr>`).join("");

  return `
    <p class="sub">AI processing: ILMU API, in Malaysia. Content storage:
      off for every request (X-ILMU-No-Capture).</p>
    ${hosting}
    <div class="dbblock">${num(overall.calls)} AI calls ·
      est. RM ${rm(overall.est_rm)}</div>
    <h3>By model</h3>
    <div class="tablewrap">
      <table class="ilmu-table">
        <thead><tr><th>Model</th><th class="num">Calls</th>
          <th class="num">Tokens in</th><th class="num">Tokens out</th>
          <th class="num">Est. RM</th></tr></thead>
        <tbody>${models}</tbody>
      </table>
    </div>
    <h3>Last ${Math.min(50, (data.calls || []).length)} calls</h3>
    <div class="tablewrap">
      <table class="ilmu-table">
        <thead><tr><th>Time</th><th>Feature</th><th>Model</th>
          <th class="num">Tokens in / out</th><th class="num">Est. RM</th>
          <th class="num">Latency (ms)</th><th>Storage</th></tr></thead>
        <tbody>${calls}</tbody>
      </table>
    </div>`;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
