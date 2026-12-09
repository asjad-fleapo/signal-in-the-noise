"""Index strip for the top bar: NIFTY 50, SENSEX, BANK NIFTY, India VIX, USD/INR via yfinance (delayed)."""

from __future__ import annotations

import math
from typing import TypedDict

import yfinance as yf

# Enough daily bars to find two closes across a long weekend or holiday.
HISTORY_PERIOD = "7d"
VALUE_DECIMALS = 2

# key, label, yfinance symbols (the first that returns data wins)
STRIP: list[tuple[str, str, list[str]]] = [
    ("NIFTY50", "NIFTY 50", ["^NSEI"]),
    ("SENSEX", "SENSEX", ["^BSESN"]),
    ("BANKNIFTY", "BANK NIFTY", ["^NSEBANK"]),
    ("INDIAVIX", "INDIA VIX", ["^INDIAVIX"]),
    ("USDINR", "USD/INR", ["INR=X", "USDINR=X"]),
]


class IndexQuote(TypedDict):
    key: str
    label: str
    value: float
    change_pct: float | None


def _last_two_closes(symbol: str) -> tuple[float, float | None] | None:
    """Latest close and the one before it (None if only one bar), or None if there is no data."""
    hist = yf.Ticker(symbol).history(period=HISTORY_PERIOD, interval="1d", auto_adjust=False)
    closes = [float(c) for c in hist["Close"].tolist() if c is not None and not math.isnan(float(c))]
    if not closes:
        return None
    return closes[-1], (closes[-2] if len(closes) > 1 else None)


def _first_available(symbols: list[str]) -> tuple[float, float | None] | None:
    """Try each symbol in turn; a failing or empty symbol falls through to the next."""
    for sym in symbols:
        try:
            got = _last_two_closes(sym)
        except Exception:  # yfinance raises many network/parse errors
            got = None
        if got:
            return got
    return None


def change_pct(last: float, prev: float | None) -> float | None:
    """Percent change from `prev` to `last`, rounded to 2 dp; None without a previous close."""
    return round((last / prev - 1) * 100, VALUE_DECIMALS) if prev else None


def fetch_indices() -> list[IndexQuote]:
    """Return [{key, label, value, change_pct}]. Raises if nothing at all could be fetched."""
    out: list[IndexQuote] = []
    for key, label, symbols in STRIP:
        got = _first_available(symbols)
        if not got:
            continue
        last, prev = got
        out.append(
            {"key": key, "label": label, "value": round(last, VALUE_DECIMALS), "change_pct": change_pct(last, prev)}
        )
    if not out:
        raise RuntimeError("no index data returned")
    return out
