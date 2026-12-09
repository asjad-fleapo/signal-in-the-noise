"""GET /api/market → MarketStrip: the top-bar index strip, open/closed, data age and mood."""

from fastapi import APIRouter

from app.domain.models import MarketStrip
from app.services.market import get_market_strip

router = APIRouter(prefix="/api", tags=["market"])


@router.get("/market", response_model=MarketStrip)
def market() -> MarketStrip:
    """The index strip, from cache when fresh; on a failed fetch, the last good snapshot marked stale (502 if none)."""
    return get_market_strip()
