"""Today summary and digests (Claude polish, 7 Dec).

One function, build_today(), answers "what changed and what's next" for the
Today screen and for the digest that goes out at 8:30, 12:30 and 17:30 MYT
(and on demand). Topic names come from the tags table (data), never from
code. Every name is passed through mask_ids before it leaves the server.

Delivery is plain and optional: a Discord webhook and/or e-mail over SMTP,
each switched on only when its environment variables are set. A failed
channel never stops the others.
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from zoneinfo import ZoneInfo

import httpx

from anv.reader.core import mask_ids

log = logging.getLogger("anv.digest")

MYT = ZoneInfo("Asia/Kuala_Lumpur")
# tests swap in an httpx.MockTransport here so nothing leaves the machine
_TRANSPORT = None

SLOTS = {"morning": "Good morning", "lunch": "Before lunch",
         "evening": "Before you head off"}


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def last_digest_at(db, workspace_id: str) -> datetime | None:
    row = db.execute(
        "SELECT at FROM digests WHERE workspace_id = ? AND at IS NOT NULL"
        " ORDER BY at DESC LIMIT 1", (workspace_id,)).fetchone()
    return _parse(row["at"]) if row else None


def _folders(db, workspace_id: str) -> list[dict]:
    """Top-level topic tags as folders, each with its biggest sub-topics.
    Documents are tagged at every level of a topic path, so a root tag's
    own count is the number of documents in that folder."""
    rows = db.execute(
        "SELECT t.id, t.name, t.parent_id,"
        " (SELECT COUNT(*) FROM document_tags dt JOIN documents d"
        "   ON d.id = dt.document_id WHERE dt.tag_id = t.id"
        "   AND d.workspace_id = ?"
        "   AND d.status IN ('processed','indexed')) AS n"
        " FROM tags t WHERE t.workspace_id = ? AND t.facet = 'topic'",
        (workspace_id, workspace_id)).fetchall()
    roots = [r for r in rows if r["parent_id"] is None and r["n"] > 0]
    children: dict[int, list] = {}
    for r in rows:
        if r["parent_id"] is not None and r["n"] > 0:
            children.setdefault(r["parent_id"], []).append(r)
    out = []
    for r in sorted(roots, key=lambda r: (-r["n"], r["name"])):
        kids = sorted(children.get(r["id"], []),
                      key=lambda c: (-c["n"], c["name"]))[:4]
        out.append({
            "tag_id": r["id"], "name": mask_ids(r["name"]), "count": r["n"],
            "children": [{"tag_id": c["id"], "name": mask_ids(c["name"]),
                          "count": c["n"]} for c in kids],
        })
    return out


def _events(db, workspace_id: str, now: datetime) -> tuple[list, int]:
    rows = db.execute(
        "SELECT e.id, e.kind, e.title, e.starts_at, e.location, e.status,"
        " e.source_document_id FROM events e WHERE e.workspace_id = ?"
        " AND e.status IN ('proposed','confirmed')",
        (workspace_id,)).fetchall()
    upcoming, proposed = [], 0
    horizon = now + timedelta(days=14)
    for r in rows:
        if r["status"] == "proposed":
            proposed += 1
            continue
        start = _parse(r["starts_at"])
        if start is None or not (now - timedelta(hours=2) <= start <= horizon):
            continue
        upcoming.append({
            "id": r["id"], "kind": r["kind"] or "event",
            "title": mask_ids(r["title"]), "starts_at": _iso(start),
            "location": mask_ids(r["location"] or "") or None,
            "document_id": r["source_document_id"],
        })
    upcoming.sort(key=lambda e: e["starts_at"])
    return upcoming[:8], proposed


def build_today(db, workspace_id: str, *, now: datetime | None = None,
                since: datetime | None = None) -> dict:
    """What's new since `since` (default: the last digest, else 24 hours),
    what's coming up, and the folder overview."""
    now = now or datetime.now(timezone.utc)
    since = since or last_digest_at(db, workspace_id) \
        or now - timedelta(hours=24)
    new_rows = db.execute(
        "SELECT d.id, d.original_name, d.sender, d.status, d.created_at,"
        " j.case_name, j.citation FROM documents d"
        " LEFT JOIN judgments j ON j.document_id = d.id"
        " WHERE d.workspace_id = ? AND d.created_at > ?"
        " AND (d.doc_type IS NULL OR d.doc_type != 'unrelated')"
        " ORDER BY d.created_at DESC", (workspace_id, _iso(since))).fetchall()
    new_ids = [r["id"] for r in new_rows]
    topics: list[dict] = []
    if new_ids:
        marks = ",".join("?" * len(new_ids))
        topics = [{"tag_id": r["id"], "name": mask_ids(r["name"]),
                   "count": r["n"]} for r in db.execute(
            "SELECT t.id, t.name, COUNT(*) AS n FROM document_tags dt"
            " JOIN tags t ON t.id = dt.tag_id WHERE t.facet = 'topic'"
            f" AND t.workspace_id = ? AND dt.document_id IN ({marks})"
            " AND t.parent_id IS NOT NULL"
            " GROUP BY t.id ORDER BY n DESC, t.name LIMIT 3",
            (workspace_id, *new_ids)).fetchall()]
    senders = sorted({mask_ids(r["sender"]) for r in new_rows
                      if r["sender"]})
    upcoming, proposed = _events(db, workspace_id, now)
    total = db.execute(
        "SELECT COUNT(*) FROM documents WHERE workspace_id = ? AND"
        " status IN ('processed','indexed')"
        " AND (doc_type IS NULL OR doc_type != 'unrelated')",
        (workspace_id,)).fetchone()[0]
    waiting = db.execute(
        "SELECT COUNT(*) FROM documents WHERE workspace_id = ? AND"
        " status IN ('inbox','needs_review','needs_ocr')",
        (workspace_id,)).fetchone()[0]
    return {
        "now": _iso(now), "since": _iso(since),
        "new_count": len(new_rows),
        "new_files": [{
            "document_id": r["id"],
            "name": mask_ids(r["case_name"] or r["original_name"]),
            "citation": r["citation"], "status": r["status"],
        } for r in new_rows[:6]],
        "new_topics": topics, "senders": senders,
        "upcoming": upcoming, "proposed_events": proposed,
        "library_count": total, "waiting_count": waiting,
        "folders": _folders(db, workspace_id),
    }


# -- digest text ----------------------------------------------------------------


def _when(iso: str) -> str:
    dt = _parse(iso).astimezone(MYT)
    hour = dt.strftime("%I:%M%p").lstrip("0").lower().replace(":00", "")
    return f"{dt.strftime('%a')} {dt.day} {dt.strftime('%b')}, {hour}"


def compose(today: dict, slot: str | None, app_url: str = "") -> str:
    """Plain text that reads well in Discord, e-mail and a phone preview."""
    head = SLOTS.get(slot or "", "Your ANV update")
    lines = [f"**{head}.**"]
    n = today["new_count"]
    if n:
        what = f"{n} new file{'s' if n != 1 else ''}"
        if today["senders"]:
            what += " from " + ", ".join(today["senders"][:3])
        if today["new_topics"]:
            what += ", about " + " and ".join(
                t["name"] for t in today["new_topics"][:2])
        lines.append(what + ", added to your library.")
        for f in today["new_files"][:4]:
            cite = f" {f['citation']}" if f.get("citation") else ""
            lines.append(f"  • {f['name']}{cite}")
    else:
        lines.append("No new files since the last update.")
    if today["upcoming"]:
        lines.append("Coming up:")
        for e in today["upcoming"][:4]:
            where = f" ({e['location']})" if e.get("location") else ""
            lines.append(f"  • {e['title']}, {_when(e['starts_at'])}{where}")
    if today["proposed_events"]:
        k = today["proposed_events"]
        lines.append(f"{k} date{'s' if k != 1 else ''} found in new files"
                     f" need{'s' if k == 1 else ''} your OK before"
                     f" {'it goes' if k == 1 else 'they go'} in your"
                     " calendar.")
    if today["waiting_count"]:
        lines.append(f"{today['waiting_count']} file(s) still waiting in"
                     " the Inbox.")
    if app_url:
        lines.append(f"Open ANV: {app_url}")
    return "\n".join(lines)


# -- delivery -----------------------------------------------------------------


def _env(name: str, workspace_id: str) -> str:
    """Per-workspace setting first (NAME_DEMO / NAME_REAL), then NAME."""
    return os.environ.get(f"{name}_{workspace_id.upper()}") \
        or os.environ.get(name, "")


def send_discord(text: str, workspace_id: str, *, transport=None) -> bool | None:
    url = _env("DISCORD_WEBHOOK_URL", workspace_id)
    if not url:
        return None
    try:
        with httpx.Client(timeout=10,
                          transport=transport or _TRANSPORT) as c:
            r = c.post(url, json={"content": text[:1900],
                                  "allowed_mentions": {"parse": []}})
        return r.status_code < 300
    except httpx.HTTPError as exc:
        log.warning("discord digest failed: %s", exc)
        return False


def send_email(text: str, workspace_id: str, subject: str,
               *, smtp_factory=None) -> bool | None:
    host = _env("SMTP_HOST", workspace_id)
    to = _env("DIGEST_EMAIL_TO", workspace_id)
    if not host or not to:
        return None
    user = _env("SMTP_USER", workspace_id)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _env("SMTP_FROM", workspace_id) or user or "anv@localhost"
    msg["To"] = to
    msg.set_content(text.replace("**", ""))
    try:
        port = int(_env("SMTP_PORT", workspace_id) or 587)
        factory = smtp_factory or smtplib.SMTP
        with factory(host, port, timeout=15) as s:
            if port != 25:
                s.starttls()
            if user:
                s.login(user, _env("SMTP_PASSWORD", workspace_id))
            s.send_message(msg)
        return True
    except (OSError, smtplib.SMTPException) as exc:
        log.warning("email digest failed: %s", exc)
        return False


def run_digest(store, workspace_id: str, slot: str | None, *,
               now: datetime | None = None, app_url: str = "",
               transport=None, smtp_factory=None) -> dict:
    """Build, store and send one digest. Reads first, sends with no
    transaction open, then one short write (never hold a write across
    network calls)."""
    now = now or datetime.now(timezone.utc)
    with store.connect() as db:
        today = build_today(db, workspace_id, now=now)
    text = compose(today, slot, app_url)
    subject = f"ANV · {SLOTS.get(slot or '', 'Update')}"
    discord = send_discord(text, workspace_id, transport=transport)
    email = send_email(text, workspace_id, subject, smtp_factory=smtp_factory)
    with store.connect(write=True) as db:
        cur = db.execute(
            "INSERT INTO digests (workspace_id, slot, at, text_md,"
            " sent_discord) VALUES (?,?,?,?,?)",
            (workspace_id, slot, _iso(now), text, int(bool(discord))))
        store.log_audit(db, workspace_id, "anv", "digest.send",
                        f"digests/{cur.lastrowid}",
                        after={"slot": slot, "discord": discord,
                               "email": email})
    return {"text": text, "discord": discord, "email": email,
            "channels": [c for c, v in (("discord", discord),
                                        ("email", email)) if v is not None]}


def channels_configured(workspace_id: str) -> list[str]:
    out = []
    if _env("DISCORD_WEBHOOK_URL", workspace_id):
        out.append("discord")
    if _env("SMTP_HOST", workspace_id) and _env("DIGEST_EMAIL_TO",
                                                 workspace_id):
        out.append("email")
    return out


__all__ = ["build_today", "compose", "run_digest", "channels_configured",
           "SLOTS", "json"]
