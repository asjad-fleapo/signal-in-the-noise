"""Stress tests on the paper book: a linear factor model, four presets and the de-risk plan.

Spec: design/dost/logic/portfolio-and-risk.md §6-§7 and design/dost/specs/16-what-if.md §5.
Pure functions over typed inputs; nothing here reads the database or the network. Betas come from
`fixtures/portfolio/betas.json`, written once by `scripts/compute_betas.py`, so a request never
fetches prices. A what-if trades nothing: the plan says what the drawdown rule *would* trim.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from statistics import fmean

from app.data.prices import Close
from app.domain.models import StressResult, WeightChange
from app.portfolio.limits import DRAWDOWN_STOP_PCT

BETAS_PATH = Path(__file__).resolve().parents[1] / "store" / "fixtures" / "portfolio" / "betas.json"
DEFAULT_BETA = 1.0  # a stock with no usable history moves with the market
BETA_MIN, BETA_MAX = 0.4, 1.8
BETA_WINDOW = 250  # trading days of daily returns
BETA_MIN_RETURNS = 60  # fewer aligned returns than this and the slope is noise: use DEFAULT_BETA

SPILL = 0.09  # a sector shock moves every other stock by this share of it, scaled by beta
DEFAULT_RATE_SENS = -1.0  # % return per +25 bps repo for a sector missing from the table
REPO_STEP_BPS = 25.0

# Hand-set, judgement-based sensitivities (portfolio-and-risk.md §7 "Default sensitivity tables";
# hackathon shortcut 4: no regression). Percent return per +25 bps of repo rate ...
RATE_SENS: Mapping[str, float] = {
    "Banking": -3.4,
    "Financials": -3.8,
    "Auto": -2.4,
    "Capital goods": -1.9,
    "Power": -1.9,
    "Consumer": -1.6,
    "Metals": -1.6,
    "Cement": -1.6,
    "Energy": -1.2,
    "Telecom": -1.2,
    "FMCG": -0.8,
    "IT": -0.5,
    "Pharma": -0.5,
}
# ... and percent return per +1% rise in USD/INR (a weaker rupee helps exporters).
FX_SENS: Mapping[str, float] = {
    "Auto": -0.15,
    "Metals": 0.10,
    "Energy": 0.10,
    "IT": 0.70,
    "Pharma": 0.40,
}

PLAN_TRIM = 0.4  # the rule trims each position by 40% of its weight ...
PLAN_CASH_TARGET = 30.0  # ... until cash reaches 30% (the last trim may be partial)
WORST_N = 3
_EPS = 1e-9


@dataclass(frozen=True)
class Shocks:
    """One scenario. `usdinr_pct` is the % rise in USD/INR, so "rupee weakens 5%" is +5."""

    nifty_pct: float = 0.0
    repo_bps: float = 0.0
    usdinr_pct: float = 0.0
    sector: Mapping[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, float]:
        """The non-zero terms, flat (`sector.IT` for a sector shock), as `StressResult.shocks`."""
        flat = {"nifty_pct": self.nifty_pct, "repo_bps": self.repo_bps, "usdinr_pct": self.usdinr_pct}
        flat |= {f"sector.{name}": value for name, value in self.sector.items()}
        return {k: v for k, v in flat.items() if v != 0}

    def is_empty(self) -> bool:
        """True when every term is zero (nothing to test)."""
        return not self.as_dict()


@dataclass(frozen=True)
class Position:
    """One holding as the model sees it."""

    ticker: str
    sector: str
    weight_pct: float
    beta: float


@dataclass(frozen=True)
class Preset:
    """A named scenario on the What-if screen. `label` is the technical line; the plain one is in i18n."""

    key: str
    label: str
    shocks: Shocks


PRESETS: tuple[Preset, ...] = (
    Preset("repo_50", "Repo rate +50 bps", Shocks(repo_bps=50)),
    Preset("nifty_10", "Whole market −10%", Shocks(nifty_pct=-10)),
    Preset("it_15", "IT sector −15%", Shocks(sector={"IT": -15})),
    Preset("inr_5", "INR −5% against the dollar", Shocks(usdinr_pct=5)),
)


# ---------- betas ----------


def clip_beta(beta: float) -> float:
    """Clip to [0.4, 1.8]; a non-finite value becomes the default."""
    if not math.isfinite(beta):
        return DEFAULT_BETA
    return min(BETA_MAX, max(BETA_MIN, beta))


def estimate_beta(stock: Sequence[Close], index: Sequence[Close], window: int = BETA_WINDOW) -> float:
    """Slope of the stock's daily returns on the index's (`cov / var`) over the last `window` days.

    Only dates both series have count. Too little history or a flat index gives `DEFAULT_BETA`.
    """
    by_date = {c["date"]: c["close"] for c in stock}
    pairs = [(by_date[c["date"]], c["close"]) for c in sorted(index, key=lambda c: c["date"]) if c["date"] in by_date]
    pairs = pairs[-(window + 1) :]
    rs = [(s1 / s0 - 1, i1 / i0 - 1) for (s0, i0), (s1, i1) in zip(pairs, pairs[1:], strict=False) if s0 and i0]
    if len(rs) < BETA_MIN_RETURNS:
        return DEFAULT_BETA
    ms, mi = fmean(r[0] for r in rs), fmean(r[1] for r in rs)
    var = sum((i - mi) ** 2 for _, i in rs)
    if var <= 0:
        return DEFAULT_BETA
    cov = sum((s - ms) * (i - mi) for s, i in rs)
    return round(clip_beta(cov / var), 2)


def load_betas(path: Path = BETAS_PATH) -> dict[str, float]:
    """Ticker → beta from the precomputed JSON; `{}` (every stock at the default) if it is missing or bad."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))["betas"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        str(t): clip_beta(float(b)) for t, b in raw.items() if isinstance(b, int | float) and not isinstance(b, bool)
    }


def beta_of(ticker: str, betas: Mapping[str, float]) -> float:
    """The stock's beta, or the default when none was computed."""
    return betas.get(ticker, DEFAULT_BETA)


# ---------- the factor model ----------


def stock_return(p: Position, s: Shocks) -> float:
    """Shocked return of one holding in %, the sum of four linear terms (§7)."""
    r = p.beta * s.nifty_pct
    r += RATE_SENS.get(p.sector, DEFAULT_RATE_SENS) * s.repo_bps / REPO_STEP_BPS
    r += FX_SENS.get(p.sector, 0.0) * s.usdinr_pct
    for name, move in s.sector.items():
        r += move if p.sector == name else SPILL * p.beta * move
    return r


def contribution(p: Position, s: Shocks) -> float:
    """What this holding adds to the whole-book move, in % points (cash adds 0)."""
    return p.weight_pct * stock_return(p, s) / 100


def book_return(positions: Sequence[Position], s: Shocks) -> float:
    """Whole-book move in %, unrounded: the sum of the holdings' contributions."""
    return sum(contribution(p, s) for p in positions)


def breaches(move_pct: float, drawdown_pct: float) -> bool:
    """True when the current drawdown plus this move lands at or below the −8% stop."""
    return drawdown_pct + move_pct <= DRAWDOWN_STOP_PCT + _EPS


def worst(positions: Sequence[Position], s: Shocks, n: int = WORST_N) -> list[dict[str, float | str]]:
    """The `n` holdings with the lowest shocked return, with their weight and cost in % points."""
    ranked = sorted(positions, key=lambda p: (stock_return(p, s), -p.weight_pct, p.ticker))[:n]
    return [
        {
            "ticker": p.ticker,
            "pct": round(stock_return(p, s), 2),
            "weight_pct": round(p.weight_pct, 2),
            "cost_pct": round(contribution(p, s), 2),
        }
        for p in ranked
    ]


# ---------- the de-risk plan ----------


def _trim_order(positions: Sequence[Position], s: Shocks) -> list[Position]:
    """Holdings that lose in this scenario, hardest hit first; for a market fall that is highest beta first."""
    losers = [p for p in positions if stock_return(p, s) < 0 and p.weight_pct > 0]
    return sorted(losers, key=lambda p: (stock_return(p, s), -p.beta, -p.weight_pct, p.ticker))


def de_risk_plan(
    positions: Sequence[Position], s: Shocks, *, cash_pct: float, drawdown_pct: float
) -> list[WeightChange]:
    """What the drawdown rule would trim if this scenario happened (specs/16-what-if.md §5.9).

    Walk the losing holdings hardest hit first and trim each by 40% of its weight. Stop once cash is at
    least 30% and the scenario lands inside the stop; the trim that crosses 30% cash is partial. Only
    trims: no weight ever rises. Returns the changed rows in walk order.
    """
    weights = {p.ticker: p.weight_pct for p in positions}
    cash = cash_pct
    plan: list[WeightChange] = []
    for p in _trim_order(positions, s):
        after = [Position(q.ticker, q.sector, weights[q.ticker], q.beta) for q in positions]
        if cash >= PLAN_CASH_TARGET - _EPS and not breaches(round(book_return(after, s), 1), drawdown_pct):
            break
        trim = p.weight_pct * PLAN_TRIM
        if cash < PLAN_CASH_TARGET - _EPS:
            trim = min(trim, math.ceil(round((PLAN_CASH_TARGET - cash) * 10, 6)) / 10)  # to the next 0.1
        to_pct = round(p.weight_pct - trim, 1)
        if to_pct >= p.weight_pct:
            continue
        cash += p.weight_pct - to_pct
        weights[p.ticker] = to_pct
        plan.append(WeightChange(ticker=p.ticker, from_pct=round(p.weight_pct, 2), to_pct=to_pct))
    return plan


def apply_plan(positions: Sequence[Position], plan: Sequence[WeightChange]) -> list[Position]:
    """The holdings with the plan's weights in place."""
    to = {c.ticker: c.to_pct for c in plan}
    return [Position(p.ticker, p.sector, to.get(p.ticker, p.weight_pct), p.beta) for p in positions]


def signed(value: float, places: int = 1) -> str:
    """'+0.6%', '−8.4%' or '0.0%': a sign and a real minus, for sentences."""
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return f"{sign}{abs(value):.{places}f}%"


STOP_TEXT = signed(DRAWDOWN_STOP_PCT, 0)  # "−8%"


def plan_text(
    label: str, move: float, *, cash_pct: float, plan: Sequence[WeightChange] | None, after: float | None
) -> str:
    """One plain sentence for screen readers and Listen. Conditional, third person, never 'sell'."""
    if move == 0:
        return f"{label}: the practice book would not move, so the rule would do nothing."
    verb = "rise" if move > 0 else "fall"
    head = f"{label}: the practice book would {verb} {abs(move):.1f}%"
    if plan is None or after is None:
        return f"{head}, inside the {STOP_TEXT} stop, so the rule would do nothing."
    cash_after = cash_pct + sum(c.from_pct - c.to_pct for c in plan)
    holdings = "holding" if len(plan) == 1 else "holdings"
    return (
        f"{head}, past the {STOP_TEXT} stop. The rule would trim {len(plan)} {holdings}, "
        f"hardest hit first, taking cash from {cash_pct:.0f}% to {cash_after:.0f}%; "
        f"the same scenario would then be {signed(after)}."
    )


def run_stress(
    positions: Sequence[Position], s: Shocks, *, key: str, label: str, cash_pct: float, drawdown_pct: float
) -> StressResult:
    """Score one scenario on the book: the move, the stop check, the worst hit and, on a breach, the plan."""
    move = round(book_return(positions, s), 1)
    breach = breaches(move, drawdown_pct)
    plan: list[WeightChange] | None = None
    after: float | None = None
    if breach:
        plan = de_risk_plan(positions, s, cash_pct=cash_pct, drawdown_pct=drawdown_pct)
        after = round(book_return(apply_plan(positions, plan), s), 1)
    return StressResult(
        key=key,
        label=label,
        shocks=s.as_dict(),
        portfolio_pct=move,
        breaches_stop=breach,
        worst=list(worst(positions, s)),
        plan=plan,
        plan_text=plan_text(label, move, cash_pct=cash_pct, plan=plan, after=after),
        after_plan_pct=after,
    )


def run_presets(positions: Sequence[Position], *, cash_pct: float, drawdown_pct: float) -> list[StressResult]:
    """The four preset scenarios on the book, in screen order."""
    return [
        run_stress(positions, p.shocks, key=p.key, label=p.label, cash_pct=cash_pct, drawdown_pct=drawdown_pct)
        for p in PRESETS
    ]


def custom_label(s: Shocks) -> str:
    """'NIFTY −5%, repo +25 bps, rupee −2%, IT −10%' from the non-zero inputs (specs/16 §5.11)."""

    def num(v: float) -> str:
        text = f"{v:+g}"
        return text.replace("-", "−")

    parts: list[str] = []
    if s.nifty_pct:
        parts.append(f"NIFTY {num(s.nifty_pct)}%")
    if s.repo_bps:
        parts.append(f"repo {num(s.repo_bps)} bps")
    if s.usdinr_pct:
        parts.append(f"rupee {num(-s.usdinr_pct)}%")  # a USD/INR rise is a weaker rupee
    parts += [f"{name} {num(v)}%" for name, v in s.sector.items() if v]
    return ", ".join(parts) or "No change"
