/* Inbox screen: drag-drop / file-picker upload, then read each file. */

import { api } from "./api.js";

export async function renderInbox(screen) {
  screen.innerHTML = `
    <h1>Inbox</h1>
    <p class="sub">PDFs only · 25 MB each. Files are read, tagged and
      indexed — never shared.</p>
    <div class="dropzone" id="dropzone">
      <div><b>Drop PDFs here</b></div>
      <div>or</div>
      <button class="btn primary" id="pick">Choose files</button>
      <input type="file" id="file" accept="application/pdf,.pdf" multiple hidden>
    </div>
    <div id="uplist"></div>
    <div id="inbox-list"></div>`;

  const dz = screen.querySelector("#dropzone");
  const file = screen.querySelector("#file");
  const pick = screen.querySelector("#pick");
  const uplist = screen.querySelector("#uplist");

  pick.onclick = () => file.click();
  dz.onclick = (e) => { if (e.target === dz) file.click(); };
  ["dragenter", "dragover"].forEach((ev) =>
    dz.addEventListener(ev, (e) => {
      e.preventDefault(); dz.classList.add("over");
    }));
  ["dragleave", "drop"].forEach((ev) =>
    dz.addEventListener(ev, (e) => {
      e.preventDefault(); dz.classList.remove("over");
    }));
  dz.addEventListener("drop", (e) => upload(e.dataTransfer.files));
  file.onchange = () => upload(file.files);

  async function upload(files) {
    if (!files.length) return;
    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    uplist.innerHTML = '<span class="spinner"></span> Uploading…';
    try {
      const docs = await api("/inbox", { method: "POST", body: fd });
      uplist.innerHTML = "";
      for (const d of docs) {
        const row = document.createElement("div");
        row.className = "card";
        row.innerHTML = `<h3>${esc(d.original_name)}</h3>
          <span class="pill">queued</span> <button class="btn">Read</button>`;
        const btn = row.querySelector("button");
        btn.onclick = async () => {
          btn.disabled = true;
          btn.innerHTML = '<span class="spinner"></span>';
          try {
            const result = await api(
              `/documents/${d.document_id}/read`, { method: "POST" });
            row.querySelector(".pill").textContent = result.status;
            row.querySelector(".pill").className =
              "pill " + (result.status === "processed" ? "ok" : "warn");
            btn.textContent = "Read again";
            btn.disabled = false;
            row.insertAdjacentHTML("beforeend",
              `<div class="meta">${esc(result.case_name || "")} ·
                 ${esc(result.citation || "")} ·
                 ${result.paragraphs} paragraphs</div>`);
          } catch (err) {
            btn.textContent = "Retry";
            btn.disabled = false;
            row.insertAdjacentHTML("beforeend",
              `<div class="error">${esc(err.message)}</div>`);
          }
        };
        uplist.appendChild(row);
      }
    } catch (err) {
      uplist.innerHTML = `<div class="error">${esc(err.message)}</div>`;
    }
  }

  await refreshList(screen.querySelector("#inbox-list"));
}

async function refreshList(listEl) {
  try {
    const docs = await api("/inbox");
    if (!docs.length) {
      listEl.innerHTML = `<div class="empty">Inbox is empty.</div>`;
      return;
    }
    listEl.innerHTML = docs.map((d) => `
      <div class="card">
        <h3>${esc(d.original_name)}</h3>
        <span class="pill ${d.status === "needs_review" ? "warn" : ""}">
          ${esc(d.status)}</span>
      </div>`).join("");
  } catch (err) {
    listEl.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
