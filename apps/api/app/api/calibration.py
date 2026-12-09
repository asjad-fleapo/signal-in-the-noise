"""GET /api/calibration/backtest and GET /api/portfolio/backtest: static BACKTEST results (api-contract §10, §17).

Both come from `app/store/backtest.json`, written by `scripts/backtest.py`; 404 `no_backtest` without it.
"""

from fastapi import APIRouter

from app.domain.models import Backtest, Calibration
from app.services.calibration import get_calibration, get_portfolio_backtest

router = APIRouter(prefix="/api", tags=["calibration"])


@router.get("/calibration/backtest", response_model=Calibration, response_model_by_alias=True)
def calibration_backtest() -> Calibration:
    """Reliability buckets, Brier and skill from the walk-forward backtest, with the leakage caveat."""
    return get_calibration()


@router.get("/portfolio/backtest", response_model=Backtest, response_model_by_alias=True)
def portfolio_backtest() -> Backtest:
    """The paper portfolio's backtest equity curve, drawdowns and stats, with the caveat."""
    return get_portfolio_backtest()
