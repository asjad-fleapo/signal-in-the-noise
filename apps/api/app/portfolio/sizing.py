"""Position size from the published chance, the target book after a full run, and de-risking after a shock.

Spec: design/dost/logic/portfolio-and-risk.md §1 and §3. Pure functions: no database, no prices.
Weights are percent of portfolio value. Long only, no leverage, no shorting: a low chance means
"do not hold", never "bet against".
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

FLOOR_P = 52  # below this chance nothing is held
CAP_PCT = 10.0  # the position limit: no stock above 10% of the book
BASE_PCT = 1.5  # size at a coin flip, before the floor removes it
SLOPE_PCT = 0.375  # extra weight per point of chance above 50
SECTOR_CAP_PCT = 30.0  # the sector limit
CASH_FLOOR_PCT = 10.0  # at least this much stays in cash
MIN_TRADE_PCT = 1.0  # smaller weight changes are skipped to save costs
MAX_HOLDINGS = 20


def size(p_yes: int) -> float:
    """Percent of practice money for a stock with this published chance (62 → 6.0, 54 → 3.0, 51 → 0.0)."""
    if p_yes < FLOOR_P:
        return 0.0
    return min(CAP_PCT, math.floor(10 * (BASE_PCT + SLOPE_PCT * (p_yes - 50)) + 0.5) / 10)  # half up: 52 → 2.3


def size_reason(p_yes: int) -> str:
    """The plain sentence that goes with `size(p_yes)` (no advice wording, paper money only)."""
    weight = size(p_yes)
    if weight == 0:
        return f"{p_yes} in 100 is too close to a coin flip, so the rule holds none of it."
    if weight < CAP_PCT:
        return f"{p_yes} in 100 is a modest edge, so a modest size: {weight:g}% of practice money."
    return f"{p_yes} in 100 is a clear edge, but one stock is capped at {CAP_PCT:g}% of practice money."


@dataclass(frozen=True)
class Candidate:
    """One stock the target book can hold: its current forecast and sector."""

    ticker: str
    sector: str
    p_yes: int


@dataclass(frozen=True)
class PlannedTrade:
    """A weight change for one stock: `side` is "add" when `to_pct` is above `from_pct`, else "trim"."""

    ticker: str
    from_pct: float
    to_pct: float
    reason: str

    @property
    def side(self) -> str:
        return "add" if self.to_pct > self.from_pct else "trim"


def target_book(candidates: Iterable[Candidate]) -> dict[str, float]:
    """The weights the rule wants after a full run (§3 step 2): {ticker: weight %}.

    Highest chance first (ticker order breaks ties); each weight is cut to the room left in its
    sector and above the cash floor, skipped below 1 point, and the book stops at 20 holdings.
    """
    book: dict[str, float] = {}
    by_sector: dict[str, float] = {}
    invested = 0.0
    for c in sorted(candidates, key=lambda c: (-c.p_yes, c.ticker)):
        if len(book) >= MAX_HOLDINGS:
            break
        room = min(SECTOR_CAP_PCT - by_sector.get(c.sector, 0.0), 100.0 - CASH_FLOOR_PCT - invested)
        weight = round(min(size(c.p_yes), room), 1)
        if weight < MIN_TRADE_PCT:
            continue
        book[c.ticker] = weight
        by_sector[c.sector] = by_sector.get(c.sector, 0.0) + weight
        invested += weight
    return book


def plan_rebalance(
    current: Mapping[str, float], target: Mapping[str, float], *, buys_allowed: bool = True
) -> list[PlannedTrade]:
    """Trades that move `current` weights to `target` (§3 step 3): changes under 1 point are skipped.

    Trims come first so their cash funds the adds. With the drawdown stop on, `buys_allowed` is
    False and only trims are planned.
    """
    trims: list[PlannedTrade] = []
    adds: list[PlannedTrade] = []
    for ticker in sorted(set(current) | set(target)):
        before, after = current.get(ticker, 0.0), target.get(ticker, 0.0)
        if abs(after - before) < MIN_TRADE_PCT:
            continue
        if after < before:
            trims.append(PlannedTrade(ticker, before, after, "Full-run rebalance: the chance fell or room ran out."))
        elif buys_allowed:
            adds.append(PlannedTrade(ticker, before, after, "Full-run rebalance: sized from the published chance."))
    return trims + adds


@dataclass(frozen=True)
class ShockChange:
    """A held stock whose chance a shock revised from `before` to `after`, and its current weight."""

    ticker: str
    before: int
    after: int
    weight_pct: float


def resize_after_shock(changes: Sequence[ShockChange], label: str) -> list[PlannedTrade]:
    """Trims after a shock (§3): a lower size scales the holding down; a higher size never adds.

    Good news waits for the next full run, so a planted "good news" item can never add anything.
    A cut under 1 point is skipped. `label` names the shock in each trade's reason.
    """
    trims: list[PlannedTrade] = []
    for d in changes:
        s_old, s_new = size(d.before), size(d.after)
        if s_old == 0 or s_new >= s_old:
            continue
        target = round(d.weight_pct * s_new / s_old, 1)
        if d.weight_pct - target >= MIN_TRADE_PCT:
            trims.append(PlannedTrade(d.ticker, d.weight_pct, target, f"{label}: chance {d.before} → {d.after}"))
    return trims
