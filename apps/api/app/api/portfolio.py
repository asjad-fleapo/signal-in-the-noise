"""GET /api/portfolio and POST /api/portfolio/paper-trades: the live paper book (contract §16 and §18).

Paper trades only. The request has no field for money, quantity, broker, account, order type or
price, and unknown fields are rejected, so nothing here can carry a real order. A trade that breaks
a limit is refused with the most the server would allow; it is never clamped silently.
"""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.data import universe
from app.domain.models import Portfolio, Trade
from app.services.portfolio import LimitRefusedError, get_portfolio, paper_trade

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


class PaperTradeIn(BaseModel):
    """Move one stock of the paper book to a target weight, against the forecast the user was shown."""

    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(min_length=1, max_length=20)
    target_weight_pct: float = Field(ge=0, le=100, allow_inf_nan=False)
    forecast_id: str = Field(pattern=r"^F-\d{4,6}$")

    @field_validator("ticker")
    @classmethod
    def in_universe(cls, value: str) -> str:
        if value not in universe.TICKERS:
            raise ValueError("ticker must be one of the 40 stocks we follow")
        return value


class PaperTradeOut(BaseModel):
    """The book after the trade was queued, and the queued trade."""

    portfolio: Portfolio
    trade: Trade


class TradeRefused(BaseModel):
    """422 body: which limit, a plain sentence, and the most the server would allow."""

    code: str
    detail: str
    max_allowed_pct: float


@router.get("", response_model=Portfolio)
def portfolio() -> Portfolio:
    """The live paper book with its limit meters; an empty book before the first run."""
    return get_portfolio()


@router.post(
    "/paper-trades",
    response_model=PaperTradeOut,
    responses={422: {"model": TradeRefused}, 409: {"description": "stale_forecast"}},
)
def paper_trades(body: PaperTradeIn) -> PaperTradeOut | JSONResponse:
    """Queue a paper trade, or refuse it with 422 `limit_position | limit_sector | drawdown_stop`."""
    try:
        book, trade = paper_trade(body.ticker, body.target_weight_pct, body.forecast_id)
    except LimitRefusedError as exc:
        refused = TradeRefused(code=exc.code, detail=exc.detail, max_allowed_pct=exc.max_allowed_pct)
        return JSONResponse(status_code=422, content=refused.model_dump())
    return PaperTradeOut(portfolio=book, trade=trade)
