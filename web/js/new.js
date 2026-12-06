/* "New since <day>" page (UI refresh, 7 Dec). The new files of the day
   grouped under fold-out headings by doc_type (TypeE.dc.html) — all
   headings start CLOSED (owner's choice; the mock-up shows them open).
   Every heading shows even when empty, greyed and not tappable. */

import { api } from "./api.js";
import { since } from "./today.js";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

/* Claude polish (touch-up): show "Notice of hearing" rather than
   "Notice_of_hearing.pdf" */
function cleanName(name) {
  return String(name ?? "").replace(/\.(pdf|docx?|txt|eml|msg)$/i, "")
    .replace(/_+/g, " ").trim();
}

function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

const GROUPS = [
  { label: "Hearings", empty: "No new hearings",
    match: (t) => t === "hearing_notice" },
  { label: "Appointments", empty: "No new appointments",
    match: (t) => t === "appointment" },
  { label: "Letters and emails", empty: "No new letters or emails",
    match: (t) => t === "client_letter" },
  { label: "Judgments", empty: "No new judgments",
    match: (t) => t === "judgment" },
  { label: "Other", empty: "Nothing else new",
    match: (t) => t !== "hearing_notice" && t !== "appointment"
      && t !== "client_letter" && t !== "judgment" },
];

export async function renderNewPage(screen) {
  const t = await api("/today");
  const groups = GROUPS.map((g) => ({
    ...g,
    files: t.new_files.filter((f) => g.match(f.doc_type)),
  }));

  screen.innerHTML = `
    <h1 class="fade">New ${esc(since(t.since))}</h1>
    <p class="sub fade">${plural(t.new_count, "new file", "new files")}${t.new_count ? " · tap a heading to open it" : ""}</p>
    <div id="groups">
      ${groups.map((g) => {
        const empty = !g.files.length;
        return `
        <div class="fgroup ${empty ? "is-empty" : "has"}" data-g="${esc(g.label)}">
          <button class="gh" aria-expanded="false"
                  ${empty ? "disabled" : ""}>
            <span class="gh-name">${esc(g.label)}</span>
            ${empty ? `<span class="gh-hint">${esc(g.empty)}</span>` : ""}
            <span class="badge">${g.files.length}</span>
            ${empty ? "" : '<span class="arrow" aria-hidden="true">+</span>'}
          </button>
          <div class="gitems" hidden></div>
        </div>`;
      }).join("")}
    </div>`;

  for (const groupEl of screen.querySelectorAll(".fgroup.has")) {
    const btn = groupEl.querySelector(".gh");
    const box = groupEl.querySelector(".gitems");
    const files = groups.find(
      (g) => g.label === groupEl.dataset.g).files;
    box.innerHTML = files.map((f) => `
      <div class="it"><a href="#/doc/${Number(f.document_id)}">
        <div class="it-name">${esc(cleanName(f.name))}</div>
        ${f.citation || f.summary
          ? `<div class="it-sub">${esc(f.citation || f.summary)}</div>` : ""}
      </a></div>`).join("");
    btn.onclick = () => {
      const open = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", String(!open));
      btn.querySelector(".arrow").textContent = open ? "+" : "−";
      box.hidden = open;
    };
  }
}
