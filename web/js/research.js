/* Research screen: search + brief with source chips + outline copy. */

import { api } from "./api.js";

export async function renderResearch(screen) {
  screen.innerHTML = `
    <h1>Research</h1>
    <p class="sub">Ask in BM or English. Every answer quotes your own
      files — nothing invented.</p>
    <div class="searchbar">
      <input id="q" type="search" placeholder="e.g. cases on setting aside a default judgment"
             autocomplete="off">
      <button class="btn primary" id="go">Search</button>
    </div>
    <div id="results"></div>`;

  const input = screen.querySelector("#q");
  const results = screen.querySelector("#results");
  const go = screen.querySelector("#go");

  const run = () => {
    const q = input.value.trim();
    if (!q) return;
    location.hash = `#/research?q=${encodeURIComponent(q)}`;
  };
  go.onclick = run;
  input.onkeydown = (e) => { if (e.key === "Enter") run(); };
  results.innerHTML = '<div class="empty">Type a question to begin.</div>';
}

export async function renderBrief(screen, question) {
  screen.innerHTML = `
    <h1>Research</h1>
    <div class="searchbar">
      <input id="q" type="search" value="${escAttr(question)}" autocomplete="off">
      <button class="btn primary" id="go">Search</button>
    </div>
    <div id="brief" class="brief"><span class="spinner"></span>
      Preparing the brief…</div>`;

  const input = screen.querySelector("#q");
  screen.querySelector("#go").onclick = () => {
    const q = input.value.trim();
    if (q) location.hash = `#/research?q=${encodeURIComponent(q)}`;
  };
  input.onkeydown = (e) => { if (e.key === "Enter")
    location.hash = `#/research?q=${encodeURIComponent(input.value.trim())}`; };

  const briefEl = screen.querySelector("#brief");
  try {
    const [brief, hits] = await Promise.all([
      api("/brief", { method: "POST",
                     body: JSON.stringify({ question }) }),
      api(`/search?q=${encodeURIComponent(question)}`),
    ]);
    renderBriefInto(briefEl, brief, hits, question);
  } catch (err) {
    briefEl.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
}

function renderBriefInto(el, brief, hits, question) {
  const src = (s) =>
    `<a class="srcchip" href="#/doc/${s.document_id}/passages?focus=${s.passage_id}"
        title="${escAttr(s.quote || "")}">
       ${esc(s.case_name || "case")} ${esc(s.pinpoint || "")}</a>`;

  const item = (it) => `
    <div class="card">
      <div class="prop-text">${esc(it.text)}</div>
      <div>${(it.sources || []).map(src).join("")}</div>
    </div>`;

  el.innerHTML = `
    <div class="card">
      <h3>Research brief — ${esc(question)}</h3>
      <div class="dbblock">From your library:
        <b>${hits.length}</b> matching files</div>
      ${brief.landmark?.length ? `<div class="dbblock">Landmark:
        <b>${esc(brief.landmark[0].case_name)}</b> — cited by
        ${brief.landmark[0].cited_by} of your cases</div>` : ""}
      ${brief.most_recent?.length ? `<div class="dbblock">Most recent:
        <b>${esc(brief.most_recent[0].case_name)}</b>
        (${esc(brief.most_recent[0].decision_date || "")})</div>` : ""}
      ${brief.not_in_library?.length ? `<div class="dbblock">
        Not in your library:
        ${brief.not_in_library.slice(0, 3).map((n) =>
          `<span class="pill">${esc(n.case_name)} · cited ${n.cited}×</span>`
        ).join(" ")}</div>` : ""}
    </div>
    <div class="prop">
      ${(brief.principles || []).map(item).join("")}
    </div>
    <div class="columns">
      <div class="col"><h4>${esc(brief.columns.for)}</h4>
        ${(brief.for || []).map(item).join("") ||
          '<div class="empty">—</div>'}</div>
      <div class="col"><h4>${esc(brief.columns.against)}</h4>
        ${(brief.against || []).map(item).join("") ||
          '<div class="empty">—</div>'}</div>
    </div>
    <button class="btn" id="copy-outline">Copy as submission outline</button>
    <div id="copied" class="meta" hidden>Copied.</div>`;

  el.querySelector("#copy-outline").onclick = () => {
    const lines = [`${question}`, ""];
    for (const p of brief.principles || []) {
      lines.push(`• ${p.text}`);
      for (const s of p.sources || []) {
        lines.push(`    ${s.case_name} ${s.citation || ""} ${s.pinpoint}:` +
                   ` "${s.quote || ""}"`);
      }
    }
    for (const [label, col] of [[brief.columns.for, brief.for],
                                [brief.columns.against, brief.against]]) {
      lines.push("", label.toUpperCase());
      for (const p of col || []) {
        lines.push(`• ${p.text}`);
        for (const s of p.sources || []) {
          lines.push(`    ${s.case_name} ${s.citation || ""} ${s.pinpoint}:` +
                     ` "${s.quote || ""}"`);
        }
      }
    }
    navigator.clipboard.writeText(lines.join("\n")).then(() => {
      const note = el.querySelector("#copied");
      note.hidden = false;
      setTimeout(() => { note.hidden = true; }, 1500);
    });
  };
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
function escAttr(s) { return esc(s); }
