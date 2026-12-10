"""Demo reset between rehearsals: put the database back to the committed post-run snapshot in seconds.

From apps/api:

    ../../scripts/py -m scripts.demo_reset            # DB_PATH ← snapshots/run-snapshot.json.gz
    ../../scripts/py -m scripts.demo_reset --db var/rehearsal.db --snapshot /path/to/other.json.gz

The ledger is append-only (SQL triggers), so rehearsal shock versions cannot be deleted row by row. Instead a
fresh file is built next to the target from the snapshot taken right after the final full run (see
scripts.snapshot), and swapped in whole; its stale -wal/-shm files are removed first. Nothing is re-dated.

It refuses:
- a read-only target: keep the pre-judging copy read-only (`chmod a-w`) and this will never overwrite it;
- a target that is not a `.db` file, or a path inside the snapshots folder;
- a missing or invalid snapshot (checked before anything is touched);
- a database with a run or shock in progress, unless `--force`.

On Render (no shell on the free plan) a restart does the same: the start command seeds the empty database.
Stop the local API first if a request may be writing while you reset.
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import stat
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from app.store.db import SCHEMA, db_path
from scripts import snapshot

log = logging.getLogger("scripts.demo_reset")


class ResetRefusedError(RuntimeError):
    """The reset will not run against this target or snapshot."""


@dataclass(frozen=True)
class ResetReport:
    """Rows restored into the target and how long the reset took."""

    target: Path
    rows: int
    seconds: float


def check_target(target: Path) -> None:
    """Refuse anything but a writable `.db` file outside the snapshots folder."""
    if target.suffix != ".db":
        raise ResetRefusedError(f"refusing {target}: the target must be a .db file")
    if target.resolve().is_relative_to(snapshot.SNAPSHOT_PATH.parent.resolve()):
        raise ResetRefusedError(f"refusing {target}: never write into the snapshots folder")
    if target.exists():
        if not target.is_file():
            raise ResetRefusedError(f"refusing {target}: not a regular file")
        if not target.stat().st_mode & stat.S_IWUSR or not os.access(target, os.W_OK):
            raise ResetRefusedError(f"refusing {target}: it is read-only (the pre-judging copy stays untouched)")


def check_idle(target: Path) -> None:
    """Refuse while the target records a queued/running run or a running shock."""
    if not target.exists():
        return
    conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
    try:
        busy = conn.execute(
            "SELECT 1 FROM runs WHERE status IN ('queued', 'running')"
            " UNION ALL SELECT 1 FROM shocks WHERE status = 'running' LIMIT 1"
        ).fetchone()
    except sqlite3.OperationalError:  # no schema yet: nothing can be running
        busy = None
    finally:
        conn.close()
    if busy:
        raise ResetRefusedError(f"refusing {target}: a run or shock is in progress (wait, or pass --force)")


def build(path: Path, doc: dict[str, object]) -> int:
    """Create a fresh database at `path` with the full schema and the snapshot's rows. Returns rows."""
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        rows = snapshot.restore(conn, doc)
        conn.commit()
    except BaseException:
        conn.close()
        path.unlink(missing_ok=True)
        raise
    conn.close()
    return rows


def reset(target: Path, snapshot_path: Path = snapshot.SNAPSHOT_PATH, *, force: bool = False) -> ResetReport:
    """Replace `target` with a fresh copy built from `snapshot_path`. Checks everything before touching it."""
    started = time.perf_counter()
    check_target(target)
    try:
        doc = snapshot.read(snapshot_path)
    except snapshot.SnapshotError as exc:
        raise ResetRefusedError(str(exc)) from exc
    if not force:
        check_idle(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".reset-tmp")
    rows = build(tmp, doc)
    for suffix in ("-wal", "-shm"):
        Path(f"{target}{suffix}").unlink(missing_ok=True)
    tmp.replace(target)
    return ResetReport(target, rows, time.perf_counter() - started)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI. Exit 0 after a reset, 2 when refused."""
    parser = argparse.ArgumentParser(description="Restore the database to the committed post-run snapshot.")
    parser.add_argument("--db", type=Path, default=None, help="database file (default: DB_PATH)")
    parser.add_argument("--snapshot", type=Path, default=snapshot.SNAPSHOT_PATH, help="default: %(default)s")
    parser.add_argument("--force", action="store_true", help="reset even if a run or shock looks in progress")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    target = args.db or db_path()
    try:
        report = reset(target, args.snapshot, force=args.force)
    except (ResetRefusedError, snapshot.SnapshotError, sqlite3.DatabaseError) as exc:
        log.error("demo reset refused: %s", exc)
        return 2
    log.info("reset %s: %d rows restored in %.2f s", report.target, report.rows, report.seconds)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
