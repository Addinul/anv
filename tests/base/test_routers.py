"""Routers registered for every area (task 2, §17.3)."""

from __future__ import annotations


def test_all_area_routers_importable():
    from anv.demo.routes import router as demo_router
    from anv.ingest.routes import make_router
    from anv.library.routes import router as library_router
    from anv.organiser.routes import router as organiser_router
    from anv.reader.routes import router as reader_router

    for r in (organiser_router, library_router, reader_router, demo_router):
        assert r is not None
    assert callable(make_router)


def test_app_boots_with_routers(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    # ingest routes registered under /api
    r = client.get("/api/demo/inbox")
    assert r.status_code == 200
    r = client.post("/api/demo/inbox")
    assert r.status_code == 422  # no files supplied, but the route exists
