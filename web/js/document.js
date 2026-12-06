/* File card (§16.4) and Show-me viewer (§14.2) with ID masking applied
   to displayed text via [IC]/[passport] markers in the reader output. */

import { api } from "./api.js";
import { loader } from "./loading.js";

export async function renderCard(screen, id) {
  screen.innerHTML = `<div class="empty">${loader("Opening the file…")}</div>`;
  try {
    const card = await api(`/documents/${id}`);
    screen.innerHTML = `
      <h1>${esc(card.case_name || "Document")}</h1>
      <p class="sub">${esc(card.citation || "")} · ${esc(card.court || "")}
        · ${esc(card.decision_date || "")}</p>

      <div class="card">
        <h3>Tags</h3>
        <div>${card.tags.map((t) => `
          <a class="tagchip" href="#/library/tag/${t.id}">
            ${esc(t.facet)} · ${esc(t.name)}</a>`).join("") ||
          '<span class="meta">none yet</span>'}</div>
      </div>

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

      <div class="card">
        <h3>Authority for</h3>
        ${card.authority_for.map((a) => `
          <div style="margin-bottom:10px">
            <div>${esc(a.proposition)}</div>
            <a class="srcchip"
               href="#/doc/${id}/passages?focus=${a.passage_id}">
              ${esc(a.pinpoint)}</a>
          </div>`).join("") || '<span class="meta">—</span>'}
      </div>

      <div class="card">
        <h3>Cited in your library</h3>
        ${card.cites.map((c) => `
          <div class="meta clickable"
               style="cursor:pointer"
               onclick="location.hash='#/doc/${c.document_id}'">
            ${esc(c.case_name)} ${esc(c.citation || "")}</div>`).join("")
          || '<span class="meta">—</span>'}
        <h3 style="margin-top:12px">Cited by (in your library)</h3>
        ${card.cited_by.map((c) => `
          <div class="meta" style="cursor:pointer"
               onclick="location.hash='#/doc/${c.document_id}'">
            ${esc(c.case_name)} ${esc(c.citation || "")}</div>`).join("")
          || '<span class="meta">—</span>'}
      </div>

      <button class="btn primary" id="open-pdf">Open PDF</button>`;

    screen.querySelector("#open-pdf").onclick = () => {
      window.open(`/api/${api._ws || "demo"}/documents/${id}/pdf`, "_blank");
    };
  } catch (err) {
    screen.innerHTML = `<div class="empty error">${esc(err.message)}</div>`;
  }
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
