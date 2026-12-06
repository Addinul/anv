/* Today: the home screen (Claude polish, 7 Dec). What came in, what's
   next, his folders, and an update on demand. Every value is escaped;
   topic names come from the library, never from code. */

import { api } from "./api.js";

const TZ = "Asia/Kuala_Lumpur";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

function greeting(now) {
  const h = Number(new Intl.DateTimeFormat("en-GB",
    { hour: "numeric", hour12: false, timeZone: TZ }).format(now));
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

function dayLine(now) {
  return new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric",
    month: "long", timeZone: TZ }).format(now);
}

function when(iso) {
  const d = new Date(iso);
  const day = new Intl.DateTimeFormat("en-GB", { weekday: "short",
    day: "numeric", month: "short", timeZone: TZ }).format(d);
  const time = new Intl.DateTimeFormat("en-GB", { hour: "numeric",
    minute: "2-digit", hour12: true, timeZone: TZ }).format(d);
  return `${day}, ${time.replace(":00", "").replace(" ", "")}`;
}

function since(iso) {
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

/* The friendly one-paragraph summary at the top, in DAIyana's voice:
   say what happened, then what needs him. */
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

export async function renderToday(screen) {
  const t = await api("/today");
  const now = new Date();

  const newList = t.new_files.length
    ? t.new_files.map((f) => `
        <a class="row-link" href="#/doc/${Number(f.document_id)}">
          <span class="row-title">${esc(f.name)}</span>
          ${f.citation ? `<span class="row-meta">${esc(f.citation)}</span>` : ""}
          ${f.summary ? `<span class="row-meta">${esc(f.summary)}</span>` : ""}
        </a>`).join("")
    : `<p class="quiet">No new files ${esc(since(t.since))}.</p>`;

  const eventList = t.upcoming.length
    ? t.upcoming.map((e) => `
        <div class="event">
          <div class="event-when">${esc(when(e.starts_at))}</div>
          <div class="event-what">${esc(e.title)}${e.location
            ? `<span class="row-meta">${esc(e.location)}</span>` : ""}</div>
        </div>`).join("")
    : `<p class="quiet">No hearings or meetings in the next two weeks.
       When a file mentions one, it shows up here.</p>`;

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

  const ideas = t.folders.flatMap((f) => f.children).slice(0, 4);
  const channels = t.channels.length
    ? `Updates go to ${t.channels.map((c) => c === "email" ? "e-mail"
        : "Discord").join(" and ")} at 8:30am, 12:30pm and 5:30pm.`
    : "Updates show here. Add Discord or e-mail in the settings to get them on your phone at 8:30am, 12:30pm and 5:30pm.";

  screen.innerHTML = `
    <section class="today-hero">
      <p class="eyebrow">${esc(dayLine(now))}</p>
      <h1 class="display">${esc(greeting(now))}.</h1>
      <p class="assistant">${summaryLine(t)}</p>
      <form class="askbar" id="ask">
        <input id="askq" type="search" autocomplete="off"
               placeholder="What do you want to understand? Ask in BM or English">
        <button class="btn primary" type="submit">Find the pattern</button>
      </form>
      ${ideas.length ? `<div class="ideas"><span class="quiet">Try</span>
        ${ideas.map((c) => `<a class="tagchip" href="#/research?q=${
          encodeURIComponent(c.name)}">${esc(c.name)}</a>`).join("")}</div>` : ""}
    </section>

    <section class="today-grid">
      <article class="panel">
        <header><h2>New ${esc(since(t.since))}</h2>
          <span class="pill">${t.new_count}</span></header>
        <div class="rows">${newList}</div>
        ${t.waiting_count ? `<a class="more" href="#/inbox">Open the Inbox</a>` : ""}
      </article>
      <article class="panel">
        <header><h2>Coming up</h2>
          ${t.proposed_events ? `<span class="pill warn">${t.proposed_events} to approve</span>` : ""}</header>
        <div class="rows">${eventList}</div>
      </article>
    </section>

    <section>
      <header class="section-head"><h2>Your folders</h2>
        <span class="quiet">${plural(t.library_count, "file", "files")} ·
          one file can sit in several folders</span></header>
      <div class="folders">${folders}</div>
    </section>

    <section class="panel digest">
      <header><h2>Your update</h2></header>
      <p class="quiet">${esc(channels)}</p>
      <div class="digest-actions">
        <button class="btn" id="preview">Preview</button>
        <button class="btn primary" id="sendnow"
          ${t.channels.length ? "" : "disabled"}>Send me an update now</button>
        <span id="digest-status" class="quiet"></span>
      </div>
      <pre class="digest-text" id="digest-text" hidden></pre>
    </section>`;

  screen.querySelector("#ask").onsubmit = (e) => {
    e.preventDefault();
    const q = screen.querySelector("#askq").value.trim();
    if (q) location.hash = `#/research?q=${encodeURIComponent(q)}`;
  };
  const out = screen.querySelector("#digest-text");
  const status = screen.querySelector("#digest-status");
  screen.querySelector("#preview").onclick = async () => {
    const r = await api("/digest/preview");
    out.textContent = r.text.replace(/\*\*/g, "");
    out.hidden = false;
  };
  screen.querySelector("#sendnow").onclick = async (e) => {
    e.target.disabled = true;
    status.textContent = "Sending…";
    try {
      const r = await api("/digest/send", { method: "POST" });
      const ok = r.channels.filter((c) => r[c]);
      status.textContent = ok.length
        ? `Sent to ${ok.join(" and ")}.` : "Couldn't send. Check the settings.";
      out.textContent = r.text.replace(/\*\*/g, "");
      out.hidden = false;
    } catch (err) {
      status.textContent = err.message;
    } finally {
      setTimeout(() => { e.target.disabled = false; }, 60000);
    }
  };
}
