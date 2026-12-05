"""Area A tag API (§17.3): tag tree, tag documents, document tag edits.

User tag edits are never overwritten by later reader runs (§16.1).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.params import Body

from anv.reader.tags import ensure_tag, tag_document, untag_document
from anv.store import Store, WORKSPACES, fetch_scoped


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
