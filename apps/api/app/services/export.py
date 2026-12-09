"""Downloads for judges and the README: forecasts.csv, portfolio.csv and the README outputs block.

Spec: design/dost/logic/forecast-and-calibration.md §7, portfolio-and-risk.md §4, api-contract.md endpoint 11.

- forecasts.csv: one row per ledger version (v1 and every revision), sorted by forecast id then version,
  with the forecast's status and outcome repeated on each of its rows.
- portfolio.csv: one row per equity date and paper holding, plus a CASH row, replayed from filled trades.
- README block: markdown generated from the database, quoting backtest figures only from backtest.json.

Every CSV cell that starts with a formula character is prefixed with "'" (CSV injection guard). Exports are
bounded (`MAX_ROWS`) and built with the `csv` module, then streamed in chunks.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from datetime import date, datetime
from typing import Any

from app.core.errors import ApiError
from app.data.universe import IST
from app.domain.models import Forecast, LedgerSummary
from app.guardrails.copy_rules import DISCLOSURES
from app.services import calibration
from app.store import ledger
from app.store.db import session
from app.store.ledger import RunRef

MAX_ROWS = 50_000  # far above 40 stocks x a few versions x many runs; stops a runaway export
CHUNK_ROWS = 500  # rows per streamed chunk
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

FORECAST_HEADER = (
    "forecast_id", "run_id", "ticker", "question", "p_yes", "band_lo", "band_hi", "version", "reason",
    "committed_at_ist", "resolves_on", "status", "outcome", "source_count",
)  # fmt: skip
PORTFOLIO_HEADER = (
    "date", "ticker", "weight_pct", "qty", "price", "value", "cash_pct", "portfolio_value", "nifty_value",
)  # fmt: skip

BENCHMARK_NOTE = (
    "Benchmark: NIFTY 50 price index (^NSEI). The stock side includes dividends and the index side does not, "
    "a gap of about 0.1 point over 4 weeks."
)
CAVEAT_FALLBACK = (
    "Backtests can flatter. The language model may already know what happened after some past dates, "
    "so treat these as an upper bound. Live forecasts resolve from 6 Jan 2027."
)

Cell = str | int | float | None


# ---- CSV plumbing -----------------------------------------------------------------------------


def safe_cell(value: Cell) -> str:
    """A cell as text; strings that a spreadsheet would run as a formula get a leading apostrophe."""
    if value is None:
        return ""
    text = str(value)
    if isinstance(value, str) and text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


def csv_chunks(header: Sequence[str], rows: Iterable[Sequence[Cell]]) -> Iterator[str]:
    """The header, then the rows in chunks of `CHUNK_ROWS`, as CSV text (RFC 4180 quoting, \\r\\n)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for i, row in enumerate(rows, start=1):
        writer.writerow([safe_cell(c) for c in row])
        if i % CHUNK_ROWS == 0:
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate()
    yield buf.getvalue()


def _fetch(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    cur = conn.execute(sql, params)
    names = [c[0] for c in cur.description]
    rows = cur.fetchmany(MAX_ROWS + 1)
    if len(rows) > MAX_ROWS:
        raise ApiError(413, "export_too_large", f"The export is larger than {MAX_ROWS:,} rows.")
    return [dict(zip(names, tuple(r), strict=True)) for r in rows]


def ist_minute(stamp: str) -> str:
    """ISO 8601 time as IST to the minute: 2026-12-09T15:30:00+05:30 → 2026-12-09 15:30."""
    return datetime.fromisoformat(stamp).astimezone(IST).strftime("%Y-%m-%d %H:%M")


# ---- forecasts.csv ----------------------------------------------------------------------------


def _status(outcome: int | None) -> str:
    if outcome is None:
        return "open"
    return "resolved_yes" if outcome == 1 else "resolved_no"


def forecast_rows(conn: sqlite3.Connection, run: RunRef | None = "latest") -> list[tuple[Cell, ...]]:
    """Every version of the run's forecasts (all runs when `run` is None) in forecasts.csv column order."""
    run_id: int | None = None
    if run is not None:
        run_id = ledger.latest_run_id(conn) if run == "latest" else run
        if run_id is None:
            return []
    rows = _fetch(
        conn,
        """SELECT fv.forecast_id, fv.run_id, fv.ticker, fv.question, fv.p_yes, fv.band_lo, fv.band_hi,
                   fv.version, fv.reason, fv.committed_at, fv.resolves_on, fv.source_count, r.outcome
            FROM forecast_versions fv
            JOIN forecast_versions v1 ON v1.forecast_id = fv.forecast_id AND v1.version = 1
            LEFT JOIN resolutions r ON r.forecast_id = fv.forecast_id
            WHERE ? IS NULL OR v1.run_id = ?
            ORDER BY fv.forecast_id, fv.version""",
        (run_id, run_id),
    )
    return [
        (
            r["forecast_id"],
            r["run_id"],
            r["ticker"],
            r["question"],
            r["p_yes"],
            r["band_lo"],
            r["band_hi"],
            r["version"],
            r["reason"],
            ist_minute(r["committed_at"]),
            r["resolves_on"],
            _status(r["outcome"]),
            r["outcome"],
            r["source_count"],
        )  # fmt: skip
        for r in rows
    ]


def forecasts_csv(run: RunRef | None = "latest") -> Iterator[str]:
    """forecasts.csv for `run` ("latest", a run id, or None for every run)."""
    with session() as conn:
        rows = forecast_rows(conn, run)
    return csv_chunks(FORECAST_HEADER, rows)


# ---- portfolio.csv ----------------------------------------------------------------------------


def portfolio_rows(conn: sqlite3.Connection) -> list[tuple[Cell, ...]]:
    """One row per equity date and holding, plus that date's CASH row.

    Holdings are replayed from filled paper trades up to and including the date (adds increase the
    share count, trims reduce it). The book keeps no per-stock daily closes, so `price` is the stock's
    last paper fill price on or before the date; `portfolio_value` is the marked-to-market equity row.
    """
    equity = _fetch(conn, "SELECT date, value, nifty FROM equity ORDER BY date")
    trades = _fetch(
        conn,
        "SELECT substr(at, 1, 10) AS day, ticker, side, qty, price FROM trades WHERE status = 'filled' ORDER BY at, id",
    )
    qty: dict[str, float] = defaultdict(float)
    price: dict[str, float] = {}
    out: list[tuple[Cell, ...]] = []
    t = 0
    for eq in equity:
        while t < len(trades) and trades[t]["day"] <= eq["date"]:
            tr = trades[t]
            qty[tr["ticker"]] += abs(tr["qty"]) if tr["side"] == "add" else -abs(tr["qty"])
            price[tr["ticker"]] = tr["price"]
            t += 1
        total = float(eq["value"])
        nifty = None if eq["nifty"] is None else round(float(eq["nifty"]), 2)
        invested = 0.0
        for ticker in sorted(k for k, q in qty.items() if q > 0):
            value = qty[ticker] * price[ticker]
            invested += value
            weight = round(100 * value / total, 2) if total > 0 else 0.0
            out.append(
                (eq["date"], ticker, weight, int(qty[ticker]), price[ticker], round(value, 2), None, total, nifty)
            )
        cash = max(total - invested, 0.0)
        cash_pct = round(100 * cash / total, 2) if total > 0 else 0.0
        out.append((eq["date"], "CASH", cash_pct, None, None, round(cash, 2), cash_pct, total, nifty))
    return out


def portfolio_csv() -> Iterator[str]:
    """portfolio.csv for the live paper book (header only before the book starts)."""
    with session() as conn:
        rows = portfolio_rows(conn)
    return csv_chunks(PORTFOLIO_HEADER, rows)


# ---- README block -----------------------------------------------------------------------------


def nice_date(iso: str) -> str:
    """2027-01-06 → 6 Jan 2027."""
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d:%b %Y}"


def inr(amount: float) -> str:
    """Whole rupees with Indian digit grouping: 1001240 → ₹10,01,240."""
    sign, n = ("-" if amount < 0 else ""), str(round(abs(amount)))
    head, tail = n[:-3], n[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return f"{sign}₹{','.join([*groups, tail])}"


def _version_text(f: Forecast) -> str:
    if f.prev is None:
        return f"v{f.version}"
    return f"v{f.version} ({f.reason}, v{f.prev.version} was {f.prev.p_yes}%)"


def _forecast_section(forecasts: list[Forecast], summary: LedgerSummary, committed_at: str) -> list[str]:
    stamp = datetime.fromisoformat(committed_at).astimezone(IST)
    lines = [
        f"## Forecast outputs (run #{summary.run_id}, {stamp.day} {stamp:%b %Y %H:%M} IST, horizon 4w, "
        f"resolves {nice_date(summary.next_resolution)})",
        "",
        "Question: will the stock's total return beat the NIFTY 50 (^NSEI) over the next 4 weeks?",
        "",
        "| Stock | P(beat NIFTY 50) | Band | Version |",
        "|---|---|---|---|",
    ]
    lines += [f"| {f.ticker} | {f.p_yes}% | {f.band[0]}–{f.band[1]} | {_version_text(f)} |" for f in forecasts]
    if summary.brier_live is None:
        live = f"pending (first resolution {nice_date(summary.next_resolution)})"
    else:
        few = ", too few to judge" if summary.resolved < 40 else ""
        live = f"{summary.brier_live:.3f} (n = {summary.resolved}{few})"
    lines += [
        "",
        f"Append-only ledger: forecasts.csv holds every version ({summary.revised} revised). Live Brier: {live}.",
        "",
        BENCHMARK_NOTE,
    ]
    return lines


def _mode_text(data: dict[str, Any]) -> str:
    if data.get("mode") == "llm":
        return f"one cheap-tier Judge call per stock-date, model {data.get('model') or 'unknown'}"
    return "no-LLM baseline rule on price momentum"


def _backtest_section(data: dict[str, Any] | None) -> list[str]:
    cal = data.get("calibration") if data else None
    if not data or not isinstance(cal, dict):
        return ["", "BACKTEST: not run yet."]
    caveat = (cal.get("caveat") or {}).get("en") or CAVEAT_FALLBACK
    return [
        "",
        f"BACKTEST ({nice_date(cal['from'])} – {nice_date(cal['to'])}, {cal['n']:,} forecasts, {_mode_text(data)}): "
        f"Brier {cal['brier']:.3f} vs 0.250 coin flip. Backtests can flatter, see caveat.",
        "",
        f"> Caveat: {caveat}",
    ]


def _portfolio_section(conn: sqlite3.Connection, data: dict[str, Any] | None) -> list[str]:
    bt = data.get("backtest") if data else None
    rows = _fetch(conn, "SELECT date, value FROM equity ORDER BY date")
    if rows:
        head = f"## Paper portfolio (live since {nice_date(rows[0]['date'])}): {inr(rows[-1]['value'])}"
    else:
        head = "## Paper portfolio: not started yet"
    lines = ["", head, ""]
    if isinstance(bt, dict):
        lines += [
            "| BACKTEST | Ours | NIFTY 50 |",
            "|---|---|---|",
            f"| CAGR | {bt['cagr_pct']:.1f}% | {bt['nifty_cagr_pct']:.1f}% |",
            f"| Sharpe | {bt['sharpe']:.2f} | {bt['nifty_sharpe']:.2f} |",
            f"| Max drawdown | {bt['max_drawdown_pct']:.1f}% | n/a |",
            f"| Worst month | {bt['worst_month_pct']:.1f}% | n/a |",
            "",
            f"Backtest period {nice_date(bt['from'])} – {nice_date(bt['to'])}, paper trades with 0.1% costs. "
            "Backtests can flatter.",
        ]
    else:
        lines.append("Portfolio BACKTEST: not run yet.")
    return lines


def _backtest_data() -> dict[str, Any] | None:
    try:
        return calibration.load()
    except ApiError:
        return None


def readme_block(run: RunRef = "latest") -> str:
    """The README outputs block as markdown, built from the ledger, the equity table and backtest.json."""
    data = _backtest_data()
    with session() as conn:
        summary = ledger.summary(conn, run)
        forecasts = ledger.current_forecasts(conn, run)
        first = _fetch(
            conn,
            "SELECT MIN(committed_at) AS at FROM forecast_versions WHERE version = 1 AND run_id = ?",
            (summary.run_id if summary else -1,),
        )
        if summary is None or not forecasts:
            lines = ["## Forecast outputs", "", "No forecasts committed yet."]
        else:
            lines = _forecast_section(forecasts, summary, first[0]["at"])
        lines += _backtest_section(data)
        lines += _portfolio_section(conn, data)
    lines += ["", f"_{DISCLOSURES[0]}_", ""]
    return "\n".join(lines)
