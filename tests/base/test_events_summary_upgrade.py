"""Review fix 1: events.summary is ensured at startup, not only when a
client document happens to be read — the agenda and the .ics feed must
not 500 on a database that never saw one."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from anv.store import SCHEMA, Store


@pytest.fixture()
def legacy_store(tmp_path, monkeypatch):
    """A store created with the ORIGINAL schema (events has no summary
    column) — the shape of the live database before this fix."""
    monkeypatch.setenv("CALENDAR_FEED_TOKEN_DEMO", "legacy-token")
    path = tmp_path / "legacy.db"
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)      # original schema, no summary column
    db.execute("PRAGMA foreign_keys = ON")
    db.execute(
        "INSERT INTO documents (workspace_id, kind, original_name,"
        " sha256, status) VALUES ('demo','judgment','x.pdf',"
        " 'a'*64,'processed')")
    db.execute(
        "INSERT INTO events (workspace_id, kind, title, starts_at,"
        " status, source_document_id) VALUES"
        " ('demo','hearing','Legacy hearing',"
        " '2027-01-05T09:00:00+08:00','confirmed', 1)")
    db.commit()
    db.close()
    return Store(path)


def test_init_schema_adds_events_summary_in_place(legacy_store):
    with legacy_store.connect(write=True) as db:
        legacy_store.init_schema(db)
        cols = {r[1] for r in db.execute("PRAGMA table_info(events)")}
    assert "summary" in cols
    # the existing event row survives (in-place, never replaced)
    with legacy_store.connect() as db:
        rows = db.execute("SELECT title FROM events").fetchall()
    assert [r["title"] for r in rows] == ["Legacy hearing"]


def _started(legacy_store):
    """The app as production starts it: init_schema once, then routes."""
    from anv.api import create_app
    with legacy_store.connect(write=True) as db:
        legacy_store.init_schema(db)
    return TestClient(create_app(legacy_store))


def test_events_endpoint_200_on_legacy_database(legacy_store):
    client = _started(legacy_store)
    r = client.get("/api/demo/events")
    assert r.status_code == 200
    body = r.json()
    assert body[0]["title"] == "Legacy hearing"
    assert body[0]["summary"] is None        # the new column, empty


def test_ics_feed_200_on_legacy_database(legacy_store):
    client = _started(legacy_store)
    r = client.get("/feeds/legacy-token.ics")
    assert r.status_code == 200
    assert "BEGIN:VCALENDAR" in r.text
    assert "Legacy hearing" in r.text
