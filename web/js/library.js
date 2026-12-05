/* Library screen: tag tree (the folders, §16.1) + tag views. */

import { api } from "./api.js";

export async function renderLibrary(screen) {
  screen.innerHTML = `
    <h1>Library</h1>
    <p class="sub">Your files live here — a file can sit in many places at
      once. Tags are the folders.</p>
    <div id="tagtree" class="tagtree"></div>`;
  const tree = screen.querySelector("#tagtree");
  try {
    const tags = await api("/tags");
    if (!tags.length) {
      tree.innerHTML =
        '<div class="empty">No tags yet — upload and read files first.</div>';
      return;
    }
    const facets = {};
    for (const t of tags) {
      (facets[t.facet] = facets[t.facet] || []).push(t);
    }
    tree.innerHTML = Object.entries(facets).map(([facet, list]) => `
      <div class="facet">
        <div class="facet-name">${esc(facet)}</div>
        ${list.map((t) => `
          <a class="tagchip" href="#/library/tag/${t.id}">
            ${esc(t.name)} <span class="count">${t.count}</span>
          </a>`).join("")}
      </div>`).join("");
  } catch (err) {
    tree.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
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
