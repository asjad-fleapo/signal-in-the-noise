"""The three hard limits: position 10%, sector 30%, drawdown stop −8% from the peak.

Spec: design/dost/logic/portfolio-and-risk.md §2 and §6. Pure functions over weights (percent of
portfolio value, filled plus queued, so a breach can never be queued). The server refuses a trade
that breaks a limit and says the most it would allow; it never clamps silently.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from app.data import universe
from app.domain.models import Limit
from app.portfolio.sizing import CASH_FLOOR_PCT, MAX_HOLDINGS, PlannedTrade

POSITION_LIMIT_PCT = 10.0
POSITION_NEAR_PCT = 9.0  # "close to limit" from here
SECTOR_LIMIT_PCT = 30.0
SECTOR_NEAR_PCT = 27.0
DRAWDOWN_STOP_PCT = -8.0  # at or below this the stop turns on
DRAWDOWN_NEAR_PCT = -6.0
DRAWDOWN_RELEASE_PCT = -6.0  # the stop turns off above this ...
DRAWDOWN_RELEASE_DAYS = 5  # ... once at least this many trading days have passed
DRAWDOWN_REASON = "Drawdown stop −8%"
_EPS = 1e-9  # float slack when comparing rounded weights

State = Literal["ok", "near", "breach"]
RefusalCode = Literal["limit_position", "limit_sector", "drawdown_stop"]


def pct(value: float) -> str:
    """A weight for a sentence: one decimal, no trailing zero ("3%", "7.5%")."""
    return f"{round(value, 1):g}%"


@dataclass(frozen=True)
class Refusal:
    """Why a paper trade is refused: the contract code, a plain sentence, and the most allowed instead."""

    code: RefusalCode
    detail: str
    max_allowed_pct: float


def sector_weights(weights: Mapping[str, float]) -> dict[str, float]:
    """{sector: summed weight} for the held tickers."""
    out: dict[str, float] = {}
    for ticker, weight in weights.items():
        sector = universe.get(ticker).sector
        out[sector] = out.get(sector, 0.0) + weight
    return out


def check_trade(
    ticker: str,
    target_pct: float,
    *,
    weights: Mapping[str, float],
    cash_pct: float,
    drawdown_active: bool,
) -> Refusal | None:
    """None when moving `ticker` to `target_pct` keeps every limit (§2), else the refusal.

    A trim is always allowed, so nothing here can block de-risking. `weights` are the post-trade
    weights of every holding (filled plus queued) and `cash_pct` the cash left after them.
    """
    current = weights.get(ticker, 0.0)
    if target_pct <= current + _EPS:
        return None
    stock = universe.get(ticker)
    if drawdown_active:
        detail = (
            f"The −8% drawdown stop is on, so new adds are paused. {stock.name} can stay at {pct(current)} or go lower."
        )
        return Refusal("drawdown_stop", detail, round(current, 1))
    if current == 0 and sum(1 for w in weights.values() if w > 0) >= MAX_HOLDINGS:
        detail = (
            f"The practice book already holds {MAX_HOLDINGS} stocks, the most it allows, "
            f"so {stock.name} cannot be added."
        )
        return Refusal("limit_position", detail, 0.0)
    sector_now = sector_weights(weights).get(stock.sector, 0.0)
    bounds = {
        "position": POSITION_LIMIT_PCT,
        "sector": SECTOR_LIMIT_PCT - (sector_now - current),
        "cash": current + cash_pct - CASH_FLOOR_PCT,
    }
    binding = min(bounds, key=lambda k: bounds[k])
    max_allowed = round(max(current, bounds[binding]), 1)
    if target_pct <= max_allowed + _EPS:
        return None
    if binding == "sector":
        detail = (
            f"{stock.sector} is at {pct(sector_now)} of the {pct(SECTOR_LIMIT_PCT)} limit, so the most we can add to "
            f"{stock.name} is {pct(max_allowed - current)} (up to {pct(max_allowed)})."
        )
        return Refusal("limit_sector", detail, max_allowed)
    if binding == "cash":
        detail = (
            f"At least {pct(CASH_FLOOR_PCT)} of practice money stays in cash and {pct(cash_pct)} is in cash now, "
            f"so {stock.name} can go up to {pct(max_allowed)}."
        )
    else:
        detail = (
            f"One stock can be at most {pct(POSITION_LIMIT_PCT)} of practice money, "
            f"so {stock.name} can go up to {pct(max_allowed)}."
        )
    return Refusal("limit_position", detail, max_allowed)


def _state(value: float, near: float, limit: float) -> State:
    """ok / near / breach for a weight meter: breach strictly above the limit."""
    if value > limit + _EPS:
        return "breach"
    return "near" if value >= near - _EPS else "ok"


def limits_view(weights: Mapping[str, float], *, drawdown_pct: float, drawdown_active: bool, day: int) -> list[Limit]:
    """The three meters in contract order (position, sector, drawdown), with plain-sentence details.

    `label` and `detail` double as screen-reader text, and `state` is a word, so no meter relies on colour.
    """
    held = {t: w for t, w in weights.items() if w > 0}
    if held:
        top = max(held, key=lambda t: (held[t], t))
        top_w = round(held[top], 1)
        pos_detail = f"{universe.get(top).name} is the largest holding at {pct(top_w)} of the 10% limit."
        sectors = sector_weights(held)
        top_sector = max(sectors, key=lambda s: (sectors[s], s))
        sec_w = round(sectors[top_sector], 1)
        sec_detail = f"{top_sector} is the biggest sector at {pct(sec_w)} of the 30% limit."
    else:
        top_w = sec_w = 0.0
        pos_detail = sec_detail = "No paper holdings yet."
    dd = round(drawdown_pct, 1)
    if dd >= 0:
        dd_detail = f"Day {day}: practice money is at its highest point so far. The stop is at −8%."
    else:
        dd_detail = f"Day {day}: practice money is {pct(-dd)} below its highest point. The stop is at −8%."
    if drawdown_active:
        dd_state: State = "breach"
        dd_detail += " The stop is on: new adds are paused."
    elif dd <= DRAWDOWN_STOP_PCT + _EPS:
        dd_state = "breach"
    else:
        dd_state = "near" if dd <= DRAWDOWN_NEAR_PCT + _EPS else "ok"
    return [
        Limit(
            key="position",
            label="Largest single stock",
            current=top_w,
            limit=POSITION_LIMIT_PCT,
            detail=pos_detail,
            state=_state(top_w, POSITION_NEAR_PCT, POSITION_LIMIT_PCT),
        ),
        Limit(
            key="sector",
            label="Biggest sector",
            current=sec_w,
            limit=SECTOR_LIMIT_PCT,
            detail=sec_detail,
            state=_state(sec_w, SECTOR_NEAR_PCT, SECTOR_LIMIT_PCT),
        ),
        Limit(
            key="drawdown",
            label="Dip from the highest point",
            current=dd,
            limit=DRAWDOWN_STOP_PCT,
            detail=dd_detail,
            state=dd_state,
        ),
    ]


def drawdown_triggers(drawdown_pct: float, active: bool) -> bool:
    """True when the stop should turn on now: the dip reached −8% and it is not already on."""
    return not active and drawdown_pct <= DRAWDOWN_STOP_PCT + _EPS


def drawdown_releases(drawdown_pct: float, trading_days_active: int) -> bool:
    """True when an active stop may turn off: the dip is back above −6% after at least 5 trading days."""
    return drawdown_pct > DRAWDOWN_RELEASE_PCT and trading_days_active >= DRAWDOWN_RELEASE_DAYS


def halve_book(weights: Mapping[str, float]) -> list[PlannedTrade]:
    """The de-risk rule (§6): halve every holding. From any invested level this leaves cash ≥ 55%."""
    return [
        PlannedTrade(ticker, weight, round(weight / 2, 1), DRAWDOWN_REASON)
        for ticker, weight in sorted(weights.items())
        if weight > 0
    ]
