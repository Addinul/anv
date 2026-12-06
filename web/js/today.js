/* Today: the short home hub (UI refresh, 7 Dec). Greetings 1 and 2
   combined — the day line and greeting in one muted line, "Next up" in a
   navy card, three count tiles, two list rows and the ask box. Long lists
   moved to their own pages: New (#/new), Folders (#/folders), Update
   (#/update). Every value is escaped; topic names come from the library,
   never from code. */

import { api } from "./api.js";
import { quillWig } from "./loading.js";

const TZ = "Asia/Kuala_Lumpur";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

export function greeting(now) {
  const h = Number(new Intl.DateTimeFormat("en-GB",
    { hour: "numeric", hour12: false, timeZone: TZ }).format(now));
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

export function dayLine(now) {
  return new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric",
    month: "long", timeZone: TZ }).format(now);
}

export function when(iso) {
  const d = new Date(iso);
  const day = new Intl.DateTimeFormat("en-GB", { weekday: "short",
    day: "numeric", month: "short", timeZone: TZ }).format(d);
  const time = new Intl.DateTimeFormat("en-GB", { hour: "numeric",
    minute: "2-digit", hour12: true, timeZone: TZ }).format(d);
  return `${day}, ${time.replace(":00", "").replace(" ", "")}`;
}

export function since(iso) {
  const d = new Date(iso);
  const time = new Intl.DateTimeFormat("en-GB", { hour: "numeric",
    minute: "2-digit", hour12: true, timeZone: TZ }).format(d)
    .replace(":00", "").replace(" ", "");
  const sameDay = new Intl.DateTimeFormat("en-CA", { timeZone: TZ });
  const today = sameDay.format(new Date());
  if (sameDay.format(d) === today) return `since ${time} today`;
  const day = new Intl.DateTimeFormat("en-GB", { weekday: "long",
    timeZone: TZ }).format(d);
  return `since ${day}, ${time}`;
}

function plural(n, one, many) { return `${n} ${n === 1 ? one : many}`; }

/* NEXT UP eyebrow: today / tomorrow / weekday + the start time */
function nextUpWhen(e) {
  const d = new Date(e.starts_at);
  const sameDay = new Intl.DateTimeFormat("en-CA", { timeZone: TZ });
  const today = new Date(new Date().toDateString());
  const days = Math.round(
    (new Date(d.toDateString()) - today) / 86400000);
  const time = new Intl.DateTimeFormat("en-GB", { hour: "numeric",
    minute: "2-digit", hour12: true, timeZone: TZ }).format(d)
    .replace(":00", "").replace(" ", "").toLowerCase();
  const day = days === 0 ? "today"
    : days === 1 ? "tomorrow"
    : new Intl.DateTimeFormat("en-GB", { weekday: "long",
      timeZone: TZ }).format(d).toLowerCase();
  return `${day} ${time}`;
}

/* The friendly one-paragraph summary — Today shows only its first
   sentence now; the digest and the Update page keep the whole thing. */
function summaryLine(t) {
  const parts = [];
  if (t.new_count) {
    let s = `${plural(t.new_count, "new file", "new files")} came in`;
    if (t.senders.length) s += ` from ${t.senders.slice(0, 2).map(esc).join(" and ")}`;
    if (t.new_topics.length) {
      s += `, mostly about <b>${t.new_topics.slice(0, 2)
        .map((x) => esc(x.name)).join("</b> and <b>")}</b>`;
    }
    parts.push(s + ". I've read and filed them.");
  } else {
    parts.push("Nothing new came in. Your library is up to date.");
  }
  if (t.upcoming.length) {
    const e = t.upcoming[0];
    parts.push(`Next up: <b>${esc(e.title)}</b>, ${esc(when(e.starts_at))}.`);
  }
  if (t.proposed_events) {
    parts.push(`${plural(t.proposed_events, "date needs", "dates need")}
      your OK before ${t.proposed_events === 1 ? "it goes" : "they go"} in
      your calendar.`);
  }
  if (t.waiting_count) {
    parts.push(`${plural(t.waiting_count, "file is", "files are")} still
      waiting in the Inbox.`);
  }
  return parts.join(" ");
}

function firstSentence(html) {
  const cut = html.indexOf(".");
  return cut >= 0 ? html.slice(0, cut + 1) : html;
}

/* Number of confirmed upcoming events in the next 7 days */
function thisWeekCount(t) {
  const now = Date.now();
  return t.upcoming.filter((e) => {
    const d = new Date(e.starts_at);
    return !isNaN(d) && d >= now - 2 * 3600000
      && d <= now + 7 * 86400000;
  }).length;
}

/* Next digest slot after now (MYT): 8:30am, 12:30pm, 5:30pm */
function nextSlot(now) {
  const myt = new Date(now.toLocaleString("en-US", { timeZone: TZ }));
  const slots = [[8, 30], [12, 30], [17, 30]];
  for (const [h, m] of slots) {
    const at = new Date(myt); at.setHours(h, m, 0, 0);
    if (at > myt) {
      const time = new Intl.DateTimeFormat("en-GB", { hour: "numeric",
        minute: "2-digit", hour12: true, timeZone: TZ }).format(at)
        .replace(":00", "").replace(" ", "").toLowerCase();
      return `next ${time}`;
    }
  }
  return "next 8:30am";
}

/* Today's skeleton (SkelToday.dc.html) while /today loads */
function todaySkeleton() {
  return `
  <div class="skel-today" aria-hidden="true">
    <div class="sk" style="width:55%;height:12px"></div>
    <div class="sk" style="height:128px;border-radius:16px;margin-top:10px"></div>
    <div class="tiles" style="margin-top:10px">
      <div class="sk" style="height:64px;border-radius:12px"></div>
      <div class="sk" style="height:64px;border-radius:12px"></div>
      <div class="sk" style="height:64px;border-radius:12px"></div>
    </div>
    <div class="sk" style="width:70%;height:11px;margin:22px 0 10px"></div>
    <div class="listrows">
      <div class="skel-row"><div class="skel-ic"></div>
        <div class="skel-body"><div class="sk" style="width:35%"></div></div></div>
      <div class="skel-row"><div class="skel-ic"></div>
        <div class="skel-body"><div class="sk" style="width:45%"></div></div></div>
    </div>
    <div class="sk" style="height:46px;border-radius:12px;margin-top:22px"></div>
  </div>`;
}

/* The quill + "Catching up…" in the phone top bar while Today loads */
export function setPhoneStatus(html) {
  const el = document.getElementById("phone-status");
  if (!el) return;
  el.innerHTML = html;
  el.hidden = !html;
}

function catchingUp() {
  setPhoneStatus(`${quillWig()}<span>Catching up…</span>`);
}

export async function renderToday(screen) {
  catchingUp();
  screen.innerHTML = todaySkeleton();
  const t = await api("/today");
  setPhoneStatus("");
  const now = new Date();

  const next = t.upcoming[0];
  const nextCard = next ? `
    <div class="nextup">
      <p class="eyebrow">Next up · ${esc(nextUpWhen(next))}</p>
      <h2>${esc(next.title)}</h2>
      ${next.location ? `<p class="loc">${esc(next.location)}</p>` : ""}
      <a class="btn" href="#/doc/${Number(next.document_id)}">Open the files</a>
    </div>` : `
    <div class="nextup quiet">Nothing in your calendar for the next
      two weeks.</div>`;

  const week = thisWeekCount(t);
  const tiles = `
    <div class="tiles">
      <a href="#/new"><span class="num navy">${t.new_count}</span>
        <span class="lbl">new files</span></a>
      <a href="#/agenda"><span class="num brass">${week}</span>
        <span class="lbl">this week</span></a>
      <a href="#/agenda"><span class="num warn">${t.proposed_events}</span>
        <span class="lbl">to approve</span></a>
    </div>`;

  const ideas = t.folders.flatMap((f) => f.children).slice(0, 4);

  screen.innerHTML = `
    <section class="today-hub fade">
      <p class="today-topline">${esc(dayLine(now))} ·
        ${esc(greeting(now))}</p>
      ${nextCard}
      ${tiles}
      <p class="today-note">${firstSentence(summaryLine(t))}</p>
      <div class="listrows">
        <a class="listrow" href="#/folders">Your folders
          <span class="hint">${plural(t.folders.length, "folder", "folders")}</span>
          <span class="chev" aria-hidden="true">›</span></a>
        <a class="listrow" href="#/update">Your update
          <span class="hint">${esc(nextSlot(now))}</span>
          <span class="chev" aria-hidden="true">›</span></a>
      </div>
      <form class="askbar askhub" id="ask">
        <label class="asklabel" for="askq">Find the pattern</label>
        <input id="askq" type="search" autocomplete="off"
               placeholder="e.g. cases on setting aside a default judgment">
        <button class="askgo" type="submit" aria-label="Ask">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" stroke-width="2" stroke-linecap="round"
            stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
        </button>
      </form>
      ${ideas.length ? `<div class="ideas"><span class="quiet">Try</span>
        ${ideas.map((c) => `<a class="tagchip" href="#/research?q=${
          encodeURIComponent(c.name)}">${esc(c.name)}</a>`).join("")}</div>` : ""}
      <p class="ilmu-link"><a href="#/ilmu">Runs on ILMU</a></p>
    </section>`;

  screen.querySelector("#ask").onsubmit = (e) => {
    e.preventDefault();
    const q = screen.querySelector("#askq").value.trim();
    if (q) location.hash = `#/research?q=${encodeURIComponent(q)}`;
  };
}
