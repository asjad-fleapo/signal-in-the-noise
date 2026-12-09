"""Price data from yfinance for NSE tickers (.NS) and the ^NSEI benchmark."""

from typing import TypedDict

import yfinance as yf

PRICE_DECIMALS = 2


class Close(TypedDict):
    date: str
    close: float


def recent_closes(ticker: str, period: str = "1mo") -> list[Close]:
    """Return daily closes for `ticker` over `period` as [{date, close}], oldest first."""
    history = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=True)
    return [
        {"date": idx.date().isoformat(), "close": round(float(row["Close"]), PRICE_DECIMALS)}
        for idx, row in history.iterrows()
    ]
