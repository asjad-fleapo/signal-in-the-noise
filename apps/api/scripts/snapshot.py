"""Committed run snapshot: keep a finished full run across Render redeploys.

Render's free plan has no persistent disk, so every deploy or restart starts with an empty SQLite file.
After the final full run, its rows are exported to a gzipped JSON file that is committed to the repo;
on start, render.yaml seeds an empty database from it before uvicorn starts. New runs write to SQLite
as normal (and are lost on the next restart unless exported again).

From apps/api:

    ../../scripts/py -m scripts.snapshot export   # after the final run; then commit snapshots/run-snapshot.json.gz
    ../../scripts/py -m scripts.snapshot seed     # what render.yaml runs; does nothing unless the DB is empty

Honesty rules:
- rows are restored exactly as committed (ids, timestamps, versions), never re-dated or re-numbered;
- the ledger triggers stay on while seeding, so the append-only checks apply to restored rows too;
- export refuses a database with no finished real full run, with a `fixture` (demo-seed) run, or with a
  run or shock still in progress;
- the file carries a format number and a SHA-256 over its rows; a mismatch stops the seed.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import sqlite3
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import API_ROOT
from app.store.db import init_db, session

log = logging.getLogger("scripts.snapshot")

FORMAT = 1
SNAPSHOT_PATH = API_ROOT / "snapshots" / "run-snapshot.json.gz"
MAX_BYTES = 64 * 1024 * 1024  # refuse to read a snapshot larger than this (compressed or not)
# Restore order: parents before children (foreign keys), the ledger before its resolutions.
TABLES: tuple[str, ...] = (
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
    "llm_calls",
    "guardrail_events",
    "kv",
)
# Not exported: `llm_cache` is a response cache that refills on its own; sqlite_sequence follows the ids.


class SnapshotError(RuntimeError):
    """The snapshot cannot be exported, read or restored."""


@dataclass(frozen=True)
class SeedReport:
    """What `seed` did: rows restored, or why it skipped."""

    rows: int
    skipped: str | None = None


def columns(conn: sqlite3.Connection, table: str) -> list[str]:
    """Column names of `table` in the open database, in schema order."""
    return [str(r[1]) for r in conn.execute(f"PRAGMA table_info({table})")]


def checksum(tables: dict[str, Any]) -> str:
    """SHA-256 of the tables in canonical JSON, so a hand edit or a truncated file is caught."""
    canonical = json.dumps(tables, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_exportable(conn: sqlite3.Connection) -> None:
    """Refuse a database that is mid-run, holds demo-seed data, or has no finished real full run."""
    if conn.execute("SELECT 1 FROM runs WHERE status IN ('queued', 'running') LIMIT 1").fetchone():
        raise SnapshotError("a run is still in progress: export after it ends")
    if conn.execute("SELECT 1 FROM shocks WHERE status = 'running' LIMIT 1").fetchone():
        raise SnapshotError("a shock is still in progress: export after it ends")
    if conn.execute("SELECT 1 FROM runs WHERE json_extract(model_json, '$.provider') = 'fixture' LIMIT 1").fetchone():
        raise SnapshotError("the database holds the fixture demo seed: export only a real run")
    if not conn.execute("SELECT 1 FROM runs WHERE kind = 'full' AND status IN ('done', 'partial') LIMIT 1").fetchone():
        raise SnapshotError("no finished full run to export")


def dump(conn: sqlite3.Connection) -> dict[str, Any]:
    """Every exported table as {columns, rows}, rows in insertion (rowid) order, read in one transaction."""
    conn.execute("BEGIN")
    try:
        tables = {}
        for table in TABLES:
            cols = columns(conn, table)
            select = f"SELECT {', '.join(cols)} FROM {table} ORDER BY rowid"  # noqa: S608 - names from TABLES/schema
            rows = [list(r) for r in conn.execute(select)]
            tables[table] = {"columns": cols, "rows": rows}
    finally:
        conn.rollback()
    return tables


def build(conn: sqlite3.Connection, *, now: datetime | None = None) -> dict[str, Any]:
    """The snapshot document for the open database (after `check_exportable`)."""
    tables = dump(conn)
    runs = tables["runs"]
    status_at = runs["columns"].index("status")
    return {
        "format": FORMAT,
        "exported_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
        "runs": [{"id": r[0], "status": r[status_at]} for r in runs["rows"]],
        "sha256": checksum(tables),
        "tables": tables,
    }


def write(doc: dict[str, Any], path: Path) -> None:
    """Write `doc` as gzipped JSON with a fixed mtime, so the same rows give the same bytes."""
    data = json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(gzip.compress(data, mtime=0))
    tmp.replace(path)


def export(path: Path = SNAPSHOT_PATH) -> dict[str, Any]:
    """Check the current database and write its snapshot to `path`. Returns the document written."""
    init_db()
    with session() as conn:
        check_exportable(conn)
        doc = build(conn)
    write(doc, path)
    return doc


def read(path: Path) -> dict[str, Any]:
    """Load and validate a snapshot file: size, gzip/JSON, format, known tables, row shape and checksum."""
    if not path.is_file():
        raise SnapshotError(f"no snapshot at {path}")
    if path.stat().st_size > MAX_BYTES:
        raise SnapshotError(f"snapshot {path} is larger than {MAX_BYTES} bytes")
    try:
        with gzip.open(path, "rb") as fh:
            raw = fh.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise SnapshotError(f"snapshot {path} unpacks to more than {MAX_BYTES} bytes")
        doc = json.loads(raw)
    except (OSError, EOFError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SnapshotError(f"snapshot {path} is not gzipped JSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise SnapshotError(f"snapshot {path} is not format {FORMAT}")
    tables = doc.get("tables")
    if not isinstance(tables, dict) or set(tables) - set(TABLES):
        raise SnapshotError(f"snapshot {path} has unknown tables")
    for name, table in tables.items():
        cols, rows = table.get("columns"), table.get("rows")
        if not isinstance(cols, list) or not isinstance(rows, list) or any(len(r) != len(cols) for r in rows):
            raise SnapshotError(f"snapshot {path}: table {name} is malformed")
    if checksum(tables) != doc.get("sha256"):
        raise SnapshotError(f"snapshot {path}: checksum does not match its rows")
    return doc


def is_empty(conn: sqlite3.Connection) -> bool:
    """True when there is nothing a seed could clash with: no runs and no ledger rows."""
    row = conn.execute("SELECT (SELECT COUNT(*) FROM runs) + (SELECT COUNT(*) FROM forecast_versions)").fetchone()
    return int(row[0]) == 0


def restore(conn: sqlite3.Connection, doc: dict[str, Any]) -> int:
    """Insert the snapshot's rows as they are, parents first. Columns must exist here. Returns rows inserted.

    Table names come from TABLES and column names must match the live schema, so no identifier from the
    file reaches SQL unchecked; values are always bound parameters. The caller owns the transaction.
    """
    total = 0
    for table in TABLES:
        data = doc["tables"].get(table)
        if not data or not data["rows"]:
            continue
        cols = data["columns"]
        unknown = set(cols) - set(columns(conn, table))
        if unknown:
            raise SnapshotError(f"snapshot column(s) not in this schema: {table}.{', '.join(sorted(unknown))}")
        marks = ", ".join("?" * len(cols))
        sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({marks})"  # noqa: S608 - names checked above
        conn.executemany(sql, data["rows"])
        total += len(data["rows"])
    return total


def seed(path: Path = SNAPSHOT_PATH) -> SeedReport:
    """Seed the configured database from `path` if, and only if, it is empty. Missing file: skip."""
    if not path.is_file():
        return SeedReport(0, skipped=f"no snapshot at {path}")
    doc = read(path)
    init_db()
    with session() as conn:
        if not is_empty(conn):
            return SeedReport(0, skipped="database already holds runs")
        rows = restore(conn, doc)
    return SeedReport(rows)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: `export` or `seed`, with an optional `--path`. Exit 0 on success or skip, 1 on refusal."""
    parser = argparse.ArgumentParser(description="Export a finished run to a committed snapshot, or seed from it.")
    parser.add_argument("command", choices=("export", "seed"))
    parser.add_argument("--path", type=Path, default=SNAPSHOT_PATH, help="snapshot file (default: %(default)s)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if args.command == "export":
            doc = export(args.path)
            n = sum(len(t["rows"]) for t in doc["tables"].values())
            log.info("exported %d rows from runs %s to %s", n, [r["id"] for r in doc["runs"]], args.path)
        else:
            report = seed(args.path)
            if report.skipped:
                log.info("seed skipped: %s", report.skipped)
            else:
                log.info("seeded %d rows from %s", report.rows, args.path)
    except (SnapshotError, sqlite3.DatabaseError) as exc:
        log.error("snapshot %s refused: %s", args.command, exc)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
