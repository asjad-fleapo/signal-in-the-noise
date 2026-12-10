"""scripts/demo_reset.py: restores the post-run snapshot fast, and refuses read-only, wrong or busy targets."""

from __future__ import annotations

import sqlite3
import stat
from pathlib import Path

import pytest

from app.store.db import session
from scripts import demo_reset, snapshot
from tests.fixtures.readapi import revise, seed

REAL_MODEL = '{"provider": "mesh", "model": "openai/gpt-4.1-mini"}'


@pytest.fixture
def snap(tmp_path: Path) -> Path:
    """A snapshot of a finished real-looking run (the fixture run relabelled), exported from the test DB."""
    seed()
    with session() as conn:
        conn.execute("UPDATE runs SET model_json = ?", (REAL_MODEL,))
    path = tmp_path / "snap" / "run-snapshot.json.gz"
    snapshot.export(path)
    return path


def count(db: Path, table: str = "forecast_versions") -> int:
    conn = sqlite3.connect(db)
    try:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # noqa: S608 - fixed names
    finally:
        conn.close()


def test_reset_drops_rehearsal_versions_in_under_five_seconds(snap: Path, temp_db: Path) -> None:
    revise("HDFCBANK")  # a rehearsal shock adds v2
    assert count(temp_db) == 41
    report = demo_reset.reset(temp_db, snap)
    assert count(temp_db) == 40
    assert report.rows == sum(len(t["rows"]) for t in snapshot.read(snap)["tables"].values())
    assert report.seconds < 5
    with session() as conn:
        assert snapshot.dump(conn) == snapshot.read(snap)["tables"]
    assert not temp_db.with_name(temp_db.name + ".reset-tmp").exists()


def test_reset_removes_stale_wal_files_and_creates_a_missing_target(snap: Path, tmp_path: Path) -> None:
    target = tmp_path / "new" / "demo.db"
    target.parent.mkdir()
    for suffix in ("-wal", "-shm"):
        Path(f"{target}{suffix}").write_bytes(b"stale")
    demo_reset.reset(target, snap)
    assert count(target) == 40
    assert not Path(f"{target}-wal").exists()
    assert not Path(f"{target}-shm").exists()


def test_refuses_the_read_only_pre_judging_copy(snap: Path, tmp_path: Path) -> None:
    judging = tmp_path / "judging.db"
    demo_reset.reset(judging, snap)
    before = judging.read_bytes()
    judging.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    try:
        with pytest.raises(demo_reset.ResetRefusedError, match="read-only"):
            demo_reset.reset(judging, snap)
        assert judging.read_bytes() == before
    finally:
        judging.chmod(stat.S_IRUSR | stat.S_IWUSR)


@pytest.mark.parametrize("name", ["dost.sqlite", "dost"])
def test_refuses_a_target_that_is_not_a_db_file(snap: Path, tmp_path: Path, name: str) -> None:
    with pytest.raises(demo_reset.ResetRefusedError, match=r"\.db file"):
        demo_reset.reset(tmp_path / name, snap)


def test_refuses_a_directory_and_the_snapshots_folder(snap: Path, tmp_path: Path) -> None:
    (tmp_path / "dir.db").mkdir()
    with pytest.raises(demo_reset.ResetRefusedError, match="regular file"):
        demo_reset.reset(tmp_path / "dir.db", snap)
    with pytest.raises(demo_reset.ResetRefusedError, match="snapshots folder"):
        demo_reset.check_target(snapshot.SNAPSHOT_PATH.parent / "x.db")


def test_a_bad_snapshot_is_caught_before_the_target_is_touched(temp_db: Path, tmp_path: Path) -> None:
    seed()
    (tmp_path / "bad.json.gz").write_text("junk")
    for path in (tmp_path / "missing.json.gz", tmp_path / "bad.json.gz"):
        with pytest.raises(demo_reset.ResetRefusedError):
            demo_reset.reset(temp_db, path)
        assert count(temp_db) == 40


def test_refuses_while_a_run_is_in_progress_unless_forced(snap: Path, temp_db: Path) -> None:
    with session() as conn:
        conn.execute("INSERT INTO runs (kind, status, started_at) VALUES ('full', 'running', '2026-12-10')")
    with pytest.raises(demo_reset.ResetRefusedError, match="in progress"):
        demo_reset.reset(temp_db, snap)
    demo_reset.reset(temp_db, snap, force=True)
    assert count(temp_db, "runs") == 1


def test_an_empty_target_file_counts_as_idle(snap: Path, tmp_path: Path) -> None:
    target = tmp_path / "empty.db"
    target.touch()
    demo_reset.reset(target, snap)
    assert count(target) == 40


def test_build_cleans_up_when_a_row_does_not_fit(snap: Path, tmp_path: Path) -> None:
    doc = snapshot.read(snap)
    doc["tables"]["kv"] = {"columns": ["nope"], "rows": [["x"]]}
    out = tmp_path / "half.db"
    with pytest.raises(snapshot.SnapshotError):
        demo_reset.build(out, doc)
    assert not out.exists()


def test_main_reports_success_and_refusal(
    snap: Path, temp_db: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    assert demo_reset.main(["--snapshot", str(snap)]) == 0  # default target: DB_PATH
    assert f"reset {temp_db}: " in caplog.text
    assert demo_reset.main(["--db", str(tmp_path / "x.txt"), "--snapshot", str(snap)]) == 2
    assert "demo reset refused" in caplog.text
