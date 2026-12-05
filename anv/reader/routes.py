"""Area A reader routes: process inbox documents (§17.3 adjacent).

POST /{ws}/documents/{id}/read runs the reader pipeline: layout-aware
extraction, paragraphs, tags, citations; status → processed (or
needs_review when flagged).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from anv.ilmu import (AIUnavailable, FRIENDLY_PAUSED_MESSAGE, IlmuWrapper, make_client)
from anv.reader.pipeline import ReaderPipeline
from anv.store import Store, WORKSPACES


def make_router(store: Store) -> APIRouter:
    api = APIRouter()

    @api.post("/{workspace}/documents/{document_id}/read")
    def read_document(workspace: str, document_id: int):
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")
        # client built lazily: no key needed until an AI call happens
        try:
            w = IlmuWrapper(make_client(), store, workspace)
        except AIUnavailable as exc:
            return _friendly(exc)
        pipeline = ReaderPipeline(store, w)
        try:
            reading = pipeline.process(workspace, document_id)
        except KeyError:
            raise HTTPException(404, "not found")
        def _friendly(exc):
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=503,
                content={"detail": FRIENDLY_PAUSED_MESSAGE,
                         "reason": exc.reason})

        return {
            "document_id": document_id,
            "status": "processed" if not reading.suspicious_instructions
                      else "needs_review",
            "layout": reading.layout,
            "case_name": reading.case_name,
            "citation": reading.citation,
            "paragraphs": len(reading.passages),
            "tags": len(reading.catchwords),
            "flags": reading.suspicious_instructions or None,
        }

    return api
