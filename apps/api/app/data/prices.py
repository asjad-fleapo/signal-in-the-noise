"""Price data from yfinance for NSE tickers (.NS) and the ^NSEI benchmark, plus the generated price card.

The price card is the one generated passage in every source pack (pipeline.md §2, "prices" row):
last close, 5/20/60-day return against NIFTY 50, 20-day volatility and the 52-week position.
Every number in it is computed here from closes, never written by a model.
yfinance is blocking: call `download_history` / `fetch_prices` through `asyncio.to_thread`.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Sequence
from typing import TypedDict

import pandas as pd
import yfinance as yf

from app.data import universe
from app.data.fetch import SNAPSHOT_REASON, FetchError, FetchResult, Item, file_key, fixture_path, now_iso, report

PRICE_DECIMALS = 2
HISTORY_PERIOD = "1y"
BENCHMARK = "^NSEI"
BENCHMARK_KEY = "NSEI"  # fixture file name for the benchmark
RETURN_WINDOWS = (5, 20, 60)  # trading days
VOL_WINDOW = 20
TRADING_DAYS_PER_YEAR = 252
MIN_CLOSES = max(RETURN_WINDOWS) + 1  # enough history for every number on the card
PUBLISHER = "NSE prices (delayed, via yfinance)"
STATUS_KEY, STATUS_LABEL = "prices", "NSE prices (delayed, yfinance)"


class Close(TypedDict):
    date: str
    close: float


class PriceCard(TypedDict):
    ticker: str
    as_of: str
    last_close: float
    returns: dict[int, float]  # window -> % return of the stock
    nifty_returns: dict[int, float]  # window -> % return of NIFTY 50
    vol_20d: float  # annualised %, from 20 daily returns
    low_52w: float
    high_52w: float
    pos_52w: float  # 0 = at the 52-week low, 100 = at the high
    text: str


def recent_closes(ticker: str, period: str = "1mo") -> list[Close]:
    """Return daily closes for `ticker` over `period` as [{date, close}], oldest first."""
    history = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=True)
    return [
        {"date": idx.date().isoformat(), "close": round(float(row["Close"]), PRICE_DECIMALS)}
        for idx, row in history.iterrows()
    ]


def _closes_from_series(series: pd.Series) -> list[Close]:
    """[{date, close}] from a yfinance Close column, skipping NaN rows."""
    out: list[Close] = []
    for idx, value in zip(pd.DatetimeIndex(series.index), series.to_list(), strict=True):
        num = float(value)
        if not math.isnan(num):
            out.append({"date": idx.date().isoformat(), "close": round(num, PRICE_DECIMALS)})
    return out


def download_history(symbols: Sequence[str], period: str = HISTORY_PERIOD) -> dict[str, list[Close]]:
    """One batch yfinance download: {symbol: closes, oldest first}. Symbols with no data are left out."""
    frame = yf.download(
        list(symbols), period=period, interval="1d", auto_adjust=True, group_by="ticker", progress=False, threads=True
    )
    if frame is None or frame.empty:
        return {}
    out: dict[str, list[Close]] = {}
    for symbol in symbols:
        if symbol not in frame.columns.get_level_values(0):
            continue
        closes = _closes_from_series(frame[symbol]["Close"])
        if closes:
            out[symbol] = closes
    return out


def pct_return(closes: Sequence[Close], days: int) -> float:
    """% change over the last `days` trading days (needs days + 1 closes), rounded to 2 dp."""
    if len(closes) <= days:
        raise ValueError(f"need {days + 1} closes, got {len(closes)}")
    return round((closes[-1]["close"] / closes[-1 - days]["close"] - 1) * 100, PRICE_DECIMALS)


def volatility(closes: Sequence[Close], days: int = VOL_WINDOW) -> float:
    """Annualised % volatility: sample std of the last `days` daily returns times sqrt(252)."""
    window = [c["close"] for c in closes[-days - 1 :]]
    if len(window) < 3:
        raise ValueError("need at least 3 closes for volatility")
    rets = [b / a - 1 for a, b in zip(window, window[1:], strict=False)]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return round(math.sqrt(var) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100, 1)


def _signed(value: float) -> str:
    return f"{value:+.1f}%"


def _rupees(value: float) -> str:
    return f"₹{value:,.2f}"


def price_card(ticker: str, closes: Sequence[Close], nifty: Sequence[Close]) -> PriceCard:
    """Build the price card for `ticker` from about a year of closes. Raises ValueError on too little history."""
    if len(closes) < MIN_CLOSES or len(nifty) < MIN_CLOSES:
        raise ValueError(f"{ticker}: need {MIN_CLOSES} closes for a price card")
    year = closes[-TRADING_DAYS_PER_YEAR:]
    low, high = min(c["close"] for c in year), max(c["close"] for c in year)
    last = closes[-1]["close"]
    pos = round((last - low) / (high - low) * 100) if high > low else 50
    rets = {d: pct_return(closes, d) for d in RETURN_WINDOWS}
    nifty_rets = {d: pct_return(nifty, d) for d in RETURN_WINDOWS}
    vol = volatility(closes)
    as_of = closes[-1]["date"]
    lines = [f"{ticker} closed at {_rupees(last)} on {as_of}."]
    lines += [f"{d}-day return {_signed(rets[d])} vs NIFTY 50 {_signed(nifty_rets[d])}." for d in RETURN_WINDOWS]
    lines.append(f"20-day volatility {vol}% a year.")
    lines.append(f"52-week range {_rupees(low)} to {_rupees(high)}; the last close sits at {pos}% of that range.")
    return {
        "ticker": ticker,
        "as_of": as_of,
        "last_close": last,
        "returns": rets,
        "nifty_returns": nifty_rets,
        "vol_20d": vol,
        "low_52w": low,
        "high_52w": high,
        "pos_52w": pos,
        "text": " ".join(lines),
    }


def card_item(ticker: str, closes: Sequence[Close], nifty: Sequence[Close], *, from_fixture: bool) -> Item:
    """The price card as a source item (one generated page)."""
    stock = universe.get(ticker)
    card = price_card(ticker, closes, nifty)
    return Item(
        kind="prices",
        issuer=ticker,
        title=f"{stock.name}: price summary to {card['as_of']}",
        publisher=PUBLISHER,
        url=f"https://finance.yahoo.com/quote/{stock.yf}",
        published_at=card["as_of"],
        fetched_at=now_iso(),
        pages=[card["text"]],
        from_fixture=from_fixture,
        trust_reason=SNAPSHOT_REASON if from_fixture else "",
        tickers=[ticker],
    )


def load_fixture_closes(name: str) -> list[Close]:
    """Closes from `fixtures/prices/<name>.json` (written by scripts/build_fixtures.py), or [] if absent."""
    path = fixture_path("prices", name)
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [{"date": str(c["date"]), "close": float(c["close"])} for c in data["closes"]]


def fixture_payload(symbol: str, closes: list[Close]) -> dict[str, object]:
    """What build_fixtures writes for one symbol: where it came from, when, and the closes."""
    return {"symbol": symbol, "source": PUBLISHER, "fetched_at": now_iso(), "closes": closes}


def _live_history(tickers: Iterable[str]) -> dict[str, list[Close]]:
    """Batch download for the tickers plus the benchmark; any yfinance failure becomes FetchError."""
    symbols = [universe.get(t).yf for t in tickers] + [BENCHMARK]
    try:
        return download_history(symbols)
    except Exception as exc:  # yfinance raises many network and parse errors
        raise FetchError(f"yfinance download failed: {type(exc).__name__}") from exc


def fetch_prices(tickers: Sequence[str]) -> FetchResult:
    """Price cards for `tickers`: live from one yfinance batch, each missing one from its bundled snapshot.

    `from_fixture` is True when any card came from a snapshot. Tickers with neither are left out.
    """
    try:
        live = _live_history(tickers)
    except FetchError:
        live = {}
    nifty = live.get(BENCHMARK, [])
    nifty_snapshot = len(nifty) < MIN_CLOSES
    if nifty_snapshot:
        nifty = load_fixture_closes(BENCHMARK_KEY)
    items: list[Item] = []
    for ticker in tickers:
        closes = live.get(universe.get(ticker).yf, [])
        snapshot = len(closes) < MIN_CLOSES
        if snapshot:
            closes = load_fixture_closes(file_key(ticker))
        try:
            items.append(card_item(ticker, closes, nifty, from_fixture=snapshot or nifty_snapshot))
        except ValueError:
            continue
    from_fixture = not items or any(item.from_fixture for item in items)
    return report(STATUS_KEY, STATUS_LABEL, FetchResult(items, from_fixture))
