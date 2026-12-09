"""Scoring resolved forecasts: Brier score, skill over a coin flip, reliability buckets (spec §5).

    Brier     = mean over forecasts of (p_yes/100 − outcome)²     always-50 baseline: 0.25
    skill_pct = round(100 · (1 − Brier / 0.25))                   0.236 → 6

Buckets are [0,40) (only if non-empty), [40,45) … [65,70), [70,∞). Each reports
`said_mid` (the midpoint, or the mean forecast for the open-ended buckets),
`happened_pct = 100 · mean(outcome)` and `n`; buckets with n < 20 are flagged
`hidden` so the chart leaves them out and a footnote lists them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

BASELINE = 0.25  # Brier of always saying 50
MIN_N = 20  # buckets smaller than this are too noisy to chart
EDGES: tuple[tuple[int, int | None], ...] = (
    (0, 40),
    (40, 45),
    (45, 50),
    (50, 55),
    (55, 60),
    (60, 65),
    (65, 70),
    (70, None),
)

Scored = tuple[int, int]  # (p_yes 1-99, outcome 0/1)


@dataclass(frozen=True)
class Bucket:
    """One reliability bucket: forecasts with lo ≤ p_yes < hi (hi None = open-ended)."""

    lo: int
    hi: int | None
    said_mid: float
    happened_pct: float
    n: int
    hidden: bool


def _check(scored: Sequence[Scored]) -> None:
    for p_yes, outcome in scored:
        if not 0 <= p_yes <= 100 or outcome not in (0, 1):
            raise ValueError(f"bad scored forecast: p_yes={p_yes}, outcome={outcome}")


def brier(scored: Sequence[Scored]) -> float | None:
    """Mean of (p_yes/100 − outcome)², rounded to 4 dp; None when nothing has resolved."""
    if not scored:
        return None
    _check(scored)
    return round(sum((p / 100 - o) ** 2 for p, o in scored) / len(scored), 4)


def skill_pct(score: float) -> int:
    """Percent better than always saying 50: `round(100 · (1 − Brier / 0.25))`."""
    return round(100 * (1 - score / BASELINE))


def reliability(scored: Sequence[Scored], min_n: int = MIN_N) -> list[Bucket]:
    """Non-empty buckets in order, each flagged hidden when n < min_n."""
    _check(scored)
    out: list[Bucket] = []
    for lo, hi in EDGES:
        members = [(p, o) for p, o in scored if lo <= p and (hi is None or p < hi)]
        if not members:
            continue
        n = len(members)
        open_ended = lo == 0 or hi is None
        mid = sum(p for p, _ in members) / n if open_ended else (lo + (hi or lo)) / 2
        out.append(
            Bucket(
                lo=lo,
                hi=hi,
                said_mid=round(mid, 1),
                happened_pct=round(100 * sum(o for _, o in members) / n, 1),
                n=n,
                hidden=n < min_n,
            )
        )
    return out
