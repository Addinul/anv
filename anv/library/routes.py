"""Area B routes (§17.3): search, file card, passages, brief."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.params import Body

from anv.ilmu import AIUnavailable, FRIENDLY_PAUSED_MESSAGE, IlmuWrapper, \
    make_client
from anv.library.card import Brief, FileCard
from anv.library.search import Indexer, Search
from anv.store import Store, WORKSPACES


def make_router(store: Store, client_factory=None) -> APIRouter:
    """client_factory: tests inject the fake ILMU client; production
    uses make_client() (lazy — built per call, workspace-bound)."""
    api = APIRouter()
    factory = client_factory or make_client

    def _wrapper(workspace: str) -> IlmuWrapper:
        return IlmuWrapper(factory(), store, workspace)

    def _check(workspace: str) -> None:
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")

    @api.get("/{workspace}/search")
    def search(workspace: str, q: str, limit: int = 20):
        """§16.3: tags first, then content; 'where it lives' in the hit."""
        _check(workspace)
        if not q.strip():
            raise HTTPException(422, "query required")
        try:
            s = Search(store, _wrapper(workspace))
            hits = s.search(workspace, q, limit=limit)
        except AIUnavailable as exc:
            return JSONResponse_friendly(exc)
        return [{
            "document_id": h.document_id,
            "case_name": h.case_name,
            "citation": h.citation,
            "snippet": h.snippet,
            "pinpoint": h.pinpoint,
            "passage_id": h.passage_id,
            "score": h.score,
        } for h in hits]

    @api.post("/{workspace}/index")
    def index(workspace: str, document_id: int | None = None):
        """Embed paragraphs of processed documents; status → indexed."""
        _check(workspace)
        try:
            indexer = Indexer(store, _wrapper(workspace))
            n = indexer.index(workspace, document_id)
        except AIUnavailable as exc:
            return JSONResponse_friendly(exc)
        return {"embedded": n}

    @api.get("/{workspace}/documents/{document_id}")
    def file_card(workspace: str, document_id: int):
        _check(workspace)
        card = FileCard(store).card(workspace, document_id)
        if card is None:
            raise HTTPException(404, "not found")
        return card

    @api.get("/{workspace}/documents/{document_id}/passages")
    def passages(workspace: str, document_id: int,
                 focus: int | None = None):
        """Ordered passages with which to highlight (§17.3)."""
        _check(workspace)
        with store.connect() as db:
            rows = db.execute(
                "SELECT p.id, p.section, p.para_no, p.report_page,"
                " p.pdf_page, p.text FROM paragraphs p"
                " JOIN documents d ON d.id = p.document_id"
                " WHERE d.id = ? AND d.workspace_id = ?"
                " ORDER BY p.id", (document_id, workspace)).fetchall()
        if not rows:
            raise HTTPException(404, "not found")
        return [{
            "passage_id": r["id"], "section": r["section"],
            "para_no": r["para_no"], "report_page": r["report_page"],
            "pdf_page": r["pdf_page"], "text": r["text"],
            "highlight": (r["id"] == focus) if focus is not None else False,
        } for r in rows]

    @api.post("/{workspace}/brief")
    def brief(workspace: str, body: dict = Body(...)):
        _check(workspace)
        question = (body.get("question") or "").strip()
        if not question:
            raise HTTPException(422, "question required")
        side = body.get("side") if body.get("side") in ("for", "against") \
            else None
        try:
            b = Brief(store, _wrapper(workspace)).brief(
                workspace, question, side)
        except AIUnavailable as exc:
            return JSONResponse_friendly(exc)
        return b

    def JSONResponse_friendly(exc: AIUnavailable):
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=503,
            content={"detail": FRIENDLY_PAUSED_MESSAGE,
                     "reason": exc.reason})

    return api
