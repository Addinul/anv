"""Routers registered for every area (task 2, §17.3)."""

from __future__ import annotations


def test_all_area_routers_importable():
    from anv.demo.routes import router as demo_router
    from anv.ingest.routes import make_router as make_ingest
    from anv.library.routes import make_router as make_library
    from anv.organiser.routes import make_router as make_organiser
    from anv.reader.routes import make_router as make_reader

    assert demo_router is not None
    assert callable(make_library)
    assert callable(make_ingest) and callable(make_reader)
    assert callable(make_organiser)


def test_app_boots_with_routers(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    # ingest routes registered under /api
    r = client.get("/api/demo/inbox")
    assert r.status_code == 200
    r = client.post("/api/demo/inbox")
    assert r.status_code == 422  # no files supplied, but the route exists
