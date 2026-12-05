"""Tag helpers (§16.1): ensure_tag, tag_document.

User tag edits are never overwritten: a (document, tag) row with
source='user' is never re-pointed or deleted by headnote/AI runs.
"""

from __future__ import annotations

import sqlite3


def ensure_tag(db: sqlite3.Connection, workspace_id: str, facet: str,
               name: str, parent_id: int | None = None) -> int:
    """Find or create a tag; returns its id. The unique index is
    (workspace_id, facet, name, COALESCE(parent_id, 0))."""
    name = name.strip()
    row = db.execute(
        "SELECT id FROM tags WHERE workspace_id = ? AND facet = ? AND"
        " name = ? AND COALESCE(parent_id, 0) = COALESCE(?, 0)",
        (workspace_id, facet, name, parent_id)).fetchone()
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO tags (workspace_id, facet, name, parent_id)"
        " VALUES (?,?,?,?)", (workspace_id, facet, name, parent_id))
    return cur.lastrowid


def tag_document(db: sqlite3.Connection, document_id: int, tag_id: int,
                 source: str, confidence: float | None = None) -> None:
    """Attach a tag unless a user tag already links them (never overwrite,
    §16.1)."""
    existing = db.execute(
        "SELECT source FROM document_tags WHERE document_id = ? AND"
        " tag_id = ?", (document_id, tag_id)).fetchone()
    if existing and existing["source"] == "user":
        return
    if existing:
        db.execute(
            "UPDATE document_tags SET source = ?, confidence = ?"
            " WHERE document_id = ? AND tag_id = ?",
            (source, confidence, document_id, tag_id))
        return
    db.execute(
        "INSERT INTO document_tags (document_id, tag_id, source, confidence)"
        " VALUES (?,?,?,?)", (document_id, tag_id, source, confidence))


def untag_document(db: sqlite3.Connection, document_id: int,
                   tag_id: int) -> None:
    db.execute(
        "DELETE FROM document_tags WHERE document_id = ? AND tag_id = ?",
        (document_id, tag_id))
