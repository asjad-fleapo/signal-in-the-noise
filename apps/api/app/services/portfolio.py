"""The paper portfolio use cases behind GET /api/portfolio and POST /api/portfolio/paper-trades.

Composes the pure rules in `app.portfolio` with the book in SQLite: fetches closes (live, each
missing symbol from its bundled snapshot), runs `catch_up` under a lock, checks limits, queues
trades and maps refusals to the contract's error codes. Paper only: nothing here calls a broker.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from collections.abc import Sequence
from datetime import datetime
from time import monotonic

from app.core.errors import ApiError
from app.data import universe
from app.data.fetch import file_key
from app.data.prices import BENCHMARK, Close, download_history, load_fixture_closes
from app.domain.models import Portfolio, Trade
from app.guardrails.copy_rules import log_event
from app.portfolio import book, limits, sizing
from app.portfolio.metrics import HeldStock, build_portfolio, drawdown_pct
from app.store import ledger
from app.store.db import session

logger = logging.getLogger(__name__)

HISTORY_PERIOD = "3mo"  # enough closes to mark every day since the book started
CLOSES_TTL_S = 15 * 60
USER_TRADE_REASON = "Your practice change."

_lock = threading.Lock()  # one catch-up or trade at a time
_closes_cache: dict[str, tuple[float, list[Close]]] = {}


class LimitRefusedError(ApiError):
    """422: the trade breaks a limit. Carries the most the server would allow (contract §18)."""

    def __init__(self, refusal: limits.Refusal):
        super().__init__(422, refusal.code, refusal.detail)
        self.max_allowed_pct = refusal.max_allowed_pct


def reset_cache() -> None:
    """Forget cached closes. Used by tests."""
    _closes_cache.clear()


def _live_closes(symbols: Sequence[str]) -> dict[str, list[Close]]:
    """One yfinance batch; any failure means no live data (the snapshot fills in)."""
    try:
        return download_history(symbols, period=HISTORY_PERIOD)
    except Exception:  # yfinance raises many network and parse errors
        logger.warning("portfolio price fetch failed", exc_info=True)
        return {}


def load_closes(tickers: Sequence[str]) -> dict[str, list[Close]]:
    """Daily closes for `tickers` and NIFTY 50 (key `book.BENCHMARK`), cached for 15 minutes.

    Live from yfinance; a symbol it does not return comes from the bundled snapshot of real closes.
    """
    wanted = sorted({*tickers, book.BENCHMARK})
    now = monotonic()
    missing = [k for k in wanted if k not in _closes_cache or now - _closes_cache[k][0] > CLOSES_TTL_S]
    if missing:
        symbol_of = {k: BENCHMARK if k == book.BENCHMARK else universe.get(k).yf for k in missing}
        live = _live_closes(list(symbol_of.values()))
        for key, symbol in symbol_of.items():
            closes = live.get(symbol) or load_fixture_closes(file_key(key))
            _closes_cache[key] = (now, closes)
    return {k: _closes_cache[k][1] for k in wanted}


def _book_tickers(conn: sqlite3.Connection) -> list[str]:
    """Every stock the book holds or has queued (the closes a catch-up needs)."""
    return sorted(set(book.positions(conn)) | {q.ticker for q in book.queued(conn)})


def _ensure_started(conn: sqlite3.Connection) -> None:
    """Build the opening book from the latest run if a run exists and the book has not started yet."""
    if book.started_on(conn) is not None:
        return
    run_id = ledger.latest_run_id(conn)
    if run_id is not None:
        book.rebuild_book(conn, run_id, {}, now=universe.now_ist())


def _catch_up() -> None:
    """Start the book if a run exists, then fill and mark to market, in its own transaction."""
    with session() as conn:
        _ensure_started(conn)
        tickers = _book_tickers(conn)
        if book.started_on(conn) is not None:
            book.catch_up(conn, load_closes(tickers), today=universe.now_ist().date())


def _assemble(conn: sqlite3.Connection) -> Portfolio:
    """The `Portfolio` for the book as it stands (an empty book before the first run)."""
    start = book.started_on(conn)
    closes = load_closes(_book_tickers(conn)) if start is not None else {}
    today = universe.now_ist().date()
    held_rows = book.positions(conn)
    p_yes = {f.ticker: f.p_yes for f in ledger.current_forecasts(conn)} if held_rows else {}
    last_prices: dict[str, float] = {}
    for ticker in _book_tickers(conn):
        price = book.close_at_or_before(closes.get(ticker, ()), today)
        last_prices[ticker] = price if price is not None else held_rows.get(ticker, (0.0, 0.0))[1]
    held = [HeldStock(t, qty, avg, last_prices[t], p_yes.get(t, 0)) for t, (qty, avg) in sorted(held_rows.items())]
    cash = book.cash(conn)
    value = cash + sum(h.qty * h.last_price for h in held)
    filled = {h.ticker: 100 * h.qty * h.last_price / value for h in held} if value > 0 else {}
    effective, _ = book.effective_weights(conn, filled)
    series = book.equity(conn)
    dd = drawdown_pct([p.value for p in series], book.START_VALUE)
    meters = limits.limits_view(
        effective, drawdown_pct=dd, drawdown_active=book.drawdown_state(conn).active, day=len(series)
    )
    return build_portfolio(
        started_on=start.isoformat() if start else "",
        start_value=book.START_VALUE,
        cash=cash,
        held=held,
        equity=series,
        trades=book.recent_trades(conn, last_prices),
        limits=meters,
        drawdown=dd,
        queued=book.pending_trades(conn),
    )


def get_portfolio() -> Portfolio:
    """The live paper book: catch up on fills and closes first, then assemble (contract §16)."""
    with _lock:
        _catch_up()
        with session() as conn:
            return _assemble(conn)


def _current_forecast_id(conn: sqlite3.Connection, ticker: str) -> str | None:
    return next((f.id for f in ledger.current_forecasts(conn) if f.ticker == ticker), None)


def paper_trade(ticker: str, target_weight_pct: float, forecast_id: str) -> tuple[Portfolio, Trade]:
    """Queue a paper trade moving `ticker` to `target_weight_pct` of the book (contract §18).

    Raises ApiError 404 `no_run_yet` before the first run, 409 `stale_forecast` when `forecast_id`
    is not the stock's current forecast, and `LimitRefusedError` (422) when a limit would break; a
    refusal writes nothing to the book and is logged as a `limit_refused` guardrail event.
    """
    target = round(target_weight_pct, 1)
    with _lock:
        _catch_up()
        refusal: limits.Refusal | None = None
        with session() as conn:
            if book.started_on(conn) is None:
                raise ApiError(404, "no_run_yet", "The practice book starts after the first full run.")
            if _current_forecast_id(conn, ticker) != forecast_id:
                raise ApiError(409, "stale_forecast", "That forecast has been updated. Reload to see the current one.")
            portfolio = _assemble(conn)
            weights = {h.ticker: h.weight_pct for h in portfolio.holdings}
            effective, cash_pct = book.effective_weights(conn, weights)
            current = effective.get(ticker, 0.0)
            refusal = limits.check_trade(
                ticker,
                target,
                weights=effective,
                cash_pct=cash_pct,
                drawdown_active=book.drawdown_state(conn).active,
            )
            if refusal is None:
                plan = sizing.PlannedTrade(ticker, current, target, USER_TRADE_REASON)
                book.queue_trade(conn, plan, at=universe.now_ist(), forecast_id=forecast_id)
                portfolio = _assemble(conn)
        if refusal is not None:
            log_event(
                "limit_refused",
                "portfolio.paper_trade",
                {"ticker": ticker, "requested": target, "max_allowed": refusal.max_allowed_pct, "limit": refusal.code},
            )
            raise LimitRefusedError(refusal)
    return portfolio, portfolio.trades[0]


def rebuild_after_run(run_id: int, now: datetime | None = None) -> list[sizing.PlannedTrade]:
    """Rebuild the book after a full run commits (called by the pipeline): opening book or rebalance."""
    with _lock:
        _catch_up()
        with session() as conn:
            return book.rebuild_book(conn, run_id, load_closes(_book_tickers(conn)), now=now or universe.now_ist())
