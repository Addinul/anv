"""Claude polish (7 Dec): letters, notices and appointments are finished
once read, so they leave the Inbox; unrelated files stay, flagged."""

from fastapi.testclient import TestClient

from anv.api import create_app
from anv.store import Store


def _client(tmp_path):
    store = Store(tmp_path / "anv.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
        for i, (status, doc_type) in enumerate([
                ("processed", "client_letter"), ("processed", "hearing_notice"),
                ("processed", "appointment"), ("processed", "other_legal"),
                ("processed", "unrelated"), ("processed", "judgment"),
                ("needs_ocr", None), ("inbox", None), ("indexed", "judgment")]):
            db.execute(
                "INSERT INTO documents (workspace_id, kind, original_name,"
                " sha256, status, doc_type) VALUES ('demo', 'client', ?, ?, ?, ?)",
                (f"f{i}.pdf", f"h{i}", status, doc_type))
    return TestClient(create_app(store))


def test_read_correspondence_leaves_the_inbox(tmp_path):
    rows = _client(tmp_path).get("/api/demo/inbox").json()
    seen = {(r["status"], r["doc_type"]) for r in rows}
    assert seen == {("processed", "unrelated"), ("processed", "judgment"),
                    ("needs_ocr", None), ("inbox", None)}
