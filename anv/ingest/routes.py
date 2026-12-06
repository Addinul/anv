"""Area A ingest: PDF upload to the Inbox (spec §17.3, §16.2).

PDF only (magic byte + extension), <= 25 MB, filename cleaned, stored once at
data/<workspace>/files/<sha256>.pdf (§16.1). A duplicate upload returns the
existing document. The real workspace requires owner login (middleware).
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
import unicodedata
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from anv.store import Store

MAX_UPLOAD_BYTES = 25 * 1024 * 1024
PDF_MAGIC = b"%PDF-"


def clean_filename(name: str) -> str:
    """Strip directories and unsafe characters; never empty."""
    name = Path(name.replace("\\", "/")).name
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[^\w.\- ()\[\]]+", "_", name).strip("._")
    return name or "unnamed.pdf"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def _read_upload(upload: UploadFile) -> bytes:
    data = await upload.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "file larger than 25 MB")
    if not data.startswith(PDF_MAGIC):
        raise HTTPException(415, "only PDF files are accepted")
    return data


def store_pdf(store: Store, workspace_id: str, data: bytes) -> Path:
    """One copy per sha256 (§16.1)."""
    path = store.file_path(workspace_id, sha256_bytes(data))
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(data)
    return path


def insert_document(db: sqlite3.Connection, store: Store, workspace_id: str,
                    original_name: str, data: bytes) -> int:
    sha = sha256_bytes(data)
    existing = db.execute(
        "SELECT id FROM documents WHERE workspace_id = ? AND sha256 = ?",
        (workspace_id, sha)).fetchone()
    if existing:
        return existing["id"]
    cur = db.execute(
        "INSERT INTO documents (workspace_id, kind, original_name, sha256,"
        " status) VALUES (?, 'judgment', ?, ?, 'inbox')",
        (workspace_id, original_name, sha))
    return cur.lastrowid


def make_router(store: Store) -> APIRouter:
    """Router bound to the app's Store (files land under data/<ws>/files/)."""
    api = APIRouter()

    @api.post("/{workspace}/inbox")
    async def upload(workspace: str, files: list[UploadFile] = File(...)):
        from anv.store import WORKSPACES
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")
        results = []
        for upload in files:
            name = clean_filename(upload.filename or "unnamed.pdf")
            data = await _read_upload(upload)
            with store.connect(write=True) as db:
                doc_id = insert_document(db, store, workspace, name, data)
                store_pdf(store, workspace, data)
                store.log_audit(db, workspace, "user", "inbox.upload",
                                f"documents/{doc_id}",
                                after={"name": name})
            results.append({"document_id": doc_id, "original_name": name,
                            "status": "inbox"})
        return results

    @api.get("/{workspace}/inbox")
    def inbox(workspace: str):
        from anv.store import WORKSPACES, fetch_scoped
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")
        with store.connect() as db:
            rows = fetch_scoped(db, "documents", workspace,
                                # Claude polish: a letter, notice or
                                # appointment is done once read ('processed'
                                # is its final state; only judgments get
                                # indexed), so it leaves the Inbox
                                where="status != 'indexed' AND NOT ("
                                      "status = 'processed' AND doc_type IN"
                                      " ('hearing_notice','appointment',"
                                      "'client_letter','other_legal'))",
                                order="created_at DESC")
        return [{
            "document_id": r["id"], "original_name": r["original_name"],
            "status": r["status"],
            "flags": r["flags_json"] or None,
            "doc_type": r["doc_type"],
        } for r in rows]

    @api.get("/{workspace}/documents/{document_id}/pdf")
    def serve_pdf(workspace: str, document_id: int):
        from anv.store import WORKSPACES, fetch_scoped
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")
        with store.connect() as db:
            rows = fetch_scoped(db, "documents", workspace,
                                where="id = ?", params=(document_id,))
        if not rows:
            raise HTTPException(404, "not found")
        path = store.file_path(workspace, rows[0]["sha256"])
        if not path.exists():
            raise HTTPException(404, "file missing")
        return FileResponse(path, media_type="application/pdf",
                            filename=rows[0]["original_name"])

    return api
