"""Wave 2: events API — proposed hearings/appointments, confirm/remove/
reschedule with audit + undo, and a Google-subscribable .ics feed.

Events are extracted by the reader (anv/reader/pipeline.py, feature
"reader.events") and land in the existing events table as 'proposed'.
GET /{ws}/events lists them, POST .../confirm, .../remove and
.../reschedule act on them (audit log, undo via the audit table). The
.ics feed lives at /feeds/{token}.ics — OUTSIDE /api so Google Calendar
can fetch it without a session cookie; the token matches env
CALENDAR_FEED_TOKEN_REAL / CALENDAR_FEED_TOKEN_DEMO (constant-time
compare, 404 otherwise).
"""

from __future__ import annotations

import hmac
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse

from anv.store import Store, WORKSPACES, fetch_scoped

# feed tokens (env) per workspace: demo feed never returns real events
FEED_TOKEN_ENV = {"real": "CALENDAR_FEED_TOKEN_REAL",
                  "demo": "CALENDAR_FEED_TOKEN_DEMO"}

DEFAULT_HOST = "anv-app.azurewebsites.net"


def _event_row(r, request: Request | None = None) -> dict:
    """One event for the JSON API, with its Add-to-Google link."""
    host = (request.url.hostname if request is not None else None) \
        or os.environ.get("ANV_BASE_URL", "").replace("https://", "") \
            .rstrip("/") or DEFAULT_HOST
    doc_id = r["source_document_id"]
    params = {
        "action": "TEMPLATE",
        "text": r["title"],
        "dates": f"{_ics_utc(r['starts_at'])}/{_ics_utc(r['ends_at'])}"
        if r["ends_at"] else
        f"{_ics_utc(r['starts_at'])}/{_all_day_end(r['starts_at'])}",
    }
    details = r["summary"] or ""
    if doc_id:
        link = f"https://{host}/#/doc/{doc_id}"
        details = f"{details}\n{link}".strip()
    if details:
        params["details"] = details
    if r["location"]:
        params["location"] = r["location"]
    return {
        "id": r["id"],
        "kind": r["kind"],
        "title": r["title"],
        "starts_at": r["starts_at"],
        "ends_at": r["ends_at"],
        "location": r["location"],
        "summary": r["summary"],
        "status": r["status"],
        "source_document_id": doc_id,
        "matter_id": r["matter_id"],
        "google_url": "https://calendar.google.com/calendar/render?"
        + urlencode(params, quote_via=quote),
    }


# -- .ics (RFC 5545) ----------------------------------------------------------------

def _dt(value: str) -> datetime:
    """Parse the stored ISO 8601 (with +08:00 or Z) into aware UTC."""
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")) \
        .astimezone(timezone.utc)


def _ics_utc(value: str) -> str:
    """UTC yyyymmddTHHMMSSZ for DTSTART/DTEND."""
    return _dt(value).strftime("%Y%m%dT%H%M%SZ")


def _all_day_end(starts_at: str) -> str:
    """No end given: Google's TEMPLATE link still needs a range — the
    same moment works and leaves the entry untimed in the calendar."""
    return _ics_utc(starts_at)


def _fold(line: str) -> list[str]:
    """RFC 5545 §3.1: fold at 75 octets, continuation lines start with
    a space. Input is ASCII-safe text (escaped, non-ASCII folded by
    octet count on the UTF-8 encoding)."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return [line]
    out = []
    first = True
    while raw:
        chunk = raw[:75 if first else 74]
        # never split inside a UTF-8 sequence
        while chunk and (chunk[-1] & 0xC0) == 0x80:
            chunk = chunk[:-1]
        out.append(("" if first else " ") + chunk.decode("utf-8"))
        raw = raw[len(chunk):]
        first = False
    return out


def _escape(text: str) -> str:
    """RFC 5545 §3.3.11 text escaping."""
    return (str(text or "")
            .replace("\\", "\\\\")
            .replace(";", "\\;")
            .replace(",", "\\,")
            .replace("\r\n", "\\n")
            .replace("\n", "\\n"))


def make_ics(events: list, host: str) -> str:
    """Valid VCALENDAR text: CRLF endings, folded 75-octet lines,
    DTSTART/DTEND in UTC, DESCRIPTION = summary + file link."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//ANV//Events//EN", "CALSCALE:GREGORIAN"]
    for e in events:
        doc_id = e["source_document_id"]
        description = e["summary"] or ""
        if doc_id:
            link = f"https://{host}/#/doc/{doc_id}"
            description = f"{description}\n{link}".strip()
        ve = [
            "BEGIN:VEVENT",
            f"UID:anv-event-{e['id']}@anv",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_ics_utc(e['starts_at'])}",
        ]
        if e["ends_at"]:
            ve.append(f"DTEND:{_ics_utc(e['ends_at'])}")
        ve += [
            f"SUMMARY:{_escape(e['title'])}",
        ]
        if e["location"]:
            ve.append(f"LOCATION:{_escape(e['location'])}")
        if description:
            ve.append(f"DESCRIPTION:{_escape(description)}")
        ve.append("END:VEVENT")
        lines.extend(ve)
    lines.append("END:VCALENDAR")
    folded: list[str] = []
    for line in lines:
        folded.extend(_fold(line))
    return "\r\n".join(folded) + "\r\n"


def _feed_workspace(token: str) -> str | None:
    """The workspace whose feed token matches (constant-time), or None."""
    for ws, env_name in FEED_TOKEN_ENV.items():
        expected = os.environ.get(env_name, "")
        if expected and hmac.compare_digest(expected, token):
            return ws
    return None


# Claude polish: the same date read twice (a file re-read, or two letters
# about one hearing) is proposed once. A proposed event is hidden while a
# confirmed event or an older proposal has the same start time.
NOT_DUPLICATE_PROPOSAL = (
    "(e.status != 'proposed' OR e.starts_at IS NULL OR NOT EXISTS ("
    "SELECT 1 FROM events e2 WHERE e2.workspace_id = e.workspace_id"
    " AND e2.starts_at = e.starts_at AND (e2.status = 'confirmed'"
    " OR (e2.status = 'proposed' AND e2.id < e.id))))")


def _settle_siblings(db, workspace: str, row) -> int:
    """After a confirm/remove, retire the other proposals for the same
    start time so they don't resurface one by one."""
    if not row["starts_at"]:
        return 0
    cur = db.execute(
        "UPDATE events SET status = 'removed' WHERE workspace_id = ?"
        " AND status = 'proposed' AND starts_at = ? AND id != ?",
        (workspace, row["starts_at"], row["id"]))
    return cur.rowcount


_BARE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _is_bare_date(value: str) -> bool:
    return bool(_BARE_DATE.match(value or ""))


MYT = ZoneInfo("Asia/Kuala_Lumpur")


def _parse_reschedule(value) -> datetime:
    """A date + optional time from the reschedule form. Bare dates mean
    midnight MYT (the lawyer's own morning, never UTC), and the stored
    value keeps the +08:00 offset like every other event. A wrong shape
    is a 422 with a message the frontend shows inline."""
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(422, "date and time required")
    text = value.strip().replace(" ", "T")
    try:
        if _is_bare_date(text):
            dt = datetime.fromisoformat(text + "T00:00:00")
        else:
            dt = datetime.fromisoformat(text)
    except ValueError:
        raise HTTPException(422, "not a valid date and time")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=MYT)
    return dt


def make_router(store: Store, *, feed_only: bool = False) -> APIRouter:
    """The calendar router. feed_only=True keeps only /feeds/{token}.ics
    (mounted at the app root, outside the /api workspace guard); the
    default router carries the events API (mounted under /api)."""
    api = APIRouter()

    def _check(workspace: str) -> None:
        if workspace not in WORKSPACES:
            raise HTTPException(404, "unknown workspace")

    # -- the .ics feed (outside /api: no cookie) ----------------------------------

    @api.get("/feeds/{token}.ics")
    def feed(token: str, request: Request):
        """Confirmed events of the workspace whose token matches, as
        RFC 5545 text Google Calendar can subscribe to."""
        workspace = _feed_workspace(token)
        if not workspace:
            raise HTTPException(404, "not found")
        with store.connect() as db:
            rows = fetch_scoped(db, "events", workspace,
                                where="status = 'confirmed'",
                                order="starts_at")
        host = request.url.hostname or DEFAULT_HOST
        return PlainTextResponse(
            make_ics(rows, host),
            media_type="text/calendar; charset=utf-8",
            headers={"Cache-Control": "no-cache"})

    if feed_only:
        return api

    @api.get("/{workspace}/calendar/feed")
    def feed_url(workspace: str, request: Request):
        """Claude polish: the subscribable .ics address for this workspace
        (behind the /api workspace guard, so the owner's token only
        reaches the signed-in owner), or null when no token is set."""
        _check(workspace)
        token = os.environ.get(FEED_TOKEN_ENV[workspace], "")
        if not token:
            return {"url": None}
        base = str(request.base_url).rstrip("/")
        return {"url": f"{base}/feeds/{token}.ics"}

    @api.get("/{workspace}/events")
    def events(workspace: str, status: str | None = None,
               request: Request = None,
               frm: str | None = Query(default=None, alias="from"),
               to: str | None = Query(default=None)):
        """Events of the workspace, optionally filtered by status and a
        [from, to] ISO date range. 'from' is a Python keyword, so the
        query parameter binds via alias."""
        _check(workspace)
        where = ["e.workspace_id = ?", NOT_DUPLICATE_PROPOSAL]
        params: list = [workspace]
        if status in ("proposed", "confirmed"):
            where.append("e.status = ?")
            params.append(status)
        elif status == "removed":
            where.append("e.status = 'removed'")
        if frm:
            # ISO dates sort as strings; a bare date '2027-01-06' means
            # from that day's start (2027-01-06T00:00)
            where.append("e.starts_at >= ?")
            params.append(frm + "T00:00" if _is_bare_date(frm) else frm)
        if to:
            where.append("e.starts_at <= ?")
            params.append(to + "T23:59:59" if _is_bare_date(to) else to)
        with store.connect() as db:
            rows = db.execute(
                "SELECT e.* FROM events e WHERE " + " AND ".join(where) +
                " ORDER BY e.starts_at", params).fetchall()
        return [_event_row(r, request) for r in rows]

    def _event(db, workspace: str, event_id: int):
        row = db.execute(
            "SELECT * FROM events WHERE id = ? AND workspace_id = ?",
            (event_id, workspace)).fetchone()
        if not row:
            raise HTTPException(404, "event not found")
        return row

    @api.post("/{workspace}/events/{event_id}/confirm")
    def confirm_event(workspace: str, event_id: int):
        _check(workspace)
        with store.connect(write=True) as db:
            row = _event(db, workspace, event_id)
            db.execute(
                "UPDATE events SET status = 'confirmed' WHERE id = ?",
                (event_id,))
            _settle_siblings(db, workspace, row)
            store.log_audit(db, workspace, "user", "event.confirm",
                            f"events/{event_id}",
                            before={"status": row["status"],
                                    "starts_at": row["starts_at"],
                                    "ends_at": row["ends_at"]},
                            after={"status": "confirmed"})
            row = _event(db, workspace, event_id)
            return _event_row(row)

    @api.post("/{workspace}/events/{event_id}/remove")
    def remove_event(workspace: str, event_id: int):
        _check(workspace)
        with store.connect(write=True) as db:
            row = _event(db, workspace, event_id)
            db.execute(
                "UPDATE events SET status = 'removed' WHERE id = ?",
                (event_id,))
            _settle_siblings(db, workspace, row)
            store.log_audit(db, workspace, "user", "event.remove",
                            f"events/{event_id}",
                            before={"status": row["status"],
                                    "starts_at": row["starts_at"],
                                    "ends_at": row["ends_at"]},
                            after={"status": "removed"})
            row = _event(db, workspace, event_id)
            return _event_row(row)

    @api.post("/{workspace}/events/{event_id}/reschedule")
    def reschedule_event(workspace: str, event_id: int, body: dict = None):
        """Client fix (7 Dec): a proposed date can be set to another date
        and time straight from the file card — rescheduling confirms it
        for the new time and retires the old-time sibling proposals, like
        confirm does. The old duration is kept; an untimed event stays
        untimed."""
        _check(workspace)
        body = body or {}
        when = _parse_reschedule(body.get("starts_at"))
        starts_at = when.isoformat()
        with store.connect(write=True) as db:
            row = _event(db, workspace, event_id)
            # Claude polish: an ignored date comes back through undo on
            # the Calendar, not through a reschedule
            if row["status"] == "removed":
                raise HTTPException(409, "this date was ignored; undo it"
                                         " on the Calendar first")
            ends_at = None
            if row["ends_at"]:
                old = _dt(row["starts_at"]) if row["starts_at"] else None
                end = _dt(row["ends_at"])
                if old is not None:
                    end = when + (end - old)
                ends_at = end.isoformat()
            db.execute(
                "UPDATE events SET status = 'confirmed', starts_at = ?,"
                " ends_at = ? WHERE id = ?",
                (starts_at, ends_at, event_id))
            _settle_siblings(db, workspace, row)
            store.log_audit(db, workspace, "user", "event.reschedule",
                            f"events/{event_id}",
                            before={"status": row["status"],
                                    "starts_at": row["starts_at"],
                                    "ends_at": row["ends_at"]},
                            after={"status": "confirmed",
                                   "starts_at": starts_at,
                                   "ends_at": ends_at})
            row = _event(db, workspace, event_id)
            return _event_row(row)

    # -- undo via the audit table ------------------------------------------------

    @api.post("/{workspace}/events/reset")
    def reset_demo_events(workspace: str):
        """Claude polish (7 Dec): the public demo is one shared workspace,
        so once a visitor approves a date the next visitor has nothing to
        approve. Put every demo date the visitors touched back to how it
        first stood (its oldest audited status). Demo only."""
        _check(workspace)
        if workspace != "demo":
            raise HTTPException(404, "not found")
        reset = 0
        with store.connect(write=True) as db:
            rows = db.execute(
                "SELECT target, before_json FROM audit WHERE"
                " workspace_id = ? AND action LIKE 'event.%'"
                " ORDER BY id ASC", (workspace,)).fetchall()
            first: dict[int, dict] = {}
            for r in rows:
                try:
                    event_id = int(r["target"].split("/", 1)[1])
                except (IndexError, ValueError):
                    continue
                if event_id not in first:
                    before = json.loads(r["before_json"] or "{}")
                    first[event_id] = {
                        "status": before.get("status", "proposed"),
                        # a rescheduled event also goes back to the date
                        # it was read with
                        "starts_at": before.get("starts_at"),
                        "ends_at": before.get("ends_at"),
                    }
            for event_id, back in first.items():
                status = back["status"]
                cur = db.execute(
                    "UPDATE events SET status = ?, starts_at ="
                    " COALESCE(?, starts_at), ends_at ="
                    " COALESCE(?, ends_at) WHERE id = ? AND"
                    " workspace_id = ? AND (status != ? OR"
                    " (status = 'confirmed' AND starts_at IS NOT ?))",
                    (status, back["starts_at"], back["ends_at"], event_id,
                     workspace, status, back["starts_at"]))
                reset += cur.rowcount
            store.log_audit(db, workspace, "user", "demo.reset_events",
                            "events", after={"reset": reset})
        return {"reset": reset}

    @api.post("/{workspace}/events/undo")
    def undo_event(workspace: str, body: dict = None):
        """Undo the last confirm/remove/reschedule on an event
        (audit-driven): status and, for a reschedule, the date and time
        go back to what they were."""
        _check(workspace)
        body = body or {}
        event_id = body.get("event_id")
        if not isinstance(event_id, int):
            raise HTTPException(422, "event_id required")
        with store.connect(write=True) as db:
            row = _event(db, workspace, event_id)
            entry = db.execute(
                "SELECT id, before_json FROM audit WHERE"
                " target = ? AND action LIKE 'event.%'"
                " ORDER BY id DESC LIMIT 1",
                (f"events/{event_id}",)).fetchone()
            if not entry:
                raise HTTPException(404, "nothing to undo")
            before = json.loads(entry["before_json"] or "{}")
            new_status = before.get("status", "proposed")
            db.execute(
                "UPDATE events SET status = ?, starts_at ="
                " COALESCE(?, starts_at), ends_at = COALESCE(?, ends_at)"
                " WHERE id = ?",
                (new_status, before.get("starts_at"), before.get("ends_at"),
                 event_id))
            store.log_audit(db, workspace, "user", "event.undo",
                            f"events/{event_id}",
                            before={"status": row["status"],
                                    "starts_at": row["starts_at"]},
                            after={"status": new_status,
                                   "starts_at": before.get("starts_at")
                                   or row["starts_at"]},
                            undo_of=entry["id"])
            row = _event(db, workspace, event_id)
            return _event_row(row)

    return api
