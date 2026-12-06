/* Folders page (UI refresh, 7 Dec): the folder grid that used to live on
   Today, now on its own route (#/folders) at every screen size. The
   sub-idea chips stay on Today. */

import { api } from "./api.js";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

export async function renderFoldersPage(screen) {
  const t = await api("/today");

  const folders = t.folders.length
    ? t.folders.map((f) => `
        <a class="folder" href="#/library?tag=${Number(f.tag_ids[0])}">
          <span class="folder-icon" aria-hidden="true"></span>
          <span class="folder-name">${esc(f.name)}</span>
          <span class="folder-count">${plural(f.count, "file", "files")}</span>
          ${f.children.length ? `<span class="folder-subs">${f.children
            .map((c) => esc(c.name)).join(" · ")}</span>` : ""}
        </a>`).join("")
    : `<p class="quiet">Your folders appear here once the first files
       are read. <a href="#/inbox">Add files</a></p>`;

  screen.innerHTML = `
    <h1 class="fade">Your folders</h1>
    <p class="sub fade">${plural(t.library_count, "file", "files")} ·
      one file can sit in several folders</p>
    <div class="folders fade">${folders}</div>`;
}
