"""From the Judge's raw number to the published chance: shrink, clamp, band (spec §2).

    shrink(p_raw)  = 50 + k · (p_raw − 50)        k = k_hi if p_raw ≥ 50 else k_lo
    clamp(p, E, D) = p limited to [45, 55] if E < 3,
                                  [25, 85] if E ≥ 8 and D ≤ 10,
                                  [35, 75] otherwise
    band(p_yes)    = [max(1, ⌊p_yes − h⌋), min(99, ⌊p_yes + h⌋)]
                     h = clip(2 + 0.25·D + e_term, 4, 15),  e_term = 2 if E < 4, 1 if E < 8, else 0.5
    p_yes          = int(round(clamp(shrink(p_raw), E, D)))

D = |p_bull − p_bear| (15 when a side is missing); E = distinct receipts cited.
Everything here is pure except `load_shrink` / `read_backtest`, which read the
committed backtest file. The probability is rounded once, in `publish`, so no
float chance leaves this module.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

log = logging.getLogger(__name__)

BACKTEST_PATH = Path(__file__).resolve().parents[1] / "store" / "backtest.json"
K_MIN, K_MAX = 0.4, 1.0  # never trust a fitted slope outside this range
K_DEFAULT = 0.6  # used when no backtest has been run yet
D_MISSING = 15  # disagreement assumed when the bull or bear side is missing
P_MIN, P_MAX = 1, 99  # the published chance is an integer in this range


@dataclass(frozen=True)
class Shrink:
    """Slopes toward 50: `k_hi` for raw numbers at or above 50, `k_lo` below."""

    k_hi: float = K_DEFAULT
    k_lo: float = K_DEFAULT


@dataclass(frozen=True)
class Published:
    """What gets written to the ledger: the integer chance, its band and the disagreement used."""

    p_yes: int
    band: tuple[int, int]
    disagreement: int


class CalibrationNoteDict(TypedDict):
    """`Research.calibration_note`: the backtest bucket holding a published chance."""

    bucket: str
    said_mid: int
    happened_pct: float
    n: int


def _check_pct(name: str, value: int) -> None:
    if not 0 <= value <= 100:
        raise ValueError(f"{name} must be 0-100, got {value}")


def shrink(p_raw: int, k_hi: float, k_lo: float) -> float:
    """Pull the raw chance toward 50: `50 + k · (p_raw − 50)`, k = k_hi at or above 50, else k_lo."""
    k = k_hi if p_raw >= 50 else k_lo
    return 50 + k * (p_raw - 50)


def clamp(p: float, evidence: int, disagreement: int) -> float:
    """Keep `p` near 50 unless evidence is plentiful and the agents agree (see the module docstring)."""
    if evidence < 3:
        lo, hi = 45, 55  # thin evidence: stay near the base rate
    elif evidence >= 8 and disagreement <= 10:
        lo, hi = 25, 85  # many receipts and the team agrees
    else:
        lo, hi = 35, 75
    return min(max(p, lo), hi)


def band(p_yes: int, disagreement: int, evidence: int) -> tuple[int, int]:
    """Range around `p_yes`: half-width `clip(2 + 0.25·D + e_term, 4, 15)`, floored, kept inside 1-99."""
    e_term = 2.0 if evidence < 4 else (1.0 if evidence < 8 else 0.5)
    half = min(max(2.0 + 0.25 * disagreement + e_term, 4.0), 15.0)
    return max(P_MIN, math.floor(p_yes - half)), min(P_MAX, math.floor(p_yes + half))


def disagreement(p_bull: int | None, p_bear: int | None) -> int:
    """D = |p_bull − p_bear|, or 15 when either side did not speak."""
    if p_bull is None or p_bear is None:
        return D_MISSING
    return abs(p_bull - p_bear)


def publish(p_raw: int, p_bull: int | None, p_bear: int | None, evidence: int, k: Shrink) -> Published:
    """The published chance: `int(round(clamp(shrink(p_raw), E, D)))` with its band. The only rounding."""
    _check_pct("p_raw", p_raw)
    for name, side in (("p_bull", p_bull), ("p_bear", p_bear)):
        if side is not None:
            _check_pct(name, side)
    if evidence < 0:
        raise ValueError(f"evidence count must be >= 0, got {evidence}")
    d = disagreement(p_bull, p_bear)
    p_yes = int(round(clamp(shrink(p_raw, k.k_hi, k.k_lo), evidence, d)))
    return Published(p_yes=p_yes, band=band(p_yes, d, evidence), disagreement=d)


def read_backtest(path: Path = BACKTEST_PATH) -> dict[str, Any] | None:
    """The committed backtest output, or None if it is missing or unreadable (logged)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        log.warning("backtest file %s is unreadable; using defaults", path)
        return None
    return data if isinstance(data, dict) else None


def _bounded_k(raw: object) -> float:
    if isinstance(raw, bool) or not isinstance(raw, int | float) or not math.isfinite(raw):
        return K_DEFAULT
    return min(max(float(raw), K_MIN), K_MAX)


def shrink_from(backtest: Mapping[str, Any] | None) -> Shrink:
    """`shrink.{k_hi,k_lo}` from a backtest dict, each bounded to [0.4, 1.0]; 0.6 for anything missing."""
    section = backtest.get("shrink") if backtest else None
    if not isinstance(section, Mapping):
        return Shrink()
    return Shrink(k_hi=_bounded_k(section.get("k_hi")), k_lo=_bounded_k(section.get("k_lo")))


def load_shrink(path: Path = BACKTEST_PATH) -> Shrink:
    """Slopes from `app/store/backtest.json`; k_hi = k_lo = 0.6 when the file is missing."""
    return shrink_from(read_backtest(path))


def _bucket_label(lo: int, hi: int | None) -> str:
    return f"{lo}+" if hi is None else f"{lo}–{hi}"


def bucket_for(p_yes: int, backtest: Mapping[str, Any] | None) -> CalibrationNoteDict | None:
    """The backtest bucket that holds `p_yes` (62 → "60–65"), or None without a backtest or a match."""
    calibration = backtest.get("calibration") if backtest else None
    buckets = calibration.get("buckets") if isinstance(calibration, Mapping) else None
    if not isinstance(buckets, list):
        return None
    for b in buckets:
        if not isinstance(b, Mapping):
            continue
        lo, hi = b.get("lo"), b.get("hi")
        if not isinstance(lo, int) or not (hi is None or isinstance(hi, int)):
            continue
        if lo <= p_yes and (hi is None or p_yes < hi):
            return {
                "bucket": _bucket_label(lo, hi),
                "said_mid": int(b.get("said_mid", 0)),
                "happened_pct": float(b.get("happened_pct", 0.0)),
                "n": int(b.get("n", 0)),
            }
    return None
