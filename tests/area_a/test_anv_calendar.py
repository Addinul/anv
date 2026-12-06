"""scripts/anv_calendar.py (Wave 2, laptop helper): pushing confirmed
events into Google Calendar — tested with a fake service and the MockTransport. No network, no keyring, no real Google account."""

from __future__ import annotations

import hashlib
import httpx
import pytest

import scripts.anv_calendar as cal


EVENT = {
    "id": 7,
    "kind": "hearing",
    "title": "CMM - Fiksyen v Fiksyen",
    "starts_at": "2027-01-12T09:30:00+08:00",
    "ends_at": "2027-01-12T10:30:00+08:00",
    "location": "Court 3, Putrajaya",
    "summary": "Case management before the JC.",
    "source_document_id": 1,
}


class FakeService:
    """googleapiclient-shaped fake: events().insert(...).execute()."""

    def __init__(self, fail_first=0):
        self.inserted: list[dict] = []
        self.fail_first = fail_first

    def events(self):
        outer = self

        class Events:
            def insert(self, calendarId, body):
                assert calendarId == "primary"
                if outer.fail_first > 0:
                    outer.fail_first -= 1
                    raise RuntimeError("Google API error")

                class Exec:
                    def execute(self):
                        outer.inserted.append(body)
                        return {"id": f"g-{len(outer.inserted)}"}

                return Exec()

        return Events()


def _server(events: list[dict]):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/demo/events":
            return httpx.Response(200, json=events)
        return httpx.Response(404)
    return httpx.MockTransport(handler)


def test_insert_event_body():
    """The event body carries the title, the Kuala Lumpur timezone and
    the summary + file link in the description."""
    service = FakeService()
    google_id = cal.insert_event(service, EVENT,
                                 "https://anv-app.azurewebsites.net")
    assert google_id == "g-1"
    body = service.inserted[0]
    assert body["summary"] == "CMM - Fiksyen v Fiksyen"
    assert body["start"]["timeZone"] == "Asia/Kuala_Lumpur"
    assert body["end"]["timeZone"] == "Asia/Kuala_Lumpur"
    assert body["start"]["dateTime"] == "2027-01-12T09:30:00+08:00"
    assert body["location"] == "Court 3, Putrajaya"
    assert "Case management before the JC." in body["description"]
    assert "https://anv-app.azurewebsites.net/#/doc/1" \
        in body["description"]


def test_sync_confirmed_inserts_once_and_remembers(monkeypatch):
    """Each confirmed event is inserted exactly once — ids remembered in
    the state file, never twice — and the count is returned."""
    transport = _server([EVENT])
    service = FakeService()
    with httpx.Client(transport=transport,
                      base_url="https://x") as client:
        # the helper builds its own client; patch the constructor
        class Client(httpx.Client):
            def __init__(self, base_url=None, timeout=None):
                super().__init__(transport=transport, base_url=base_url)

        monkeypatch.setattr(cal.httpx, "Client", Client)
        state = {}
        added = cal.sync_confirmed("https://x", state, service=service)
        assert added == 1 and len(service.inserted) == 1
        # second cycle: the same event is NOT inserted again
        added2 = cal.sync_confirmed("https://x", state, service=service)
        assert added2 == 0 and len(service.inserted) == 1
        assert "7" in state["google_event_ids"]


def test_sync_confirmed_google_not_authorised(monkeypatch, capsys):
    """No keyring token: one plain line, zero inserts, no crash — the
    .ics feed on the server still covers it."""
    transport = _server([EVENT])

    class Client(httpx.Client):
        def __init__(self, base_url=None, timeout=None):
            super().__init__(transport=transport, base_url=base_url)

    monkeypatch.setattr(cal.httpx, "Client", Client)

    def no_service():
        raise RuntimeError("Google not authorised yet: run"
                           " scripts/anv_calendar.py --authorize")

    monkeypatch.setattr(cal, "_service", no_service)
    state = {}
    added = cal.sync_confirmed("https://x", state)
    assert added == 0
    out = capsys.readouterr().out
    assert out.count("\n") <= 2 and "Google Calendar skipped" in out


def test_sync_confirmed_api_error_stops_cleanly(monkeypatch, capsys):
    """A Google API error logs one line and stops the batch; state is
    not marked, so the next cycle retries."""
    transport = _server([EVENT, dict(EVENT, id=8, title="Another")])

    class Client(httpx.Client):
        def __init__(self, base_url=None, timeout=None):
            super().__init__(transport=transport, base_url=base_url)

    monkeypatch.setattr(cal.httpx, "Client", Client)
    service = FakeService(fail_first=1)
    state = {}
    added = cal.sync_confirmed("https://x", state, service=service)
    assert added == 0 and not state.get("google_event_ids")
    assert "Google Calendar skipped" in capsys.readouterr().out


def test_anv_sync_google_flag(monkeypatch, tmp_path):
    """anv_sync --google calls the helper once per cycle."""
    calls = {"n": 0}

    def fake_push(url, state, *, service=None):
        calls["n"] += 1
        return 0

    import scripts.anv_sync as sync

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/demo/folders":
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=[{"document_id": 1}])

    factory = lambda url: httpx.Client(
        transport=httpx.MockTransport(handler), base_url=url)
    watch = tmp_path / "Inbox"
    watch.mkdir()
    rc = sync.main(
        ["--once", "--watch", str(watch),
         "--library", str(tmp_path / "L"), "--google"],
        client_factory=factory)
    assert rc == 0
    # --google imported the helper lazily; force it via monkeypatch on
    # the imported module attribute
    import scripts.anv_calendar
    monkeypatch.setattr("scripts.anv_calendar.sync_confirmed",
                        fake_push)
    rc = sync.main(
        ["--once", "--watch", str(watch),
         "--library", str(tmp_path / "L"), "--google"],
        client_factory=factory)
    assert rc == 0 and calls["n"] == 1
