"""The paper book in SQLite: positions, trades, fills at real closes, and the daily equity series.

Spec: design/dost/logic/portfolio-and-risk.md §3, §4 and §6. Paper only: a "fill" is a row
update priced from a public daily close, never an order.

- A trade is queued with `at`; it fills at the close of its fill date (the same day when made
  before 15:30 IST on a trading day, else the next trading day), with a 0.1% cost taken from cash.
- The opening book is the exception: built from a run's forecasts, it fills at that run's own close.
- `catch_up()` fills what is due and appends one equity row per missing trading day, then applies
  the drawdown stop. It is idempotent: a second call with the same prices changes nothing.
- Cash is not stored: it is the start value minus every filled trade's value and cost.

Every function takes a connection and never commits: the caller owns the transaction (and the lock).
"""

from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.data import universe
from app.data.prices import Close
from app.data.universe import IST, MARKET_CLOSE, is_trading_day
from app.domain.models import EquityPoint, PendingTrade, Trade
from app.portfolio import limits, sizing
from app.portfolio.metrics import drawdown_pct
from app.store import ledger

START_VALUE = 1_000_000.0  # ₹10,00,000 of practice money; there is no deposit or withdraw route
COST_RATE = 0.001  # 0.1% of traded value per fill
BENCHMARK = "NSEI"  # key of the NIFTY 50 closes in a closes mapping; its dates are the trading calendar
RECENT_TRADES = 20
KV_STARTED_ON = "portfolio.started_on"
KV_NIFTY_BASE = "portfolio.nifty_base"
KV_DRAWDOWN = "portfolio.drawdown"

Closes = Mapping[str, Sequence[Close]]  # ticker (and BENCHMARK) -> daily closes, oldest first


# ---- pure fill math ---------------------------------------------------------------------------


def fill_date_for(at: datetime) -> date:
    """The close a trade made at `at` fills at: today's before 15:30 IST on a trading day, else the next one."""
    local = at.astimezone(IST)
    d = local.date()
    if is_trading_day(d) and local.time() < MARKET_CLOSE:
        return d
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def fill_qty(to_pct: float, value: float, price: float, held: float) -> int:
    """Whole shares to trade so the holding is `to_pct` of `value` (negative means trim)."""
    return math.floor(to_pct / 100 * value / price) - int(held)


def trade_cost(qty: float, price: float) -> float:
    """The 0.1% cost of trading `qty` shares at `price`."""
    return abs(qty) * price * COST_RATE


def new_avg_price(qty: float, avg: float, bought: float, price: float) -> float:
    """Average price after buying `bought` more shares (trims leave the average unchanged)."""
    return (qty * avg + bought * price) / (qty + bought)


def close_on(closes: Sequence[Close], d: date) -> float | None:
    """The close dated exactly `d`, or None (a fill needs a close that exists)."""
    key = d.isoformat()
    return next((c["close"] for c in closes if c["date"] == key), None)


def close_at_or_before(closes: Sequence[Close], d: date) -> float | None:
    """The latest close on or before `d` (for marking a holding to market), or None."""
    key = d.isoformat()
    found = [c["close"] for c in closes if c["date"] <= key]
    return found[-1] if found else None


# ---- reads ------------------------------------------------------------------------------------


def _kv(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
    return None if row is None else row[0]


def _kv_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO kv(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value)
    )


def started_on(conn: sqlite3.Connection) -> date | None:
    """The first run date the book started on, or None before the first book."""
    raw = _kv(conn, KV_STARTED_ON)
    return None if raw is None else date.fromisoformat(raw)


@dataclass(frozen=True)
class DrawdownState:
    """Whether the −8% stop is on, and the trading date it turned on."""

    active: bool
    since: str | None = None


def drawdown_state(conn: sqlite3.Connection) -> DrawdownState:
    raw = _kv(conn, KV_DRAWDOWN)
    if raw is None:
        return DrawdownState(active=False)
    data = json.loads(raw)
    return DrawdownState(active=bool(data["active"]), since=data.get("since"))


def _set_drawdown(conn: sqlite3.Connection, state: DrawdownState) -> None:
    _kv_set(conn, KV_DRAWDOWN, json.dumps({"active": state.active, "since": state.since}))


def positions(conn: sqlite3.Connection) -> dict[str, tuple[float, float]]:
    """{ticker: (qty, avg_price)} for every filled holding."""
    return {r[0]: (float(r[1]), float(r[2])) for r in conn.execute("SELECT ticker, qty, avg_price FROM positions")}


def cash(conn: sqlite3.Connection) -> float:
    """Start value minus the value of filled adds, plus filled trims, minus every fill's cost."""
    row = conn.execute(
        """SELECT COALESCE(SUM(CASE side WHEN 'add' THEN qty * price ELSE -qty * price END), 0),
                  COALESCE(SUM(qty * price), 0)
           FROM trades WHERE status = 'filled'"""
    ).fetchone()
    return START_VALUE - float(row[0]) - float(row[1]) * COST_RATE


def equity(conn: sqlite3.Connection) -> list[EquityPoint]:
    """The daily equity series, oldest first."""
    rows = conn.execute("SELECT date, value, nifty FROM equity ORDER BY date").fetchall()
    return [EquityPoint(date=r[0], value=float(r[1]), nifty=float(r[2] or 0.0)) for r in rows]


@dataclass(frozen=True)
class QueuedTrade:
    """A trade waiting for its fill close."""

    id: int
    at: datetime
    ticker: str
    side: str
    from_pct: float
    to_pct: float
    reason: str = ""


def queued(conn: sqlite3.Connection) -> list[QueuedTrade]:
    """Trades waiting to fill, oldest first."""
    rows = conn.execute(
        "SELECT id, at, ticker, side, from_pct, to_pct, reason FROM trades WHERE status = 'queued' ORDER BY id"
    ).fetchall()
    return [
        QueuedTrade(r[0], datetime.fromisoformat(r[1]), r[2], r[3], float(r[4]), float(r[5]), r[6] or "") for r in rows
    ]


def pending_trades(conn: sqlite3.Connection) -> list[PendingTrade]:
    """Every trade waiting for its fill close, newest first, with the close it fills at (contract §16 `queued`)."""
    return [
        PendingTrade(
            at=ledger.ist_iso(q.at),
            ticker=q.ticker,
            name=universe.get(q.ticker).name,
            side="add" if q.side == "add" else "trim",
            from_pct=q.from_pct,
            to_pct=q.to_pct,
            fill_date=fill_date_for(q.at).isoformat(),
            reason=q.reason,
        )
        for q in reversed(queued(conn))
    ]


def recent_trades(conn: sqlite3.Connection, last_prices: Mapping[str, float]) -> list[Trade]:
    """The latest filled and queued trades, newest first. A queued trade shows its last close as price."""
    rows = conn.execute(
        """SELECT at, ticker, side, from_pct, to_pct, price, reason, status FROM trades
           WHERE status IN ('filled', 'queued') ORDER BY id DESC LIMIT ?""",
        (RECENT_TRADES,),
    ).fetchall()
    out: list[Trade] = []
    for at, ticker, side, from_pct, to_pct, price, reason, status in rows:
        text = reason or ""
        if status == "queued":
            when = fill_date_for(datetime.fromisoformat(at))
            text = f"{text} Fills at the close on {when.day} {when:%b}.".strip()
            price = last_prices.get(ticker, 0.0)
        out.append(
            Trade(at=at, ticker=ticker, side=side, from_pct=from_pct, to_pct=to_pct, price=round(price, 2), reason=text)
        )
    return out


def effective_weights(conn: sqlite3.Connection, filled: Mapping[str, float]) -> tuple[dict[str, float], float]:
    """Post-trade weights (a queued trade's target replaces the filled weight) and the cash left after them.

    The limit meters and `check_trade` use these, so a breach can never be queued.
    """
    out = dict(filled)
    for q in queued(conn):
        out[q.ticker] = q.to_pct
    out = {t: w for t, w in out.items() if w > 0}
    return out, round(100 - sum(out.values()), 2)


# ---- writes -----------------------------------------------------------------------------------


def start_weight(conn: sqlite3.Connection, ticker: str, current: float) -> float:
    """The weight a newly queued trade for `ticker` moves from: what is filled, never a queued target.

    A new trade replaces any queued one for the stock, so the queued target is not a starting point:
    0 for a stock not held, else the replaced trade's own start, else `current` (the filled weight).
    """
    if ticker not in positions(conn):
        return 0.0
    row = conn.execute(
        "SELECT from_pct FROM trades WHERE status = 'queued' AND ticker = ? ORDER BY id DESC LIMIT 1", (ticker,)
    ).fetchone()
    return current if row is None else float(row[0])


def queue_trade(
    conn: sqlite3.Connection, plan: sizing.PlannedTrade, *, at: datetime, forecast_id: str | None = None
) -> int:
    """Queue one trade, replacing an earlier queued trade for the same stock. Returns its id.

    Callers pass the post-trade weight as `plan.from_pct`; the stored row starts from `start_weight`
    instead, and `side` follows from comparing that with the target, so an add to a stock with a queued
    add is stored as an add and fills (it was once stored as a 3.8 → 3.8 trim that bought nothing).
    """
    from_pct = round(start_weight(conn, plan.ticker, plan.from_pct), 2)
    to_pct = round(plan.to_pct, 2)
    conn.execute("UPDATE trades SET status = 'replaced' WHERE status = 'queued' AND ticker = ?", (plan.ticker,))
    cur = conn.execute(
        """INSERT INTO trades (at, ticker, side, from_pct, to_pct, qty, price, reason, forecast_id, status)
           VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, 'queued')""",
        (
            ledger.ist_iso(at),
            plan.ticker,
            "add" if to_pct > from_pct else "trim",
            from_pct,
            to_pct,
            plan.reason,
            forecast_id,
        ),
    )
    return int(cur.lastrowid or 0)


def _apply_fill(conn: sqlite3.Connection, ticker: str, side: str, qty: int, price: float) -> None:
    """Move `qty` shares in or out of the position (whole shares; the average changes on adds only)."""
    held = positions(conn).get(ticker)
    have, avg = held if held else (0.0, 0.0)
    if side == "add":
        avg = new_avg_price(have, avg, qty, price)
        have += qty
    else:
        have -= qty
    if have <= 0:
        conn.execute("DELETE FROM positions WHERE ticker = ?", (ticker,))
    else:
        conn.execute(
            """INSERT INTO positions (ticker, qty, avg_price) VALUES (?, ?, ?)
               ON CONFLICT(ticker) DO UPDATE SET qty = excluded.qty, avg_price = excluded.avg_price""",
            (ticker, have, avg),
        )


def _record_fill(conn: sqlite3.Connection, trade_id: int, qty: int, price: float) -> None:
    conn.execute("UPDATE trades SET qty = ?, price = ?, status = 'filled' WHERE id = ?", (qty, price, trade_id))


def _value_at(conn: sqlite3.Connection, closes: Closes, d: date) -> float:
    """Cash plus every holding at its latest close on or before `d` (its average price if it has none)."""
    total = cash(conn)
    for ticker, (qty, avg) in positions(conn).items():
        price = close_at_or_before(closes.get(ticker, ()), d)
        total += qty * (price if price is not None else avg)
    return total


def fill_due(conn: sqlite3.Connection, closes: Closes, d: date) -> int:
    """Fill queued trades due on or before `d` at `d`'s close: trims first, so their cash funds the adds.

    A trade whose stock has no close dated `d` waits. Adds never take cash below zero. Returns fills made.
    """
    due = [q for q in queued(conn) if fill_date_for(q.at) <= d and close_on(closes.get(q.ticker, ()), d)]
    value = _value_at(conn, closes, d)
    filled = 0
    for q in sorted(due, key=lambda q: (q.side != "trim", q.id)):
        price = close_on(closes[q.ticker], d) or 0.0
        held = positions(conn).get(q.ticker, (0.0, 0.0))[0]
        delta = fill_qty(q.to_pct, value, price, held)
        if q.side == "add":
            affordable = math.floor(max(cash(conn), 0.0) / (price * (1 + COST_RATE)))
            qty = max(0, min(delta, affordable))
        else:
            qty = min(max(0, -delta), int(held))
        if qty:
            _apply_fill(conn, q.ticker, q.side, qty, price)
        _record_fill(conn, q.id, qty, price)
        filled += 1
    return filled


def _append_equity(conn: sqlite3.Connection, d: date, value: float, nifty: float) -> None:
    conn.execute("INSERT INTO equity (date, value, nifty) VALUES (?, ?, ?)", (d.isoformat(), value, nifty))


def filled_weights(conn: sqlite3.Connection, closes: Closes, d: date) -> dict[str, float]:
    """Filled weights at `d`'s closes, in percent of portfolio value."""
    value = _value_at(conn, closes, d)
    out: dict[str, float] = {}
    for ticker, (qty, avg) in positions(conn).items():
        price = close_at_or_before(closes.get(ticker, ()), d)
        out[ticker] = 100 * qty * (price if price is not None else avg) / value if value > 0 else 0.0
    return out


def _trading_days_between(start: date, end: date) -> int:
    """Trading days after `start` up to and including `end`."""
    days, d = 0, start
    while d < end:
        d += timedelta(days=1)
        days += is_trading_day(d)
    return days


def _apply_drawdown_rule(conn: sqlite3.Connection, closes: Closes, d: date) -> None:
    """§6: at −8% from the peak, queue trims that halve every holding and pause adds; release later."""
    values = [p.value for p in equity(conn)]
    dd = drawdown_pct(values, START_VALUE)
    state = drawdown_state(conn)
    if limits.drawdown_triggers(dd, state.active):
        at = datetime.combine(d, MARKET_CLOSE, tzinfo=IST)
        for plan in limits.halve_book(filled_weights(conn, closes, d)):
            queue_trade(conn, plan, at=at)
        _set_drawdown(conn, DrawdownState(active=True, since=d.isoformat()))
    elif (
        state.active
        and state.since is not None
        and limits.drawdown_releases(dd, _trading_days_between(date.fromisoformat(state.since), d))
    ):
        _set_drawdown(conn, DrawdownState(active=False))


def catch_up(conn: sqlite3.Connection, closes: Closes, *, today: date) -> int:
    """Fill what is due and append one equity row per trading day with a NIFTY close after the last row.

    Runs on every `GET /api/portfolio` (there is no scheduler). Idempotent. Without prices it does
    nothing, so the last equity row stays. Returns the number of equity rows added.
    """
    start = started_on(conn)
    nifty_base = _kv(conn, KV_NIFTY_BASE)
    if start is None or nifty_base is None:
        return 0
    series = equity(conn)
    last = series[-1].date if series else ""
    days = [
        date.fromisoformat(c["date"])
        for c in closes.get(BENCHMARK, ())
        if last < c["date"] <= today.isoformat() and c["date"] >= start.isoformat()
    ]
    for d in days:
        fill_due(conn, closes, d)
        nifty = close_on(closes[BENCHMARK], d) or 0.0
        _append_equity(conn, d, _value_at(conn, closes, d), START_VALUE * nifty / float(nifty_base))
        _apply_drawdown_rule(conn, closes, d)
    return len(days)


@dataclass(frozen=True)
class RunBase:
    """What the opening book needs from a run: its base date, closes and the NIFTY close that day."""

    base_date: date
    committed_at: datetime
    nifty_base_close: float
    base_closes: dict[str, float]


def run_base(conn: sqlite3.Connection, run_id: int) -> RunBase | None:
    """The base date and closes a full run's version-1 forecasts were made against, or None."""
    rows = conn.execute(
        """SELECT ticker, base_close, base_date, nifty_base_close, committed_at
           FROM forecast_versions WHERE run_id = ? AND version = 1 ORDER BY ticker""",
        (run_id,),
    ).fetchall()
    if not rows or rows[0][2] is None or not rows[0][3]:
        return None
    return RunBase(
        base_date=date.fromisoformat(rows[0][2]),
        committed_at=datetime.fromisoformat(rows[0][4]),
        nifty_base_close=float(rows[0][3]),
        base_closes={r[0]: float(r[1]) for r in rows if r[1]},
    )


def _open_book(conn: sqlite3.Connection, base: RunBase, target: Mapping[str, float]) -> list[sizing.PlannedTrade]:
    """The first book: fill every target weight at the run's own close and write the first equity row."""
    plans: list[sizing.PlannedTrade] = []
    for ticker, weight in sorted(target.items(), key=lambda kv: (-kv[1], kv[0])):
        price = base.base_closes.get(ticker)
        if not price:
            continue
        plan = sizing.PlannedTrade(ticker, 0.0, weight, "Opening book: sized from the published chance.")
        trade_id = queue_trade(conn, plan, at=base.committed_at)
        qty = max(0, fill_qty(weight, START_VALUE, price, 0))
        if qty:
            _apply_fill(conn, ticker, "add", qty, price)
        _record_fill(conn, trade_id, qty, price)
        plans.append(plan)
    _kv_set(conn, KV_STARTED_ON, base.base_date.isoformat())
    _kv_set(conn, KV_NIFTY_BASE, repr(base.nifty_base_close))
    value = cash(conn) + sum(qty * base.base_closes[t] for t, (qty, _) in positions(conn).items())
    _append_equity(conn, base.base_date, value, START_VALUE)
    return plans


def rebuild_book(conn: sqlite3.Connection, run_id: int, closes: Closes, *, now: datetime) -> list[sizing.PlannedTrade]:
    """After a full run commits: the opening book on the first run, else a queued rebalance (§3).

    Trims come before adds, changes under 1 point are skipped, and with the drawdown stop on no adds
    are planned. Call `catch_up` first so the weights are current. Returns the trades made or queued.
    """
    forecasts = ledger.current_forecasts(conn, run_id)
    target = sizing.target_book(sizing.Candidate(f.ticker, f.sector, f.p_yes) for f in forecasts)
    if started_on(conn) is None:
        base = run_base(conn, run_id)
        return [] if base is None else _open_book(conn, base, target)
    current, _ = effective_weights(conn, filled_weights(conn, closes, now.astimezone(IST).date()))
    plans = sizing.plan_rebalance(current, target, buys_allowed=not drawdown_state(conn).active)
    for plan in plans:
        queue_trade(conn, plan, at=now)
    return plans
