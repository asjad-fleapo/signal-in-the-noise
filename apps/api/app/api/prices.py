"""GET /prices/{ticker}: daily closes for one ticker (scaffold route, kept as-is by the API contract)."""

from fastapi import APIRouter

from app.core.errors import ApiError
from app.data.prices import Close, recent_closes

router = APIRouter(tags=["prices"])


@router.get("/prices/{ticker}")
def prices(ticker: str, period: str = "1mo") -> dict[str, object]:
    """Daily closes for `ticker` over `period`; 404 when yfinance has none, 502 when the fetch fails."""
    try:
        closes: list[Close] = recent_closes(ticker, period)
    except Exception as exc:  # yfinance raises a variety of network/parse errors
        raise ApiError(502, "price_fetch_failed", f"Price fetch failed: {exc}") from exc
    if not closes:
        raise ApiError(404, "no_price_data", f"No price data for {ticker}")
    return {"ticker": ticker, "period": period, "closes": closes}
