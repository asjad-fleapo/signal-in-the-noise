"""A seeded ledger like the demo: run 7 at 9 Dec 2026 15:30 IST, all 40 stocks, four revised by an RBI shock.

`seed_run()` writes it through the real ledger repo (so the triggers and the calibration maths run);
`seed_book()` adds paper trades and equity rows; `write_backtest()` writes a small valid backtest.json.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from app.data.universe import IST, UNIVERSE
from app.forecast.calibrate import Shrink
from app.store import ledger
from app.store.db import session
from app.store.ledger import NewForecast

K = Shrink(k_hi=0.62, k_lo=0.93)
RUN7_AT = datetime(2026, 12, 9, 15, 30, tzinfo=IST)
SHOCK_AT = RUN7_AT + timedelta(minutes=12)
REVISED = ("HDFCBANK", "ICICIBANK", "RELIANCE", "TCS")  # universe indexes 0-3
CAVEAT = {"en": "Backtests can flatter.", "hi": "बैकटेस्ट असल से बेहतर दिख सकते हैं।"}


def add_run(conn: sqlite3.Connection, kind: str = "full") -> int:
    """A `runs` row (forecast_versions references it)."""
    cur = conn.execute(
        "INSERT INTO runs(kind, status, started_at) VALUES (?, 'done', '2026-12-09T09:00:00+05:30')", (kind,)
    )
    assert cur.lastrowid is not None
    return cur.lastrowid


def universe_rows() -> list[NewForecast]:
    """All 40 stocks with raw chances spread over 40-79."""
    return [
        NewForecast(
            index=i,
            ticker=s.ticker,
            name=s.name,
            sector=s.sector,
            p_raw=69 if s.ticker == "HDFCBANK" else 40 + i,
            p_bull=76 if s.ticker == "HDFCBANK" else None,
            p_bear=62 if s.ticker == "HDFCBANK" else None,
            source_count=6,
            base_close=100.0 + i,
            nifty_base_close=24000.0,
        )
        for i, s in enumerate(UNIVERSE)
    ]


def seed_run(*, revise: bool = True, reason: str = "RBI shock 15:42") -> tuple[int, list[str]]:
    """Run 7's 40 forecasts (ids F-0281…), plus v2 for the four `REVISED` stocks when `revise`."""
    with session() as conn:
        for _ in range(6):
            add_run(conn)  # so the full run gets id 7
        run_id = add_run(conn)
        ids = ledger.insert_v1_batch(conn, run_id, universe_rows(), k=K, committed_at=RUN7_AT)
        if revise:
            shock = add_run(conn, "shock")
            for fid in ids[: len(REVISED)]:
                ledger.insert_revision(
                    conn, fid, run_id=shock, p_raw=56, p_bull=63, p_bear=49, source_count=7, reason=reason, k=K,
                    committed_at=SHOCK_AT,
                )  # fmt: skip
    return run_id, ids


def resolve(fid: str, outcome: Literal[0, 1]) -> None:
    """Record a resolution for `fid`."""
    with session() as conn:
        ledger.insert_resolution(conn, fid, outcome=outcome, stock_return=0.02, nifty_return=0.01)


def seed_book() -> None:
    """Two equity days; HDFCBANK bought on day 1, TCS bought then partly trimmed on day 2, one queued trade."""
    with session() as conn:
        conn.executemany(
            "INSERT INTO equity(date, value, nifty) VALUES (?, ?, ?)",
            [("2026-12-09", 1_000_000.0, 1_000_000.0), ("2026-12-10", 1_001_240.0, 1_002_000.0)],
        )
        conn.executemany(
            "INSERT INTO trades(at, ticker, side, from_pct, to_pct, qty, price, reason, status)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("2026-12-09T15:30:00+05:30", "HDFCBANK", "add", 0, 6.0, 35, 1700.0, "=cmd()", "filled"),
                ("2026-12-09T15:30:00+05:30", "TCS", "add", 0, 3.0, 10, 3000.0, "run 7", "filled"),
                ("2026-12-10T15:30:00+05:30", "TCS", "trim", 3.0, 1.5, 5, 3100.0, "RBI shock", "filled"),
                ("2026-12-10T16:00:00+05:30", "INFY", "add", 0, 2.0, 12, 1500.0, "queued", "queued"),
            ],
        )


def backtest_dict() -> dict[str, Any]:
    """A minimal backtest.json in the shape scripts/backtest.py writes (a fresh deep copy each call)."""
    return copy.deepcopy(_BACKTEST)


_BACKTEST: dict[str, Any] = {
    "generated_at": "2026-12-09T20:00:00+05:30",
    "mode": "baseline",
    "model": None,
    "git_sha": "abc1234",
    "calibration": {
        "label": "Backtest",
        "from": "2024-01-02",
        "to": "2026-10-06",
        "n": 1480,
        "brier": 0.2592,
        "brier_baseline": 0.25,
        "skill_pct": -4,
        "buckets": [
            {"lo": 40, "hi": 45, "said_mid": 42, "happened_pct": 49.0, "n": 700},
            {"lo": 60, "hi": 65, "said_mid": 62, "happened_pct": 49.6, "n": 712},
            {"lo": 70, "hi": None, "said_mid": 72, "happened_pct": 50.0, "n": 68},
        ],
        "readout": {"en": "4% worse than a coin flip.", "hi": "सिक्का उछालने से 4% ख़राब।"},
        "caveat": CAVEAT,
        "live_resolves_from": "2027-01-06",
    },
    "backtest": {
        "label": "Backtest",
        "from": "2024-01-01",
        "to": "2026-11-02",
        "cagr_pct": 1.9,
        "nifty_cagr_pct": 2.7,
        "sharpe": -0.59,
        "nifty_sharpe": -0.21,
        "max_drawdown_pct": -8.8,
        "worst_month_pct": -5.5,
        "equity": [{"date": "2024-01-01", "value": 1000000, "nifty": 1000000}],
        "drawdown": [{"date": "2024-01-01", "pct": 0.0}],
        "caveat": CAVEAT,
    },
    "shrink": {"k_hi": 0.6, "k_lo": 0.6},
}


def write_backtest(path: Path, data: dict[str, Any] | None = None) -> Path:
    """Write `data` (default: `backtest_dict()`) as JSON to `path`."""
    path.write_text(json.dumps(data if data is not None else backtest_dict(), ensure_ascii=False), encoding="utf-8")
    return path
