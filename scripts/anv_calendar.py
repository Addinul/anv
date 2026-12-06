"""Laptop helper (Wave 2, optional): push APPROVED events from the ANV
workspace into Google Calendar, direct from the laptop — no token or
client secret ever goes to the server or the repo.

Ported from the working study-buddy code (studybuddy/tools/calendar.py
GoogleCalendar.insert + scripts/google_auth.py):
- OAuth Desktop client, secret in config/google_client_secret.json
  (git-ignored);
- token in the OS keyring (Windows Credential Manager via `keyring`);
- events inserted with timeZone Asia/Kuala_Lumpur and the summary + ANV
  file link in the description;
- inserted Google event ids are remembered in the anv_sync state file,
  so nothing is ever inserted twice;
- if Google isn't authorised, it logs ONE line and does nothing — the
  .ics feed on the server still covers Google Calendar.

One-time setup (see docs/checklists/google-calendar.md in the study
companion):
  1. Google Cloud Console → new project → enable "Google Calendar API".
  2. OAuth consent screen: External, Testing mode, add the account as a
     test user.
  3. Credentials → Create OAuth client ID → Desktop app → download the
     JSON as config/google_client_secret.json
  4. .venv/Scripts/python scripts/anv_calendar.py --authorize

Usage (called by anv_sync.py each cycle after syncing folders):
    python scripts/anv_sync.py --workspace demo --google
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TZ = "Asia/Kuala_Lumpur"
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
KEYRING_SERVICE, KEYRING_USER = "anv-google", "token"
SECRET_PATH = ROOT / "config" / "google_client_secret.json"
NO_GOOGLE_ENV = "ANV_NO_GOOGLE"


def _creds():
    """Stored OAuth credentials, refreshed in place when expired.

    Raises RuntimeError when Google was never authorised (the caller
    logs one line and falls back to the .ics feed)."""
    import json
    import os
    import keyring

    if os.environ.get(NO_GOOGLE_ENV) == "1":
        raise RuntimeError(f"Google off for this run ({NO_GOOGLE_ENV}=1)")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    raw = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    if not raw:
        raise RuntimeError(
            "Google not authorised yet: run"
            " scripts/anv_calendar.py --authorize")
    creds = Credentials.from_authorized_user_info(json.loads(raw), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        keyring.set_password(KEYRING_SERVICE, KEYRING_USER, creds.to_json())
    return creds


def _service():
    try:
        from googleapiclient.discovery import build
    except ImportError:
        raise RuntimeError(
            "google libraries not installed"
            " (pip install google-api-python-client google-auth-"
            "oauthlib keyring)")
    return build("calendar", "v3", credentials=_creds(),
                 cache_discovery=False)


def insert_event(service, event: dict, url: str) -> str:
    """Insert one event into the primary calendar. `event` is an ANV
    event dict (title, starts_at, ends_at, location, summary,
    source_document_id); `url` is the public ANV base URL for the file
    link. Returns the Google event id."""
    from datetime import datetime

    start = datetime.fromisoformat(event["starts_at"])
    end = datetime.fromisoformat(event["ends_at"]) \
        if event.get("ends_at") else None
    body = {
        "summary": event["title"],
        "description": (event.get("summary") or "") + (
            f"\n{url}/#/doc/{event['source_document_id']}"
            if event.get("source_document_id") else ""),
        "start": {"dateTime": start.isoformat(), "timeZone": TZ},
        "end": {"dateTime": (end or start).isoformat(), "timeZone": TZ},
    }
    if event.get("location"):
        body["location"] = event["location"]
    return service.events().insert(calendarId="primary",
                                    body=body).execute()["id"]


def sync_confirmed(base_url: str, state: dict, *, service=None) -> int:
    """Insert every confirmed event not yet in Google (ids remembered in
    state['google_event_ids'], never twice). Returns the number added;
    0 with one log line when Google isn't authorised — the .ics feed on
    the server still covers it."""
    if service is None:
        try:
            service = _service()
        except RuntimeError as exc:
            print(f"Google Calendar skipped: {exc}")
            return 0
    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        r = client.get("/api/demo/events?status=confirmed")
        if r.status_code != 200:
            print(f"Google Calendar skipped: could not read events"
                  f" ({r.status_code})")
            return 0
        events = r.json()
    inserted = state.setdefault("google_event_ids", {})
    added = 0
    for event in events:
        if str(event["id"]) in inserted:
            continue
        try:
            google_id = insert_event(service, event, base_url)
        except Exception as exc:      # API error, expired token: next try
            print(f"Google Calendar skipped: {str(exc)[:80]}")
            break
        inserted[str(event["id"])] = google_id
        print(f"Added to Google Calendar: {event['title']}")
        added += 1
    return added


def authorize() -> int:
    """One-time sign-in: store the OAuth token in the OS keyring."""
    import keyring
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not SECRET_PATH.exists():
        print(f"missing {SECRET_PATH}: download the Desktop OAuth client"
              " JSON first")
        return 2
    creds = InstalledAppFlow.from_client_secrets_file(
        str(SECRET_PATH), SCOPES).run_local_server(port=0)
    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, creds.to_json())
    print("Google Calendar authorised (token saved in the OS keyring).")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--authorize", action="store_true",
                    help="one-time Google sign-in (OAuth Desktop flow)")
    ap.add_argument("--url", default="https://anv-app.azurewebsites.net")
    args = ap.parse_args(argv)
    if args.authorize:
        return authorize()
    state: dict = {}
    sync_confirmed(args.url, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
