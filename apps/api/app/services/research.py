"""GET /api/research/{ticker}: the stored research document, brought up to date with the ledger and the book.

The pipeline stores each document once (`app.store.research_repo`). On read this service:
- refuses tickers outside the 40-stock universe (404 `unknown_ticker`) and says when nothing has run yet;
- swaps in the ledger's current forecast for the latest document, so status, resolution and `prev`
  match GET /api/forecasts, and marks a document `stale` when a newer run or a revision replaced it;
- recounts `support` and each receipt's `used_in` from the claims, so the counts can never drift;
- repairs a receipt's quote offsets if they do not slice out its quote (the UI highlights by offset);
- adds `calibration_note` from the committed backtest and `holding` from the paper book.
"""

from __future__ import annotations

import sqlite3

from app.core.errors import ApiError
from app.data import universe
from app.domain.models import CalibrationNote, Forecast, HoldingRef, Receipt, Research
from app.forecast.calibrate import bucket_for, read_backtest
from app.store import ledger, research_repo
from app.store.db import session

START_VALUE = 1_000_000  # the paper book's opening value in rupees (logic/portfolio-and-risk.md)
BUCKET_WIDTH = 5  # matches the backtest buckets ("60–65")


def check_ticker(ticker: str) -> None:
    """Raise 404 `unknown_ticker` unless `ticker` is one of the 40 stocks."""
    if ticker not in universe.TICKERS:
        raise ApiError(404, "unknown_ticker", "We only cover 40 large NSE stocks. This one is not on the list.")


def calibration_note(forecast: Forecast | None) -> CalibrationNote:
    """The backtest bucket holding the published chance; `n = 0` when no backtest (or no forecast) exists yet."""
    if forecast is None:
        return CalibrationNote(bucket="n/a", said_mid=0, happened_pct=0.0, n=0)
    found = bucket_for(forecast.p_yes, read_backtest())
    if found is not None:
        return CalibrationNote.model_validate(found)
    lo = forecast.p_yes // BUCKET_WIDTH * BUCKET_WIDTH
    return CalibrationNote(bucket=f"{lo}–{lo + BUCKET_WIDTH}", said_mid=lo + BUCKET_WIDTH // 2, happened_pct=0.0, n=0)


def _holding(conn: sqlite3.Connection, ticker: str, price: float) -> HoldingRef | None:
    """This stock's paper position valued at `price`, as a share of the latest book value."""
    row = conn.execute("SELECT qty FROM positions WHERE ticker = ?", (ticker,)).fetchone()
    if row is None or row[0] <= 0:
        return None
    equity = conn.execute("SELECT value FROM equity ORDER BY date DESC LIMIT 1").fetchone()
    book = float(equity[0]) if equity and equity[0] > 0 else float(START_VALUE)
    value = float(row[0]) * price
    return HoldingRef(weight_pct=round(value / book * 100, 1), value=round(value))


def _fixed_offsets(receipt: Receipt) -> Receipt:
    """The receipt with offsets that slice out its quote, found again with `str.find` when they do not."""
    p = receipt.passage
    if p.text[p.quote_start : p.quote_end] == p.quote:
        return receipt
    start = p.text.find(p.quote)
    if start < 0:  # the quote is not in the passage: show the passage without a highlight
        start, quote = 0, ""
    else:
        quote = p.quote
    passage = p.model_copy(update={"quote": quote, "quote_start": start, "quote_end": start + len(quote)})
    return receipt.model_copy(update={"passage": passage})


def _with_counts(doc: Research) -> Research:
    published = research_repo.published_claims(doc)
    receipts = [
        _fixed_offsets(r).model_copy(update={"used_in": sum(1 for c in published if r.label in c.receipts)})
        for r in doc.receipts
    ]
    return doc.model_copy(update={"receipts": receipts, "support": research_repo.support_summary(doc)})


def _current_forecast(conn: sqlite3.Connection, ticker: str) -> Forecast | None:
    return next((f for f in ledger.current_forecasts(conn) if f.ticker == ticker), None)


def _reconcile(doc: Research, current: Forecast | None) -> Research:
    """Use the ledger's forecast for the current version; mark older documents stale."""
    stored = doc.forecast
    if stored is None or current is None:
        return doc
    if stored.id == current.id and stored.version == current.version:
        return doc.model_copy(update={"forecast": current})
    if doc.status == "ready":
        return doc.model_copy(update={"status": "stale"})
    return doc


def get_research(ticker: str, version: int | None = None) -> Research:
    """The research document for `ticker` (latest, or as it stood for forecast `version`)."""
    check_ticker(ticker)
    with session() as conn:
        doc = research_repo.get_research(conn, ticker, version)
        if doc is None:
            if version is not None and research_repo.get_research(conn, ticker) is not None:
                raise ApiError(404, "unknown_version", f"There is no version {version} of this research.")
            raise ApiError(404, "no_run_yet", "The research team has not looked at this stock yet.")
        doc = _reconcile(doc, _current_forecast(conn, ticker))
        holding = _holding(conn, ticker, doc.price)
    return _with_counts(doc).model_copy(update={"calibration_note": calibration_note(doc.forecast), "holding": holding})
