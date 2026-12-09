"""Price data from yfinance for NSE tickers (.NS) and the ^NSEI benchmark."""

import yfinance as yf


def recent_closes(ticker: str, period: str = "1mo") -> list[dict]:
    """Return daily closes for `ticker` over `period` as [{date, close}]."""
    history = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=True)
    return [
        {"date": idx.date().isoformat(), "close": round(float(row["Close"]), 2)}
        for idx, row in history.iterrows()
    ]
