"""app/services/export.py: forecasts.csv, portfolio.csv and the README block, built from the database."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from pathlib import Path

import pytest

from app.core.errors import ApiError
from app.forecast import calibrate
from app.guardrails.copy_rules import DISCLOSURES, find_hits
from app.services import export as service
from app.store.db import session
from tests.fixtures.report_card.seed import backtest_dict, resolve, seed_book, seed_run, write_backtest


@pytest.fixture(autouse=True)
def backtest_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "backtest.json"
    monkeypatch.setattr(calibrate, "BACKTEST_PATH", path)
    return path


def _parse(chunks: Iterable[str]) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO("".join(chunks))))


# ---- CSV plumbing ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=HYPERLINK(1)", "'=HYPERLINK(1)"),
        ("+1", "'+1"),
        ("-2", "'-2"),
        ("@SUM", "'@SUM"),
        ("\tx", "'\tx"),
        ("RBI shock 15:42", "RBI shock 15:42"),
        (None, ""),
        (-3, "-3"),  # numbers are data, not formulas
        (0.25, "0.25"),
    ],
)
def test_safe_cell(value: service.Cell, expected: str) -> None:
    assert service.safe_cell(value) == expected


def test_csv_chunks_streams_in_bounded_pieces(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "CHUNK_ROWS", 2)
    chunks = list(service.csv_chunks(("a", "b"), [(1, "x"), (2, "y"), (3, 'z,"q"')]))
    assert len(chunks) == 2
    assert "".join(chunks) == 'a,b\r\n1,x\r\n2,y\r\n3,"z,""q"""\r\n'


def test_export_too_large_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    seed_run()
    monkeypatch.setattr(service, "MAX_ROWS", 10)
    with pytest.raises(ApiError) as caught:
        list(service.forecasts_csv())
    assert (caught.value.status, caught.value.code) == (413, "export_too_large")


def test_ist_minute() -> None:
    assert service.ist_minute("2026-12-09T10:00:00+00:00") == "2026-12-09 15:30"


# ---- forecasts.csv -----------------------------------------------------------------------------


def test_forecasts_csv_before_any_run_is_the_header_only() -> None:
    assert "".join(service.forecasts_csv()) == ",".join(service.FORECAST_HEADER) + "\r\n"


def test_forecasts_csv_matches_the_database() -> None:
    _, ids = seed_run()
    resolve(ids[1], 1)
    text = "".join(service.forecasts_csv())
    assert text.splitlines()[0] == (
        "forecast_id,run_id,ticker,question,p_yes,band_lo,band_hi,version,reason,committed_at_ist,resolves_on,"
        "status,outcome,source_count"
    )
    rows = _parse([text])
    assert len(rows) == 44  # 40 v1 + 4 revisions
    assert [(r["forecast_id"], int(r["version"])) for r in rows] == sorted(
        (r["forecast_id"], int(r["version"])) for r in rows
    )
    with session() as conn:
        db = conn.execute(
            "SELECT forecast_id, version, run_id, p_yes, band_lo, band_hi, reason, source_count FROM forecast_versions"
            " ORDER BY forecast_id, version"
        ).fetchall()
    for row, ref in zip(rows, db, strict=True):
        assert (row["forecast_id"], int(row["version"]), int(row["run_id"]), int(row["p_yes"])) == tuple(ref)[:4]
        assert (int(row["band_lo"]), int(row["band_hi"]), row["reason"] or None, int(row["source_count"])) == tuple(
            ref
        )[4:]
    hdfc = [r for r in rows if r["ticker"] == "HDFCBANK"]
    assert [r["committed_at_ist"] for r in hdfc] == ["2026-12-09 15:30", "2026-12-09 15:42"]
    assert {r["question"] for r in rows} == {"Beats NIFTY 50 by 6 Jan 2027?"}
    assert {r["resolves_on"] for r in rows} == {"2027-01-06"}
    icici = [r for r in rows if r["ticker"] == "ICICIBANK"]
    assert {(r["status"], r["outcome"]) for r in icici} == {("resolved_yes", "1")}  # repeated on every version
    assert {(r["status"], r["outcome"]) for r in hdfc} == {("open", "")}


def test_forecasts_csv_by_run_and_for_all_runs() -> None:
    seed_run()
    assert _parse(service.forecasts_csv(99)) == []
    assert len(_parse(service.forecasts_csv(None))) == 44
    assert len(_parse(service.forecasts_csv(7))) == 44


def test_formula_like_reasons_are_neutralised() -> None:
    seed_run(reason="=HYPERLINK(evil)")
    rows = _parse(service.forecasts_csv())
    assert {r["reason"] for r in rows if r["version"] == "2"} == {"'=HYPERLINK(evil)"}


# ---- portfolio.csv -----------------------------------------------------------------------------


def test_portfolio_csv_before_the_book_starts_is_the_header_only() -> None:
    rows = _parse(service.portfolio_csv())
    assert rows == []
    assert "".join(service.portfolio_csv()).startswith(",".join(service.PORTFOLIO_HEADER))


def test_portfolio_csv_replays_filled_trades_per_day() -> None:
    seed_book()
    rows = _parse(service.portfolio_csv())
    day1 = [r for r in rows if r["date"] == "2026-12-09"]
    day2 = [r for r in rows if r["date"] == "2026-12-10"]
    assert [r["ticker"] for r in day1] == ["HDFCBANK", "TCS", "CASH"]
    assert [r["ticker"] for r in day2] == ["HDFCBANK", "TCS", "CASH"]  # the queued INFY trade is not a holding
    hdfc = day1[0]
    assert (hdfc["qty"], hdfc["price"], hdfc["value"], hdfc["weight_pct"]) == ("35", "1700.0", "59500.0", "5.95")
    tcs2 = day2[1]
    assert (tcs2["qty"], tcs2["price"]) == ("5", "3100.0")  # 10 bought, 5 trimmed, last fill price
    cash1 = day1[-1]
    assert cash1["cash_pct"] == cash1["weight_pct"] == str(round(100 - 5.95 - 3.0, 2))
    assert cash1["portfolio_value"] == "1000000.0"
    assert cash1["nifty_value"] == "1000000.0"
    assert day2[-1]["portfolio_value"] == "1001240.0"


def test_portfolio_csv_handles_a_zero_value_day() -> None:
    with session() as conn:
        conn.execute("INSERT INTO equity(date, value, nifty) VALUES ('2026-12-09', 0, NULL)")
    rows = _parse(service.portfolio_csv())
    assert rows == [
        {
            "date": "2026-12-09", "ticker": "CASH", "weight_pct": "0.0", "qty": "", "price": "", "value": "0.0",
            "cash_pct": "0.0", "portfolio_value": "0.0", "nifty_value": "",
        }
    ]  # fmt: skip


def test_portfolio_csv_with_holdings_on_a_zero_value_day() -> None:
    seed_book()
    with session() as conn:
        conn.execute("INSERT INTO equity(date, value, nifty) VALUES ('2026-12-11', 0, 1000000)")
    day3 = [r for r in _parse(service.portfolio_csv()) if r["date"] == "2026-12-11"]
    assert {r["weight_pct"] for r in day3} == {"0.0"}


# ---- README block ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("amount", "text"),
    [(1001240, "₹10,01,240"), (999, "₹999"), (1000, "₹1,000"), (123456789, "₹12,34,56,789"), (-5000, "-₹5,000")],
)
def test_inr(amount: float, text: str) -> None:
    assert service.inr(amount) == text


def test_nice_date() -> None:
    assert service.nice_date("2027-01-06") == "6 Jan 2027"


def test_readme_before_anything_exists() -> None:
    text = service.readme_block()
    assert "No forecasts committed yet." in text
    assert "BACKTEST: not run yet." in text
    assert "## Paper portfolio: not started yet" in text
    assert "Portfolio BACKTEST: not run yet." in text
    assert DISCLOSURES[0] in text


def test_readme_block_snapshot(backtest_path: Path) -> None:
    seed_run()
    seed_book()
    write_backtest(backtest_path)
    text = service.readme_block()
    lines = text.splitlines()
    assert lines[0] == "## Forecast outputs (run #7, 9 Dec 2026 15:30 IST, horizon 4w, resolves 6 Jan 2027)"
    table = [line for line in lines if line.startswith("| ") and "%" in line and "BACKTEST" not in line]
    stock_rows = [line for line in table if not line.startswith(("| CAGR", "| Sharpe", "| Max", "| Worst"))]
    assert len(stock_rows) == 40
    assert stock_rows[0] == "| HDFCBANK | 54% | 47–60 | v2 (RBI shock 15:42, v1 was 62%) |"
    assert "| Stock | P(beat NIFTY 50) | Band | Version |" in lines
    assert "|---|---|---|---|" in lines
    assert "forecasts.csv holds every version (4 revised). Live Brier: pending (first resolution 6 Jan 2027)." in text
    assert (
        "BACKTEST (2 Jan 2024 – 6 Oct 2026, 1,480 forecasts, no-LLM baseline rule on price momentum): "
        "Brier 0.259 vs 0.250 coin flip." in text
    )
    assert "> Caveat: Backtests can flatter." in text
    assert "## Paper portfolio (live since 9 Dec 2026): ₹10,01,240" in text
    assert "| Sharpe | -0.59 | -0.21 |" in text
    assert "| Max drawdown | -8.8% | n/a |" in text
    assert service.BENCHMARK_NOTE in text


def test_readme_numbers_come_from_the_file_not_the_design(backtest_path: Path) -> None:
    data = backtest_dict()
    data["calibration"]["brier"] = 0.2481
    data["mode"], data["model"] = "llm", "anthropic/claude-haiku"
    data["calibration"]["caveat"] = {"en": "", "hi": "x"}
    write_backtest(backtest_path, data)
    seed_run(revise=False)
    text = service.readme_block()
    assert "Brier 0.248 vs 0.250" in text
    assert "one cheap-tier Judge call per stock-date, model anthropic/claude-haiku" in text
    assert service.CAVEAT_FALLBACK in text  # an empty caveat never leaves the numbers bare
    assert "0.236" not in text
    assert "1.18" not in text
    assert "| HDFCBANK | 62% | 55–68 | v1 |" in text


def test_readme_after_resolutions_shows_the_live_score(backtest_path: Path) -> None:
    _, ids = seed_run()
    for fid in ids:
        resolve(fid, 1)
    text = service.readme_block()
    assert "Live Brier: " in text
    assert "(n = 40)" in text
    assert "too few" not in text
    resolved_text = text
    assert "pending" not in resolved_text


def test_readme_with_few_resolutions_says_too_few() -> None:
    _, ids = seed_run()
    resolve(ids[0], 1)
    assert "(n = 1, too few to judge)" in service.readme_block()


def test_readme_carries_no_advice_language(backtest_path: Path) -> None:
    seed_run()
    seed_book()
    write_backtest(backtest_path)
    text = service.readme_block().replace(DISCLOSURES[0], "")
    assert find_hits(text, "en") == []
