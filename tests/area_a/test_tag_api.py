"""Tag API (§17.3): tree, documents, user add/remove, never-overwrite."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from anv.ingest.routes import insert_document, store_pdf
from anv.reader.pipeline import ReaderPipeline
from anv.ilmu import IlmuWrapper
from tests.conftest import FakeIlmuClient

FIXTURES = __import__("pathlib").Path(__file__).resolve().parent.parent \
    / "fixtures"


@pytest.fixture()
def processed(client: TestClient, store):
    """s01 uploaded and read (has catchword tags)."""
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "s01.pdf", data)
        store_pdf(store, "demo", data)
    ReaderPipeline(store, IlmuWrapper(FakeIlmuClient(), store, "demo")) \
        .process("demo", doc_id)
    return store, doc_id


def test_tag_tree_with_counts(processed, client):
    store, doc_id = processed
    r = client.get("/api/demo/tags")
    assert r.status_code == 200
    tags = r.json()
    civil = [t for t in tags if t["name"] == "Civil Procedure"]
    assert civil and civil[0]["count"] == 1
    assert all(t["facet"] in ("topic", "case", "person", "court", "year",
                              "statute", "judge", "language", "mine")
               for t in tags)


def test_tag_documents_view(processed, client):
    store, doc_id = processed
    tags = client.get("/api/demo/tags").json()
    civil = [t for t in tags if t["name"] == "Civil Procedure"][0]
    r = client.get(f"/api/demo/tags/{civil['id']}/documents")
    assert r.status_code == 200
    body = r.json()
    assert body["tag"]["name"] == "Civil Procedure"
    assert body["documents"][0]["document_id"] == doc_id


def test_tag_documents_unknown_tag_404(client):
    r = client.get("/api/demo/tags/9999/documents")
    assert r.status_code == 404


def test_user_add_and_remove_tag(processed, client):
    store, doc_id = processed
    r = client.post(f"/api/demo/documents/{doc_id}/tags",
                    json={"facet": "mine", "name": "Favourite"})
    assert r.status_code == 200
    names = {t["name"]: t for t in r.json()}
    assert "Favourite" in names
    assert names["Favourite"]["source"] == "user"
    tag_id = names["Favourite"]["id"]
    r = client.delete(f"/api/demo/documents/{doc_id}/tags/{tag_id}")
    assert r.status_code == 200
    assert all(t["name"] != "Favourite" for t in r.json())


def test_user_tag_survives_reader_rerun(processed, client, store):
    """User tags are never overwritten (§16.1) — even by a full re-read."""
    store, doc_id = processed
    client.post(f"/api/demo/documents/{doc_id}/tags",
                json={"facet": "mine", "name": "Favourite"})
    ReaderPipeline(store, IlmuWrapper(FakeIlmuClient(), store, "demo")) \
        .process("demo", doc_id)
    r = client.get(f"/api/demo/documents/{doc_id}/tags"
                   ).json() if client.get(
        f"/api/demo/documents/{doc_id}/tags").status_code == 200 else []
    tags = client.get("/api/demo/tags").json()
    fav = [t for t in tags if t["name"] == "Favourite"]
    assert fav and fav[0]["count"] == 1


def test_add_tag_requires_name(processed, client):
    store, doc_id = processed
    r = client.post(f"/api/demo/documents/{doc_id}/tags",
                    json={"facet": "mine", "name": ""})
    assert r.status_code == 422


def test_tag_scoped_by_workspace(client, store):
    """A demo tag id can't be used against the real workspace."""
    r = client.get("/api/real/tags")
    assert r.status_code == 503  # no owner hash configured: disabled
    # with login, real tags are a different tree
    from anv import auth
    import os
    os.environ["OWNER_PASSWORD_HASH"] = auth.hash_password("pw")
    import re
    login = client.post("/api/real/login", json={"password": "pw"})
    token = re.search(r"anv_session=([^;]+)",
                      login.headers["set-cookie"]).group(1)
    r = client.get("/api/real/tags", cookies={"anv_session": token})
    assert r.status_code == 200 and r.json() == []
    del os.environ["OWNER_PASSWORD_HASH"]


# -- R20: library document list --------------------------------------------

def test_library_documents_list(processed, client):
    """The list contains the processed doc with its topics."""
    store, doc_id = processed
    r = client.get("/api/demo/documents")
    assert r.status_code == 200
    docs = r.json()
    assert [d["document_id"] for d in docs] == [doc_id]
    doc = docs[0]
    assert doc["case_name"]
    assert doc["summary"] == doc["summary"][:160]
    assert isinstance(doc["topics"], list) and len(doc["topics"]) <= 2


def test_library_documents_filter_by_tag(processed, client):
    """?tag= with a tag the doc carries returns it; one it doesn't
    returns empty; multiple tags AND."""
    store, doc_id = processed
    tags = client.get("/api/demo/tags").json()
    carried = [t for t in tags if t["count"] == 1][0]["id"]
    absent = client.post(f"/api/demo/documents/{doc_id}/tags",
                         json={"facet": "mine", "name": "Absent"}
                         ).json()[0]["id"]
    r = client.get(f"/api/demo/documents?tag={carried}")
    assert [d["document_id"] for d in r.json()] == [doc_id]
    r = client.get(f"/api/demo/documents?tag={carried}&tag={absent}")
    assert r.json() == []
    # AND: both carried tags
    other = [t for t in tags if t["count"] == 1 and t["id"] != carried][0]["id"]
    r = client.get(f"/api/demo/documents?tag={carried}&tag={other}")
    assert [d["document_id"] for d in r.json()] == [doc_id]


def test_library_documents_scoped_by_workspace(processed, client):
    """The demo workspace never returns real-workspace rows."""
    store, doc_id = processed
    with store.connect(write=True) as db:
        cur = db.execute(
            "INSERT INTO documents (workspace_id, kind, original_name,"
            " sha256, status) VALUES ('real', 'judgment', 'x.pdf',"
            " 'deadbeef', 'processed')")
        real_id = cur.lastrowid
    r = client.get("/api/demo/documents")
    ids = [d["document_id"] for d in r.json()]
    assert real_id not in ids and doc_id in ids


def test_library_documents_only_processed(client, store):
    """Inbox-only documents are not listed."""
    data = (FIXTURES / "s01_reported_mlj_star_pages.pdf").read_bytes()
    with store.connect(write=True) as db:
        doc_id = insert_document(db, store, "demo", "inbox.pdf", data)
    r = client.get("/api/demo/documents")
    assert all(d["document_id"] != doc_id for d in r.json())





def test_library_list_shows_canonical_court(processed, client):
    """Claude polish: the card's court line is the canonical court and
    place, not the raw header text."""
    store, doc_id = processed
    docs = client.get("/api/demo/documents").json()
    item = next(d for d in docs if d["document_id"] == doc_id)
    assert item["court"] == "High Court · Fictional City"
