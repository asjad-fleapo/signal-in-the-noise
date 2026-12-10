"""Live metrics from the daily equity series, and the `Portfolio` the API returns.

Spec: design/dost/logic/portfolio-and-risk.md §5. Pure functions. Sharpe is null until 20 daily
returns exist: a live Sharpe from fewer days is never shown. The drawdown peak is the highest
equity value ever recorded and is never reset. Money is whole rupees at the API edge, and the
holding weights plus cash always add up to 100%.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.data import universe
from app.domain.models import EquityPoint, Holding, Limit, PendingTrade, Portfolio, SectorWeight, Trade

TRADING_DAYS_PER_YEAR = 252
RISK_FREE_RATE = 0.065  # a year, the Indian T-bill rate used for the excess return
SHARPE_MIN_RETURNS = 20  # README rule 1: no live Sharpe before 20 trading days


def daily_returns(values: Sequence[float]) -> list[float]:
    """Day-on-day fractional returns of an equity series (one fewer than the values)."""
    return [b / a - 1 for a, b in zip(values, values[1:], strict=False) if a > 0]


def sharpe(values: Sequence[float]) -> float | None:
    """Annualised Sharpe of the daily excess returns, or None with fewer than 20 returns (or no spread)."""
    returns = daily_returns(values)
    if len(returns) < SHARPE_MIN_RETURNS:
        return None
    excess = [r - RISK_FREE_RATE / TRADING_DAYS_PER_YEAR for r in returns]
    spread = statistics.stdev(excess)
    if spread == 0:
        return None
    return round(float(statistics.fmean(excess) / spread * TRADING_DAYS_PER_YEAR**0.5), 2)


def sharpe_ready_in_days(values: Sequence[float]) -> int:
    """Trading days still needed before Sharpe is shown (0 once 20 daily returns exist)."""
    return max(0, SHARPE_MIN_RETURNS - len(daily_returns(values)))


def peak(values: Sequence[float], start_value: float) -> float:
    """The highest value ever recorded (the start value before any equity row)."""
    return max(values, default=start_value)


def drawdown_pct(values: Sequence[float], start_value: float) -> float:
    """Current dip from the all-time peak in percent (0 or negative), one decimal."""
    if not values:
        return 0.0
    return round(100 * (values[-1] / peak(values, start_value) - 1), 1)


def max_drawdown_pct(values: Sequence[float]) -> float:
    """The deepest dip from a running peak in percent (0 or negative), one decimal."""
    worst, top = 0.0, 0.0
    for v in values:
        top = max(top, v)
        worst = min(worst, v / top - 1)
    return round(100 * worst, 1)


def weights(position_values: Mapping[str, float], total: float) -> tuple[dict[str, float], float]:
    """Holding weights (2 decimals) and cash as the remainder, so weights + cash is exactly 100."""
    if total <= 0:
        return dict.fromkeys(position_values, 0.0), 100.0
    out = {t: round(100 * v / total, 2) for t, v in position_values.items()}
    return out, round(100 - sum(out.values()), 2)


def _by_weight(item: tuple[str, float]) -> tuple[float, str]:
    return (-item[1], item[0])


@dataclass(frozen=True)
class HeldStock:
    """One filled position marked at its last close, with the stock's current published chance."""

    ticker: str
    qty: float
    avg_price: float
    last_price: float
    p_yes: int


def build_portfolio(
    *,
    started_on: str,
    start_value: float,
    cash: float,
    held: Sequence[HeldStock],
    equity: Sequence[EquityPoint],
    trades: Sequence[Trade],
    limits: list[Limit],
    drawdown: float,
    queued: Sequence[PendingTrade] = (),
) -> Portfolio:
    """Assemble the live `Portfolio` (contract §16) from the book, its equity series and the limit meters."""
    values = [p.value for p in equity]
    position_values = {h.ticker: h.qty * h.last_price for h in held}
    value = cash + sum(position_values.values())
    weight, cash_pct = weights(position_values, value)
    holdings = sorted(
        (
            Holding(
                ticker=h.ticker,
                name=universe.get(h.ticker).name,
                sector=universe.get(h.ticker).sector,
                weight_pct=weight[h.ticker],
                value=round(position_values[h.ticker]),
                qty=h.qty,
                avg_price=round(h.avg_price, 2),
                last_price=round(h.last_price, 2),
                pnl_pct=round(100 * (h.last_price / h.avg_price - 1), 2) if h.avg_price > 0 else 0.0,
                p_yes=h.p_yes,
            )
            for h in held
        ),
        key=lambda h: (-h.weight_pct, h.ticker),
    )
    sectors: dict[str, float] = {}
    for h in holdings:
        sectors[h.sector] = sectors.get(h.sector, 0.0) + h.weight_pct
    nifty_now = equity[-1].nifty if equity else start_value
    return Portfolio(
        started_on=started_on,
        day=len(equity),
        start_value=round(start_value),
        value=round(value),
        change_pct=round(100 * (value / start_value - 1), 2),
        nifty_change_pct=round(100 * (nifty_now / start_value - 1), 2),
        cash_pct=cash_pct,
        sharpe=sharpe(values),
        sharpe_ready_in_days=sharpe_ready_in_days(values),
        drawdown_pct=drawdown,
        peak_value=round(max(peak(values, start_value), value)),  # today's mark can sit above the last close row
        limits=limits,
        holdings=holdings,
        sectors=[SectorWeight(name=n, weight_pct=round(w, 2)) for n, w in sorted(sectors.items(), key=_by_weight)],
        equity=[EquityPoint(date=p.date, value=round(p.value), nifty=round(p.nifty)) for p in equity],
        trades=list(trades),
        queued=list(queued),
    )
