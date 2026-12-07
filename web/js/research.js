/* Research screen: search + brief with source chips + outline copy.
   While the brief is prepared the question sits in a navy chat bubble,
   the quill-on-ink-line loader runs and a skeleton of the brief shimmers
   underneath (SkelResearch.dc.html). */

import { api } from "./api.js";
import { loader } from "./loading.js";

const BRIEF_MSGS = ["Searching your files…", "Pulling the exact quotes…",
                    "Writing your brief…"];

/* The skeleton of the brief: title bar, paragraph lines and two quote
   blocks with a brass left border and a pill-shaped citation. */
function briefSkeleton() {
  return `
  <div class="skel-brief" aria-hidden="true">
    <div class="sk" style="width:60%;height:16px"></div>
    <div class="sk" style="width:100%"></div>
    <div class="sk" style="width:94%"></div>
    <div class="sk" style="width:70%"></div>
    <div class="skel-quote">
      <div class="sk" style="width:96%"></div>
      <div class="sk" style="width:80%"></div>
      <div class="sk" style="width:38%;height:18px;border-radius:999px"></div>
    </div>
    <div class="sk" style="width:100%"></div>
    <div class="sk" style="width:88%"></div>
    <div class="skel-quote">
      <div class="sk" style="width:90%"></div>
      <div class="sk" style="width:66%"></div>
      <div class="sk" style="width:44%;height:18px;border-radius:999px"></div>
    </div>
  </div>`;
}

export async function renderResearch(screen) {
  screen.innerHTML = `
    <h1>Ask</h1>
    <p class="sub">Ask in BM or English. Every answer quotes your own
      files — nothing invented.</p>
    <div class="searchbar">
      <input id="q" type="search" placeholder="Ask a legal question"
             aria-label="Ask a legal question" autocomplete="off">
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
  results.innerHTML = askStart([]);
  // Claude polish (3B, 7 Dec; the owner may revisit this layout):
  // example questions come from the library's own topics, never
  // hardcoded, so the demo and his real workspace each suggest their own.
  try {
    const t = await api("/today");
    const ideas = (t.folders || []).flatMap((f) => f.children || [])
      .map((c) => c.name).filter(Boolean).slice(0, 3);
    if (ideas.length && !location.hash.includes("?q=")) {
      results.innerHTML = askStart(ideas);
    }
  } catch (_) { /* no examples is fine; the steps still show */ }
}

function askStart(ideas) {
  return `
    ${ideas.length ? `<div class="ideas ask-ideas"><span class="quiet">Try</span>
      ${ideas.map((n) => `<a class="tagchip" href="#/research?q=${
        encodeURIComponent(n)}">${esc(n)}</a>`).join("")}</div>` : ""}
    <ol class="ask-steps">
      <li>Oratrice finds the passages in your files that answer it.</li>
      <li>You get a short brief, each point with its quote.</li>
      <li>Tap a quote to see it in the judgment.</li>
    </ol>`;
}

export async function renderBrief(screen, question) {
  screen.innerHTML = `
    <h1>Ask</h1>
    <div class="searchbar">
      <input id="q" type="search" value="${escAttr(question)}" autocomplete="off">
      <button class="btn primary" id="go">Search</button>
    </div>
    <div class="qbubble">${esc(question)}</div>
    <div id="loader">${loader(BRIEF_MSGS)}</div>
    <div id="brief" class="skel-card">${briefSkeleton()}</div>`;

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
    screen.querySelector("#loader").remove();
    renderBriefInto(briefEl, brief, hits, question);
  } catch (err) {
    screen.querySelector("#loader").remove();
    briefEl.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
}

/* Claude polish (temporary, 7 Dec): when the brief has no points, nothing
   in the library answers the question, so say so instead of showing a
   file count and library-wide cases as if they matched. The proper search
   fix (relevance floor) is ILMUcode's Prompt H. */
function noAnswer(el, question) {
  el.innerHTML = `
    <div class="card fade">
      <h3>Nothing in your library answers this</h3>
      <p class="sub">Oratrice only answers from your own files, so it
        won't guess. Nothing matched “${esc(question)}”.</p>
      <div id="no-answer-ideas"></div>
    </div>`;
  api("/today").then((t) => {
    const ideas = (t.folders || []).flatMap((f) => f.children || [])
      .map((c) => c.name).filter(Boolean).slice(0, 3);
    const box = el.querySelector("#no-answer-ideas");
    if (box && ideas.length) {
      box.innerHTML = `<div class="ideas ask-ideas"><span class="quiet">Try</span>
        ${ideas.map((n) => `<a class="tagchip" href="#/research?q=${
          encodeURIComponent(n)}">${esc(n)}</a>`).join("")}</div>`;
    }
  }).catch(() => {});
}

function renderBriefInto(el, brief, hits, question) {
  const points = (brief.principles || []).length + (brief.for || []).length +
    (brief.against || []).length;
  if (!points) { noAnswer(el, question); return; }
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
    <div class="card fade">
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
    <div class="prop fade">
      ${(brief.principles || []).map(item).join("")}
    </div>
    <div class="columns fade">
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
