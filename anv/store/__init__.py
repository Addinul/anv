"""SQLite store: schema, connection, workspace helpers.

Schema follows spec §7.4 plus the §16.1 tag tables. All tables carry workspace_id
('real' or 'demo'). Files live on disk at data/<workspace>/files/<sha256>.pdf
(§16.1: one copy, no folder tree).

Usage:
    store = Store(path)
    with store.connect() as db:  # BEGIN … COMMIT/ROLLBACK, foreign_keys on
        store.init_schema(db)
"""

from __future__ import annotations

import contextvars
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS matters (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    client_id INTEGER REFERENCES clients(id),
    title TEXT NOT NULL,
    case_no TEXT,
    court TEXT,
    parties_json TEXT NOT NULL DEFAULT '[]',
    case_type TEXT,
    status TEXT,
    brief_md TEXT,
    brief_updated_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('client', 'judgment')),
    original_name TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    sender TEXT,
    received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    status TEXT NOT NULL DEFAULT 'inbox'
        CHECK (status IN ('inbox','needs_review','processed','indexed',
                          'needs_ocr')),
    matter_id INTEGER REFERENCES matters(id),
    doc_type TEXT,
    reader_json TEXT,
    flags_json TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_documents_workspace ON documents(workspace_id);
CREATE INDEX IF NOT EXISTS idx_documents_sha ON documents(workspace_id, sha256);

CREATE TABLE IF NOT EXISTS judgments (
    document_id INTEGER PRIMARY KEY REFERENCES documents(id),
    case_name TEXT NOT NULL,
    citation TEXT,
    court TEXT,
    decision_date TEXT,
    judges_json TEXT,
    parties_json TEXT,
    issues_json TEXT,
    outcome TEXT,
    summary TEXT,
    language TEXT
);

CREATE TABLE IF NOT EXISTS paragraphs (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id),
    section TEXT,          -- headnote | held | bm_summary | cases_referred | judgment (§14.2)
    para_no INTEGER,       -- numbered paragraph, or NULL
    report_page INTEGER,   -- last [*NNN] seen (reported cases), or NULL
    pdf_page INTEGER,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_paragraphs_doc ON paragraphs(document_id);

CREATE VIRTUAL TABLE IF NOT EXISTS paragraphs_fts USING fts5(
    text, content='paragraphs', content_rowid='id', tokenize='unicode61'
);

-- Keep paragraphs_fts in sync with paragraphs (review fix 7). External
-- content table + insert/update/delete triggers; FTS5's 'delete' command
-- requires the content option to verify the old text.
CREATE TRIGGER IF NOT EXISTS paragraphs_ai AFTER INSERT ON paragraphs BEGIN
    INSERT INTO paragraphs_fts(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER IF NOT EXISTS paragraphs_ad AFTER DELETE ON paragraphs BEGIN
    INSERT INTO paragraphs_fts(paragraphs_fts, rowid, text)
        VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER IF NOT EXISTS paragraphs_au AFTER UPDATE OF text ON paragraphs
BEGIN
    INSERT INTO paragraphs_fts(paragraphs_fts, rowid, text)
        VALUES ('delete', old.id, old.text);
    INSERT INTO paragraphs_fts(rowid, text) VALUES (new.id, new.text);
END;

CREATE TABLE IF NOT EXISTS embeddings (
    paragraph_id INTEGER PRIMARY KEY REFERENCES paragraphs(id),
    vector BLOB            -- float32, cosine similarity in numpy (§7.1)
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    facet TEXT NOT NULL,   -- topic|case|person|court|year|statute|judge|language|mine (§16.1)
    name TEXT NOT NULL,
    parent_id INTEGER REFERENCES tags(id)
);
-- Unique per (workspace, facet, name) with NULL parent treated as a distinct
-- root (review fix 6). NULLs never compare equal in unique indexes, so a
-- functional index on COALESCE(parent_id, 0) is required.
CREATE UNIQUE INDEX IF NOT EXISTS uq_tags_ws_facet_name_parent
    ON tags(workspace_id, facet, name, COALESCE(parent_id, 0));

CREATE TABLE IF NOT EXISTS document_tags (
    document_id INTEGER NOT NULL REFERENCES documents(id),
    tag_id INTEGER NOT NULL REFERENCES tags(id),
    source TEXT NOT NULL CHECK (source IN ('headnote','ai','user')),
    confidence REAL,
    PRIMARY KEY (document_id, tag_id)
);

CREATE TABLE IF NOT EXISTS citations (
    from_document_id INTEGER NOT NULL REFERENCES documents(id),
    cited_name TEXT NOT NULL,
    cited_citation TEXT,
    treatment TEXT,        -- refd | folld | not-folld | ... (§14.3)
    matched_document_id INTEGER REFERENCES documents(id)
);
CREATE INDEX IF NOT EXISTS idx_citations_from ON citations(from_document_id);
CREATE INDEX IF NOT EXISTS idx_citations_matched ON citations(matched_document_id);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    matter_id INTEGER REFERENCES matters(id),
    kind TEXT CHECK (kind IN ('hearing','deadline','meeting','prep')),
    title TEXT NOT NULL,
    starts_at TEXT,
    ends_at TEXT,
    location TEXT,
    source_document_id INTEGER REFERENCES documents(id),
    status TEXT NOT NULL DEFAULT 'proposed'
        CHECK (status IN ('proposed','confirmed','removed'))
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    matter_id INTEGER REFERENCES matters(id),
    text TEXT NOT NULL,
    due_at TEXT,
    status TEXT,
    source TEXT
);

CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    kind TEXT CHECK (kind IN ('file','event','task','note')),
    payload_json TEXT,
    reason TEXT,
    confidence REAL,
    status TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    actor TEXT NOT NULL CHECK (actor IN ('user','anv')),
    action TEXT NOT NULL,
    target TEXT NOT NULL,
    before_json TEXT,
    after_json TEXT,
    undo_of INTEGER REFERENCES audit(id)
);

CREATE TABLE IF NOT EXISTS ai_calls (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    feature TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER,
    cached_tokens INTEGER,
    completion_tokens INTEGER,
    audio_seconds REAL,
    chars INTEGER,
    est_rm REAL,
    billing TEXT NOT NULL CHECK (billing IN ('plan','payg')),
    latency_ms INTEGER,
    ok INTEGER NOT NULL DEFAULT 1,
    no_capture INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS digests (
    id INTEGER PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    slot TEXT CHECK (slot IN ('morning','lunch','evening')),
    at TEXT,
    text_md TEXT,
    audio_path TEXT,
    sent_discord INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS settings (
    workspace_id TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT,
    PRIMARY KEY (workspace_id, key)
);
"""

WORKSPACES = ("real", "demo")

BUSY_TIMEOUT_SECONDS = 10


class Store:
    def __init__(self, path: str | Path, *, journal_delete: bool = False):
        self.path = Path(path)
        # Azure App Service: /home is a network share — one worker,
        # journal_mode=DELETE (no WAL) and a busy timeout (spec §16.8).
        self.journal_delete = journal_delete

    @contextmanager
    def connect(self, *, write: bool = False):
        """Yield a connection with foreign_keys ON inside a transaction.

        `write=True` marks a write transaction for *this* request/thread
        (contextvars — never shared across threads), and the ILMU wrapper
        refuses AI calls while any write transaction is open, enforcing the
        rule that no store write transaction is held across an AI call.
        Read-only connect() (the default) never sets the flag, so a read on
        one request cannot block another request's AI call.
        """
        db = sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_SECONDS)
        db.row_factory = sqlite3.Row
        if self.journal_delete:
            db.execute("PRAGMA journal_mode = DELETE")
        else:
            db.execute("PRAGMA journal_mode = WAL")
        db.execute("PRAGMA foreign_keys = ON")
        if write:
            self._write_depth.set(self._write_depth.get() + 1)
        try:
            db.execute("BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            if write:
                self._write_depth.set(max(0, self._write_depth.get() - 1))
            db.close()

    _write_depth = contextvars.ContextVar("anv_write_depth", default=0)

    def in_writing_transaction(self) -> bool:
        """True while a *write* connect() is open on this thread/request.
        Reads don't count — a read on one request must never block another
        request's AI call."""
        return self._write_depth.get() > 0

    def init_schema(self, db: sqlite3.Connection) -> None:
        db.executescript(SCHEMA)
        # In-place upgrades (never REPLACE the database). Wave 2 added
        # events.summary only inside the reader's client path, so a
        # database that had never read a client document crashed the
        # agenda and the .ics feed — now the column is ensured on every
        # startup instead (review fix 1). R21 adds judgments.ai_summary
        # the same way, so existing databases upgrade at startup.
        events_cols = {r[1] for r in
                       db.execute("PRAGMA table_info(events)")}
        if "summary" not in events_cols:
            db.execute("ALTER TABLE events ADD COLUMN summary TEXT")
        judgment_cols = {r[1] for r in
                         db.execute("PRAGMA table_info(judgments)")}
        if "ai_summary" not in judgment_cols:
            db.execute(
                "ALTER TABLE judgments ADD COLUMN ai_summary TEXT")

    # -- workspace guards ---------------------------------------------------

    @staticmethod
    def check_workspace(workspace_id: str) -> None:
        """Every query path takes a workspace_id; reject anything unknown."""
        if workspace_id not in WORKSPACES:
            raise ValueError(f"unknown workspace: {workspace_id!r}")

    # -- files on disk (§16.1: one copy per sha256) --------------------------

    def file_path(self, workspace_id: str, sha256: str) -> Path:
        self.check_workspace(workspace_id)
        if len(sha256) != 64 or any(c not in "0123456789abcdef" for c in sha256):
            raise ValueError("bad sha256")
        return self.path.parent / "data" / workspace_id / "files" / f"{sha256}.pdf"

    # -- helpers used across areas ------------------------------------------

    def log_audit(self, db, workspace_id, actor, action, target,
                  before=None, after=None, undo_of=None):
        db.execute(
            "INSERT INTO audit (workspace_id, actor, action, target,"
            " before_json, after_json, undo_of) VALUES (?,?,?,?,?,?,?)",
            (workspace_id, actor, action, target,
             _json(before), _json(after), undo_of),
        )

    def log_ai_call(self, db, workspace_id, feature, model, billing, *,
                    prompt_tokens=None, cached_tokens=None, completion_tokens=None,
                    audio_seconds=None, chars=None, est_rm=None, latency_ms=None,
                    ok=True, no_capture=True):
        cur = db.execute(
            "INSERT INTO ai_calls (workspace_id, feature, model, prompt_tokens,"
            " cached_tokens, completion_tokens, audio_seconds, chars, est_rm,"
            " billing, latency_ms, ok, no_capture) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (workspace_id, feature, model, prompt_tokens, cached_tokens,
             completion_tokens, audio_seconds, chars, est_rm, billing,
             latency_ms, int(ok), int(no_capture)),
        )
        return cur.lastrowid


def _json(value) -> str | None:
    import json
    return None if value is None else json.dumps(value, ensure_ascii=False)


def init_db(path: str | Path) -> Store:
    """Create (or open) the database with the schema applied."""
    store = Store(path)
    with store.connect(write=True) as db:
        store.init_schema(db)
    return store


# Query helpers. Areas must use these (never raw table names) so every
# workspace-scoped read is filtered by workspace_id and demo queries can
# never return real rows (review fix 8, spec §9).

# table -> (workspace column, id column)
_SCOPED_TABLES = {
    "documents": ("workspace_id", "id"),
    "paragraphs": (None, "id"),        # scoped via documents join
    "tags": ("workspace_id", "id"),
    "citations": (None, "from_document_id"),
    "matters": ("workspace_id", "id"),
    "clients": ("workspace_id", "id"),
    "events": ("workspace_id", "id"),
    "tasks": ("workspace_id", "id"),
    "proposals": ("workspace_id", "id"),
    "audit": ("workspace_id", "id"),
    "digests": ("workspace_id", "id"),
}


def scoped_sql(table: str, workspace_id: str,
               where: str = "", order: str = "") -> tuple[str, list]:
    """Build a workspace-scoped SELECT for a known table.

    Placeholder-only `where` clauses pair with the params argument of
    fetch_scoped (probe fix 4). Raises ValueError for unknown tables so no
    new table can be queried unscoped by accident. Paragraphs and citations
    join documents to scope.
    """
    Store.check_workspace(workspace_id)
    if table not in _SCOPED_TABLES:
        raise ValueError(f"unscoped table: {table!r}")
    ws_col, id_col = _SCOPED_TABLES[table]
    if table == "paragraphs":
        sql = ("SELECT p.* FROM paragraphs p JOIN documents d"
               " ON d.id = p.document_id WHERE d.workspace_id = ?")
    elif table == "citations":
        sql = ("SELECT c.* FROM citations c JOIN documents d"
               " ON d.id = c.from_document_id WHERE d.workspace_id = ?")
    else:
        sql = f"SELECT * FROM {table} WHERE {ws_col} = ?"
    if where:
        sql += f" AND ({where})"
    if order:
        sql += f" ORDER BY {order}"
    return sql, []


def fetch_scoped(db: sqlite3.Connection, table: str, workspace_id: str,
                 where: str = "", order: str = "",
                 params: list | tuple = ()) -> list[sqlite3.Row]:
    """Run scoped_sql and return rows — the read path areas must use.

    `params` binds the placeholders in `where` (values only; never splice
    user input into the SQL string).
    """
    sql, _ = scoped_sql(table, workspace_id, where, order)
    return db.execute(sql, [workspace_id, *params]).fetchall()


def search_fts_scoped(db: sqlite3.Connection, workspace_id: str,
                      match: str, limit: int = 50) -> list[sqlite3.Row]:
    """Workspace-scoped FTS search over paragraphs (probe fix 4).

    Returns the matching paragraphs of *this workspace only*, joined to
    documents for scope. `match` is an FTS5 MATCH expression — callers pass
    user terms through the fts5 quoted-token form, never raw SQL.
    """
    Store.check_workspace(workspace_id)
    sql = (
        "SELECT p.* FROM paragraphs_fts f"
        " JOIN paragraphs p ON p.id = f.rowid"
        " JOIN documents d ON d.id = p.document_id"
        " WHERE paragraphs_fts MATCH ? AND d.workspace_id = ?"
        " LIMIT ?"
    )
    return db.execute(sql, (match, workspace_id, limit)).fetchall()


def fetch_document_tags_scoped(db: sqlite3.Connection, workspace_id: str,
                               document_id: int) -> list[sqlite3.Row]:
    """Tags of one document, scoped to the workspace (probe fix 4).

    Joining through documents guarantees a demo document_id can never see
    real-workspace tags (and vice versa), even if the id is wrong.
    """
    Store.check_workspace(workspace_id)
    sql = (
        "SELECT t.*, dt.source, dt.confidence FROM document_tags dt"
        " JOIN tags t ON t.id = dt.tag_id"
        " JOIN documents d ON d.id = dt.document_id"
        " WHERE dt.document_id = ? AND d.workspace_id = ? AND t.workspace_id = ?"
        " ORDER BY t.facet, t.name"
    )
    return db.execute(sql, (document_id, workspace_id, workspace_id)).fetchall()
