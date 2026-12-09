"""Company news from Google News RSS and outlet market feeds (pipeline.md §2, "news" row).

An item is kept only when its publisher is on the trusted-outlet allowlist
(trust-and-injection.md §4) and its title or summary names the company or its sector.
Falls back to `fixtures/news/<TICKER>.json`. Results are cached for 5 minutes, because Market Shock
counts independent outlets from the same feeds.

Feed text is untrusted: it is parsed as data here and the orchestrator runs the injection
scanner on it before anything is stored or shown to a model.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

import httpx

from app.data import universe
from app.data.fetch import (
    FeedEntry,
    FetchError,
    FetchResult,
    Item,
    TTLCache,
    client_scope,
    file_key,
    fixture_path,
    get_bytes,
    load_items,
    now_iso,
    parse_feed,
    report,
)

GOOGLE_NEWS_URL = "https://news.google.com/rss/search"
LOOKBACK_DAYS = 7
# Outlet market feeds (Business Standard's refuses plain requests; Google News still covers it).
OUTLET_FEEDS: dict[str, str] = {
    "The Economic Times": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "Moneycontrol": "https://www.moneycontrol.com/rss/business.xml",
    "Mint": "https://www.livemint.com/rss/markets",
    "BusinessLine": "https://www.thehindubusinessline.com/markets/feeder/default.rss",
}
ALLOWED_HOSTS = (
    "news.google.com",
    "economictimes.indiatimes.com",
    "www.moneycontrol.com",
    "www.livemint.com",
    "www.thehindubusinessline.com",
)
# Trusted outlets, by normalised publisher name, mapped to an owner group so sister titles count once.
OUTLET_GROUPS: dict[str, str] = {
    "economic times": "times",
    "times of india": "times",
    "et markets": "times",
    "etmarkets": "times",
    "mint": "ht",
    "livemint": "ht",
    "hindustan times": "ht",
    "business standard": "business-standard",
    "businessline": "hindu",
    "hindu businessline": "hindu",
    "hindubusinessline": "hindu",
    "hindu": "hindu",
    "moneycontrol": "network18",
    "cnbc tv18": "network18",
    "cnbctv18": "network18",
    "reuters": "reuters",
    "bloomberg": "bloomberg",
    "pti": "pti",
    "press trust of india": "pti",
    "financial express": "express",
    "indian express": "express",
    "ndtv profit": "ndtv-profit",
}
# Site names that show up as publishers ("bfsi.economictimes.indiatimes.com").
OUTLET_SITE_TOKENS: dict[str, str] = {
    "economictimes": "times",
    "livemint": "ht",
    "moneycontrol": "network18",
    "thehindubusinessline": "hindu",
    "business-standard": "business-standard",
    "financialexpress": "express",
}
SECTOR_TERMS: dict[str, tuple[str, ...]] = {
    "Banking": ("bank", "banks", "banking", "lender", "lenders", "deposits", "NPA"),
    "Financials": ("NBFC", "NBFCs", "lender", "lenders", "financial services", "insurance"),
    "IT": ("IT services", "IT stocks", "software", "tech services", "Nasscom"),
    "Energy": ("oil", "crude", "refiner", "refiners", "refining", "gas", "energy", "coal"),
    "Telecom": ("telecom", "telcos", "tariff", "tariffs", "5G"),
    "FMCG": ("FMCG", "consumer goods", "staples"),
    "Pharma": ("pharma", "drugmaker", "drugmakers", "USFDA", "generics"),
    "Auto": ("auto", "automaker", "automakers", "vehicle", "vehicles", "two-wheeler", "two-wheelers"),
    "Capital goods": ("capital goods", "infrastructure", "order book", "ports", "engineering"),
    "Power": ("power", "electricity", "power demand", "transmission"),
    "Metals": ("steel", "metal", "metals", "aluminium", "copper"),
    "Consumer": ("jewellery", "paints", "consumer demand", "discretionary"),
    "Cement": ("cement",),
}
MAX_ITEMS = 10
CACHE_TTL_S = 300.0
STATUS_KEY, STATUS_LABEL = "news", "News RSS"

_cache = TTLCache(CACHE_TTL_S)


def reset_cache() -> None:
    """Drop cached feeds (tests)."""
    _cache.clear()


def _normalise_publisher(name: str) -> str:
    text = name.lower().strip()
    text = re.sub(r"^the\s+", "", text)
    text = re.sub(r"\.com$", "", text)
    return re.sub(r"[^a-z0-9.-]+", " ", text).strip()


def outlet_group(publisher: str) -> str | None:
    """The owner group of a trusted outlet ("Moneycontrol.com" gives "network18"), or None if not trusted."""
    norm = _normalise_publisher(publisher)
    if norm in OUTLET_GROUPS:
        return OUTLET_GROUPS[norm]
    labels = set(re.split(r"[.\s]+", norm))
    return next((group for token, group in OUTLET_SITE_TOKENS.items() if token in labels), None)


def _term_pattern(terms: Iterable[str]) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(t) for t in terms) + r")(?!\w)", re.IGNORECASE)


_SECTOR_PATTERNS = {sector: _term_pattern(terms) for sector, terms in SECTOR_TERMS.items()}


def relevance(text: str, ticker: str) -> int:
    """2 when `text` names the company (an alias), 1 when it names only its sector, 0 otherwise."""
    if ticker in universe.by_alias(text):
        return 2
    return 1 if _SECTOR_PATTERNS[universe.get(ticker).sector].search(text) else 0


def _strip_publisher_suffix(title: str, publisher: str) -> str:
    """Google News titles end with " - Publisher": drop it."""
    suffix = f" - {publisher}"
    return title[: -len(suffix)] if publisher and title.endswith(suffix) else title


def to_items(entries: Iterable[FeedEntry], *, default_publisher: str, now: datetime) -> list[Item]:
    """Feed entries from trusted outlets in the last 7 days, as news items (not yet filtered by company)."""
    cutoff = now - timedelta(days=LOOKBACK_DAYS)
    fetched_at = now_iso()
    items: list[Item] = []
    for entry in entries:
        publisher = entry.publisher or default_publisher
        if outlet_group(publisher) is None or entry.published is None or entry.published < cutoff:
            continue
        title = _strip_publisher_suffix(entry.title, publisher)
        summary = "" if entry.summary.startswith(title) else entry.summary
        text = f"{title}\n\n{summary}".strip()
        items.append(
            Item(
                kind="news",
                issuer="news",
                title=title,
                publisher=publisher,
                url=entry.link or None,
                published_at=entry.published.isoformat(),
                fetched_at=fetched_at,
                pages=[text],
                tickers=universe.by_alias(text),
            )
        )
    return items


def select_for(ticker: str, items: Iterable[Item]) -> list[Item]:
    """Items that name `ticker` (first) or its sector, each group newest first, one per title, at most MAX_ITEMS."""
    seen: set[str] = set()
    scored: list[tuple[int, Item]] = []
    for item in items:
        key = re.sub(r"\W+", " ", item.title.lower()).strip()
        score = relevance(item.pages[0], ticker)
        if key in seen or not score:
            continue
        seen.add(key)
        scored.append((score, item))
    scored.sort(key=lambda pair: (pair[0], pair[1].published_at), reverse=True)
    return [item for _, item in scored[:MAX_ITEMS]]


def _google_news(client: httpx.Client, ticker: str, now: datetime) -> list[Item]:
    name = universe.get(ticker).name
    params = {"q": f'"{name}" when:{LOOKBACK_DAYS}d', "hl": "en-IN", "gl": "IN", "ceid": "IN:en"}
    body = get_bytes(client, GOOGLE_NEWS_URL, ALLOWED_HOSTS, params=params)
    return to_items(parse_feed(body), default_publisher="", now=now)


def fetch_outlet_feeds(client: httpx.Client | None = None, *, now: datetime | None = None) -> FetchResult:
    """All trusted-outlet market feed items from the last 7 days (cached 5 minutes). Feeds that fail are skipped."""
    if (hit := _cache.get("outlets")) is not None:
        return hit
    at = now or datetime.now(UTC)
    items: list[Item] = []
    failures = 0
    with client_scope(client) as http:
        for outlet, url in OUTLET_FEEDS.items():
            try:
                items += to_items(parse_feed(get_bytes(http, url, ALLOWED_HOSTS)), default_publisher=outlet, now=at)
            except FetchError:
                failures += 1
    result = FetchResult(items, from_fixture=False)
    if failures < len(OUTLET_FEEDS):
        _cache.put("outlets", result)
    return result


def fetch_news(ticker: str, client: httpx.Client | None = None, *, now: datetime | None = None) -> FetchResult:
    """News that names `ticker` or its sector: live (Google News + outlet feeds), else the bundled snapshot."""
    key = f"news:{ticker}"
    if (hit := _cache.get(key)) is not None:
        return hit
    at = now or datetime.now(UTC)
    live: list[Item] = []
    with client_scope(client) as http:
        with contextlib.suppress(FetchError):
            live += _google_news(http, ticker, at)
        live += fetch_outlet_feeds(http, now=at).items
    selected = select_for(ticker, live)
    if selected:
        result = FetchResult(selected, from_fixture=False)
    else:
        result = FetchResult(load_items([fixture_path("news", file_key(ticker))]), from_fixture=True)
    _cache.put(key, result)
    return report(STATUS_KEY, STATUS_LABEL, result)
