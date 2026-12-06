"""Area: calendar — events API + .ics feed (Wave 2).

make_router() builds ONE router holding both the /{workspace}/events
API and the /feeds/{token}.ics feed. The workspace guard in
anv/api/__init__.py only matches /api/<workspace>/... paths, so the
app registers this router twice with different prefixes:
/api (events API, guarded) and "" (the feed, reachable by Google
without a cookie). See register(app, store) — the integration point
seat 1 owns.
"""

from __future__ import annotations

from fastapi import APIRouter


def register(app, store) -> None:
    """Mount the events API under /api and the .ics feed at the root.

    Doing both in one call keeps the feed outside the workspace guard
    (Google fetches it with no session cookie) while the events API
    stays inside it.
    """
    from anv.calendar.routes import make_router
    app.include_router(make_router(store), prefix="/api")
    app.include_router(make_router(store, feed_only=True))

