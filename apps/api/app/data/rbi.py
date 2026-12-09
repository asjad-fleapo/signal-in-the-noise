"""RBI press releases from the official RSS feed, filtered to monetary-policy items (pipeline.md §2, "rbi" row).

Keeps items from the last 14 days whose title or text mentions policy, repo, rates, liquidity or CRR.
Falls back to `fixtures/rbi/latest.json`. Results are cached for 5 minutes, because Market Shock
reads the same feed to confirm an RBI claim (trust-and-injection.md §4, `official_source`).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import httpx

from app.data.fetch import (
    FetchError,
    FetchResult,
    Item,
    TTLCache,
    client_scope,
    fixture_path,
    get_bytes,
    load_items,
    now_iso,
    parse_feed,
    report,
)

RSS_URL = "https://www.rbi.org.in/pressreleases_rss.xml"
ALLOWED_HOSTS = ("www.rbi.org.in", "rbi.org.in")
LOOKBACK_DAYS = 14
POLICY_RE = re.compile(r"\b(?:policy|repo|rates?|liquidity|CRR)\b", re.IGNORECASE)
CACHE_TTL_S = 300.0
PUBLISHER = "Reserve Bank of India"
STATUS_KEY, STATUS_LABEL = "rbi", "RBI releases"
FIXTURE = "latest"

_cache = TTLCache(CACHE_TTL_S)


def reset_cache() -> None:
    """Drop the cached feed (tests)."""
    _cache.clear()


def parse_releases(body: bytes, *, now: datetime) -> list[Item]:
    """Policy-related press releases from the last 14 days, newest first, as source items."""
    cutoff = now - timedelta(days=LOOKBACK_DAYS)
    fetched_at = now_iso()
    items: list[Item] = []
    for entry in parse_feed(body):
        if entry.published is None or entry.published < cutoff:
            continue
        if not POLICY_RE.search(f"{entry.title} {entry.summary}"):
            continue
        items.append(
            Item(
                kind="rbi",
                issuer="rbi",
                title=entry.title,
                publisher=PUBLISHER,
                url=entry.link or None,
                published_at=entry.published.isoformat(),
                fetched_at=fetched_at,
                pages=[f"{entry.title}\n\n{entry.summary}".strip()],
            )
        )
    items.sort(key=lambda i: i.published_at, reverse=True)
    return items


def _live(client: httpx.Client, now: datetime) -> list[Item]:
    items = parse_releases(get_bytes(client, RSS_URL, ALLOWED_HOSTS), now=now)
    if not items:
        raise FetchError("no policy releases in the last 14 days")
    return items


def fetch_rbi(client: httpx.Client | None = None, *, now: datetime | None = None) -> FetchResult:
    """Recent RBI policy releases: cached for 5 minutes, live from the RSS feed, else the bundled snapshot."""
    if (hit := _cache.get(FIXTURE)) is not None:
        return hit
    try:
        with client_scope(client) as http:
            result = FetchResult(_live(http, now or datetime.now(UTC)), from_fixture=False)
    except FetchError:
        result = FetchResult(load_items([fixture_path("rbi", FIXTURE)]), from_fixture=True)
    _cache.put(FIXTURE, result)
    return report(STATUS_KEY, STATUS_LABEL, result)
