"""The What-if use cases behind GET and POST /api/portfolio/stress (contract §19).

Reads the live paper book through `app.services.portfolio` (which owns its catch-up transaction),
pairs each holding with its precomputed beta and runs the pure model in `app.portfolio.stress`.
Preset results are cached per book: any change to holdings, cash or drawdown (a paper trade, a shock,
a new close) gives a new key, so the numbers are always computed from the book as it stands.
Nothing here trades or calls the network.
"""

from __future__ import annotations

import threading

from pydantic import BaseModel

from app.data import universe
from app.domain.models import Portfolio, StressResult
from app.portfolio import stress
from app.services.portfolio import get_portfolio

BookKey = tuple[tuple[tuple[str, float], ...], float, float]


class StressReport(BaseModel):
    """GET /api/portfolio/stress: when the tests were run and the four preset results."""

    as_of: str
    results: list[StressResult]


_lock = threading.Lock()
_betas: dict[str, float] | None = None
_presets_cache: dict[BookKey, StressReport] = {}


def reset_cache() -> None:
    """Forget the loaded betas and cached results. Used by tests and after betas.json is rewritten."""
    global _betas
    with _lock:
        _betas = None
        _presets_cache.clear()


def betas() -> dict[str, float]:
    """Ticker → beta, read once from the JSON (every stock at 1.0 if the file is missing)."""
    global _betas
    with _lock:
        if _betas is None:
            _betas = stress.load_betas()
        return _betas


def positions_of(book: Portfolio, beta_by_ticker: dict[str, float]) -> list[stress.Position]:
    """The model's view of the book: ticker, sector, weight and beta of each holding."""
    return [
        stress.Position(h.ticker, h.sector, h.weight_pct, stress.beta_of(h.ticker, beta_by_ticker))
        for h in book.holdings
    ]


def _book_key(book: Portfolio) -> BookKey:
    """What the results depend on: every weight, cash and the current drawdown."""
    holdings = tuple(sorted((h.ticker, h.weight_pct) for h in book.holdings))
    return holdings, book.cash_pct, book.drawdown_pct


def _now() -> str:
    return universe.now_ist().isoformat(timespec="seconds")


def preset_report() -> StressReport:
    """The four presets on the live book, recomputed whenever the book has changed."""
    book = get_portfolio()
    key = _book_key(book)
    with _lock:
        cached = _presets_cache.get(key)
    if cached is not None:
        return cached
    results = stress.run_presets(positions_of(book, betas()), cash_pct=book.cash_pct, drawdown_pct=book.drawdown_pct)
    report = StressReport(as_of=_now(), results=results)
    with _lock:
        _presets_cache.clear()  # only the current book's results are worth keeping
        _presets_cache[key] = report
    return report


def custom(shocks: stress.Shocks, label: str | None = None) -> StressResult:
    """One custom scenario on the live book; the label defaults to one built from the shocks."""
    book = get_portfolio()
    return stress.run_stress(
        positions_of(book, betas()),
        shocks,
        key="custom",
        label=label or stress.custom_label(shocks),
        cash_pct=book.cash_pct,
        drawdown_pct=book.drawdown_pct,
    )
