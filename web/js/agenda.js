/* Agenda screen (Wave 2): proposed events waiting for his OK, and the
   confirmed ones coming up — each with an Add-to-Google button and the
   subscribable .ics feed URL. Vanilla JS, styles inline (anv.css is
   owned by the restyling branch). */

import { api, WS } from "./api.js";

export async function renderAgenda(screen) {
  screen.innerHTML = `
    <h1>Calendar</h1>
    <p class="sub">Dates Oratrice reads out of hearing notices, appointments
      and client letters.</p>
    <div id="proposal-list"></div>
    <h2 style="font-size:1.05em; margin:18px 0 6px;">Coming up</h2>
    <p class="sub" id="upcoming-sub" style="margin:0 0 8px;"></p>
    <div id="upcoming-list"></div>
    <div id="feed-box" class="card" style="margin-top:18px;
        background:#f8fafc;"></div>
    ${WS === "demo" ? `<p class="sub" style="margin-top:14px;">
      This demo is shared. <button class="btn" id="demo-reset">Reset the
      demo dates</button> <span id="demo-reset-status"></span></p>` : ""}`;

  const proposalList = screen.querySelector("#proposal-list");
  const upcomingList = screen.querySelector("#upcoming-list");
  const feedBox = screen.querySelector("#feed-box");
  const resetBtn = screen.querySelector("#demo-reset");
  if (resetBtn) {
    resetBtn.onclick = async () => {
      resetBtn.disabled = true;
      try {
        await api("/events/reset", { method: "POST" });
        window.dispatchEvent(new HashChangeEvent("hashchange"));
      } catch (err) {
        resetBtn.disabled = false;
        screen.querySelector("#demo-reset-status").textContent = err.message;
      }
    };
  }

  try {
    const [proposed, confirmed] = await Promise.all([
      api("/events?status=proposed"),
      api("/events?status=confirmed"),
    ]);
    renderProposed(proposalList, proposed);
    renderUpcoming(upcomingList, confirmed,
                   screen.querySelector("#upcoming-sub"));
    renderFeed(feedBox, (await api("/calendar/feed").catch(() => ({}))).url);
  } catch (err) {
    proposalList.innerHTML =
      `<div class="error">${esc(err.message)}</div>`;
  }
}

/* Claude polish (4B, 7 Dec): the hearing's title and date open its file
   (with a chevron), instead of a separate blue "open the file" link. */
function eventHead(e) {
  const body = `
      <h3>${esc(e.title)}</h3>
      <div class="meta">${esc(whenLabel(e))}${e.location
        ? " · " + esc(e.location) : ""}</div>
      ${e.summary ? `<div class="meta">${esc(e.summary)}</div>` : ""}`;
  if (!e.source_document_id) return body;
  return `
      <a class="event-head" href="#/doc/${Number(e.source_document_id)}"
         aria-label="${esc(e.title)}: open the file">
        <span>${body}</span>
        <span class="chev" aria-hidden="true">›</span></a>`;
}

function renderProposed(el, events) {
  if (!events.length) {
    el.innerHTML = `<div class="empty">Nothing needs your OK right
      now.</div>`;
    return;
  }
  el.innerHTML = `<h2 style="font-size:1.05em; margin:18px 0 6px;">
      Needs your OK</h2>`;
  for (const e of events) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      ${eventHead(e)}
      <div style="display:flex; gap:8px; margin-top:8px;">
        <button class="btn primary" data-act="confirm">Approve</button>
        <button class="btn" data-act="reschedule">Set another
          date</button>
        <button class="btn" data-act="remove">Not an event</button>
      </div>
      <div class="reschedule-box" hidden
           style="display:flex; gap:8px; margin-top:8px;
                  align-items:center;">
        <input type="datetime-local" aria-label="New date and time"
               style="background:var(--bg-raised);
                      border:1px solid var(--line);
                      border-radius:9px; color:var(--fg);
                      font:14px var(--font); padding:8px 10px;">
        <button class="btn primary" data-act="save">Save</button>
        <button class="btn" data-act="cancel">Cancel</button>
      </div>`;
    card.querySelector('[data-act="confirm"]').onclick = async () => {
      await act(card, e, "confirm");
    };
    card.querySelector('[data-act="remove"]').onclick = async () => {
      await act(card, e, "remove");
    };
    wireReschedule(card, e);
    el.appendChild(card);
  }
}

/* Client fix (7 Dec): the same three choices on the Calendar card —
   a reschedule confirms the event at a new date and time. */
function wireReschedule(card, e) {
  const openBtn = card.querySelector('[data-act="reschedule"]');
  const box = card.querySelector(".reschedule-box");
  const input = box.querySelector("input");
  const saveBtn = box.querySelector('[data-act="save"]');
  const cancelBtn = box.querySelector('[data-act="cancel"]');
  openBtn.onclick = () => {
    openBtn.hidden = true;
    box.hidden = false;
    input.focus();
  };
  cancelBtn.onclick = () => {
    box.hidden = true;
    openBtn.hidden = false;
  };
  saveBtn.onclick = async () => {
    if (!input.value) {
      card.insertAdjacentHTML("beforeend",
        '<div class="error">Pick a date first</div>');
      return;
    }
    saveBtn.disabled = true;
    cancelBtn.disabled = true;
    try {
      await api(`/events/${Number(e.id)}/reschedule`, {
        method: "POST", body: JSON.stringify({ starts_at: input.value }) });
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    } catch (err) {
      saveBtn.disabled = false;
      cancelBtn.disabled = false;
      card.insertAdjacentHTML("beforeend",
        `<div class="error">${esc(err.message)}</div>`);
    }
  };
}

async function act(card, event, action) {
  const buttons = card.querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  try {
    await api(`/events/${Number(event.id)}/${action}`,
              { method: "POST" });
    // Claude polish: redraw so an approved date moves to "Coming up"
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } catch (err) {
    buttons.forEach((b) => (b.disabled = false));
    card.insertAdjacentHTML("beforeend",
      `<div class="error">${esc(err.message)}</div>`);
  }
}

function renderUpcoming(el, events, sub) {
  const cutoff = new Date();
  cutoff.setDate(cutoff.getDate() + 30);
  const soon = events.filter((e) => {
    const d = new Date(e.starts_at);
    return !isNaN(d) && d >= new Date() && d <= cutoff;
  });
  if (sub) {
    sub.textContent = soon.length
      ? `Next 30 days · ${soon.length} confirmed`
      : "Next 30 days";
  }
  if (!soon.length) {
    el.innerHTML = `<div class="empty">No confirmed events in the next
      30 days.</div>`;
    return;
  }
  for (const e of soon) {
    const card = document.createElement("div");
    card.className = "card";
    card.innerHTML = `
      ${eventHead(e)}
      ${e.google_url ? `<a class="btn" style="display:inline-block;
          margin-top:8px; text-decoration:none;"
          href="${esc(e.google_url)}" target="_blank" rel="noopener">
          Add to Google Calendar</a>` : ""}`;
    el.appendChild(card);
  }
}

/* Claude polish: show the real subscribe address, or nothing at all
   when no feed token is set (no placeholder text in the demo). */
function renderFeed(el, url) {
  if (!url) { el.remove(); return; }
  el.innerHTML = `
    <h3 style="margin:0 0 4px;">Subscribe in Google Calendar</h3>
    <div class="meta">In Google Calendar open <b>Other calendars →
      From URL</b> and paste this address. Google refreshes subscribed
      calendars every few hours.</div>
    <code style="display:block; margin-top:6px; padding:6px 8px;
        background:#fff; border:1px solid #e2e8f0; border-radius:6px;
        font-size:0.85em; word-break:break-all;">${esc(url)}</code>`;
}

// Same clock as Today: Malaysian time, day-month order, whatever the
// phone's own locale or time zone (a US-locale browser showed "Dec 10, 7:36 AM").
const TZ = "Asia/Kuala_Lumpur";
const fmtDate = new Intl.DateTimeFormat("en-GB", { weekday: "short",
  day: "numeric", month: "short", year: "numeric", timeZone: TZ });
const fmtTime = new Intl.DateTimeFormat("en-GB", { hour: "numeric",
  minute: "2-digit", hour12: true, timeZone: TZ });

function whenLabel(e) {
  const d = new Date(e.starts_at);
  if (isNaN(d)) return String(e.starts_at || "");
  let label = `${fmtDate.format(d)} · ${fmtTime.format(d)}`;
  if (e.ends_at) {
    const end = new Date(e.ends_at);
    if (!isNaN(end)) label += `–${fmtTime.format(end)}`;
  }
  return label;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
