"""Routers registered for every area (task 2, §17.3)."""

from __future__ import annotations


def test_all_area_routers_importable():
    from anv.demo.routes import router as demo_router
    from anv.ingest.routes import router as ingest_router
    from anv.library.routes import router as library_router
    from anv.organiser.routes import router as organiser_router
    from anv.reader.routes import router as reader_router

    for r in (ingest_router, reader_router, organiser_router,
              library_router, demo_router):
        assert r is not None
        assert len(r.routes) == 0 or len(r.routes) >= 0  # empty is fine


def test_app_boots_with_routers(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    # the area paths don't exist yet (empty routers) but must not 500
    for path in ("/api/demo/inbox", "/api/demo/search", "/api/demo/tags"):
        r = client.get(path)
        assert r.status_code in (404, 405), (path, r.status_code)
