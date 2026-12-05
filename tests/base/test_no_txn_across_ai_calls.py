"""Probe fix 1: no AI call while a store write transaction is open.

The park-and-flush fallback is gone. Store.connect() marks the store as
writing; the wrapper raises a clear RuntimeError if any AI method is called
inside that window. The correct reader-style flow — write, commit, AI call,
write — works with no stall and every call lands in ai_calls.
"""

from __future__ import annotations

import pytest

from anv.ilmu import IlmuWrapper
from tests.conftest import FakeIlmuClient


def _insert_doc(store, sha="1"):
    with store.connect() as db:
        db.execute(
            "INSERT INTO documents (workspace_id, kind, original_name, sha256,"
            " status) VALUES ('real', 'judgment', 'x.pdf', ?, 'inbox')", (sha,))


def test_reader_style_flow_commits_between_write_and_ai_call(store, fake_client):
    """write → commit → AI call → write: no stall, all calls logged."""
    wrapper = IlmuWrapper(fake_client, store, "real")

    _insert_doc(store, sha="1")                      # write, committed
    response = wrapper.chat("reader", "ilmu-mini-v3.3",
                            messages=[{"role": "user", "content": "doc"}])
    assert response.choices[0].message.content == "{}"
    _insert_doc(store, sha="2")                      # write again

    with store.connect() as db:
        rows = db.execute(
            "SELECT feature, model, ok FROM ai_calls").fetchall()
    assert [tuple(r) for r in rows] == [("reader", "ilmu-mini-v3.3", 1)]


def test_ai_call_inside_open_write_transaction_raises(store, fake_client):
    """Calling ILMU while a write transaction is open is a programming error
    the wrapper catches loudly instead of deadlocking on SQLite's writer."""
    wrapper = IlmuWrapper(fake_client, store, "real")

    with store.connect() as db:
        db.execute(
            "INSERT INTO documents (workspace_id, kind, original_name, sha256,"
            " status) VALUES ('real', 'judgment', 'x.pdf', '1', 'inbox')")
        assert store.in_writing_transaction()
        with pytest.raises(RuntimeError, match="write transaction is open"):
            wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])
        with pytest.raises(RuntimeError, match="write transaction is open"):
            wrapper.embed("index", "ilmu-embedding-v1", inputs=["x"])
    # after commit, the store is unmarked and calls work again
    assert not store.in_writing_transaction()
    wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])


def test_guard_covers_all_methods(store, fake_client, tmp_path):
    """Every AI entry point refuses to run inside an open write txn."""
    wrapper = IlmuWrapper(fake_client, store, "real")
    audio = tmp_path / "note.webm"
    audio.write_bytes(b"...")

    with store.connect() as db:
        db.execute("SELECT 1")
        for attempt in (
            lambda: wrapper.chat("f", "ilmu-mini-v3.3", messages=[]),
            lambda: wrapper.embed("f", "ilmu-embedding-v1", inputs=["x"]),
            lambda: wrapper.rerank("f", "bge-reranker", query="q", documents=["d"]),
            lambda: wrapper.transcribe("f", "ilmu-asr-v4.2",
                                       audio_path=audio),
            lambda: wrapper.speak("f", "ilmu-tts-v2.1", text="x"),
        ):
            with pytest.raises(RuntimeError, match="write transaction is open"):
                attempt()


def test_failed_ai_call_still_logged_after_commit(store, fake_client):
    """Failure path: the log write happens on its own connection after the
    caller's transaction is gone, and lands in ai_calls with ok=0."""
    wrapper = IlmuWrapper(fake_client, store, "real")
    fake_client.fail_next = True
    with pytest.raises(RuntimeError):
        wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])
    with store.connect() as db:
        rows = db.execute("SELECT ok FROM ai_calls").fetchall()
    assert [tuple(r) for r in rows] == [(0,)]


def test_nested_connect_marks_writing_until_outermost_closes(store):
    assert not store.in_writing_transaction()
    with store.connect() as db:
        assert store.in_writing_transaction()
        with store.connect() as inner:
            assert store.in_writing_transaction()
            inner.execute("SELECT 1")
        assert store.in_writing_transaction()
    assert not store.in_writing_transaction()
