"""app/forecast/calibrate.py: shrink, clamp, band, publish, and reading the backtest file."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.forecast.calibrate import (
    K_DEFAULT,
    Shrink,
    band,
    bucket_for,
    clamp,
    disagreement,
    load_shrink,
    publish,
    read_backtest,
    shrink,
    shrink_from,
)

DESIGN_K = Shrink(k_hi=0.62, k_lo=0.93)


@pytest.mark.parametrize(
    ("p_raw", "expected"),
    [
        (69, 61.78),  # HDFCBANK v1
        (56, 53.72),  # HDFCBANK v2
        (40, 40.7),  # ASIANPAINT, below 50 uses k_lo
        (50, 50.0),  # 50 uses k_hi but moves nowhere
        (0, 3.5),
        (100, 81.0),
    ],
)
def test_shrink_uses_the_slope_for_its_side(p_raw: int, expected: float) -> None:
    assert shrink(p_raw, DESIGN_K.k_hi, DESIGN_K.k_lo) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("p", "evidence", "d", "expected"),
    [
        (70.0, 2, 0, 55),  # E < 3: thin evidence pins to [45, 55]
        (30.0, 2, 0, 45),
        (52.0, 2, 30, 52),
        (90.0, 3, 0, 75),  # E = 3 is out of the thin range: default [35, 75]
        (90.0, 8, 10, 85),  # E >= 8 and D <= 10: wide [25, 85]
        (10.0, 8, 10, 25),
        (90.0, 8, 11, 75),  # D just over 10: back to default
        (90.0, 7, 0, 75),  # E just under 8: back to default
        (20.0, 5, 14, 35),
        (61.78, 6, 14, 61.78),  # inside the range: untouched
    ],
)
def test_clamp_ranges_by_evidence_and_agreement(p: float, evidence: int, d: int, expected: float) -> None:
    assert clamp(p, evidence, d) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("p_yes", "d", "evidence", "expected"),
    [
        (62, 14, 6, (55, 68)),  # h = 2 + 3.5 + 1 = 6.5
        (54, 14, 7, (47, 60)),
        (50, 0, 8, (46, 54)),  # h = 2.5 → raised to the 4.0 floor
        (50, 0, 3, (46, 54)),  # h = 4.0 exactly (E < 4 → e_term 2)
        (50, 60, 2, (35, 65)),  # h = 19 → capped at 15
        (50, 15, 4, (43, 56)),  # one side missing: D = 15, h = 6.75
        (3, 40, 2, (1, 17)),  # never below 1
        (97, 40, 2, (83, 99)),  # never above 99
    ],
)
def test_band_from_disagreement_and_evidence(p_yes: int, d: int, evidence: int, expected: tuple[int, int]) -> None:
    assert band(p_yes, d, evidence) == expected


@pytest.mark.parametrize(
    ("bull", "bear", "expected"),
    [(76, 62, 14), (49, 63, 14), (50, 50, 0), (None, 60, 15), (60, None, 15), (None, None, 15)],
)
def test_disagreement(bull: int | None, bear: int | None, expected: int) -> None:
    assert disagreement(bull, bear) == expected


@pytest.mark.parametrize(
    ("p_raw", "bull", "bear", "evidence", "p_yes", "band_", "d"),
    [
        (69, 76, 62, 6, 62, (55, 68), 14),  # HDFCBANK v1
        (56, 63, 49, 7, 54, (47, 60), 14),  # HDFCBANK v2, after the RBI hike
        (40, 45, 35, 5, 41, (35, 46), 10),  # ASIANPAINT
        (64, 70, 58, 5, 59, (53, 65), 12),  # ICICIBANK v1
        (55, 60, 50, 5, 53, (47, 58), 10),  # ICICIBANK v2
        (63, None, 60, 5, 58, (51, 64), 15),  # RELIANCE v1, one side missing
        (61, 66, 56, 5, 57, (51, 62), 10),  # RELIANCE v2
        (47, 50, 44, 5, 47, (42, 51), 6),  # TCS v1
        (49, 52, 46, 5, 49, (44, 53), 6),  # TCS v2
        (68, 72, 64, 5, 61, (56, 66), 8),  # BHARTIARTL
    ],
)
def test_publish_reproduces_the_worked_examples(
    p_raw: int,
    bull: int | None,
    bear: int | None,
    evidence: int,
    p_yes: int,
    band_: tuple[int, int],
    d: int,
) -> None:
    out = publish(p_raw, bull, bear, evidence, DESIGN_K)
    assert (out.p_yes, out.band, out.disagreement) == (p_yes, band_, d)


@pytest.mark.parametrize("k", [Shrink(1.0, 1.0), DESIGN_K, Shrink(0.4, 0.4)])
def test_publish_is_always_an_integer_1_to_99_inside_its_band(k: Shrink) -> None:
    for p_raw in range(101):
        for evidence in (0, 3, 8, 20):
            for bull, bear in ((50, 50), (90, 10), (None, None)):
                out = publish(p_raw, bull, bear, evidence, k)
                assert isinstance(out.p_yes, int)
                assert 1 <= out.band[0] <= out.p_yes <= out.band[1] <= 99


@pytest.mark.parametrize(
    ("p_raw", "bull", "bear", "evidence"),
    [(-1, 50, 50, 5), (101, 50, 50, 5), (60, 101, 50, 5), (60, 50, -5, 5), (60, 50, 50, -1)],
)
def test_publish_rejects_out_of_range_inputs(p_raw: int, bull: int, bear: int, evidence: int) -> None:
    with pytest.raises(ValueError, match="must be"):
        publish(p_raw, bull, bear, evidence, DESIGN_K)


def _write(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_load_shrink_defaults_without_a_backtest(tmp_path: Path) -> None:
    assert load_shrink(tmp_path / "missing.json") == Shrink(K_DEFAULT, K_DEFAULT)


def test_load_shrink_reads_the_fitted_slopes(tmp_path: Path) -> None:
    path = _write(tmp_path / "bt.json", {"shrink": {"k_hi": 0.62, "k_lo": 0.93}})
    assert load_shrink(path) == DESIGN_K


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"k_hi": 1.7, "k_lo": 0.1}, Shrink(1.0, 0.4)),  # bounded to [0.4, 1.0]
        ({"k_hi": "0.7", "k_lo": True}, Shrink(K_DEFAULT, K_DEFAULT)),  # wrong types fall back
        ({"k_hi": 0.8}, Shrink(0.8, K_DEFAULT)),  # missing key falls back
        ({"k_hi": float("nan"), "k_lo": 1}, Shrink(K_DEFAULT, 1.0)),
        ("not a dict", Shrink()),
    ],
)
def test_shrink_from_bounds_and_defaults(raw: Any, expected: Shrink) -> None:
    assert shrink_from({"shrink": raw}) == expected


def test_shrink_from_none_is_the_default() -> None:
    assert shrink_from(None) == Shrink()


def test_read_backtest_tolerates_bad_files(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert read_backtest(broken) is None
    assert "unreadable" in caplog.text
    assert read_backtest(_write(tmp_path / "list.json", [1, 2])) is None
    assert read_backtest(_write(tmp_path / "ok.json", {"shrink": {}})) == {"shrink": {}}


BACKTEST: dict[str, Any] = {
    "calibration": {
        "buckets": [
            {"lo": 0, "hi": 40, "said_mid": 35, "happened_pct": 38.0, "n": 12},
            {"lo": 55, "hi": 60, "said_mid": 57, "happened_pct": 55.0, "n": 190},
            {"lo": 60, "hi": 65, "said_mid": 62, "happened_pct": 58.0, "n": 212},
            {"lo": 70, "hi": None, "said_mid": 73, "happened_pct": 63.0, "n": 40},
            "junk",
            {"lo": "x", "hi": 99},
        ]
    }
}


@pytest.mark.parametrize(
    ("p_yes", "bucket", "n"),
    [(62, "60–65", 212), (60, "60–65", 212), (59, "55–60", 190), (88, "70+", 40), (12, "0–40", 12)],
)
def test_bucket_for_finds_the_backtest_bucket(p_yes: int, bucket: str, n: int) -> None:
    note = bucket_for(p_yes, BACKTEST)
    assert note is not None
    assert (note["bucket"], note["n"]) == (bucket, n)


def test_bucket_for_returns_the_full_note() -> None:
    assert bucket_for(62, BACKTEST) == {"bucket": "60–65", "said_mid": 62, "happened_pct": 58.0, "n": 212}


@pytest.mark.parametrize("backtest", [None, {}, {"calibration": []}, {"calibration": {"buckets": "x"}}])
def test_bucket_for_without_a_backtest_is_none(backtest: Any) -> None:
    assert bucket_for(62, backtest) is None


def test_bucket_for_gap_is_none() -> None:
    assert bucket_for(66, BACKTEST) is None
