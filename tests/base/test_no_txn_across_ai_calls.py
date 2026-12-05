"""Fix 1 (Claude review): no DB write transaction is held across an AI call.

A reader-style flow inserts a document inside a transaction, then calls the
LLM while that transaction is still open. The wrapper must log on its own
connection; when that connection would block on SQLite's single writer, the
record is parked and flushed once the caller's transaction commits — never a
deadlock, never a lost log row.
"""

from __future__ import annotations

import sqlite3
import threading

import pytest

from anv.ilmu import IlmuWrapper
from tests.conftest import FakeIlmuClient


def test_ai_call_during_open_write_transaction_does_not_deadlock(store, fake_client):
    wrapper = IlmuWrapper(fake_client, store, "real")

    # reader-style flow: open a write transaction (insert a document)...
    with store.connect() as db:
        db.execute(
            "INSERT INTO documents (workspace_id, kind, original_name, sha256,"
            " status) VALUES ('real', 'judgment', 'x.pdf', 'a', 'inbox')"
        )
        # ...and call the LLM while it is open
        response = wrapper.chat("reader", "ilmu-mini-v3.3",
                                messages=[{"role": "user", "content": "doc"}])
        assert response.choices[0].message.content == "{}"
        # the log is parked, not written, and the txn is still usable
        with store.connect() as check:
            logged = check.execute("SELECT COUNT(*) FROM ai_calls").fetchone()[0]
        assert logged == 0
    # transaction committed — flush and the record appears
    wrapper.flush_now()
    with store.connect() as db:
        logged = db.execute(
            "SELECT feature, model FROM ai_calls").fetchall()
    assert [tuple(r) for r in logged] == [("reader", "ilmu-mini-v3.3")]


def test_parked_log_writes_when_no_transaction_is_open(store, fake_client):
    """No open transaction: logging writes immediately, nothing parked."""
    wrapper = IlmuWrapper(fake_client, store, "real")
    wrapper.chat("quick-question", "ilmu-glm-5.3-flash", messages=[])
    assert wrapper._pending == []
    with store.connect() as db:
        count = db.execute("SELECT COUNT(*) FROM ai_calls").fetchone()[0]
    assert count == 1
