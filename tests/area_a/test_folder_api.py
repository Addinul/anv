"""Wave 2 folder API: /areas (law-area roll-up) and /folders (paths +
Windows-safe file names for anv_sync.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anv.ingest.routes import insert_document, store_pdf
from anv.ilmu import IlmuWrapper
from anv.reader.pipeline import ReaderPipeline
from anv.store import Store
from tests.conftest import FakeIlmuClient

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def _process(store, ws, name, ai_tags=None):
    """Upload + read one fixture; returns its document id."""
    data = (FIXTURES / name).read_bytes()

    class Client(FakeIlmuClient):
        def __init__(self):
            super().__init__()
            self.chat_response = self._chat_response(
                json.dumps({"tags": ai_tags or []}))

    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, ws, name, data)
        store_pdf(store, ws, data)
    ReaderPipeline(store, IlmuWrapper(Client(), store, ws)) \
        .process(ws, doc_id)
    return doc_id


@pytest.fixture()
def filed(store, client):
    """s01 (catchwords: Civil Procedure - Judgments - Setting aside -
    Fraud) and s06 (portal, AI tags: Bail > Conditions + Criminal
    Procedure, Sessions Court, 2099)."""
    _process(store, "demo", "s01_reported_mlj_star_pages.pdf")
    _process(store, "demo", "s06_court_portal_footer.pdf", [
        {"facet": "topic", "name": "Bail > Conditions", "confidence": 0.9},
        {"facet": "topic", "name": "Criminal Procedure",
         "confidence": 0.9},
        {"facet": "court", "name": "Sessions Court", "confidence": 0.9},
    ])
    return store


# -- /areas ------------------------------------------------------------------------


def test_areas_counts_each_document_once_per_area(filed, client):
    r = client.get("/api/demo/areas")
    assert r.status_code == 200
    body = r.json()
    by_area = {a["area"]: a for a in body}
    # s01: Civil Procedure (catchword root); s06: Criminal Law &
    # Procedure (Bail > Conditions AND the Criminal Procedure root)
    assert by_area["Civil Procedure"]["count"] == 1
    assert by_area["Criminal Law & Procedure"]["count"] == 1
    # sorted by count desc
    counts = [a["count"] for a in body]
    assert counts == sorted(counts, reverse=True)
    # shape contract
    assert set(body[0]) == {"area", "count", "subtopics"}
    assert set(body[0]["subtopics"][0]) == {"name", "count"}


def test_areas_subtopics(filed, client):
    body = client.get("/api/demo/areas").json()
    by_area = {a["area"]: a for a in body}
    sub = {s["name"]: s["count"] for s in
           by_area["Civil Procedure"]["subtopics"]}
    assert "Judgments" in sub
    sub2 = {s["name"]: s["count"] for s in
            by_area["Criminal Law & Procedure"]["subtopics"]}
    assert "Conditions" in sub2


def test_areas_never_says_other(filed, client):
    body = client.get("/api/demo/areas").json()
    assert all(a["area"] != "Other" for a in body)


def test_areas_unknown_workspace_404(client):
    assert client.get("/api/nope/areas").status_code == 404


def test_areas_empty(store, client):
    assert client.get("/api/demo/areas").json() == []


# -- /folders ----------------------------------------------------------------------


def test_folders_paths_and_names(filed, client):
    r = client.get("/api/demo/folders")
    assert r.status_code == 200
    docs = {d["document_id"]: d for d in r.json()}
    assert len(docs) == 2
    for d in docs.values():
        assert set(d) == {"document_id", "file_name", "sha256", "paths"}
        for p in d["paths"]:
            assert p and not p.startswith("/")
            # max 3 levels
            assert len(p.split("/")) <= 3
    # s01: law-area folder + By court + By year
    d1 = docs[min(docs)]
    assert "Civil Procedure/Judgments" in d1["paths"]
    assert "Civil Procedure/Judgments/Setting aside" in d1["paths"]
    assert any(p.startswith("By court/High Court") for p in d1["paths"])
    assert "By year/2099" in d1["paths"]
    # s06: AI topic Bail > Conditions
    d6 = docs[max(docs)]
    assert "Criminal Law & Procedure/Conditions" in d6["paths"]
    assert "By court/Sessions Court" in d6["paths"]


def test_folders_file_name_case_and_citation(filed, client):
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    d1 = docs[min(docs)]
    assert d1["file_name"] == \
        "Fictional Pioneer Sdn Bhd v Fictional Trader Ltd" \
        " [[2099] 1 ANV-TEST 381].pdf"
    assert d1["sha256"] and len(d1["sha256"]) == 64


def test_folders_windows_safe_names(store, client):
    """A case name with ':' and an IC number must not survive into a
    file name; the IC is masked, ':' is stripped."""
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "s01.pdf", data)
        store_pdf(store, "demo", data)
        db.execute(
            "INSERT OR REPLACE INTO judgments (document_id, case_name,"
            " citation) VALUES (?, ?, ?)",
            (doc_id, "Weird: Lim Mei Ling 900101-01-2345 v Tan",
             "[2099] 1 ANV-TEST 381"))
        db.execute("UPDATE documents SET status = 'processed' WHERE id = ?",
                   (doc_id,))
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    name = docs[doc_id]["file_name"]
    for bad in '<>:"/\\|?*':
        assert bad not in name, name
    assert "900101-01-2345" not in name
    assert "[IC]" in name
    assert name.endswith(".pdf")


def test_folders_client_documents(store, client):
    """kind='client' documents also filed under Clients/<client name>."""
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        cur = db.execute(
            "INSERT INTO clients (workspace_id, name) VALUES"
            " ('demo', 'Lim Mei Ling')")
        client_id = cur.lastrowid
        cur = db.execute(
            "INSERT INTO matters (workspace_id, client_id, title)"
            " VALUES ('demo', ?, 'Sale of shop lot')", (client_id,))
        matter_id = cur.lastrowid
        doc_id = insert_document(db, store, "demo", "letter.pdf", data)
        store_pdf(store, "demo", data)
        db.execute(
            "UPDATE documents SET kind = 'client', matter_id = ?,"
            " status = 'processed' WHERE id = ?",
            (matter_id, doc_id))
    docs = {d["document_id"]: d for d in
            client.get("/api/demo/folders").json()}
    assert "Clients/Lim Mei Ling" in docs[doc_id]["paths"]


def test_folders_excludes_unprocessed(store, client):
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        insert_document(db, store, "demo", "s01.pdf", data)
        store_pdf(store, "demo", data)   # status stays 'inbox'
    assert client.get("/api/demo/folders").json() == []


def test_folders_unknown_workspace_404(client):
    assert client.get("/api/nope/folders").status_code == 404
