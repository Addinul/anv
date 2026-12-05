"""Review fixes 6 and 7: unique tags (NULL parent as root) and FTS triggers."""

from __future__ import annotations

import sqlite3

import pytest


def _insert_tag(db, ws="real", facet="topic", name="Bail", parent=None):
    cur = db.execute(
        "INSERT INTO tags (workspace_id, facet, name, parent_id)"
        " VALUES (?,?,?,?)", (ws, facet, name, parent))
    return cur.lastrowid


# -- fix 6: unique tags with COALESCE(parent_id, 0) ---------------------------


def test_duplicate_root_tag_rejected(store):
    with pytest.raises(sqlite3.IntegrityError):
        with store.connect() as db:
            _insert_tag(db, name="Same")
            _insert_tag(db, name="Same")           # same (ws, facet, name, root)


def test_same_name_different_parent_allowed(store):
    """Two children with the same name under different parents are distinct
    tags; the NULL-parent root is its own group (fix 6)."""
    with store.connect() as db:
        root_a = _insert_tag(db, name="TopicA")
        root_b = _insert_tag(db, name="TopicB")
        child1 = _insert_tag(db, name="Sub", parent=root_a)
        child2 = _insert_tag(db, name="Sub", parent=root_b)
        root_c = _insert_tag(db, name="Sub")       # same name, NULL parent
    assert len({root_a, root_b, child1, child2, root_c}) == 5


def test_same_name_different_workspace_or_facet_allowed(store):
    with store.connect() as db:
        _insert_tag(db, ws="real", facet="topic", name="X")
        _insert_tag(db, ws="demo", facet="topic", name="X")
        _insert_tag(db, ws="real", facet="case", name="X")


# -- fix 7: FTS triggers keep paragraphs_fts in sync --------------------------


def _insert_paragraph(db, text, doc_id=1):
    cur = db.execute(
        "INSERT INTO paragraphs (document_id, section, para_no, text)"
        " VALUES (?, 'judgment', 1, ?)", (doc_id, text))
    return cur.lastrowid


def _search(store, term):
    with store.connect() as db:
        return db.execute(
            "SELECT rowid FROM paragraphs_fts WHERE paragraphs_fts MATCH ?",
            (term,)).fetchall()


def _seed_doc(store, doc_id, ws="real"):
    with store.connect() as db:
        db.execute(
            "INSERT INTO documents (id, workspace_id, kind, original_name,"
            " sha256, status) VALUES (?, ?, 'judgment', 'x.pdf', ?, 'indexed')",
            (doc_id, ws, f"{doc_id:064d}"))


def test_fts_insert_visible(store):
    _seed_doc(store, 1)
    with store.connect() as db:
        _insert_paragraph(db, "the writ was served irregularly")
    assert len(_search(store, "irregularly")) == 1


def test_fts_delete_removed(store):
    _seed_doc(store, 1)
    with store.connect() as db:
        pid = _insert_paragraph(db, "service of the writ was defective")
    assert len(_search(store, "defective")) == 1
    with store.connect() as db:
        db.execute("DELETE FROM paragraphs WHERE id = ?", (pid,))
    assert _search(store, "defective") == []


def test_fts_update_reindexed(store):
    _seed_doc(store, 1)
    with store.connect() as db:
        pid = _insert_paragraph(db, "original wording here")
    with store.connect() as db:
        db.execute("UPDATE paragraphs SET text = ? WHERE id = ?",
                   ("replacement wording there", pid))
    assert _search(store, "original") == []
    assert _search(store, "replacement") == [ (pid,) ] or \
        len(_search(store, "replacement")) == 1
