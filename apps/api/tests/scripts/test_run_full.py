"""scripts/run_full.py: argument parsing, the measured summary line, exit codes."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.llm import LLMUnavailable
from app.llm.providers import set_provider
from app.services import runs
from scripts import run_full
from tests.fixtures.runs.desk import DeskFake, go_offline


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[DeskFake]:
    go_offline(monkeypatch)
    monkeypatch.setattr(run_full, "ENV_FILE", tmp_path / "missing.env")  # never the developer's real key file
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


def test_main_loads_the_env_file_without_overriding_the_shell(
    desk: DeskFake, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("RUN_FULL_TEST_FROM_FILE=file\nRUN_FULL_TEST_SHELL_WINS=file\n")
    monkeypatch.setenv("RUN_FULL_TEST_FROM_FILE", "")  # recorded first, so teardown removes what the file sets
    monkeypatch.delenv("RUN_FULL_TEST_FROM_FILE")
    monkeypatch.setenv("RUN_FULL_TEST_SHELL_WINS", "shell")
    assert run_full.main(["--tickers", "TCS", "--offline", "--env-file", str(env_file)]) == 0
    assert os.environ["RUN_FULL_TEST_FROM_FILE"] == "file"
    assert os.environ["RUN_FULL_TEST_SHELL_WINS"] == "shell"


def test_main_runs_without_an_env_file(desk: DeskFake, tmp_path: Path) -> None:
    assert run_full.main(["--tickers", "TCS", "--offline", "--env-file", str(tmp_path / "none.env")]) == 0
