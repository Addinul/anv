"""Schema and store behaviour (shared base)."""

from __future__ import annotations

import sqlite3

import pytest

from anv.store import Store, WORKSPACES


def test_schema_creates_all_tables(store: Store):
    with store.connect() as db:
        names = {
            r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    expected = {
        "clients", "matters", "documents", "judgments", "paragraphs",
        "paragraphs_fts", "embeddings", "tags", "document_tags", "citations",
        "events", "tasks", "proposals", "audit", "ai_calls", "digests",
        "settings",
    }
    assert expected <= names


def test_workspaces_are_real_and_demo():
    assert WORKSPACES == ("real", "demo")


def test_connect_rolls_back_on_error(store: Store):
    with pytest.raises(sqlite3.IntegrityError):
        with store.connect() as db:
            db.execute(
                "INSERT INTO documents (workspace_id, kind, original_name, sha256,"
                " status) VALUES ('real', 'bogus', 'x.pdf', '0'*64, 'inbox')"
            )
    with store.connect() as db:
        count = db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    assert count == 0


def test_unknown_workspace_rejected(store: Store):
    with pytest.raises(ValueError):
        store.check_workspace("evil")


def test_file_path_shape(store: Store, tmp_path):
    sha = "a" * 64
    p = store.file_path("real", sha)
    assert p == tmp_path / "data" / "real" / "files" / f"{sha}.pdf"
    with pytest.raises(ValueError):
        store.file_path("real", "short")
    with pytest.raises(ValueError):
        store.file_path("evil", sha)


def test_audit_and_ai_call_logging(store: Store):
    with store.connect() as db:
        store.log_audit(db, "real", "user", "tag.add", "documents/1",
                        before={"tags": []}, after={"tags": ["Bail"]})
        call_id = store.log_ai_call(db, "real", "reader", "ilmu-mini-v3.3",
                                    "payg", prompt_tokens=100,
                                    completion_tokens=50, est_rm=0.00008,
                                    latency_ms=900)
    with store.connect() as db:
        audit = db.execute("SELECT actor, action, target FROM audit").fetchone()
        call = db.execute("SELECT feature, model, ok, no_capture FROM ai_calls"
                          " WHERE id = ?", (call_id,)).fetchone()
    assert tuple(audit) == ("user", "tag.add", "documents/1")
    assert tuple(call) == ("reader", "ilmu-mini-v3.3", 1, 1)
