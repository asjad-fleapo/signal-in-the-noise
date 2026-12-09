"""app/services/calibration.py: backtest.json → Calibration / Backtest, never a fabricated figure."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.core.errors import ApiError
from app.forecast import calibrate
from app.services import calibration as service
from tests.fixtures.report_card.seed import backtest_dict, write_backtest


@pytest.fixture(autouse=True)
def backtest_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the service at a temp file (absent until a test writes it)."""
    path = tmp_path / "backtest.json"
    monkeypatch.setattr(calibrate, "BACKTEST_PATH", path)
    return path


def _assert_no_backtest() -> pytest.ExceptionInfo[ApiError]:
    with pytest.raises(ApiError) as caught:
        service.get_calibration()
    assert (caught.value.status, caught.value.code) == (404, "no_backtest")
    return caught


def test_missing_file_is_no_backtest() -> None:
    _assert_no_backtest()
    with pytest.raises(ApiError):
        service.get_portfolio_backtest()


def test_reads_the_measured_calibration(backtest_path: Path) -> None:
    write_backtest(backtest_path)
    cal = service.get_calibration()
    assert cal.label == "Backtest"
    assert (cal.n, cal.brier, cal.skill_pct) == (1480, 0.2592, -4)
    assert [b.lo for b in cal.buckets] == [40, 60, 70]
    assert cal.buckets[-1].hi is None
    assert set(cal.caveat) == {"en", "hi"}
    assert set(cal.readout) == {"en", "hi"}
    assert cal.model_dump(by_alias=True)["from"] == "2024-01-02"


def test_reads_the_portfolio_backtest(backtest_path: Path) -> None:
    write_backtest(backtest_path)
    bt = service.get_portfolio_backtest()
    assert bt.label == "Backtest"
    assert (bt.sharpe, bt.max_drawdown_pct) == (-0.59, -8.8)
    assert bt.caveat["hi"]


def test_explicit_path_wins(tmp_path: Path) -> None:
    other = write_backtest(tmp_path / "other.json")
    assert service.get_calibration(other).n == 1480


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("calibration"),
        lambda d: d.__setitem__("calibration", ["not", "a", "dict"]),
        lambda d: d["calibration"].pop("caveat"),
        lambda d: d["calibration"]["caveat"].pop("hi"),
        lambda d: d["calibration"]["readout"].__setitem__("en", ""),
        lambda d: d["calibration"].pop("brier"),
        lambda d: d["calibration"].__setitem__("label", "Live"),
    ],
    ids=["no-section", "not-a-dict", "no-caveat", "no-hindi", "empty-readout", "no-brier", "not-backtest-label"],
)
def test_incomplete_file_is_no_backtest(backtest_path: Path, mutate: Any) -> None:
    data = backtest_dict()
    mutate(data)
    write_backtest(backtest_path, data)
    _assert_no_backtest()


def test_unreadable_file_is_no_backtest(backtest_path: Path) -> None:
    backtest_path.write_text("{not json", encoding="utf-8")
    _assert_no_backtest()


def test_load_returns_the_whole_file(backtest_path: Path) -> None:
    write_backtest(backtest_path)
    assert service.load()["mode"] == "baseline"


def test_committed_backtest_file_is_valid_and_measured() -> None:
    """The file in the repo came from scripts/backtest.py: valid against the contract, labelled, with provenance."""
    committed = Path(__file__).resolve().parents[2] / "app" / "store" / "backtest.json"
    data = service.load(committed)
    assert data["mode"] in ("llm", "baseline")
    assert data["generated_at"]
    assert "git_sha" in data
    assert "model" in data
    cal = service.get_calibration(committed)
    bt = service.get_portfolio_backtest(committed)
    assert cal.label == bt.label == "Backtest"
    assert cal.brier != 0.236  # the design placeholder
    assert bt.sharpe != 1.18
    assert data["mode"] == "llm" or data["shrink"] == {"k_hi": 0.6, "k_lo": 0.6}
