"""GET /api/feed → FeedPage: every outside item we were offered, what the trust ladder decided, and why."""

from fastapi import APIRouter, Query

from app.services.feed import DEFAULT_LIMIT, MAX_LIMIT, FeedPage, get_feed

router = APIRouter(prefix="/api", tags=["feed"])


@router.get("/feed", response_model=FeedPage)
def feed(
    trust: str | None = Query(None, max_length=100, description="Comma list, e.g. rejected,injection"),
    ticker: str | None = Query(None, max_length=200, description="Comma list of universe tickers"),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
) -> FeedPage:
    """Items newest first, per-trust counts and fakes caught today. An empty feed shows the 6 seeded samples."""
    return get_feed(trust, ticker, limit)
