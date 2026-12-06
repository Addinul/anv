/* Inbox screen: drag-drop / file-picker upload; each file is then read
   and indexed automatically (Claude clean-up, 6 Dec). */

import { api, WS } from "./api.js";
import { loader, quillWig, skeletonRows } from "./loading.js";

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
    <div id="inbox-list">${skeletonRows(2)}</div>`;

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
    uplist.innerHTML = loader("Uploading…");
    let docs;
    try {
      docs = await api("/inbox", { method: "POST", body: fd });
    } catch (err) {
      uplist.innerHTML = `<div class="error">${esc(err.message)}</div>`;
      return;
    }
    uplist.innerHTML = "";
    const rows = docs.map((d) => {
      const row = docRow(d.original_name, "queued");
      uplist.appendChild(row);
      return row;
    });
    // read, then index, one file at a time (Claude clean-up, 6 Dec):
    // before this the user tapped "Read" per file and nothing ever ran
    // the embedding step, so uploads stayed half-searchable
    for (let i = 0; i < docs.length; i++) {
      await processDoc(docs[i].document_id, rows[i]);
    }
    await refreshList(screen.querySelector("#inbox-list"));
  }

  await refreshList(screen.querySelector("#inbox-list"));
}

const STATUS_LABELS = {
  inbox: "not read yet",
  processed: "read, not yet searchable",
  indexed: "ready",
  needs_ocr: "scanned — OCR is not enabled yet",
  needs_review: "needs review — text looked like instructions",
};

function docRow(name, label) {
  const row = document.createElement("div");
  row.className = "card";
  row.innerHTML = `<h3>${esc(name)}</h3>
    <span class="pill">${esc(label)}</span>`;
  return row;
}

function setPill(row, status, busy) {
  const pill = row.querySelector(".pill");
  pill.innerHTML = (busy ? quillWig() + " " : "") +
    esc(STATUS_LABELS[status] || status);
  pill.className = "pill " + (status === "indexed" ? "ok"
    : ["needs_ocr", "needs_review", "failed"].includes(status) ? "warn" : "");
}

// read (reader + tags) then index (embeddings) one document; safe to
// repeat: reading is idempotent and indexing only touches 'processed'
async function processDoc(documentId, row) {
  row.querySelectorAll(".meta, .error, button").forEach((el) => el.remove());
  try {
    setPill(row, "reading…", true);
    const r = await api(`/documents/${documentId}/read`, { method: "POST" });
    if (r.status !== "processed") {
      setPill(row, r.status);
      return r.status;
    }
    setPill(row, "making it searchable…", true);
    await api(`/index?document_id=${documentId}`, { method: "POST" });
    setPill(row, "indexed");
    row.insertAdjacentHTML("beforeend",
      `<div class="meta">${esc(r.case_name || "")}${r.citation
        ? " · " + esc(r.citation) : ""} · ${r.paragraphs} passages ·
        <a href="#/doc/${Number(documentId)}">open</a></div>`);
    return "indexed";
  } catch (err) {
    setPill(row, "failed");
    row.insertAdjacentHTML("beforeend",
      `<div class="error">${esc(err.message)}</div>`);
    const retry = document.createElement("button");
    retry.className = "btn";
    retry.textContent = "Try again";
    retry.onclick = () => processDoc(documentId, row);
    row.appendChild(retry);
    return "failed";
  }
}

async function refreshList(listEl) {
  try {
    const docs = await api("/inbox");
    if (!docs.length) {
      listEl.innerHTML = `<div class="empty">Inbox is empty — every file is
        in the Library.</div>`;
      return;
    }
    listEl.innerHTML = "";
    for (const d of docs) {
      const row = docRow(d.original_name, "");
      setPill(row, d.status);
      // Claude polish: a scanned file can't be read yet, but it can be opened
      if (d.status === "needs_ocr") {
        row.insertAdjacentHTML("beforeend", `<div class="meta">The text
          can't be read until OCR is added. <a href="/api/${encodeURIComponent(WS)}/documents/${
          Number(d.document_id)}/pdf" target="_blank" rel="noopener">Open
          the PDF</a></div>`);
      }
      // a file left half-done (phone slept, network dropped) can finish
      if (d.doc_type === "unrelated") {
        // Claude polish: read and set aside, nothing left to finish
        row.querySelector(".pill").textContent = "not a legal document · kept out of the library";
      } else if (d.status === "inbox" || d.status === "processed") {
        const btn = document.createElement("button");
        btn.className = "btn";
        btn.textContent = "Finish";
        btn.onclick = () => processDoc(d.document_id, row);
        row.appendChild(btn);
      }
      listEl.appendChild(row);
    }
  } catch (err) {
    listEl.innerHTML = `<div class="error">${esc(err.message)}</div>`;
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;",
              '"': "&quot;", "'": "&#39;" }[c]));
}
