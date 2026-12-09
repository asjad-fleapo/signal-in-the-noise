"""SQLite storage: one file, stdlib sqlite3, nested objects as JSON columns.

Path comes from DB_PATH (default apps/api/var/dost.db, see app.core.config). On Render,
put it on a persistent disk or the ledger is lost on redeploy.

The forecast ledger (`forecast_versions`) and its `resolutions` are append-only,
enforced in SQL so even a mistake in our own code cannot rewrite history:
- UPDATE and DELETE abort on both tables, and a forecast is resolved at most once
  (which also stops INSERT OR REPLACE, whose implicit delete skips DELETE triggers);
- a new version must be the previous version + 1 (`fv_seq`);
- no version may be added once the forecast is resolved (`fv_closed`);
- a published chance must sit inside its own band (`fv_band`).
A revision is a new row with version + 1 and a reason. Repo functions: app.store.ledger.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.core.config import get_settings

BUSY_TIMEOUT_S = 10  # wait this long for a write lock before raising "database is locked"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kind          TEXT NOT NULL CHECK (kind IN ('full', 'shock')),
    status        TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed', 'partial')),
    started_at    TEXT NOT NULL,
    committed_at  TEXT,
    horizon_weeks INTEGER NOT NULL DEFAULT 4,
    resolves_on   TEXT,
    stocks_done   INTEGER NOT NULL DEFAULT 0,
    stocks_total  INTEGER NOT NULL DEFAULT 0,
    model_json    TEXT,
    data_sources_json TEXT,
    cost_json     TEXT,
    stages_json   TEXT,
    shock_json    TEXT,
    log_json      TEXT
);

-- The ledger. Insert only: see the triggers below.
CREATE TABLE IF NOT EXISTS forecast_versions (
    forecast_id      TEXT NOT NULL,
    version          INTEGER NOT NULL,
    run_id           INTEGER NOT NULL REFERENCES runs(id),
    ticker           TEXT NOT NULL,
    name             TEXT,
    sector           TEXT,
    question         TEXT NOT NULL,
    p_yes            INTEGER NOT NULL CHECK (p_yes BETWEEN 1 AND 99),
    p_raw            INTEGER NOT NULL CHECK (p_raw BETWEEN 0 AND 100),
    band_lo          INTEGER NOT NULL,
    band_hi          INTEGER NOT NULL,
    reason           TEXT,
    committed_at     TEXT NOT NULL,
    source_count     INTEGER NOT NULL DEFAULT 0,
    base_date        TEXT,
    base_close       REAL,
    nifty_base_close REAL,
    resolves_on      TEXT,
    PRIMARY KEY (forecast_id, version),
    CHECK (version = 1 OR reason IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_fv_ticker ON forecast_versions(ticker);
CREATE INDEX IF NOT EXISTS ix_fv_run ON forecast_versions(run_id);

CREATE TRIGGER IF NOT EXISTS forecast_versions_no_update
BEFORE UPDATE ON forecast_versions
BEGIN
    SELECT RAISE(ABORT, 'forecast_versions is append-only: add a new version instead');
END;

CREATE TRIGGER IF NOT EXISTS forecast_versions_no_delete
BEFORE DELETE ON forecast_versions
BEGIN
    SELECT RAISE(ABORT, 'forecast_versions is append-only: rows are never deleted');
END;

CREATE TABLE IF NOT EXISTS resolutions (
    forecast_id  TEXT PRIMARY KEY,
    resolved_at  TEXT NOT NULL,
    outcome      INTEGER NOT NULL CHECK (outcome IN (0, 1)),
    stock_return REAL,
    nifty_return REAL
);

CREATE TRIGGER IF NOT EXISTS fv_seq
BEFORE INSERT ON forecast_versions
WHEN NEW.version != COALESCE((SELECT MAX(version) FROM forecast_versions WHERE forecast_id = NEW.forecast_id), 0) + 1
BEGIN
    SELECT RAISE(ABORT, 'forecast_versions: version must be previous + 1');
END;

CREATE TRIGGER IF NOT EXISTS fv_closed
BEFORE INSERT ON forecast_versions
WHEN EXISTS (SELECT 1 FROM resolutions WHERE forecast_id = NEW.forecast_id)
BEGIN
    SELECT RAISE(ABORT, 'forecast_versions: forecast already resolved');
END;

CREATE TRIGGER IF NOT EXISTS fv_band
BEFORE INSERT ON forecast_versions
WHEN NEW.band_lo > NEW.p_yes OR NEW.band_hi < NEW.p_yes
BEGIN
    SELECT RAISE(ABORT, 'forecast_versions: p_yes must lie inside its band');
END;

-- Also blocks INSERT OR REPLACE / upserts, whose implicit delete skips the DELETE trigger.
CREATE TRIGGER IF NOT EXISTS resolutions_once
BEFORE INSERT ON resolutions
WHEN EXISTS (SELECT 1 FROM resolutions WHERE forecast_id = NEW.forecast_id)
BEGIN
    SELECT RAISE(ABORT, 'resolutions is append-only: a resolution is final');
END;

CREATE TRIGGER IF NOT EXISTS resolutions_known
BEFORE INSERT ON resolutions
WHEN NOT EXISTS (SELECT 1 FROM forecast_versions WHERE forecast_id = NEW.forecast_id)
BEGIN
    SELECT RAISE(ABORT, 'resolutions: unknown forecast');
END;

CREATE TRIGGER IF NOT EXISTS resolutions_no_update
BEFORE UPDATE ON resolutions
BEGIN
    SELECT RAISE(ABORT, 'resolutions is append-only: a resolution is final');
END;

CREATE TRIGGER IF NOT EXISTS resolutions_no_delete
BEFORE DELETE ON resolutions
BEGIN
    SELECT RAISE(ABORT, 'resolutions is append-only: rows are never deleted');
END;

CREATE TABLE IF NOT EXISTS sources (
    id           TEXT PRIMARY KEY,
    kind         TEXT NOT NULL,
    title        TEXT NOT NULL,
    publisher    TEXT,
    domain       TEXT,
    url          TEXT,
    published_at TEXT,
    fetched_at   TEXT,
    pages        INTEGER,
    trust        TEXT NOT NULL CHECK (trust IN ('verified', 'unverified', 'rejected', 'injection')),
    trust_reason TEXT,
    sha256       TEXT,
    text         TEXT
);

CREATE TABLE IF NOT EXISTS passages (
    id        TEXT PRIMARY KEY,           -- source_id:p<page>:c<chunk>
    source_id TEXT NOT NULL REFERENCES sources(id),
    page      INTEGER,
    text      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_passages_source ON passages(source_id);

CREATE TABLE IF NOT EXISTS research (
    ticker           TEXT NOT NULL,
    forecast_version INTEGER NOT NULL,
    run_id           INTEGER NOT NULL,
    json             TEXT NOT NULL,
    PRIMARY KEY (ticker, forecast_version)
);

CREATE TABLE IF NOT EXISTS feed (
    id          TEXT PRIMARY KEY,
    received_at TEXT NOT NULL,
    origin      TEXT NOT NULL,
    trust       TEXT NOT NULL,
    json        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_feed_received ON feed(received_at);

CREATE TABLE IF NOT EXISTS shocks (
    id          TEXT PRIMARY KEY,
    feed_id     TEXT REFERENCES feed(id),
    status      TEXT NOT NULL,
    result_json TEXT,
    events_json TEXT
);

CREATE TABLE IF NOT EXISTS positions (
    ticker    TEXT PRIMARY KEY,
    qty       REAL NOT NULL,
    avg_price REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS trades (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,
    ticker      TEXT NOT NULL,
    side        TEXT NOT NULL CHECK (side IN ('add', 'trim')),
    from_pct    REAL NOT NULL,
    to_pct      REAL NOT NULL,
    qty         REAL NOT NULL,
    price       REAL NOT NULL,
    reason      TEXT,
    forecast_id TEXT,
    status      TEXT NOT NULL DEFAULT 'filled'
);

CREATE TABLE IF NOT EXISTS equity (
    date  TEXT PRIMARY KEY,
    value REAL NOT NULL,
    nifty REAL
);

CREATE TABLE IF NOT EXISTS llm_cache (
    key           TEXT PRIMARY KEY,
    response_json TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id            INTEGER,
    agent             TEXT NOT NULL,
    ticker            TEXT,
    model             TEXT,
    input_tokens      INTEGER NOT NULL DEFAULT 0,
    output_tokens     INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    inr               REAL NOT NULL DEFAULT 0,
    usd               REAL NOT NULL DEFAULT 0,
    ms                INTEGER NOT NULL DEFAULT 0,
    cached            INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_llm_calls_run ON llm_calls(run_id);

CREATE TABLE IF NOT EXISTS guardrail_events (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    at     TEXT NOT NULL,
    kind   TEXT NOT NULL,
    where_ TEXT,
    text   TEXT
);

CREATE TABLE IF NOT EXISTS kv (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def db_path() -> Path:
    """The SQLite file from settings (DB_PATH, else apps/api/var/dost.db)."""
    return get_settings().db_path


def connect() -> sqlite3.Connection:
    """Open the database (creating its folder), with foreign keys on and WAL journaling."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=BUSY_TIMEOUT_S, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, roll back on error, always close."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create every table, index and trigger that does not exist yet. Safe to run on each start."""
    with session() as conn:
        conn.executescript(SCHEMA)


def kv_get(key: str) -> str | None:
    """Value stored under `key` in the kv table, or None."""
    with session() as conn:
        row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row and row["value"] is not None else None


def kv_set(key: str, value: str) -> None:
    """Insert or replace the value under `key`."""
    with session() as conn:
        conn.execute(
            "INSERT INTO kv(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
