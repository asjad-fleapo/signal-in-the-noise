"""app/forecast/brier.py: Brier score, skill over a coin flip, reliability buckets (hand-computed)."""

from __future__ import annotations

import pytest

from app.forecast.brier import Bucket, brier, reliability, skill_pct


def test_brier_on_a_hand_computed_set() -> None:
    # (0.7-1)² + (0.7-0)² + (0.4-0)² + (0.5-1)² = 0.09 + 0.49 + 0.16 + 0.25 = 0.99 → / 4
    assert brier([(70, 1), (70, 0), (40, 0), (50, 1)]) == pytest.approx(0.2475)


def test_brier_extremes() -> None:
    assert brier([(50, 0), (50, 1)]) == pytest.approx(0.25)
    assert brier([(99, 1), (1, 0)]) == pytest.approx(0.0001)
    assert brier([(1, 1)]) == pytest.approx(0.9801)


def test_brier_is_none_before_anything_resolves() -> None:
    assert brier([]) is None


@pytest.mark.parametrize("bad", [[(101, 1)], [(-1, 0)], [(50, 2)]])
def test_brier_rejects_bad_input(bad: list[tuple[int, int]]) -> None:
    with pytest.raises(ValueError, match="bad scored forecast"):
        brier(bad)


@pytest.mark.parametrize(("score", "skill"), [(0.236, 6), (0.25, 0), (0.0, 100), (0.30, -20)])
def test_skill_pct(score: float, skill: int) -> None:
    assert skill_pct(score) == skill


def test_reliability_buckets_by_edges() -> None:
    scored = [(30, 0), (38, 1), (42, 0), (44, 1), (62, 1), (64, 1), (60, 0), (75, 1), (85, 0)]
    buckets = reliability(scored, min_n=2)
    assert buckets == [
        Bucket(lo=0, hi=40, said_mid=34.0, happened_pct=50.0, n=2, hidden=False),  # open-ended: mean forecast
        Bucket(lo=40, hi=45, said_mid=42.5, happened_pct=50.0, n=2, hidden=False),
        Bucket(lo=60, hi=65, said_mid=62.5, happened_pct=66.7, n=3, hidden=False),
        Bucket(lo=70, hi=None, said_mid=80.0, happened_pct=50.0, n=2, hidden=False),
    ]


def test_reliability_hides_small_buckets_by_default() -> None:
    scored = [(52, 1)] * 20 + [(57, 0)] * 19
    shown = {(b.lo, b.hidden, b.n) for b in reliability(scored)}
    assert shown == {(50, False, 20), (55, True, 19)}


def test_reliability_edge_values_go_up() -> None:
    lows = {b.lo for b in reliability([(40, 0), (45, 0), (70, 0)], min_n=1)}
    assert lows == {40, 45, 70}


def test_reliability_empty() -> None:
    assert reliability([]) == []
