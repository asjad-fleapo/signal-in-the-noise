"""The forecast ledger: append-only, versioned writes and the reads every screen, CSV and score use.

Spec: design/dost/logic/forecast-and-calibration.md §1 and §3.

- A full run writes version 1 for every stock in one transaction with one `committed_at`
  (`insert_v1_batch`). A shock adds version N+1 with a reason (`insert_revision`), copying
  the question, base date, base prices and resolution date from version 1.
- The published chance and its band are computed here from the Judge's raw number via
  `app.forecast.calibrate.publish`, so neither is ever typed in.
- Nothing is updated or deleted. The SQL triggers in `app.store.db` enforce that, the version
  sequence, and "no revision after resolution"; this module adds "no revision on or after
  the resolution date".

Every function takes a connection and never commits: the caller owns the transaction. Writes
run inside a SAVEPOINT, so a failure part-way leaves nothing behind. Times are stored as ISO 8601 in IST
with the +05:30 offset.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import groupby
from typing import Any, Literal

from app.data.universe import IST, is_trading_day, last_close, now_ist
from app.domain.models import Forecast, ForecastPrev, LedgerRow, LedgerSummary, LedgerVersion
from app.forecast.brier import brier
from app.forecast.calibrate import Shrink, publish

UNIVERSE_SIZE = 40
HORIZON_DAYS = 28  # base date + 28 calendar days, rolled to the next trading day (~20 sessions)
MAX_REASON_LEN = 200
MAX_LIMIT = 200
STATUSES = ("open", "resolved_yes", "resolved_no")

RunRef = int | Literal["latest"]
Status = Literal["open", "resolved_yes", "resolved_no"]
Quote = tuple[float, float]  # (price, change_pct)


class LedgerError(ValueError):
    """A write or query the ledger refuses (bad input, unknown forecast, too late to revise)."""


@dataclass(frozen=True)
class NewForecast:
    """One stock's version-1 forecast as the pipeline hands it over: raw numbers, not published ones."""

    index: int  # position in the 40-stock universe, 0-39; fixes the forecast id
    ticker: str
    name: str
    sector: str
    p_raw: int
    p_bull: int | None
    p_bear: int | None
    source_count: int
    base_close: float
    nifty_base_close: float


@dataclass(frozen=True)
class Due:
    """An open forecast whose resolution date has arrived, with what resolving it needs."""

    forecast_id: str
    ticker: str
    base_date: date
    resolves_on: date
    base_close: float
    nifty_base_close: float


# ---- dates and ids ----------------------------------------------------------------------------


def _ist(at: datetime) -> datetime:
    if at.tzinfo is None:
        raise LedgerError("timestamps must be timezone-aware")
    return at.astimezone(IST)


def ist_iso(at: datetime) -> str:
    """`at` as ISO 8601 in IST with its offset, to the second: 2026-12-09T15:30:00+05:30."""
    return _ist(at).isoformat(timespec="seconds")


def base_date(committed_at: datetime) -> date:
    """The last completed NSE session at or before the commit (a commit at 15:30 or later counts that day)."""
    return last_close(_ist(committed_at)).date()


def resolves_on(committed_at: datetime) -> date:
    """Base date + 28 calendar days, rolled forward past weekends and NSE holidays (9 Dec 2026 → 6 Jan 2027)."""
    d = base_date(committed_at) + timedelta(days=HORIZON_DAYS)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def question_for(resolve_date: date) -> str:
    """The fixed yes/no question in its UI short form: "Beats NIFTY 50 by 6 Jan 2027?"."""
    return f"Beats NIFTY 50 by {resolve_date.day} {resolve_date:%b %Y}?"


def forecast_id(run_id: int, index: int) -> str:
    """Stable id for a stock in a run: F-{run_id·40 + index + 1:04d}."""
    if not 0 <= index < UNIVERSE_SIZE:
        raise LedgerError(f"universe index must be 0-{UNIVERSE_SIZE - 1}, got {index}")
    return f"F-{run_id * UNIVERSE_SIZE + index + 1:04d}"


# ---- writes -----------------------------------------------------------------------------------

_INSERT = """
INSERT INTO forecast_versions
    (forecast_id, version, run_id, ticker, name, sector, question, p_yes, p_raw, band_lo, band_hi,
     reason, committed_at, source_count, base_date, base_close, nifty_base_close, resolves_on)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


@contextmanager
def _atomic(conn: sqlite3.Connection) -> Iterator[None]:
    """All-or-nothing, inside a transaction the caller commits or rolls back (opened here if none is)."""
    if not conn.in_transaction:
        conn.execute("BEGIN")
    conn.execute("SAVEPOINT ledger_write")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK TO ledger_write")
        conn.execute("RELEASE ledger_write")
        raise
    conn.execute("RELEASE ledger_write")


def _check_batch(rows: Sequence[NewForecast]) -> None:
    if not rows:
        raise LedgerError("a run must publish at least one forecast")
    if len({r.index for r in rows}) != len(rows) or len({r.ticker for r in rows}) != len(rows):
        raise LedgerError("each stock may appear only once in a run")
    for r in rows:
        if r.base_close <= 0 or r.nifty_base_close <= 0:
            raise LedgerError(f"{r.ticker}: base prices must be positive")
        if r.source_count < 0:
            raise LedgerError(f"{r.ticker}: source_count must be >= 0")


def insert_v1_batch(
    conn: sqlite3.Connection,
    run_id: int,
    rows: Sequence[NewForecast],
    *,
    k: Shrink,
    committed_at: datetime | None = None,
) -> list[str]:
    """Write version 1 of every row with one `committed_at`, atomically. Returns the forecast ids.

    Each row's question, base date and resolution date come from `committed_at`; its p_yes and band
    from `publish(p_raw, p_bull, p_bear, source_count, k)`.
    """
    _check_batch(rows)
    at = committed_at or now_ist()
    stamp, base, resolve = ist_iso(at), base_date(at), resolves_on(at)
    question = question_for(resolve)
    ids: list[str] = []
    with _atomic(conn):
        for r in rows:
            fid = forecast_id(run_id, r.index)
            pub = publish(r.p_raw, r.p_bull, r.p_bear, r.source_count, k)
            conn.execute(
                _INSERT,
                (
                    fid, 1, run_id, r.ticker, r.name, r.sector, question, pub.p_yes, r.p_raw, pub.band[0],
                    pub.band[1], None, stamp, r.source_count, base.isoformat(), r.base_close,
                    r.nifty_base_close, resolve.isoformat(),
                ),
            )  # fmt: skip
            ids.append(fid)
    return ids


def insert_revision(
    conn: sqlite3.Connection,
    forecast_id: str,
    *,
    run_id: int,
    p_raw: int,
    p_bull: int | None,
    p_bear: int | None,
    source_count: int,
    reason: str,
    k: Shrink,
    committed_at: datetime | None = None,
) -> int:
    """Append version N+1 with a reason; question, base date, base prices and resolution date stay v1's.

    Refused (LedgerError) without a reason, for an unknown id, or on or after the resolution date.
    The database itself refuses it once the forecast is resolved. Returns the new version number.
    """
    why = reason.strip()
    if not why or len(why) > MAX_REASON_LEN:
        raise LedgerError(f"a revision needs a reason of 1-{MAX_REASON_LEN} characters")
    if source_count < 0:
        raise LedgerError("source_count must be >= 0")
    first = _rows(conn, "SELECT * FROM forecast_versions WHERE forecast_id = ? AND version = 1", (forecast_id,))
    if not first:
        raise LedgerError(f"unknown forecast {forecast_id}")
    v1 = first[0]
    at = committed_at or now_ist()
    if _ist(at).date() >= date.fromisoformat(v1["resolves_on"]):
        raise LedgerError(f"{forecast_id} resolves on {v1['resolves_on']}: too late to revise")
    pub = publish(p_raw, p_bull, p_bear, source_count, k)
    with _atomic(conn):
        latest = conn.execute(
            "SELECT MAX(version) FROM forecast_versions WHERE forecast_id = ?", (forecast_id,)
        ).fetchone()[0]
        version = int(latest) + 1
        conn.execute(
            _INSERT,
            (
                forecast_id, version, run_id, v1["ticker"], v1["name"], v1["sector"], v1["question"], pub.p_yes,
                p_raw, pub.band[0], pub.band[1], why, ist_iso(at), source_count, v1["base_date"],
                v1["base_close"], v1["nifty_base_close"], v1["resolves_on"],
            ),
        )  # fmt: skip
    return version


def insert_resolution(
    conn: sqlite3.Connection,
    forecast_id: str,
    *,
    outcome: Literal[0, 1],
    stock_return: float,
    nifty_return: float,
    resolved_at: datetime | None = None,
) -> None:
    """Record how a forecast turned out. Final: the database refuses to change or remove it."""
    conn.execute(
        "INSERT INTO resolutions(forecast_id, resolved_at, outcome, stock_return, nifty_return) VALUES (?, ?, ?, ?, ?)",
        (forecast_id, ist_iso(resolved_at or now_ist()), outcome, stock_return, nifty_return),
    )


# ---- reads ------------------------------------------------------------------------------------


def _rows(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    """Rows as dicts, whatever row factory the connection uses."""
    cur = conn.execute(sql, params)
    names = [c[0] for c in cur.description]
    return [dict(zip(names, tuple(row), strict=True)) for row in cur.fetchall()]


def latest_run_id(conn: sqlite3.Connection) -> int | None:
    """The newest run that committed version-1 forecasts, or None before the first run."""
    value = conn.execute("SELECT MAX(run_id) FROM forecast_versions WHERE version = 1").fetchone()[0]
    return None if value is None else int(value)


def _run_id(conn: sqlite3.Connection, run: RunRef) -> int | None:
    return latest_run_id(conn) if run == "latest" else run


def _versions_by_id(conn: sqlite3.Connection, run: RunRef) -> tuple[int | None, list[list[dict[str, Any]]]]:
    """Every version (oldest first) of each forecast first published in `run`, with its resolution."""
    run_id = _run_id(conn, run)
    if run_id is None:
        return None, []
    rows = _rows(
        conn,
        """SELECT fv.*, r.resolved_at, r.outcome
           FROM forecast_versions fv
           JOIN forecast_versions v1 ON v1.forecast_id = fv.forecast_id AND v1.version = 1
           LEFT JOIN resolutions r ON r.forecast_id = fv.forecast_id
           WHERE v1.run_id = ?
           ORDER BY fv.forecast_id, fv.version""",
        (run_id,),
    )
    return run_id, [list(group) for _, group in groupby(rows, key=lambda r: r["forecast_id"])]


def _status(row: Mapping[str, Any]) -> Status:
    if row["outcome"] is None:
        return "open"
    return "resolved_yes" if row["outcome"] == 1 else "resolved_no"


def _to_forecast(versions: list[dict[str, Any]], quotes: Mapping[str, Quote]) -> Forecast:
    cur = versions[-1]
    prev = versions[-2] if len(versions) > 1 else None
    price, change_pct = quotes.get(cur["ticker"], (float(cur["base_close"] or 0.0), 0.0))
    return Forecast(
        id=cur["forecast_id"],
        run_id=cur["run_id"],
        ticker=cur["ticker"],
        name=cur["name"] or "",
        sector=cur["sector"] or "",
        question=cur["question"],
        p_yes=cur["p_yes"],
        p_raw=cur["p_raw"],
        band=(cur["band_lo"], cur["band_hi"]),
        version=cur["version"],
        reason=cur["reason"],
        committed_at=cur["committed_at"],
        status=_status(cur),
        resolved_at=cur["resolved_at"],
        outcome=cur["outcome"],
        source_count=cur["source_count"],
        price=price,
        change_pct=change_pct,
        prev=None
        if prev is None
        else ForecastPrev(
            p_yes=prev["p_yes"],
            band=(prev["band_lo"], prev["band_hi"]),
            version=prev["version"],
            committed_at=prev["committed_at"],
        ),
    )


def current_forecasts(
    conn: sqlite3.Connection, run: RunRef = "latest", quotes: Mapping[str, Quote] | None = None
) -> list[Forecast]:
    """The latest version of each forecast in `run` (by id), with `prev` set when it was revised.

    `quotes` maps ticker → (price, change_pct) from the market feed; without one a forecast shows
    its base close and a 0% change.
    """
    _, groups = _versions_by_id(conn, run)
    return [_to_forecast(g, quotes or {}) for g in groups]


def _to_ledger_row(versions: list[dict[str, Any]]) -> LedgerRow:
    cur = versions[-1]
    return LedgerRow(
        id=cur["forecast_id"],
        ticker=cur["ticker"],
        name=cur["name"] or "",
        question=cur["question"],
        status=_status(cur),
        source_count=cur["source_count"],
        resolves_on=cur["resolves_on"],
        versions=[
            LedgerVersion(
                version=v["version"],
                p_yes=v["p_yes"],
                band=(v["band_lo"], v["band_hi"]),
                committed_at=v["committed_at"],
                reason=v["reason"],
                superseded=v is not cur,
                source_count=v["source_count"],
            )
            for v in versions
        ],
    )


def ledger_rows(
    conn: sqlite3.Connection,
    *,
    run: RunRef = "latest",
    ticker: str | None = None,
    status: str | None = None,
    limit: int = 40,
    offset: int = 0,
) -> tuple[list[LedgerRow], int]:
    """One row per forecast with every version (oldest first), filtered and paged; plus the filtered total."""
    if not 1 <= limit <= MAX_LIMIT or offset < 0:
        raise LedgerError(f"limit must be 1-{MAX_LIMIT} and offset >= 0")
    if status is not None and status not in STATUSES:
        raise LedgerError(f"status must be one of {', '.join(STATUSES)}")
    _, groups = _versions_by_id(conn, run)
    rows = [_to_ledger_row(g) for g in groups]
    if ticker:
        rows = [r for r in rows if r.ticker == ticker.upper()]
    if status:
        rows = [r for r in rows if r.status == status]
    return rows[offset : offset + limit], len(rows)


def summary(conn: sqlite3.Connection, run: RunRef = "latest") -> LedgerSummary | None:
    """Counts for the ledger header, or None before the first run.

    `avg_p_yes` is the mean current chance to 1 dp; `next_resolution` the earliest open resolution date
    (the last one once all are resolved); `brier_live` stays None until something resolves, then scores
    each resolved forecast's latest version; `revised` counts forecasts past version 1.
    """
    run_id, groups = _versions_by_id(conn, run)
    if run_id is None or not groups:
        return None
    current = [g[-1] for g in groups]
    open_rows = [c for c in current if c["outcome"] is None]
    upcoming = open_rows or current  # once everything has resolved, report the last date
    resolved = [(int(c["p_yes"]), int(c["outcome"])) for c in current if c["outcome"] is not None]
    return LedgerSummary(
        run_id=run_id,
        open=len(open_rows),
        resolved=len(resolved),
        avg_p_yes=round(sum(c["p_yes"] for c in current) / len(current), 1),
        next_resolution=(min if open_rows else max)(c["resolves_on"] for c in upcoming),
        brier_live=brier(resolved),
        revised=sum(1 for g in groups if len(g) > 1),
    )


def due_for_resolution(conn: sqlite3.Connection, on: date) -> list[Due]:
    """Open forecasts whose resolution date is on or before `on`, oldest first."""
    rows = _rows(
        conn,
        """SELECT fv.forecast_id, fv.ticker, fv.base_date, fv.resolves_on, fv.base_close, fv.nifty_base_close
           FROM forecast_versions fv
           WHERE fv.version = 1 AND fv.resolves_on <= ?
             AND NOT EXISTS (SELECT 1 FROM resolutions r WHERE r.forecast_id = fv.forecast_id)
           ORDER BY fv.resolves_on, fv.forecast_id""",
        (on.isoformat(),),
    )
    return [
        Due(
            forecast_id=r["forecast_id"],
            ticker=r["ticker"],
            base_date=date.fromisoformat(r["base_date"]),
            resolves_on=date.fromisoformat(r["resolves_on"]),
            base_close=float(r["base_close"]),
            nifty_base_close=float(r["nifty_base_close"]),
        )
        for r in rows
    ]
