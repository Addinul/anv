"""Area A tag API (§17.3): tag tree, tag documents, document tag edits.

User tag edits are never overwritten by later reader runs (§16.1).
"""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Query
from fastapi.params import Body

from anv.reader.courts import canonical_court
from anv.reader.tags import ensure_tag, tag_document, untag_document
from anv.store import Store, WORKSPACES, fetch_scoped

_TOPIC_SEP = "\x1f"


def _library_row(r) -> dict:
    """One document for the Library list: year, short summary and up to
    2 topic tag names."""
    date = r["decision_date"] or ""
    year = re.search(r"\d{4}", date)
    summary = (r["summary"] or "")[:160]
    topics = (r["topics"] or "").split(_TOPIC_SEP)[:2]
    # Claude polish: "High Court · Kuala Lumpur", not the raw header
    court = r["court"]
    canonical = canonical_court(court) if court else None
    if canonical:
        court = " · ".join(part for part in canonical if part)
    return {
        "document_id": r["id"],
        "case_name": r["case_name"] or r["original_name"],
        "court": court,
        "decision_date": r["decision_date"],
        "year": int(year.group(0)) if year else None,
        "summary": summary,
        "topics": topics,
    }


def make_router(store: Store) -> APIRouter:
    api = APIRouter()

    def _check(workspace: str) -> None:
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")

    @api.get("/{workspace}/tags")
    def tag_tree(workspace: str):
        """Tag tree with counts per facet (§17.3)."""
        _check(workspace)
        with store.connect() as db:
            rows = db.execute(
                "SELECT t.id, t.facet, t.name, t.parent_id,"
                " (SELECT COUNT(*) FROM document_tags dt"
                "  JOIN documents d ON d.id = dt.document_id"
                "  WHERE dt.tag_id = t.id AND d.workspace_id = ?) AS count"
                " FROM tags t WHERE t.workspace_id = ?"
                " ORDER BY t.facet, t.name",
                (workspace, workspace)).fetchall()
        return [{"id": r["id"], "facet": r["facet"], "name": r["name"],
                 "parent_id": r["parent_id"], "count": r["count"]}
                for r in rows]

    @api.get("/{workspace}/documents")
    def documents(workspace: str,
                  tag: list[int] = Query(default=[])):
        """Library list (R20): processed documents, newest decision
        first, optionally filtered to documents carrying ALL the given
        tags (AND)."""
        _check(workspace)
        where = ["d.workspace_id = ?",
                 "d.status IN ('processed', 'indexed')"]
        # SELECT binds: topic separator + subquery workspace, then the
        # WHERE params, then the AND-filter's tag ids and HAVING count
        params: list = [_TOPIC_SEP, workspace, workspace]
        if tag:
            placeholders = ",".join("?" * len(tag))
            where.append(
                f"d.id IN (SELECT document_id FROM document_tags"
                f" WHERE tag_id IN ({placeholders})"
                f" GROUP BY document_id HAVING COUNT(DISTINCT tag_id) = ?)")
            params += list(tag)
            params.append(len(tag))
        with store.connect() as db:
            rows = db.execute(
                "SELECT d.id, d.original_name, j.case_name, j.court,"
                " j.decision_date, j.summary,"
                " (SELECT GROUP_CONCAT(t.name, ?)"
                "  FROM tags t JOIN document_tags dt ON dt.tag_id = t.id"
                "  WHERE t.workspace_id = ? AND dt.document_id = d.id"
                "    AND t.facet = 'topic') AS topics"
                " FROM documents d LEFT JOIN judgments j"
                " ON j.document_id = d.id"
                f" WHERE {' AND '.join(where)}",
                params).fetchall()
        # year desc (nulls last), then case_name — decision dates are not
        # a fixed format, so the year is extracted in Python, not SQL
        results = [_library_row(r) for r in rows]
        results.sort(key=lambda d: (d["year"] is None, -(d["year"] or 0),
                                    d["case_name"]))
        return results

    @api.get("/{workspace}/tags/{tag_id}/documents")
    def tag_documents(workspace: str, tag_id: int):
        """Documents carrying the tag — the 'folder' view (§16.1)."""
        _check(workspace)
        with store.connect() as db:
            tag = db.execute(
                "SELECT id, facet, name FROM tags WHERE id = ? AND"
                " workspace_id = ?", (tag_id, workspace)).fetchone()
            if not tag:
                raise HTTPException(404, "tag not found")
            rows = db.execute(
                "SELECT d.id, d.original_name, d.status, j.case_name,"
                " j.citation FROM document_tags dt"
                " JOIN documents d ON d.id = dt.document_id"
                " LEFT JOIN judgments j ON j.document_id = d.id"
                " WHERE dt.tag_id = ? AND d.workspace_id = ?"
                " ORDER BY d.created_at DESC", (tag_id, workspace)).fetchall()
        return {
            "tag": {"id": tag["id"], "facet": tag["facet"],
                    "name": tag["name"]},
            "documents": [{
                "document_id": r["id"],
                "original_name": r["original_name"],
                "case_name": r["case_name"],
                "citation": r["citation"],
                "status": r["status"],
            } for r in rows],
        }

    @api.post("/{workspace}/documents/{document_id}/tags")
    def add_tag(workspace: str, document_id: int,
                body: dict = Body(...)):
        """User adds a tag (source 'user'; never overwritten, §16.1)."""
        _check(workspace)
        facet = body.get("facet", "mine")
        name = (body.get("name") or "").strip()
        if not name:
            raise HTTPException(422, "tag name required")
        with store.connect() as db:
            doc = fetch_scoped(db, "documents", workspace,
                               where="id = ?", params=(document_id,))
            if not doc:
                raise HTTPException(404, "not found")
        with store.connect(write=True) as db:
            tag_id = ensure_tag(db, workspace, facet, name)
            tag_document(db, document_id, tag_id, source="user")
            store.log_audit(db, workspace, "user", "tag.add",
                            f"documents/{document_id}",
                            after={"tag": name, "facet": facet})
        return _document_tags(store, workspace, document_id)

    @api.delete("/{workspace}/documents/{document_id}/tags/{tag_id}")
    def remove_tag(workspace: str, document_id: int, tag_id: int):
        _check(workspace)
        with store.connect() as db:
            doc = fetch_scoped(db, "documents", workspace,
                               where="id = ?", params=(document_id,))
            if not doc:
                raise HTTPException(404, "not found")
        with store.connect(write=True) as db:
            tag = db.execute(
                "SELECT name FROM tags WHERE id = ? AND workspace_id = ?",
                (tag_id, workspace)).fetchone()
            if not tag:
                raise HTTPException(404, "tag not found")
            untag_document(db, document_id, tag_id)
            store.log_audit(db, workspace, "user", "tag.remove",
                            f"documents/{document_id}",
                            before={"tag": tag["name"]})
        return _document_tags(store, workspace, document_id)

    def _document_tags(store, workspace, document_id):
        from anv.store import fetch_document_tags_scoped
        with store.connect() as db:
            rows = fetch_document_tags_scoped(db, workspace, document_id)
        return [{"id": r["id"], "facet": r["facet"], "name": r["name"],
                 "source": r["source"], "confidence": r["confidence"]}
                for r in rows]

    return api
