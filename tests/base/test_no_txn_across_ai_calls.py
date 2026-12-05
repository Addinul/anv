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
    with store.connect(write=True) as db:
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

    with store.connect(write=True) as db:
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

    with store.connect(write=True) as db:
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


def test_nested_write_connects_mark_until_outermost_closes(store):
    assert not store.in_writing_transaction()
    with store.connect(write=True) as db:
        assert store.in_writing_transaction()
        with store.connect(write=True) as inner:
            assert store.in_writing_transaction()
            inner.execute("SELECT 1")
        assert store.in_writing_transaction()
    assert not store.in_writing_transaction()


def test_read_connect_does_not_mark_writing(store):
    """A read transaction must never set the flag — otherwise a read on one
    request would block another request's AI call (recheck fix 1a)."""
    assert not store.in_writing_transaction()
    with store.connect() as db:
        db.execute("SELECT 1")
        assert not store.in_writing_transaction()
    assert not store.in_writing_transaction()


def test_read_on_one_thread_does_not_block_ai_on_another(store, fake_client):
    """Recheck fix 1: a read connect() held open while another thread makes
    an AI call — the call succeeds and is logged."""
    import threading

    wrapper = IlmuWrapper(fake_client, store, "real")
    started = threading.Event()
    done = threading.Event()
    errors: list[Exception] = []

    def hold_read():
        with store.connect() as db:
            db.execute("SELECT 1")
            started.set()
            done.wait(timeout=5)

    reader = threading.Thread(target=hold_read)
    reader.start()
    started.wait(timeout=5)
    try:
        wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])  # other thread
    except Exception as exc:  # pragma: no cover
        errors.append(exc)
    finally:
        done.set()
        reader.join(timeout=5)
    assert errors == []
    with store.connect() as db:
        count = db.execute("SELECT COUNT(*) FROM ai_calls").fetchone()[0]
    assert count == 1


def test_write_on_one_thread_does_not_block_ai_on_another(store, fake_client):
    """The write guard is per thread/request: a write transaction open on
    one thread must not fail an AI call on another thread (recheck 1a)."""
    import threading

    wrapper = IlmuWrapper(fake_client, store, "real")
    started = threading.Event()
    done = threading.Event()

    def hold_write():
        with store.connect(write=True) as db:
            db.execute(
                "INSERT INTO documents (workspace_id, kind, original_name,"
                " sha256, status) VALUES ('real', 'judgment', 'x.pdf', 'w',"
                " 'inbox')")
            started.set()
            done.wait(timeout=5)

    writer = threading.Thread(target=hold_write)
    writer.start()
    started.wait(timeout=5)
    try:
        wrapper.chat("reader", "ilmu-mini-v3.3", messages=[])  # other thread
    finally:
        done.set()
        writer.join(timeout=5)
    # the writer thread's flag is unwound in its own context
    assert not store.in_writing_transaction()


def test_interleaved_write_connects_leave_flag_false(store):
    """Recheck fix 1b: interleaved (not nested) write contexts on the same
    thread, closed out of order, never leave the flag stuck True."""
    ctx_a = store.connect(write=True)
    ctx_b = store.connect(write=True)
    db_a = ctx_a.__enter__()
    db_b = ctx_b.__enter__()
    assert store.in_writing_transaction()
    ctx_b.__exit__(None, None, None)     # close inner-of-time first
    assert store.in_writing_transaction()  # A still open
    ctx_a.__exit__(None, None, None)
    assert not store.in_writing_transaction()
    db_a.close()
    db_b.close()


def test_exception_in_write_unwinds_flag(store):
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        with store.connect(write=True) as db:
            db.execute(
                "INSERT INTO documents (workspace_id, kind, original_name,"
                " sha256, status) VALUES ('real', 'bad', 'x.pdf', '1', 'nope')")
    assert not store.in_writing_transaction()
