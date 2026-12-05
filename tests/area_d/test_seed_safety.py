"""R13: the demo seed refuses databases holding real-workspace rows."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent


def _run_seed(folder: Path, db: Path):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "seed_demo.py"),
         str(folder), "--db", str(db)],
        capture_output=True, text=True, timeout=60,
        env={"PATH": "", "SYSTEMROOT": "C:\\Windows",
             "ILMU_API_KEY": ""})


def test_seed_refuses_real_row_database(tmp_path):
    """A DB with real-workspace rows must never be seeded into."""
    from anv.store import Store

    db = tmp_path / "mixed.db"
    store = Store(db)
    with store.connect(write=True) as db_conn:
        store.init_schema(db_conn)
        db_conn.execute(
            "INSERT INTO documents (workspace_id, kind, original_name,"
            " sha256, status) VALUES ('real', 'judgment', 'x.pdf', 'a',"
            " 'inbox')")

    fixtures = ROOT / "tests" / "fixtures"
    result = _run_seed(fixtures, db)
    assert result.returncode != 0
    assert "refusing" in (result.stderr + result.stdout).lower()
    # and no demo rows were added
    with store.connect() as db_conn:
        rows = db_conn.execute(
            "SELECT COUNT(*) FROM documents WHERE workspace_id = 'demo'"
        ).fetchone()[0]
    assert rows == 0


def test_seed_default_db_is_fresh_path():
    """The default --db is a dedicated demo-seed file, not anv.db."""
    src = (ROOT / "scripts" / "seed_demo.py").read_text(encoding="utf-8")
    assert 'default="data/demo-seed.db"' in src
    assert 'default="data/anv.db"' not in src
