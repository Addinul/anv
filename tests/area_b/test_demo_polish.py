"""Claude polish (7 Dec): fixes found while checking the demo flow."""

from fastapi.testclient import TestClient

from anv.api import create_app
from anv.store import Store


def _client(tmp_path):
    store = Store(tmp_path / "anv.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
    return TestClient(create_app(store))


def test_feed_url_null_without_token(tmp_path, monkeypatch):
    monkeypatch.delenv("CALENDAR_FEED_TOKEN_DEMO", raising=False)
    r = _client(tmp_path).get("/api/demo/calendar/feed")
    assert r.status_code == 200 and r.json() == {"url": None}


def test_feed_url_with_token(tmp_path, monkeypatch):
    monkeypatch.setenv("CALENDAR_FEED_TOKEN_DEMO", "tok123")
    url = _client(tmp_path).get("/api/demo/calendar/feed").json()["url"]
    assert url.endswith("/feeds/tok123.ics")


def test_real_feed_url_needs_owner_session(tmp_path, monkeypatch):
    monkeypatch.setenv("CALENDAR_FEED_TOKEN_REAL", "secret")
    monkeypatch.setenv("ANV_OWNER_PASSWORD", "pw-for-test")
    r = _client(tmp_path).get("/api/real/calendar/feed")
    assert r.status_code in (401, 403, 503)
    assert "secret" not in r.text


def test_not_in_library_lists_each_case_once(tmp_path):
    from anv.library.card import Brief
    store = Store(tmp_path / "anv.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
        d = db.execute("INSERT INTO documents (workspace_id, kind,"
                       " original_name, sha256, status) VALUES"
                       " ('demo','judgment','a.pdf','h','indexed')").lastrowid
        for cit in ("[1990] 1 MLJ 1", "[1990] 2 CLJ 5", None):
            db.execute("INSERT INTO citations (from_document_id, cited_name,"
                       " cited_citation) VALUES (?, 'Balachandran v PP', ?)",
                       (d, cit))
    rows = Brief(store, None)._not_in_library("demo")
    assert [r["case_name"] for r in rows] == ["Balachandran v PP"]
    assert rows[0]["cited"] == 3
