/* ANV app: hash router + screen mounting. Vanilla JS, no build step. */

import { api, WS } from "./api.js";
import { renderAgenda } from "./agenda.js";
import { renderInbox } from "./inbox.js";
import { renderLibrary, renderTagView } from "./library.js";
import { renderResearch, renderBrief } from "./research.js";
import { renderCard, renderViewer } from "./document.js";
import { renderLanding } from "./landing.js";
import { renderIlmu } from "./ilmu.js";
import { renderToday } from "./today.js";

const screen = document.getElementById("screen");
const nav = document.getElementById("nav");
const wsLabel = document.getElementById("workspace-label");

wsLabel.textContent = WS;

const routes = [
  { hash: "#/today", render: () => renderToday(screen) },
  { hash: "#/inbox", render: () => renderInbox(screen) },
  { hash: "#/library", render: (id, focus, params) =>
      renderLibrary(screen, params) },
  { hash: "#/library/tag/:id", render: (id) => renderTagView(screen, id) },
  { hash: "#/research", render: (rest) => renderResearch(screen, rest) },
  { hash: "#/ilmu", render: () => renderIlmu(screen) },
  { hash: "#/agenda", render: () => renderAgenda(screen) },
  { hash: "#/doc/:id", render: (id) => renderCard(screen, id) },
  { hash: "#/doc/:id/passages", render: (id, focus) =>
      renderViewer(screen, id, focus) },
];

function parseHash() {
  const h = location.hash || "#/today";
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
  const h = location.hash || "#/today";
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

// Boot (Claude clean-up, 6 Dec). The demo opens straight into Research;
// the owner's workspace needs a session. Before this fix the sign-in form
// was unreachable (demo skipped the landing; the sidebar button was hidden
// and unwired) and a successful sign-in reloaded back to the landing.
// /api/real/inbox answers 503 (owner workspace not configured), 401 (not
// signed in) or 200 (signed in).
const toggle = document.getElementById("ws-toggle");

function startApp() {
  if (!location.hash) location.hash = "#/today";
  window.addEventListener("hashchange", route);
  route();
}

function useWorkspace(ws) {
  localStorage.setItem("anv_ws", ws);
  location.hash = "#/today";
  location.reload();
}

async function boot() {
  const status = await fetch("/api/real/inbox", { credentials: "same-origin" })
    .then((r) => r.status).catch(() => 0);
  const configured = status === 200 || status === 401;

  if (WS === "real") {
    if (status === 200) {
      toggle.textContent = "Sign out";
      toggle.hidden = false;
      toggle.onclick = async () => {
        await fetch("/api/real/logout", { method: "POST" }).catch(() => {});
        useWorkspace("demo");
      };
      startApp();
    } else if (configured) {
      // session expired or never made: sign in again, or go to the demo
      renderLanding(screen, () => useWorkspace("demo"));
    } else {
      useWorkspace("demo");
    }
    return;
  }

  if (configured) {
    toggle.textContent = status === 200 ? "My workspace" : "Sign in";
    toggle.hidden = false;
    toggle.onclick = () => {
      if (status === 200) useWorkspace("real");
      else renderLanding(screen, () => useWorkspace("demo"));
    };
  }
  // Claude polish: say plainly that this is the public demo
  const banner = document.getElementById("demo-banner");
  banner.innerHTML = `<b>Demo workspace</b> — public court judgments, open to
    everyone. Nothing here is a client's file.${configured
      ? ' <a href="#" id="banner-signin">Sign in</a> for your private workspace.'
      : ""}`;
  banner.hidden = false;
  const bannerSignin = document.getElementById("banner-signin");
  if (bannerSignin) {
    bannerSignin.onclick = (e) => { e.preventDefault(); toggle.click(); };
  }
  startApp();
}

boot();
