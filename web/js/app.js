/* ANV app: hash router + screen mounting. Vanilla JS, no build step. */

import { api, WS } from "./api.js";
import { renderInbox } from "./inbox.js";
import { renderLibrary, renderTagView } from "./library.js";
import { renderResearch, renderBrief } from "./research.js";
import { renderCard, renderViewer } from "./document.js";
import { renderLanding } from "./landing.js";
import { renderIlmu } from "./ilmu.js";

const screen = document.getElementById("screen");
const nav = document.getElementById("nav");
const wsLabel = document.getElementById("workspace-label");

wsLabel.textContent = WS;

const routes = [
  { hash: "#/inbox", render: () => renderInbox(screen) },
  { hash: "#/library", render: (id, focus, params) =>
      renderLibrary(screen, params) },
  { hash: "#/library/tag/:id", render: (id) => renderTagView(screen, id) },
  { hash: "#/research", render: (rest) => renderResearch(screen, rest) },
  { hash: "#/ilmu", render: () => renderIlmu(screen) },
  { hash: "#/doc/:id", render: (id) => renderCard(screen, id) },
  { hash: "#/doc/:id/passages", render: (id, focus) =>
      renderViewer(screen, id, focus) },
];

function parseHash() {
  const h = location.hash || "#/research";
  for (const route of routes) {
    const pattern = route.hash.replace(/:(\w+)/g, "(?<$1>[^/]+)");
    const m = h.match(`^${pattern}(?:\\?(?<query>.*))?$`);
    if (m) {
      const params = new URLSearchParams(m.groups.query || "");
      return { route, m, params };
    }
  }
  return null;
}

function setActiveNav() {
  const h = location.hash || "#/research";
  for (const a of nav.querySelectorAll("a")) {
    a.classList.toggle("active", h.startsWith(a.getAttribute("href")));
  }
}

async function route() {
  setActiveNav();
  const parsed = parseHash();
  if (!parsed) {
    screen.innerHTML = '<div class="empty">Not found.</div>';
    return;
  }
  const { route: r, m, params } = parsed;
  screen.innerHTML = '<div class="empty"><span class="spinner"></span></div>';
  try {
    if (r.hash === "#/research" && params.get("q")) {
      await renderBrief(screen, params.get("q"));
    } else {
      await r.render(m.groups.id, params.get("focus"), params);
    }
  } catch (err) {
    screen.innerHTML =
      `<div class="empty error">${escapeHtml(err.message)}</div>`;
  }
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

// the demo workspace opens straight into Research; the real workspace
// shows the landing (sign-in) view first (§16.2)
if (WS === "demo") {
  if (!location.hash) location.hash = "#/research";
  window.addEventListener("hashchange", route);
  route();
} else {
  renderLanding(screen, () => {
    location.hash = "#/research";
    window.addEventListener("hashchange", route);
    route();
  });
}
