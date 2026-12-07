"""App shell assets are gzip-compressed for phones (Claude polish, 7 Dec)."""
from fastapi.testclient import TestClient

from anv.api import create_app
from anv.store import Store


def test_css_is_gzipped(tmp_path):
    store = Store(tmp_path / "anv.db")
    with store.connect(write=True) as db:
        store.init_schema(db)
    client = TestClient(create_app(store))
    r = client.get("/css/anv.css", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"
