"""Probe fix 4: scoped helpers with params, FTS and document_tags."""

from __future__ import annotations

import pytest

from anv.store import (
    fetch_document_tags_scoped,
    fetch_scoped,
    search_fts_scoped,
)


@pytest.fixture()
def seeded(store):
    with store.connect() as db:
        for i, (doc_id, ws) in enumerate(
                [(1, "real"), (2, "demo"), (3, "demo")], start=1):
            db.execute(
                "INSERT INTO documents (id, workspace_id, kind, original_name,"
                " sha256, status) VALUES (?, ?, 'judgment', ?, ?, 'indexed')",
                (doc_id, ws, f"{ws}{i}.pdf", f"{doc_id:064d}"))
        db.execute(
            "INSERT INTO paragraphs (id, document_id, section, para_no, text)"
            " VALUES (10, 1, 'judgment', 1, 'real service irregular')")
        db.execute(
            "INSERT INTO paragraphs (id, document_id, section, para_no, text)"
            " VALUES (11, 2, 'judgment', 1, 'demo service irregular')")
        db.execute(
            "INSERT INTO paragraphs (id, document_id, section, para_no, text)"
            " VALUES (12, 3, 'judgment', 2, 'demo costs order')")
        tag_real = db.execute(
            "INSERT INTO tags (workspace_id, facet, name)"
            " VALUES ('real', 'topic', 'RealT')").lastrowid
        tag_demo = db.execute(
            "INSERT INTO tags (workspace_id, facet, name)"
            " VALUES ('demo', 'topic', 'DemoT')").lastrowid
        db.execute(
            "INSERT INTO document_tags (document_id, tag_id, source)"
            " VALUES (1, ?, 'user'), (2, ?, 'user')",
            (tag_real, tag_demo))
    return store


def test_fetch_scoped_with_params(seeded):
    """where-clause values bind via params, never string interpolation."""
    with seeded.connect() as db:
        rows = fetch_scoped(db, "documents", "demo",
                            where="status = ?", params=("indexed",))
        assert [r["original_name"] for r in rows] == \
            ["demo2.pdf", "demo3.pdf"]
        # placeholder binds, same result
        rows = fetch_scoped(db, "paragraphs", "demo",
                            where="p.para_no = ?", params=(2,))
        assert [r["text"] for r in rows] == ["demo costs order"]


def test_fetch_scoped_params_with_multiple_values(seeded):
    with seeded.connect() as db:
        rows = fetch_scoped(db, "documents", "demo",
                            where="status = ? AND original_name LIKE ?",
                            params=("indexed", "demo3%"))
        assert [r["original_name"] for r in rows] == ["demo3.pdf"]


def test_search_fts_scoped(seeded):
    """FTS hits from both workspaces come back demo-only for demo."""
    with seeded.connect() as db:
        demo_rows = search_fts_scoped(db, "demo", "irregular")
        real_rows = search_fts_scoped(db, "real", "irregular")
    assert [r["id"] for r in demo_rows] == [11]
    assert [r["id"] for r in real_rows] == [10]


def test_search_fts_scoped_limit(seeded):
    with seeded.connect() as db:
        rows = search_fts_scoped(db, "demo", "demo", limit=1)
    assert len(rows) == 1


def test_document_tags_scoped(seeded):
    with seeded.connect() as db:
        demo_tags = fetch_document_tags_scoped(db, "demo", 2)
        real_tags = fetch_document_tags_scoped(db, "real", 1)
    assert [t["name"] for t in demo_tags] == ["DemoT"]
    assert [t["name"] for t in real_tags] == ["RealT"]


def test_document_tags_scoped_rejects_cross_workspace_id(seeded):
    """A real document id asked through the demo scope sees nothing."""
    with seeded.connect() as db:
        rows = fetch_document_tags_scoped(db, "demo", 1)
    assert rows == []


def test_scoped_helpers_reject_unknown_workspace(seeded):
    with seeded.connect() as db:
        with pytest.raises(ValueError):
            search_fts_scoped(db, "evil", "x")
        with pytest.raises(ValueError):
            fetch_document_tags_scoped(db, "evil", 1)
