"""scripts/snapshot.py: export refuses unfinished or demo data; seed restores rows exactly, once, after checks."""

from __future__ import annotations

import gzip
import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.store.db import init_db, session
from scripts import snapshot
from tests.fixtures.readapi import revise, seed

REAL_MODEL = '{"provider": "mesh", "model": "openai/gpt-4.1-mini"}'


def real_run() -> None:
    """The fixture run relabelled as a real one (export refuses the demo seed), plus a v2 revision."""
    seed()
    with session() as conn:
        conn.execute("UPDATE runs SET model_json = ?", (REAL_MODEL,))
        conn.execute("INSERT INTO kv (key, value) VALUES ('book.started_on', '2026-12-09')")
    revise("HDFCBANK")


def all_rows() -> dict[str, Any]:
    with session() as conn:
        return snapshot.dump(conn)


def move_db(set_env: Callable[..., None], tmp_path: Path, name: str = "fresh.db") -> Path:
    """Point DB_PATH at a new empty file, as after a Render redeploy."""
    path = tmp_path / name
    set_env(DB_PATH=str(path))
    return path


def write_doc(path: Path, doc: dict[str, Any]) -> Path:
    path.write_bytes(gzip.compress(json.dumps(doc).encode()))
    return path


# ---------- export ----------


def test_export_refuses_an_empty_database(tmp_path: Path) -> None:
    with pytest.raises(snapshot.SnapshotError, match="no finished full run"):
        snapshot.export(tmp_path / "s.json.gz")
    assert not (tmp_path / "s.json.gz").exists()


def test_export_refuses_the_fixture_demo_seed(tmp_path: Path) -> None:
    seed()
    with pytest.raises(snapshot.SnapshotError, match="fixture"):
        snapshot.export(tmp_path / "s.json.gz")


@pytest.mark.parametrize(
    ("sql", "match"),
    [
        ("UPDATE runs SET status = 'running'", "run is still in progress"),
        ("INSERT INTO shocks (id, status) VALUES ('shk_0001', 'running')", "shock is still in progress"),
    ],
)
def test_export_refuses_work_in_progress(tmp_path: Path, sql: str, match: str) -> None:
    real_run()
    with session() as conn:
        conn.execute(sql)
    with pytest.raises(snapshot.SnapshotError, match=match):
        snapshot.export(tmp_path / "s.json.gz")


def test_export_writes_a_checked_gzip_and_skips_the_cache(tmp_path: Path) -> None:
    real_run()
    with session() as conn:
        conn.execute("INSERT INTO llm_cache VALUES ('k', '{}', '2026-12-10')")
    path = tmp_path / "nested" / "s.json.gz"
    doc = snapshot.export(path)
    assert doc["format"] == snapshot.FORMAT
    assert doc["runs"] == [{"id": 1, "status": "done"}]
    assert "llm_cache" not in doc["tables"]
    assert snapshot.read(path) == json.loads(json.dumps(doc))
    assert not path.with_name(path.name + ".tmp").exists()


def test_same_rows_give_the_same_bytes(tmp_path: Path) -> None:
    real_run()
    at = datetime(2026, 12, 10, 18, 0, tzinfo=UTC)
    with session() as conn:
        snapshot.write(snapshot.build(conn, now=at), tmp_path / "a.json.gz")
        snapshot.write(snapshot.build(conn, now=at), tmp_path / "b.json.gz")
    assert (tmp_path / "a.json.gz").read_bytes() == (tmp_path / "b.json.gz").read_bytes()


# ---------- seed ----------


def test_seed_restores_every_row_exactly(tmp_path: Path, set_env: Callable[..., None]) -> None:
    real_run()
    before = all_rows()
    path = tmp_path / "s.json.gz"
    snapshot.export(path)
    move_db(set_env, tmp_path)
    report = snapshot.seed(path)
    assert report.skipped is None
    assert report.rows == sum(len(t["rows"]) for t in before.values())
    assert all_rows() == before  # same ids, versions and committed_at: nothing re-dated
    with session() as conn:
        versions = conn.execute("SELECT version FROM forecast_versions WHERE ticker = 'HDFCBANK'").fetchall()
        assert [v[0] for v in versions] == [1, 2]


def test_restored_ledger_stays_append_only_and_new_runs_follow(tmp_path: Path, set_env: Callable[..., None]) -> None:
    real_run()
    path = tmp_path / "s.json.gz"
    snapshot.export(path)
    move_db(set_env, tmp_path)
    snapshot.seed(path)
    with session() as conn, pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("UPDATE forecast_versions SET p_yes = 99")
    with session() as conn:
        cur = conn.execute("INSERT INTO runs (kind, status, started_at) VALUES ('full', 'queued', '2026-12-11')")
        assert cur.lastrowid == 2


def test_seed_only_fills_an_empty_database(tmp_path: Path) -> None:
    real_run()
    path = tmp_path / "s.json.gz"
    snapshot.export(path)
    before = all_rows()
    report = snapshot.seed(path)
    assert report == snapshot.SeedReport(0, skipped="database already holds runs")
    assert all_rows() == before


def test_seed_without_a_snapshot_is_a_no_op(tmp_path: Path) -> None:
    report = snapshot.seed(tmp_path / "missing.json.gz")
    assert report.rows == 0
    assert "no snapshot" in (report.skipped or "")


def test_seed_rolls_back_when_a_row_breaks_the_ledger(tmp_path: Path, set_env: Callable[..., None]) -> None:
    real_run()
    path = tmp_path / "s.json.gz"
    doc = snapshot.export(path)
    fv = doc["tables"]["forecast_versions"]
    fv["rows"].append(list(fv["rows"][0]))  # a duplicate v1: fv_seq aborts
    doc["sha256"] = snapshot.checksum(doc["tables"])
    write_doc(path, doc)
    move_db(set_env, tmp_path)
    with pytest.raises(sqlite3.IntegrityError):
        snapshot.seed(path)
    with session() as conn:
        assert snapshot.is_empty(conn)
        assert conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0] == 0


# ---------- read: the file is checked before any row is written ----------


@pytest.fixture
def exported(tmp_path: Path) -> dict[str, Any]:
    real_run()
    return snapshot.export(tmp_path / "s.json.gz")


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda d: d.update(format=99), "not format"),
        (lambda d: d["tables"].update(users={"columns": [], "rows": []}), "unknown tables"),
        (lambda d: d["tables"]["runs"]["rows"].append([1]), "malformed"),
        (lambda d: d["tables"]["runs"].update(rows="x"), "malformed"),
        (lambda d: d["tables"]["kv"]["rows"][0].__setitem__(1, "edited"), "checksum"),
    ],
)
def test_read_rejects_a_tampered_or_foreign_file(
    tmp_path: Path, exported: dict[str, Any], change: Callable[[dict[str, Any]], None], match: str
) -> None:
    change(exported)
    with pytest.raises(snapshot.SnapshotError, match=match):
        snapshot.read(write_doc(tmp_path / "bad.json.gz", exported))


def test_read_rejects_non_gzip_and_non_objects(tmp_path: Path) -> None:
    (tmp_path / "plain.json.gz").write_text("{}")
    with pytest.raises(snapshot.SnapshotError, match="not gzipped JSON"):
        snapshot.read(tmp_path / "plain.json.gz")
    with pytest.raises(snapshot.SnapshotError, match="not format"):
        snapshot.read(write_doc(tmp_path / "list.json.gz", []))  # type: ignore[arg-type]
    with pytest.raises(snapshot.SnapshotError, match="no snapshot"):
        snapshot.read(tmp_path / "missing.json.gz")


def test_read_caps_the_file_size(tmp_path: Path, exported: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "s.json.gz"
    monkeypatch.setattr(snapshot, "MAX_BYTES", path.stat().st_size - 1)
    with pytest.raises(snapshot.SnapshotError, match="larger than"):
        snapshot.read(path)
    monkeypatch.setattr(snapshot, "MAX_BYTES", path.stat().st_size + 1)
    with pytest.raises(snapshot.SnapshotError, match="unpacks to more"):
        snapshot.read(path)


def test_restore_refuses_columns_this_schema_lacks(tmp_path: Path, exported: dict[str, Any]) -> None:
    exported["tables"]["kv"]["columns"].append("value; DROP TABLE runs")
    for row in exported["tables"]["kv"]["rows"]:
        row.append(None)
    conn = sqlite3.connect(tmp_path / "other.db")
    conn.executescript("CREATE TABLE runs (id INTEGER); CREATE TABLE kv (key TEXT, value TEXT);")
    with pytest.raises(snapshot.SnapshotError, match="not in this schema"):
        snapshot.restore(conn, {"tables": {"kv": exported["tables"]["kv"]}})
    conn.close()


def test_restore_skips_absent_and_empty_tables(tmp_path: Path) -> None:
    init_db()
    with session() as conn:
        assert snapshot.restore(conn, {"tables": {"runs": {"columns": ["id"], "rows": []}}}) == 0


# ---------- CLI ----------


def test_main_exports_and_seeds(tmp_path: Path, set_env: Callable[..., None], caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    path = str(tmp_path / "s.json.gz")
    assert snapshot.main(["export", "--path", path]) == 1  # nothing finished yet
    real_run()
    assert snapshot.main(["export", "--path", path]) == 0
    assert snapshot.main(["seed", "--path", path]) == 0
    assert "seed skipped: database already holds runs" in caplog.text
    move_db(set_env, tmp_path)
    assert snapshot.main(["seed", "--path", path]) == 0
    assert "seeded" in caplog.text
    (tmp_path / "s.json.gz").write_text("junk")
    move_db(set_env, tmp_path, "again.db")
    assert snapshot.main(["seed", "--path", path]) == 1


def test_the_default_snapshot_lives_in_the_api_tree() -> None:
    assert snapshot.SNAPSHOT_PATH.parts[-3:] == ("api", "snapshots", "run-snapshot.json.gz")
