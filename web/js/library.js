/* Library screen: judgment list with topic/court/year/language filters
   (R20) + tag views. Selection lives in the hash (#/library?tag=3&tag=7). */

import { api } from "./api.js";
import { skeletonRows } from "./loading.js";

const FACETS = ["topic", "court", "year", "language"];
const LANGUAGES = { en: "English", ms: "Bahasa Malaysia" };
const FACET_LABELS = { topic: "Topic", court: "Court", year: "Year",
                       language: "Language" };

export async function renderLibrary(screen, params) {
  const selected = new Set(params.getAll("tag").map(Number)
    .filter((n) => Number.isInteger(n) && n > 0));

  screen.innerHTML = `
    <h1>Library</h1>
    <p class="sub" id="doccount"></p>
    <p class="sub" style="margin:0 0 8px; font-size:0.85em; color:#6b7280;">
      Open on laptop: this library can also live as real folders on your
      computer — download the repo, then run
      <code>python scripts\\anv_sync.py --workspace demo</code> (see the
      README section "Folder sync on your laptop").</p>
    <div class="searchbar">
      <input id="q" type="search" autocomplete="off"
             placeholder="Search the library…">
      <button class="btn primary" id="go">Search</button>
    </div>
    <details class="filterbox" id="filterbox">
      <summary>Filters${selected.size ? ` · ${selected.size} on` : ""}</summary>
      <div id="filters" class="filters"></div>
    </details>
    <div id="doclist" class="doclist">${skeletonRows(3)}</div>`;
  // open on wide screens; on a phone the list comes first (Claude polish)
  const box = screen.querySelector("#filterbox");
  box.open = selected.size > 0 || window.matchMedia("(min-width: 700px)").matches;

  const input = screen.querySelector("#q");
  const run = () => {
    const q = input.value.trim();
    if (q) location.hash = `#/research?q=${encodeURIComponent(q)}`;
  };
  screen.querySelector("#go").onclick = run;
  input.onkeydown = (e) => { if (e.key === "Enter") run(); };

  try {
    const [tags, docs] = await Promise.all([
      api("/tags"),
      api(selected.size
        ? `/documents?${[...selected].map((id) => `tag=${id}`).join("&")}`
        : "/documents"),
    ]);
    renderFilters(screen.querySelector("#filters"), tags, selected);
    renderDocs(screen.querySelector("#doclist"), docs, screen);
  } catch (err) {
    screen.querySelector("#doclist").innerHTML =
      `<div class="error">${esc(err.message)}</div>`;
  }
}

function renderFilters(el, tags, selected) {
  const facetTags = FACETS
    .map((f) => [f, tags.filter((t) => t.facet === f)])
    .filter(([, list]) => list.some((t) => chipLabel(t) && t.count > 0));

  const chip = (t, child) => {
    const isSel = selected.has(t.id);
    const children = child ? [] : tags.filter(
      (c) => c.parent_id === t.id && c.count > 0);
    return `
      <span class="tagchip${isSel ? " chip-selected" : ""}${child ? " chip-child" : ""}"
            role="button" tabindex="0" data-id="${t.id}">
        ${esc(chipLabel(t))} <span class="count">${t.count}</span>
      </span>
      ${isSel ? children.map((c) => chip(c, true)).join("") : ""}`;
  };

  el.innerHTML = facetTags.map(([facet, list]) => {
    const tops = list.filter((t) => !t.parent_id && t.count > 0);
    return `
      <div class="facet">
        <div class="facet-name">${esc(FACET_LABELS[facet] || facet)}</div>
        ${tops.map((t) => chip(t)).join("")}
      </div>`;
  }).join("") + (selected.size
    ? '<a href="#/library" class="clearlink">Clear filters</a>'
    : "");

  el.querySelectorAll(".tagchip").forEach((c) => {
    const id = Number(c.dataset.id);
    const toggle = () => {
      const next = new Set(selected);
      if (next.has(id)) next.delete(id); else next.add(id);
      const qs = [...next].map((n) => `tag=${n}`).join("&");
      location.hash = next.size ? `#/library?${qs}` : "#/library";
    };
    c.onclick = toggle;
    c.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault(); toggle();
      }
    };
  });
}

function chipLabel(t) {
  if (t.facet === "language") {
    return LANGUAGES[String(t.name).trim().toLowerCase()] ?? String(t.name);
  }
  return t.name;
}

function renderDocs(el, docs, screen) {
  const count = screen.querySelector("#doccount");
  count.textContent = docs.length === 1
    ? "1 document" : `${docs.length} documents`;
  if (!docs.length) {
    el.innerHTML = '<div class="empty">No documents match these filters.</div>';
    return;
  }
  el.innerHTML = docs.map((d) => `
    <div class="card clickable" onclick="location.hash='#/doc/${d.document_id}'">
      <h3>${esc(d.case_name || "")}</h3>
      <div class="meta">${esc([d.court, d.decision_date].filter(Boolean).join(" · "))}</div>
      ${d.summary ? `<div class="meta">${esc(d.summary)}</div>` : ""}
      ${(d.topics || []).length
        ? `<div class="card-tags">${d.topics.map((t) =>
            `<span class="srcchip">${esc(t)}</span>`).join("")}</div>`
        : ""}
    </div>`).join("");
}

export async function renderTagView(screen, tagId) {
  screen.innerHTML = `
    <h1 id="tagtitle">Tag</h1>
    <p class="sub">Files carrying this tag.</p>
    <div id="docs"></div>`;
  try {
    const data = await api(`/tags/${tagId}/documents`);
    screen.querySelector("#tagtitle").textContent = data.tag.name;
    const docs = screen.querySelector("#docs");
    if (!data.documents.length) {
      docs.innerHTML = '<div class="empty">No files carry this tag.</div>';
      return;
    }
    docs.innerHTML = data.documents.map((d) => `
      <div class="card clickable" onclick="location.hash='#/doc/${d.document_id}'">
        <h3>${esc(d.case_name || d.original_name)}</h3>
        <div class="meta">${esc(d.citation || "")}</div>
      </div>`).join("");
  } catch (err) {
    screen.querySelector("#docs").innerHTML =
      `<div class="error">${esc(err.message)}</div>`;
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
