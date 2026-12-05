"""Review fix 8 (spec §9): demo queries never return real rows.

Seeds rows in both workspaces, then reads through the scoped helpers for
every table a demo search would touch — documents, paragraphs, tags,
citations — and asserts zero real-workspace leakage.
"""

from __future__ import annotations

import sqlite3

import pytest

from anv.store import fetch_scoped, scoped_sql


@pytest.fixture()
def seeded(store):
    """Real + demo rows in every table a search touches."""
    with store.connect() as db:
        db.execute(
            "INSERT INTO documents (id, workspace_id, kind, original_name,"
            " sha256, status) VALUES (1, 'real', 'judgment', 'real.pdf',"
            " '1', 'indexed')")
        db.execute(
            "INSERT INTO documents (id, workspace_id, kind, original_name,"
            " sha256, status) VALUES (2, 'demo', 'judgment', 'demo.pdf',"
            " '2', 'indexed')")
        db.execute(
            "INSERT INTO paragraphs (id, document_id, section, para_no, text)"
            " VALUES (10, 1, 'judgment', 1, 'real only secretword alpha')")
        db.execute(
            "INSERT INTO paragraphs (id, document_id, section, para_no, text)"
            " VALUES (11, 2, 'judgment', 1, 'demo only secretword beta')")
        db.execute(
            "INSERT INTO tags (id, workspace_id, facet, name) VALUES"
            " (1, 'real', 'topic', 'RealTopic')")
        db.execute(
            "INSERT INTO tags (id, workspace_id, facet, name) VALUES"
            " (2, 'demo', 'topic', 'DemoTopic')")
        db.execute(
            "INSERT INTO document_tags (document_id, tag_id, source)"
            " VALUES (1, 1, 'user'), (2, 2, 'user')")
        db.execute(
            "INSERT INTO judgments (document_id, case_name, citation)"
            " VALUES (1, 'Real Case', '[1990] 1 MLJ 1')")
        db.execute(
            "INSERT INTO judgments (document_id, case_name, citation)"
            " VALUES (2, 'Demo Case', '[2020] MLJU 2')")
        db.execute(
            "INSERT INTO citations (from_document_id, cited_name)"
            " VALUES (1, 'Cited In Real'), (2, 'Cited In Demo')")
    return store


def test_demo_documents_never_return_real_rows(seeded):
    with seeded.connect() as db:
        rows = fetch_scoped(db, "documents", "demo")
    assert [r["original_name"] for r in rows] == ["demo.pdf"]


def test_demo_paragraphs_never_return_real_rows(seeded):
    with seeded.connect() as db:
        rows = fetch_scoped(db, "paragraphs", "demo")
    texts = [r["text"] for r in rows]
    assert texts == ["demo only secretword beta"]
    assert all("real only" not in t for t in texts)


def test_demo_tags_never_return_real_rows(seeded):
    with seeded.connect() as db:
        rows = fetch_scoped(db, "tags", "demo")
    assert [r["name"] for r in rows] == ["DemoTopic"]


def test_demo_citations_never_return_real_rows(seeded):
    with seeded.connect() as db:
        rows = fetch_scoped(db, "citations", "demo")
    assert [r["cited_name"] for r in rows] == ["Cited In Demo"]


def test_demo_fts_search_scoped_to_demo(seeded):
    """The search path: FTS matches both workspaces' paragraphs, but only
    demo ids survive the workspace filter."""
    with seeded.connect() as db:
        hits = db.execute(
            "SELECT rowid FROM paragraphs_fts"
            " WHERE paragraphs_fts MATCH 'secretword'").fetchall()
        assert {h[0] for h in hits} == {10, 11}
        demo_rows = fetch_scoped(db, "paragraphs", "demo")
        demo_ids = {r["id"] for r in demo_rows}
        scoped_hits = {h[0] for h in hits} & demo_ids
    assert scoped_hits == {11}


def test_real_reads_still_work(seeded):
    with seeded.connect() as db:
        rows = fetch_scoped(db, "documents", "real")
    assert [r["original_name"] for r in rows] == ["real.pdf"]


def test_unknown_table_rejected(seeded):
    """No future table can be queried unscoped by accident."""
    with pytest.raises(ValueError):
        scoped_sql("ai_calls", "demo")     # not in the scoped map


def test_unknown_workspace_rejected_in_query(seeded):
    with pytest.raises(ValueError):
        scoped_sql("documents", "evil")
