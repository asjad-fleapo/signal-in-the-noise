"""scripts/run_full.py: argument parsing, the measured summary line, exit codes."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app.llm import LLMUnavailable
from app.llm.providers import set_provider
from app.services import runs
from scripts import run_full
from tests.fixtures.runs.desk import DeskFake, go_offline


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> Iterator[DeskFake]:
    go_offline(monkeypatch)
    fake = DeskFake()
    set_provider(fake)
    yield fake
    set_provider(None)
    runs.reset()


def test_parse_tickers() -> None:
    assert run_full.parse_tickers(None) is None
    assert run_full.parse_tickers(" hdfcbank, TCS ,") == ["HDFCBANK", "TCS"]
    with pytest.raises(ValueError, match="NOPE"):
        run_full.parse_tickers("HDFCBANK,NOPE")
    with pytest.raises(ValueError, match="unknown tickers"):
        run_full.parse_tickers(",")


def test_main_runs_offline_and_reports_measured_figures(desk: DeskFake, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    assert run_full.main(["--tickers", "TCS", "--offline"]) == 0
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("run 1 done"))
    assert "1/1 stocks" in line
    assert "calls" in line
    assert "₹" in line


def test_main_exit_codes(desk: DeskFake) -> None:
    assert run_full.main(["--tickers", "NOPE"]) == 2
    desk.fail = {t: LLMUnavailable() for t in ("HDFCBANK", "TCS", "ITC")}
    assert run_full.main(["--tickers", "HDFCBANK,TCS,ITC"]) == 1
