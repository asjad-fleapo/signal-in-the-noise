"""app/data/universe.py: the fixed 40-stock universe, forecast ids and alias matching (pipeline.md §1)."""

from __future__ import annotations

import pytest

from app.data import universe
from app.data.universe import SECTORS, TICKERS, UNIVERSE, by_alias, forecast_id

DOCUMENTED_ORDER = [
    "HDFCBANK",
    "ICICIBANK",
    "RELIANCE",
    "TCS",
    "INFY",
    "BHARTIARTL",
    "ITC",
    "SUNPHARMA",
    "LT",
    "SBIN",
    "AXISBANK",
    "KOTAKBANK",
    "HINDUNILVR",
    "BAJFINANCE",
    "MARUTI",
    "M&M",
    "NTPC",
    "POWERGRID",
    "TITAN",
    "ASIANPAINT",
    "ULTRACEMCO",
    "TATASTEEL",
    "JSWSTEEL",
    "HCLTECH",
    "WIPRO",
    "TECHM",
    "NESTLEIND",
    "DRREDDY",
    "CIPLA",
    "ONGC",
    "COALINDIA",
    "BAJAJFINSV",
    "ADANIPORTS",
    "GRASIM",
    "HINDALCO",
    "EICHERMOT",
    "HEROMOTOCO",
    "TATACONSUM",
    "BPCL",
    "INDUSINDBK",
]


def test_forty_unique_tickers_in_documented_order() -> None:
    assert list(TICKERS) == DOCUMENTED_ORDER
    assert len(set(TICKERS)) == 40


def test_every_stock_is_complete() -> None:
    for stock in UNIVERSE:
        assert stock.sector in SECTORS
        assert stock.yf == f"{stock.ticker}.NS"
        assert stock.aliases
        assert "." in stock.ir_domain
        assert "/" not in stock.ir_domain
        assert stock.bse_code.isdigit()
    assert len({s.bse_code for s in UNIVERSE}) == 40


@pytest.mark.parametrize(
    ("run_id", "ticker", "expected"),
    [(7, "HDFCBANK", "F-0281"), (7, "INDUSINDBK", "F-0320"), (0, "HDFCBANK", "F-0001"), (8, "HDFCBANK", "F-0321")],
)
def test_forecast_id(run_id: int, ticker: str, expected: str) -> None:
    assert forecast_id(run_id, ticker) == expected


def test_forecast_ids_never_collide_across_runs() -> None:
    ids = [forecast_id(run, t) for run in range(1, 4) for t in TICKERS]
    assert len(set(ids)) == len(ids)


def test_forecast_id_rejects_unknown_ticker() -> None:
    with pytest.raises(KeyError):
        forecast_id(1, "NOTASTOCK")


def test_get() -> None:
    assert universe.get("M&M").name == "Mahindra & Mahindra"
    with pytest.raises(KeyError):
        universe.get("hdfcbank")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("HDFC Bank raises deposit rates", ["HDFCBANK"]),
        ("hdfc bank and icici bank both fell", ["HDFCBANK", "ICICIBANK"]),
        ("HDFC Life and HDFC AMC rally", []),  # "HDFC" alone names neither the bank nor anything else here
        ("L&T wins an order; M&M sales rise", ["LT", "M&M"]),
        ("SBI cuts rates", ["SBIN"]),
        ("sbi in lower case is not the acronym", []),  # acronyms match case-sensitively
        ("Airtelx is a made-up word", []),  # whole words only
        ("Infosys, TCS and Wipro report", ["TCS", "INFY", "WIPRO"]),  # universe order, not text order
        ("Dr. Reddy's gets USFDA nod", ["DRREDDY"]),
        ("RELIANCE shares and the POWERGRID ticker", ["RELIANCE", "POWERGRID"]),
        ("Nothing about listed companies", []),
    ],
)
def test_by_alias(text: str, expected: list[str]) -> None:
    assert by_alias(text) == expected
