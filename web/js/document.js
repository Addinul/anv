/* File card (§16.4) and Show-me viewer (§14.2) with ID masking applied
   to displayed text via [IC]/[passport] markers in the reader output.
   Non-judgment files (letters, emails, notices) get their own card:
   type, summary, and the dates found in them — no judgment furniture. */

import { api, WS } from "./api.js";
import { loader } from "./loading.js";

const TYPE_WORDS = {
  client_letter: "Client letter",
  hearing_notice: "Hearing notice",
  appointment: "Appointment",
  other_legal: "Other legal document",
};

function whenMYT(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return String(iso || "");
  return d.toLocaleDateString("en-MY",
    { weekday: "short", day: "numeric", month: "short", year: "numeric",
      timeZone: "Asia/Kuala_Lumpur" })
    + " · " + d.toLocaleTimeString("en-MY",
      { hour: "numeric", minute: "2-digit", timeZone: "Asia/Kuala_Lumpur" });
}

export async function renderCard(screen, id) {
  screen.innerHTML = `<div class="empty">${loader("Opening the file…")}</div>`;
  try {
    const card = await api(`/documents/${id}`);
    const isJudgment = !card.doc_type || card.doc_type === "judgment";
    screen.innerHTML = isJudgment
      ? judgmentCard(card, id)
      : clientFileCard(card, id);

    screen.querySelector("#open-pdf").onclick = () => {
      window.open(`/api/${WS}/documents/${id}/pdf`, "_blank");
    };
  } catch (err) {
    screen.innerHTML = `<div class="empty error">${esc(err.message)}</div>`;
  }
}

function judgmentCard(card, id) {
  // join only the parts that exist — no ". ." for missing fields
  const sub = [card.citation, card.court, card.decision_date]
    .filter(Boolean).map(esc).join(" · ");
  return `
      <h1>${esc(card.case_name || "Document")}</h1>
      ${headRow(sub)}
      ${tagRow(card.tags)}

      ${card.ai_summary ? `
      <div class="card">
        <h3>AI summary · check it against the judgment</h3>
        <div>${esc(card.ai_summary)}</div>
      </div>` : ""}

      ${card.summary ? `
      <div class="card">
        <h3>Headnote (publisher's summary)</h3>
        <div>${esc(card.summary)}</div>
      </div>` : ""}

      ${card.authority_for.length ? `
      <div class="card">
        <h3>Authority for</h3>
        ${card.authority_for.map((a) => `
          <div style="margin-bottom:10px">
            <div>${esc(a.proposition)}</div>
            <a class="srcchip"
               href="#/doc/${id}/passages?focus=${a.passage_id}">
              ${esc(a.pinpoint)}</a>
          </div>`).join("")}
      </div>` : ""}

      ${citeCard("Cited in your library", card.cites)}
      ${citeCard("Cited by (in your library)", card.cited_by)}`;
}

/* Claude polish (1A, 7 Dec): sections with nothing in them are left out
   instead of showing a lone dash; Open PDF sits beside the citation. */
function citeCard(title, rows) {
  if (!rows || !rows.length) return "";
  return `
      <div class="card">
        <h3>${esc(title)}</h3>
        ${rows.map((c) => `
          <a class="meta clickable" href="#/doc/${c.document_id}">
            ${esc(c.case_name)} ${esc(c.citation || "")}</a>`).join("")}
      </div>`;
}

function headRow(sub) {
  return `
      <div class="card-head">
        ${sub ? `<p class="sub">${sub}</p>` : ""}
        <button class="btn primary" id="open-pdf">Open PDF</button>
      </div>`;
}

/* Tag chips show the tag's own name; the facet (topic, court, …) is in
   the tooltip, not printed as "topic · …". */
function tagRow(tags) {
  if (!tags || !tags.length) return "";
  return `
      <div class="tagrow">${tags.map((t) => `
        <a class="tagchip" href="#/library/tag/${t.id}"
           title="${esc(t.facet)}">${esc(t.name)}</a>`).join("")}</div>`;
}

function clientFileCard(card, id) {
  const type = TYPE_WORDS[card.doc_type] || "Document";
  const received = card.received_at
    ? "received " + new Date(card.received_at)
        .toLocaleDateString("en-MY",
          { day: "numeric", month: "short", year: "numeric" })
    : "";
  const events = card.events || [];
  return `
      <h1>${esc(card.title || "Document")}</h1>
      ${headRow([type, received].filter(Boolean).map(esc).join(" · "))}
      ${tagRow(card.tags)}

      <div class="card">
        <h3>Summary</h3>
        ${card.file_summary
          ? `<div>${esc(card.file_summary)}</div>`
          : '<span class="meta">No summary yet</span>'}
      </div>

      <div class="card">
        <h3>Dates from this file</h3>
        ${events.length ? events.map((e) => `
          <div style="margin-bottom:10px">
            <div>${esc(e.title)}</div>
            <span class="meta">${esc(whenMYT(e.starts_at))}${e.location
              ? " · " + esc(e.location) : ""}</span>
            ${e.status === "proposed" ? `
              <a class="tagchip" href="#/agenda">needs your OK</a>` : ""}
          </div>`).join("")
        : '<span class="meta">No dates found in this file</span>'}
      </div>`;
}

export async function renderViewer(screen, id, focus) {
  screen.innerHTML = `<div class="empty">${loader("Opening the file…")}</div>`;
  try {
    const rows = await api(`/documents/${id}/passages`);
    let card = null;
    try { card = await api(`/documents/${id}`); } catch (e) { /* optional */ }
    screen.innerHTML = `
      <h1>${esc(card?.case_name || "Show me")}</h1>
      <p class="sub">${esc(card?.citation || "")} — passages
        ${focus ? "(highlighted passage first)" : ""}</p>
      <div id="passages">${rows.map((p) => `
        <div class="passage ${p.highlight ? "highlight" : ""}"
             id="p${p.passage_id}">
          <span class="pin">${esc(p.section)} ·
            ${p.para_no != null ? `[${p.para_no}]` : ""}
            ${p.report_page != null ? `at ${p.report_page}` : ""}
            (PDF p.${p.pdf_page})</span>
          ${esc(p.text)}
        </div>`).join("")}</div>`;
    const target = screen.querySelector(`#p${focus}`);
    if (target) target.scrollIntoView({ block: "center" });
  } catch (err) {
    screen.innerHTML = `<div class="empty error">${esc(err.message)}</div>`;
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
