/* Update page (UI refresh, 7 Dec): the digest preview / send-now panel
   that used to live on Today, now on its own route (#/update). */

import { api } from "./api.js";

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}

export async function renderUpdatePage(screen) {
  const t = await api("/today");
  const channels = t.channels.length
    ? `Goes to ${t.channels.map((c) => c === "email" ? "e-mail"
        : "Discord").join(" and ")} at 8:30am, 12:30pm and 5:30pm.`
    : "Updates show here. Add Discord or e-mail in the settings to get"
      + " them on your phone at 8:30am, 12:30pm and 5:30pm.";

  screen.innerHTML = `
    <h1 class="fade">Your update</h1>
    <p class="sub fade">${esc(channels)}</p>
    <section class="panel digest fade">
      <div class="digest-actions">
        <button class="btn" id="preview">Preview</button>
        <button class="btn primary" id="sendnow"
          ${t.channels.length ? "" : "disabled"}>Send me an update now</button>
        <span id="digest-status" class="quiet"></span>
      </div>
      <pre class="digest-text" id="digest-text" hidden></pre>
    </section>`;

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
