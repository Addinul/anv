"""Review fix 2: client documents are filed under "Clients/<name>" from
their 'client' facet tag — the matters/clients tables nothing fills are
no longer the only source."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anv.ingest.routes import insert_document, store_pdf
from anv.reader.tags import ensure_tag, tag_document

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _client_doc(store, name="letter.pdf", *, doc_type="client_letter"):
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", name, data)
        store_pdf(store, "demo", data)
        db.execute(
            "UPDATE documents SET kind = 'client', doc_type = ?,"
            " status = 'processed' WHERE id = ?", (doc_type, doc_id))
    return doc_id


def test_client_tag_becomes_a_clients_folder(store, client):
    doc_id = _client_doc(store)
    with store.connect(write=True) as db:
        tag_id = ensure_tag(db, "demo", "client", "Fiksyen Trading Sdn Bhd")
        tag_document(db, doc_id, tag_id, source="ai")
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    assert "Clients/Fiksyen Trading Sdn Bhd" in docs[doc_id]["paths"]


def test_client_tag_name_masked_and_windows_safe(store, client):
    doc_id = _client_doc(store)
    with store.connect(write=True) as db:
        # a name with a colon (Windows-unsafe) and an IC number
        tag_id = ensure_tag(db, "demo", "client",
                            "Lim 991231-99-0001: file")
        tag_document(db, doc_id, tag_id, source="ai")
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    paths = docs[doc_id]["paths"]
    clients = [p for p in paths if p.startswith("Clients/")]
    assert len(clients) == 1
    assert ":" not in clients[0] and "991231" not in clients[0]
    assert "[IC]" in clients[0]


def test_matter_client_still_works(store, client):
    """The matters/clients path keeps working where data exists."""
    doc_id = _client_doc(store)
    with store.connect(write=True) as db:
        cur = db.execute(
            "INSERT INTO clients (workspace_id, name) VALUES"
            " ('demo', 'Wira Sdn Bhd')")
        client_id = cur.lastrowid
        cur = db.execute(
            "INSERT INTO matters (workspace_id, client_id, title)"
            " VALUES ('demo', ?, 'Sale matter')", (client_id,))
        db.execute(
            "UPDATE documents SET matter_id = ? WHERE id = ?",
            (cur.lastrowid, doc_id))
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    assert "Clients/Wira Sdn Bhd" in docs[doc_id]["paths"]


def test_judgment_without_client_tag_has_no_clients_path(store, client):
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "j.pdf", data)
        store_pdf(store, "demo", data)
        db.execute(
            "UPDATE documents SET status = 'processed' WHERE id = ?",
            (doc_id,))
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    assert not [p for p in docs[doc_id]["paths"]
                if p.startswith("Clients/")]
