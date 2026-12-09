"""SQLite storage: one file, stdlib sqlite3, nested objects as JSON columns.

Path comes from DB_PATH (default apps/api/store/dost.db). On Render, put it on a
persistent disk or the ledger is lost on redeploy.

The forecast ledger (`forecast_versions`) is append-only: triggers abort any
UPDATE or DELETE. A revision is a new row with version + 1 and a reason.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "dost.db"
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
    """DB_PATH from the environment, else store/dost.db next to this file."""
    return Path(os.getenv("DB_PATH") or DEFAULT_DB_PATH)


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
