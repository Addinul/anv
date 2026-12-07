/* ANV app: hash router + screen mounting. Vanilla JS, no build step. */

import { api, WS } from "./api.js";
import { renderAgenda } from "./agenda.js";
import { renderInbox } from "./inbox.js";
import { renderLibrary, renderTagView } from "./library.js";
import { renderResearch, renderBrief } from "./research.js";
import { renderCard, renderViewer } from "./document.js";
import { showGate, closeGate } from "./gate.js";
import { renderIlmu } from "./ilmu.js";
import { renderToday } from "./today.js";
import { renderNewPage } from "./new.js";
import { renderFoldersPage } from "./folders.js";
import { renderUpdatePage } from "./update.js";
import { loader } from "./loading.js";

const screen = document.getElementById("screen");
const nav = document.getElementById("nav");
const wsLabel = document.getElementById("workspace-label");
const phoneTitle = document.getElementById("phone-title");
const phoneStatus = document.getElementById("phone-status");

wsLabel.textContent = WS;

/* Sub-pages of Today (New / Folders / Update) show a back arrow and the
   page title in the phone bar; every other screen shows "Oratrice". */
const SUB_PAGES = {
  "#/new": "New",
  "#/folders": "Folders",
  "#/update": "Update",
};

const routes = [
  { hash: "#/today", render: () => renderToday(screen) },
  { hash: "#/new", render: () => renderNewPage(screen) },
  { hash: "#/folders", render: () => renderFoldersPage(screen) },
  { hash: "#/update", render: () => renderUpdatePage(screen) },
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
    const on = h.startsWith(a.getAttribute("href"));
    a.classList.toggle("active", on);
    if (on) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  // phone tabs: the three Today sub-pages keep the Today tab marked
  const sub = Object.keys(SUB_PAGES).find((p) => h.startsWith(p));
  const activeTab = sub ? "today" : h.slice(1).split(/[/?]/)[1] || "today";
  for (const a of document.querySelectorAll("#tabbar a")) {
    const on = a.dataset.tab === activeTab;
    a.classList.toggle("active", on);
    if (on) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  // phone top bar: back arrow + title on sub-pages, "ANV" otherwise
  if (sub) {
    phoneTitle.innerHTML =
      '<button class="ib" id="phone-back" aria-label="Back to Today">'
      + '<svg width="20" height="20" viewBox="0 0 24 24" fill="none"'
      + ' stroke="currentColor" stroke-width="2" stroke-linecap="round"'
      + ' aria-hidden="true"><path d="M15 6l-6 6 6 6"></path></svg>'
      + `</button><span class="ptitle">${SUB_PAGES[sub]}</span>`;
    document.getElementById("phone-back").onclick = () => {
      location.hash = "#/today";
    };
    phoneStatus.hidden = true;
  } else {
    // Claude polish (7 Dec): the wordmark with its tagline, as on the
    // landing page
    phoneTitle.innerHTML = '<span class="pb-mark">Oratrice</span>'
      + '<span class="pb-tag">Your chambers, sorted</span>';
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
  screen.innerHTML = `<div class="empty">${loader("Opening…")}</div>`;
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

// Exposed for today.js: the quill + "Catching up…" while Today loads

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
//
// Claude polish (ILMUCODE-CL-LP): every visit starts at the landing gate
// (web/js/gate.js), a page of its own. Nothing from inside the app is
// rendered or fetched for display until the visitor picks the demo or
// signs in. The choice is remembered for this tab only (sessionStorage),
// so a reload goes straight back in but a new visit sees the gate again.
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

function hasEntered() {
  try { return !!sessionStorage.getItem("anv_entered"); } catch (e) { return false; }
}

// Shows the gate; true when the app can carry on in this page, false
// when the page is reloading into the chosen workspace.
async function passGate(mode) {
  const choice = await showGate({ mode });
  try { sessionStorage.setItem("anv_entered", "1"); } catch (e) { /* */ }
  if (choice === "real" || choice !== WS) {
    // a fresh sign-in or a switch of workspace: reload under the paper
    // the gate has just faded in, so the hand-over has no flash
    localStorage.setItem("anv_ws", choice);
    location.reload();
    return false;
  }
  closeGate();
  return true;
}

function signOutToGate() {
  try { sessionStorage.removeItem("anv_entered"); } catch (e) { /* */ }
  localStorage.setItem("anv_ws", "demo");
  location.hash = "";
  location.reload();
}

async function boot() {
  const statusReady = fetch("/api/real/inbox", { credentials: "same-origin" })
    .then((r) => r.status).catch(() => 0);
  if (!hasEntered() && !(await passGate("choose"))) return;
  const status = await statusReady;
  const configured = status === 200 || status === 401;

  if (WS === "real") {
    if (status === 200) {
      toggle.textContent = "Sign out";
      toggle.hidden = false;
      toggle.onclick = async () => {
        await fetch("/api/real/logout", { method: "POST" }).catch(() => {});
        signOutToGate();
      };
      startApp();
    } else if (configured) {
      // session expired or never made: sign in again, or go to the demo
      await passGate("signin");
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
      else passGate("signin");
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
