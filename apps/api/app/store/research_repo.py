"""Research documents: one contract `Research` JSON per (ticker, forecast version) in the `research` table.

The pipeline (#16) writes a document per stock in the same transaction as the ledger rows; a
shock (#26) adds the next version. Reads serve GET /api/research/{ticker} and the source viewer.

The table key is (ticker, forecast_version), so a newer full run's version 1 replaces the older
run's version 1. "Latest" therefore means the newest run first, then the highest version, and a
version lookup only answers for the same forecast as the latest document: an older run's leftover
version 2 is never served as if it belonged to today's forecast.

Like `app.store.ledger`, every function takes a connection and never commits.
"""

from __future__ import annotations

import sqlite3

from app.domain.models import Claim, Research, SupportSummary

PUBLISHED = frozenset({"supported", "reworded"})  # claims that may cite a receipt (logic/citations.md §3)

_LATEST = "SELECT json FROM research WHERE ticker = ? ORDER BY run_id DESC, forecast_version DESC LIMIT 1"
_CURRENT = """
SELECT json FROM (
    SELECT json, ticker,
           ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY run_id DESC, forecast_version DESC) AS rn
    FROM research
) WHERE rn = 1 ORDER BY ticker
"""


def version_of(research: Research) -> int:
    """The forecast version a document belongs to: its forecast's version, or 1 when it has none yet."""
    return research.forecast.version if research.forecast else 1


def put_research(conn: sqlite3.Connection, research: Research) -> None:
    """Store `research` under (ticker, forecast version), replacing an older run's document for that key."""
    conn.execute(
        "INSERT INTO research (ticker, forecast_version, run_id, json) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(ticker, forecast_version) DO UPDATE SET run_id = excluded.run_id, json = excluded.json",
        (research.ticker, version_of(research), research.run_id, research.model_dump_json()),
    )


def get_research(conn: sqlite3.Connection, ticker: str, version: int | None = None) -> Research | None:
    """The latest document for `ticker`, or the one for forecast `version` of the same forecast; else None."""
    row = conn.execute(_LATEST, (ticker,)).fetchone()
    if row is None:
        return None
    latest = Research.model_validate_json(row[0])
    if version is None or version == version_of(latest):
        return latest
    row = conn.execute(
        "SELECT json FROM research WHERE ticker = ? AND forecast_version = ?", (ticker, version)
    ).fetchone()
    if row is None:
        return None
    doc = Research.model_validate_json(row[0])
    same_forecast = doc.forecast is None or latest.forecast is None or doc.forecast.id == latest.forecast.id
    return doc if same_forecast else None


def current_research(conn: sqlite3.Connection) -> list[Research]:
    """The latest document of every ticker that has one, by ticker."""
    return [Research.model_validate_json(r[0]) for r in conn.execute(_CURRENT).fetchall()]


def all_claims(research: Research) -> list[Claim]:
    """Findings, then debate claims, each claim once (a finding repeated in `claims` is not counted twice)."""
    seen: set[str] = set()
    out: list[Claim] = []
    for claim in [*research.findings, *research.claims]:
        if claim.id not in seen:
            seen.add(claim.id)
            out.append(claim)
    return out


def published_claims(research: Research) -> list[Claim]:
    """Claims that stand with a receipt: supported or reworded, citing at least one label."""
    return [c for c in all_claims(research) if c.support in PUBLISHED and c.receipts]


def support_summary(research: Research) -> SupportSummary:
    """Counts over findings plus debate claims, cut ones included (the strip on the Research screen)."""
    claims = all_claims(research)
    counts = {kind: sum(1 for c in claims if c.support == kind) for kind in ("supported", "reworded", "opinion", "cut")}
    return SupportSummary(total=len(claims), **counts)
