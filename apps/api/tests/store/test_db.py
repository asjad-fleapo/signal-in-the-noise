"""app/store/db.py: schema creation, the append-only ledger triggers (raw SQL), the kv table."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from app.core.config import DEFAULT_DB_PATH
from app.store.db import connect, db_path, init_db, kv_get, kv_set, session

EXPECTED_TABLES = {
    "runs",
    "forecast_versions",
    "resolutions",
    "sources",
    "passages",
    "research",
    "feed",
    "shocks",
    "positions",
    "trades",
    "equity",
    "llm_cache",
    "llm_calls",
    "guardrail_events",
    "kv",
}

EXPECTED_TRIGGERS = {
    "forecast_versions_no_update",
    "forecast_versions_no_delete",
    "fv_seq",
    "fv_closed",
    "fv_band",
    "resolutions_once",
    "resolutions_known",
    "resolutions_no_update",
    "resolutions_no_delete",
}


def _insert_run(conn: sqlite3.Connection) -> int:
    cur = conn.execute(
        "INSERT INTO runs(kind, status, started_at) VALUES ('full', 'done', '2026-12-09T09:00:00+05:30')"
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def _insert_forecast(
    conn: sqlite3.Connection,
    run_id: int,
    version: int = 1,
    reason: str | None = None,
    band: tuple[int, int] = (55, 68),
) -> None:
    conn.execute(
        """INSERT INTO forecast_versions
           (forecast_id, version, run_id, ticker, question, p_yes, p_raw, band_lo, band_hi, reason, committed_at)
           VALUES ('F-0001', ?, ?, 'HDFCBANK', 'Beats NIFTY 50?', 62, 65, ?, ?, ?, '2026-12-09T10:00:00+05:30')""",
        (version, run_id, band[0], band[1], reason),
    )


def _insert_resolution(conn: sqlite3.Connection) -> None:
    conn.execute(
        """INSERT INTO resolutions(forecast_id, resolved_at, outcome, stock_return, nifty_return)
           VALUES ('F-0001', '2027-01-06T16:05:00+05:30', 1, 0.03, 0.01)"""
    )


def test_db_path_uses_env(temp_db: Path) -> None:
    assert db_path() == temp_db
    assert temp_db.exists()


def test_db_path_default_when_unset(set_env: Callable[..., None]) -> None:
    set_env(DB_PATH=None)
    assert db_path() == DEFAULT_DB_PATH


def test_connect_creates_missing_folders(tmp_path: Path, set_env: Callable[..., None]) -> None:
    nested = tmp_path / "a" / "b" / "dost.db"
    set_env(DB_PATH=str(nested))
    connect().close()
    assert nested.exists()


def test_init_db_creates_all_tables() -> None:
    with session() as conn:
        names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert names >= EXPECTED_TABLES


def test_init_db_is_idempotent_and_keeps_data() -> None:
    kv_set("k", "kept")
    init_db()
    init_db()
    assert kv_get("k") == "kept"
    with session() as conn:
        triggers = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    assert triggers == EXPECTED_TRIGGERS


def test_connect_enables_foreign_keys_and_wal() -> None:
    conn = connect()
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        conn.close()


def test_session_commits_and_closes() -> None:
    with session() as conn:
        conn.execute("INSERT INTO kv(key, value) VALUES ('c', '1')")
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        conn.execute("SELECT 1")
    assert kv_get("c") == "1"


def test_kv_get_treats_null_as_missing() -> None:
    with session() as conn:
        conn.execute("INSERT INTO kv(key, value) VALUES ('n', NULL)")
    assert kv_get("n") is None


def test_ledger_accepts_inserts_and_revisions() -> None:
    with session() as conn:
        run_id = _insert_run(conn)
        _insert_forecast(conn, run_id)
        _insert_forecast(conn, run_id, version=2, reason="RBI shock 15:42")
        count = conn.execute("SELECT COUNT(*) FROM forecast_versions").fetchone()[0]
    assert count == 2


def test_ledger_blocks_update() -> None:
    with session() as conn:
        _insert_forecast(conn, _insert_run(conn))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"), session() as conn:
        conn.execute("UPDATE forecast_versions SET p_yes = 90")
    with session() as conn:
        assert conn.execute("SELECT p_yes FROM forecast_versions").fetchone()[0] == 62


def test_ledger_blocks_delete() -> None:
    with session() as conn:
        _insert_forecast(conn, _insert_run(conn))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"), session() as conn:
        conn.execute("DELETE FROM forecast_versions")
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM forecast_versions").fetchone()[0] == 1


@pytest.mark.parametrize("versions", [[2], [1, 3], [1, 1], [1, 2, 2]])
def test_ledger_versions_must_go_up_by_one(versions: list[int]) -> None:
    with session() as conn:
        run_id = _insert_run(conn)

    def insert_all() -> None:
        with session() as conn:
            for v in versions:
                _insert_forecast(conn, run_id, version=v, reason=None if v == 1 else "shock")

    with pytest.raises(sqlite3.IntegrityError, match="previous \\+ 1"):
        insert_all()
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM forecast_versions").fetchone()[0] == 0


def test_ledger_closed_after_resolution() -> None:
    with session() as conn:
        run_id = _insert_run(conn)
        _insert_forecast(conn, run_id)
        _insert_resolution(conn)
    with pytest.raises(sqlite3.IntegrityError, match="already resolved"), session() as conn:
        _insert_forecast(conn, run_id, version=2, reason="late shock")


@pytest.mark.parametrize("band", [(63, 70), (50, 61)])
def test_ledger_chance_must_sit_inside_its_band(band: tuple[int, int]) -> None:
    with pytest.raises(sqlite3.IntegrityError, match="inside its band"), session() as conn:
        _insert_forecast(conn, _insert_run(conn), band=band)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE resolutions SET outcome = 0",
        "DELETE FROM resolutions",
        "INSERT OR REPLACE INTO resolutions SELECT forecast_id, resolved_at, 0, 0, 0 FROM resolutions",
        "INSERT INTO resolutions SELECT forecast_id, resolved_at, 0, 0, 0 FROM resolutions WHERE true"
        " ON CONFLICT(forecast_id) DO UPDATE SET outcome = 0",
    ],
)
def test_resolutions_are_final(sql: str) -> None:
    with session() as conn:
        _insert_forecast(conn, _insert_run(conn))
        _insert_resolution(conn)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"), session() as conn:
        conn.execute(sql)
    with session() as conn:
        assert tuple(conn.execute("SELECT outcome FROM resolutions").fetchall()[0]) == (1,)


def test_resolution_needs_a_forecast() -> None:
    with pytest.raises(sqlite3.IntegrityError, match="unknown forecast"), session() as conn:
        _insert_resolution(conn)


def test_ledger_insert_or_replace_cannot_rewrite_a_version() -> None:
    with session() as conn:
        _insert_forecast(conn, _insert_run(conn))
    with pytest.raises(sqlite3.IntegrityError), session() as conn:
        conn.execute("INSERT OR REPLACE INTO forecast_versions SELECT * FROM forecast_versions")
    with session() as conn:
        assert conn.execute("SELECT COUNT(*) FROM forecast_versions").fetchone()[0] == 1


def test_ledger_revision_needs_reason() -> None:
    with pytest.raises(sqlite3.IntegrityError), session() as conn:
        _insert_forecast(conn, _insert_run(conn), version=2, reason=None)


@pytest.mark.parametrize("p_yes", [0, 100])
def test_ledger_rejects_out_of_range_probability(p_yes: int) -> None:
    with session() as conn:
        run_id = _insert_run(conn)
    with pytest.raises(sqlite3.IntegrityError), session() as conn:
        conn.execute(
            """INSERT INTO forecast_versions
               (forecast_id, version, run_id, ticker, question, p_yes, p_raw, band_lo, band_hi, committed_at)
               VALUES ('F-1', 1, ?, 'X', 'q', ?, 50, 40, 60, 'now')""",
            (run_id, p_yes),
        )


def test_ledger_requires_existing_run() -> None:
    with pytest.raises(sqlite3.IntegrityError), session() as conn:
        _insert_forecast(conn, run_id=999)


def test_session_rolls_back_on_error() -> None:
    def write_then_fail() -> None:
        with session() as conn:
            conn.execute("INSERT INTO kv(key, value) VALUES ('a', '1')")
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        write_then_fail()
    assert kv_get("a") is None


def test_kv_roundtrip_and_overwrite() -> None:
    assert kv_get("missing") is None
    kv_set("k", "one")
    assert kv_get("k") == "one"
    kv_set("k", "two")
    assert kv_get("k") == "two"
