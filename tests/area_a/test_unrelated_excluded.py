"""Review fix 4: files marked "not a legal document" (doc_type
'unrelated') stay out of the library — /documents, /areas, /folders,
the Today counts, and the laptop's _All files folder. They stay in the
Inbox with their flag."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from anv.digest import build_today
from anv.ingest.routes import insert_document, store_pdf
from anv.reader.tags import ensure_tag, tag_document
import scripts.anv_sync as sync

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
NOW = datetime(2099, 1, 5, 0, 30, tzinfo=timezone.utc)


def _doc(store, ws="demo", *, doc_type=None, status="processed",
         topic=None, name="file.pdf"):
    """Each document gets distinct bytes (insert_document dedupes by
    sha256, which would collapse identical fixtures into one row)."""
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    data += b"\n%" + name.encode() + b"\n"       # still a valid PDF tail
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, ws, name, data)
        store_pdf(store, ws, data)
        db.execute(
            "UPDATE documents SET status = ?"
            + (", doc_type = ?" if doc_type else "")
            + " WHERE id = ?",
            (status, doc_type, doc_id) if doc_type else (status, doc_id))
        if topic:
            tag_id = ensure_tag(db, ws, "topic", topic)
            tag_document(db, doc_id, tag_id, source="headnote")
    return doc_id


@pytest.fixture()
def mixed(store, client):
    """One judgment, one unrelated file (with a topic tag, to prove
    tags alone are not enough), one client letter."""
    _doc(store, name="judgment.pdf", topic="Civil Procedure")
    _doc(store, name="receipt.pdf", doc_type="unrelated",
         topic="Civil Procedure")
    _doc(store, name="letter.pdf", doc_type="client_letter")
    return store


def test_documents_excludes_unrelated(mixed, client):
    docs = client.get("/api/demo/documents").json()
    names = [d["case_name"] for d in docs]
    assert len(docs) == 2          # judgment + client letter
    assert "receipt.pdf" not in names


def test_areas_excludes_unrelated(mixed, client):
    areas = client.get("/api/demo/areas").json()
    # only the judgment carries the topic; the receipt's tag is ignored
    assert [a["count"] for a in areas if a["area"] == "Civil Procedure"] \
        == [1]


def test_folders_excludes_unrelated(mixed, client):
    folders = client.get("/api/demo/folders").json()
    assert len(folders) == 2       # judgment + client letter
    assert all(d["file_name"] != "receipt.pdf" for d in folders)


def test_today_excludes_unrelated(mixed):
    with mixed.connect(write=True) as db:
        # make everything "new" for the Today screen
        db.execute(
            "UPDATE documents SET created_at = ?",
            ("2099-01-04T23:30:00.000Z",))
        t = build_today(db, "demo", now=NOW)
    assert t["new_count"] == 2
    assert all(f["name"] != "receipt.pdf" for f in t["new_files"])
    assert t["library_count"] == 2
    assert "receipt.pdf" not in repr(t)


def test_inbox_still_shows_unrelated(mixed, client):
    """The Inbox list keeps status != 'indexed'; the unrelated file is
    'processed' — where he sees it and its flag."""
    inbox = client.get("/api/demo/inbox").json()
    row = [d for d in inbox if d["original_name"] == "receipt.pdf"]
    assert row, "the unrelated file must stay visible in the Inbox"


# -- the laptop never downloads it ---------------------------------------------------


def test_anv_sync_skips_unrelated(tmp_path, monkeypatch):
    """Files the server marks unrelated are not downloaded into
    _All files and not linked anywhere."""
    watch = tmp_path / "Inbox"
    watch.mkdir()
    library = tmp_path / "Library"
    calls = {"downloaded": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/demo/folders":
            return httpx.Response(200, json=[
                {"document_id": 1,
                 "file_name": "Judgment [2099] 1 ANV-TEST 1.pdf",
                 "sha256": "a" * 64,
                 "paths": ["Evidence"]},
                {"document_id": 2, "file_name": "receipt.pdf",
                 "sha256": "b" * 64,
                 "doc_type": "unrelated", "paths": []},
            ])
        if request.url.path == "/api/demo/documents/1/pdf":
            return httpx.Response(200, content=b"%PDF-judgment")
        if request.url.path == "/api/demo/documents/2/pdf":
            calls["downloaded"] += 1
            return httpx.Response(200, content=b"%PDF-receipt")
        return httpx.Response(200, json=[{"document_id": 1}])

    factory = lambda url: httpx.Client(
        transport=httpx.MockTransport(handler), base_url=url)
    sync.main(["--once", "--watch", str(watch), "--library", str(library)],
              client_factory=factory)
    assert calls["downloaded"] == 0
    assert not (library / "_All files" / ("b" * 64 + ".pdf")).exists()
    assert (library / "_All files" / ("a" * 64 + ".pdf")).exists()
