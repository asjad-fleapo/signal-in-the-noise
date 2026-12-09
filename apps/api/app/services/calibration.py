"""The BACKTEST evidence behind the report card and the portfolio page, read from `app/store/backtest.json`.

Spec: design/dost/logic/forecast-and-calibration.md §6 and api-contract.md endpoints 10 and 17.
The file is written only by `scripts/backtest.py` (it records `mode`: "llm" or the no-LLM "baseline").
This module never fabricates a figure: a missing, unreadable or incomplete file is 404 `no_backtest`,
and the UI then says "Backtest not generated yet" instead of showing placeholder numbers.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from app.core.errors import ApiError
from app.domain.models import Backtest, Calibration
from app.forecast import calibrate

log = logging.getLogger(__name__)

NO_BACKTEST = "The backtest has not been generated yet. Run scripts/backtest.py."
LANGS = ("en", "hi")


def _missing() -> ApiError:
    return ApiError(404, "no_backtest", NO_BACKTEST)


def load(path: Path | None = None) -> dict[str, Any]:
    """The whole backtest file as a dict; 404 `no_backtest` when it is missing or unreadable."""
    data = calibrate.read_backtest(path or calibrate.BACKTEST_PATH)
    if data is None:
        raise _missing()
    return data


def _bilingual_ok(section: Mapping[str, Any], *fields: str) -> bool:
    for name in fields:
        texts = section.get(name)
        if not isinstance(texts, Mapping) or not all(isinstance(texts.get(k), str) and texts[k] for k in LANGS):
            return False
    return True


def _section[M: BaseModel](data: Mapping[str, Any], key: str, model: type[M], *bilingual: str) -> M:
    section = data.get(key)
    if not isinstance(section, Mapping) or not _bilingual_ok(section, *bilingual):
        log.warning("backtest.json has no usable %r section", key)
        raise _missing()
    try:
        return model.model_validate(section)
    except ValidationError as exc:
        log.warning("backtest.json %r section does not match the contract: %s", key, exc)
        raise _missing() from exc


def get_calibration(path: Path | None = None) -> Calibration:
    """Reliability buckets and Brier from the last backtest run, always labelled Backtest, caveat in EN and HI."""
    return _section(load(path), "calibration", Calibration, "readout", "caveat")


def get_portfolio_backtest(path: Path | None = None) -> Backtest:
    """The backtest equity curve and its stats (CAGR, Sharpe, max drawdown) against NIFTY 50, with the caveat."""
    return _section(load(path), "backtest", Backtest, "caveat")
