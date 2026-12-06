"""Area A tag API (§17.3): tag tree, tag documents, document tag edits.

Wave 2 adds the folder view: /areas (law-area roll-up for the home
screen's folder cards) and /folders (every document's relative folder
paths — the same structure anv_sync.py mirrors on the laptop).
User tag edits are never overwritten by later reader runs (§16.1).
"""

from __future__ import annotations

import re
import unicodedata

from fastapi import APIRouter, HTTPException, Query
from fastapi.params import Body

from anv.organiser.areas import law_area_for
from anv.reader.courts import canonical_court
from anv.reader.core import mask_ids
from anv.reader.tags import ensure_tag, tag_document, untag_document
from anv.store import Store, WORKSPACES, fetch_scoped

_TOPIC_SEP = "\x1f"
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _library_row(r) -> dict:
    """One document for the Library list: year, short summary (R21: the
    AI summary first, else the publisher's) and up to 2 topic tag
    names."""
    date = r["decision_date"] or ""
    year = re.search(r"\d{4}", date)
    # R21: ai_summary first, else the publisher's summary
    summary = (r["ai_summary"] or r["summary"] or "")[:160]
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


def _windows_safe(name: str) -> str:
    """Windows-safe file/folder name: strip <>:"/\\|?* and control chars,
    collapse whitespace, <= 120 chars, no trailing dot or space."""
    text = unicodedata.normalize("NFKC", str(name or ""))
    text = _UNSAFE_CHARS.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip().strip(". ")
    return text[:120].strip().strip(". ") or "unnamed"


def _strip_case_tail(name: str, citation: str | None) -> str:
    """Drop a citation (and anything after it) that the reader kept glued
    to the end of the case name: 'X v Y [2099] 1 ANV-TEST 381' → 'X v Y'.
    A mid-sentence name from a problematic portal extraction loses its
    tail the same way."""
    name = name.strip()
    if not name:
        return name
    if citation:
        idx = name.find(citation)
        if idx > 0:
            name = name[:idx].strip()
    # anything from a bracketed citation onward, even without the stored
    # one (e.g. '… [2099] 6 ANV-TEST 635 (refd), the court considers…')
    m = re.search(r"\[\d{4}\]\s*\d*\s*[A-Za-z-]+\s*\d+", name)
    if m and m.start() > 0:
        name = name[:m.start()].strip()
    return name.rstrip(" ,-–") or name


def _folder_name(case_name: str | None, citation: str | None,
                 original_name: str) -> str:
    """'<case name> [<citation>].pdf' (or the original name), masked and
    Windows-safe. A case name may arrive with its citation glued on; the
    name in brackets is added exactly once."""
    base = None
    name = (case_name or "").strip()
    if name:
        name = _strip_case_tail(name, citation)
        masked = mask_ids(name).strip()
        # a party form (X v Y) is the signal this is a case name, not a
        # stray sentence; anything without one falls back to the file name
        if masked and re.search(r"\bv\.?\s|lwn|lawan|versus", masked,
                                re.IGNORECASE):
            base = f"{masked} [{citation.strip()}].pdf" \
                if citation and citation.strip() else f"{masked}.pdf"
    if base:
        return _windows_safe(base)
    fallback = str(original_name or "unnamed").strip()
    if not fallback.lower().endswith(".pdf"):
        fallback += ".pdf"
    return _windows_safe(fallback)


def topic_context(db, workspace: str) -> dict[int, list[dict]]:
    """document_id -> [topic entries] where each entry is
    {'segments': [root, child, ...], 'area': folder, 'tag_id': int}.
    Computed from the tags + document_tags tables; shared by /areas,
    /folders and the Today screen's folder roll-up (review fix 5)."""
    rows = db.execute(
        "SELECT id, name, parent_id FROM tags"
        " WHERE workspace_id = ? AND facet = 'topic'",
        (workspace,)).fetchall()
    by_id = {r["id"]: r for r in rows}

    def segments_of(row) -> list[str]:
        names, seen = [], set()
        while row is not None and row["id"] not in seen:
            seen.add(row["id"])
            names.append(row["name"])
            row = by_id.get(row["parent_id"])
        return list(reversed(names))

    topics: dict[int, dict] = {}
    for r in rows:
        segments = segments_of(r)
        topics[r["id"]] = {"segments": segments,
                           "area": law_area_for(segments[0], segments[1:]),
                           "tag_id": r["id"]}
    links = db.execute(
        "SELECT dt.document_id, dt.tag_id FROM document_tags dt"
        " JOIN documents d ON d.id = dt.document_id"
        " WHERE d.workspace_id = ? AND d.status IN"
        " ('processed', 'indexed')"
        " AND (d.doc_type IS NULL OR d.doc_type != 'unrelated')",
        (workspace,)).fetchall()
    by_doc: dict[int, list[dict]] = {}
    for link in links:
        entry = topics.get(link["tag_id"])
        if entry:
            by_doc.setdefault(link["document_id"], []).append(entry)
    return by_doc


def area_rollup(db, workspace: str) -> list[dict]:
    """The law-area roll-up shared by GET /{ws}/areas and the Today
    screen's folders (review fix 5 — one function, never duplicated):
    [{"area", "count", "subtopics": [{"name", "count"}]}], count desc.
    Each document counts once per area."""
    by_doc = topic_context(db, workspace)
    counts: dict[str, int] = {}
    subtopics: dict[str, dict[str, int]] = {}
    for entries in by_doc.values():
        for area in {e["area"] for e in entries}:
            counts[area] = counts.get(area, 0) + 1
        for e in entries:
            if len(e["segments"]) > 1:
                child = e["segments"][1]
                subtopics.setdefault(area, {})
                subtopics[area][child] = \
                    subtopics[area].get(child, 0) + 1
    return [{
        "area": area,
        "count": count,
        "subtopics": sorted(
            ({"name": name, "count": n}
             for name, n in subtopics.get(area, {}).items()),
            key=lambda s: (-s["count"], s["name"])),
    } for area, count in
        sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def area_folders(db, workspace: str) -> list[dict]:
    """The same roll-up as the /areas endpoint but shaped for folder
    cards (review fix 5): [{"name", "count", "tag_ids": [...root topic
    tag ids in that area...], "children": [{"tag_id", "name",
    "count"}]}] — tag_ids let a card link into the library."""
    by_doc = topic_context(db, workspace)
    tag_ids: dict[str, set[int]] = {}
    counts: dict[str, int] = {}
    children: dict[str, dict[str, dict]] = {}
    for doc, entries in by_doc.items():
        for area in {e["area"] for e in entries}:
            counts[area] = counts.get(area, 0) + 1
        for e in entries:
            tag_ids.setdefault(e["area"], set()).add(e["tag_id"])
            if len(e["segments"]) > 1:
                child = e["segments"][1]
                children.setdefault(e["area"], {})
                bucket = children[e["area"]].setdefault(
                    child, {"tag_id": e["tag_id"], "name": child,
                            "count": 0})
                bucket["count"] += 1
    out = []
    for area, count in sorted(counts.items(),
                              key=lambda kv: (-kv[1], kv[0])):
        kids = sorted(children.get(area, {}).values(),
                      key=lambda c: (-c["count"], c["name"]))[:4]
        out.append({
            "name": area, "count": count,
            "tag_ids": sorted(tag_ids.get(area, set())),
            "children": kids,
        })
    return out


def make_router(store: Store) -> APIRouter:
    api = APIRouter()

    def _check(workspace: str) -> None:
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")

    # -- topic context shared by /areas and /folders (Wave 2) ---------------
    # (the module-level topic_context/area_rollup above; bound here so
    # route handlers read short)

    _topic_context = topic_context

    @api.get("/{workspace}/areas")
    def areas(workspace: str):
        """Law-area roll-up (Wave 2): one entry per area, count desc.
        Each document counts once per area (its topic paths may roll into
        the same area through several roots). Feeds the home screen's
        folder cards."""
        _check(workspace)
        with store.connect() as db:
            return area_rollup(db, workspace)

    @api.get("/{workspace}/folders")
    def folders(workspace: str):
        """Folder paths for every processed/indexed document (Wave 2) —
        the same structure anv_sync.py mirrors on the laptop. One copy of
        the PDF at <library>/_All files/, hard links everywhere else."""
        _check(workspace)
        with store.connect() as db:
            by_doc = _topic_context(db, workspace)
            docs = fetch_scoped(db, "documents", workspace,
                                where="status IN ('processed', 'indexed')"
                                " AND (doc_type IS NULL OR"
                                " doc_type != 'unrelated')",
                                order="id")
            judgments = {r["document_id"]: r for r in db.execute(
                "SELECT document_id, case_name, citation, court,"
                " decision_date FROM judgments")}
            matters = {r["id"]: r for r in db.execute(
                "SELECT id, title, client_id FROM matters"
                " WHERE workspace_id = ?", (workspace,))}
            clients = {r["id"]: r["name"] for r in db.execute(
                "SELECT id, name FROM clients WHERE workspace_id = ?",
                (workspace,))}
            court_tag_rows = db.execute(
                "SELECT dt.document_id, t.name, t.parent_id FROM"
                " document_tags dt JOIN tags t ON t.id = dt.tag_id"
                " JOIN documents d ON d.id = dt.document_id"
                " WHERE t.facet = 'court' AND d.workspace_id = ?",
                (workspace,)).fetchall()
            year_rows = db.execute(
                "SELECT dt.document_id, t.name, t.parent_id, t.id FROM"
                " document_tags dt JOIN tags t ON t.id = dt.tag_id"
                " JOIN documents d ON d.id = dt.document_id"
                " WHERE t.facet = 'year' AND d.workspace_id = ?",
                (workspace,)).fetchall()
            court_tag_ids = db.execute(
                "SELECT id, name FROM tags WHERE facet = 'court'"
                " AND workspace_id = ?", (workspace,)).fetchall()
            # review fix 2: the reader saves the client as a 'client'
            # facet tag — that (not only matters/clients, which nothing
            # fills today) is where Clients/<name> folders come from
            client_tag_rows = db.execute(
                "SELECT dt.document_id, t.name FROM document_tags dt"
                " JOIN tags t ON t.id = dt.tag_id"
                " JOIN documents d ON d.id = dt.document_id"
                " WHERE t.facet = 'client' AND d.workspace_id = ?",
                (workspace,)).fetchall()
        # court facet: the canonical level tag (parent_id NULL) gives the
        # folder; its place child is a row whose parent is a court tag of
        # the same doc
        tag_ids = {r["id"]: r["name"] for r in court_tag_ids}
        levels: dict[int, str] = {}          # doc id -> level tag name
        court_tag_id_for: dict[int, int] = {}  # doc id -> level tag id
        for r in court_tag_rows:
            if r["parent_id"] is None:
                levels[r["document_id"]] = r["name"]
                # the level tag's id comes from the tags table
                court_tag_id_for[r["document_id"]] = next(
                    (tid for tid, name in tag_ids.items()
                     if name == r["name"]), None)
        places: dict[int, str] = {}          # doc id -> place child name
        for r in court_tag_rows:
            if r["parent_id"] is not None and \
                    r["parent_id"] == court_tag_id_for.get(
                        r["document_id"]):
                places[r["document_id"]] = r["name"]
        years: dict[int, str] = {}
        for r in year_rows:
            years[r["document_id"]] = r["name"]

        result = []
        for d in docs:
            did = d["id"]
            paths: set[str] = set()
            # topic paths, deepest first (max 3 levels)
            for e in by_doc.get(did, []):
                segments = [_windows_safe(s) for s in e["segments"][:3]]
                if segments:
                    paths.add("/".join([e["area"], *segments[1:]]))
            # court + year
            court_name = levels.get(did)
            if court_name:
                place = places.get(did)
                paths.add("/".join(["By court", _windows_safe(court_name),
                                    _windows_safe(place)])
                           if place else
                           "By court/" + _windows_safe(court_name))
            year = years.get(did)
            if not year:
                j = judgments.get(did)
                if j and j["decision_date"]:
                    m = re.search(r"\d{4}", j["decision_date"])
                    year = m.group(0) if m else None
            if year:
                paths.add(f"By year/{_windows_safe(year)}")
            # client documents also filed under their client/matter
            matter = matters.get(d["matter_id"]) if d["matter_id"] else None
            is_client_doc = d["kind"] == "client" or \
                str(d["doc_type"] or "").strip().lower().startswith("client")
            if is_client_doc:
                client_name = clients.get(matter["client_id"]) \
                    if matter and matter["client_id"] else None
                label = client_name or (matter["title"] if matter else None)
                if label:
                    paths.add("Clients/" + _windows_safe(mask_ids(label)))
                # the reader's 'client' facet tags (review fix 2)
                for r in client_tag_rows:
                    if r["document_id"] == did and r["name"].strip():
                        paths.add("Clients/" + _windows_safe(
                            mask_ids(r["name"])))
            j = judgments.get(did)
            file_name = _folder_name(
                j["case_name"] if j else None,
                j["citation"] if j else None,
                d["original_name"])
            result.append({
                "document_id": did,
                "file_name": file_name,
                "sha256": d["sha256"],
                "paths": sorted(paths),
            })
        return result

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
                 "d.status IN ('processed', 'indexed')",
                 "(d.doc_type IS NULL OR d.doc_type != 'unrelated')"]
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
                " j.decision_date, j.summary, j.ai_summary,"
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
