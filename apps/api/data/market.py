"""Index strip for the top bar: NIFTY 50, SENSEX, BANK NIFTY, India VIX, USD/INR via yfinance (delayed)."""

from __future__ import annotations

import math

import yfinance as yf

# key, label, yfinance symbols (first that returns data wins)
STRIP = [
    ("NIFTY50", "NIFTY 50", ["^NSEI"]),
    ("SENSEX", "SENSEX", ["^BSESN"]),
    ("BANKNIFTY", "BANK NIFTY", ["^NSEBANK"]),
    ("INDIAVIX", "INDIA VIX", ["^INDIAVIX"]),
    ("USDINR", "USD/INR", ["INR=X", "USDINR=X"]),
]


def _last_two_closes(symbol: str) -> tuple[float, float | None] | None:
    hist = yf.Ticker(symbol).history(period="7d", interval="1d", auto_adjust=False)
    closes = [float(c) for c in hist["Close"].tolist() if c is not None and not math.isnan(float(c))]
    if not closes:
        return None
    return closes[-1], (closes[-2] if len(closes) > 1 else None)


def fetch_indices() -> list[dict]:
    """Return [{key, label, value, change_pct}]. Raises if nothing at all could be fetched."""
    out: list[dict] = []
    for key, label, symbols in STRIP:
        got = None
        for sym in symbols:
            try:
                got = _last_two_closes(sym)
            except Exception:  # yfinance raises many network/parse errors
                got = None
            if got:
                break
        if not got:
            continue
        last, prev = got
        change = round((last / prev - 1) * 100, 2) if prev else None
        out.append({"key": key, "label": label, "value": round(last, 2), "change_pct": change})
    if not out:
        raise RuntimeError("no index data returned")
    return out
