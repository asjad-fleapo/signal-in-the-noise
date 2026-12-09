"""Source packs: each stock's scanned, verified and capped passages (design/dost/logic/pipeline.md §2, no LLM).

For one stock the pack builder

1. takes the price card from one batch download for the whole run (`warm_prices`), and fetches the
   filings, the RBI releases and the news (each fetcher falls back to its bundled snapshot);
2. runs the injection scanner on every news and RBI body *before* storage. A hit drops the item and
   writes a `feed` row with `trust = "injection"` (trust-and-injection.md §1); nothing from it is stored
   as a source or reaches a prompt;
3. stores the rest as `verified` sources (news only from the trusted-outlet allowlist) and reads back
   only verified passages, ranked and capped at 24 (price card, RBI, news, then filings);
4. lists the feed items about the stock that were not verified as `excluded` notes: title and reason
   only, never a body (trust-and-injection.md §5).

Everything here is blocking (yfinance, httpx, sqlite): call it through `asyncio.to_thread`.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.citations.store import SourceKind, StoredPassage, add_source, get_passages
from app.citations.verifier import Pack
from app.data import filings, news, prices, rbi, universe
from app.data.fetch import SNAPSHOT_REASON, FetchResult, Item, file_key, fixture_path, load_items, report
from app.domain.models import ExcludedItem, FeedItem, Source, Trust
from app.feed import repo as feed_repo
from app.feed.ingest import injection_reasons
from app.guardrails.injection_scanner import scan_text
from app.guardrails.isolation import DocPassage
from app.guardrails.trust_ladder import INJECTION_REASON
from app.store.db import session

logger = logging.getLogger(__name__)

MAX_PASSAGES = 24  # passages sent to the agents per stock (about 4,500 input tokens)
MAX_FILINGS = 2  # latest results + latest material announcement
MAX_RBI = 1
MAX_NEWS = 5
RBI_PASSAGES = 2  # an RBI release is long; its first passages carry the decision
NEWS_PASSAGES = 1  # a news item is a headline and summary: one passage
MAX_EXCLUDED = 20  # excluded notes shown to the Skeptic
EXCLUDED_TRUSTS: tuple[Trust, ...] = ("unverified", "rejected", "injection")

# Packs are built in worker threads, several at once, and share documents (the RBI release, sector news).
# The store's check-then-insert is not atomic across connections, so source writes go one at a time.
_store_lock = threading.Lock()

PackKind = Literal["prices", "filing", "rbi", "news"]
KIND_ORDER: tuple[PackKind, ...] = ("prices", "rbi", "news", "filing")  # ranking for the 24-passage cap
SOURCE_LABELS: dict[PackKind, str] = {
    "prices": "NSE prices (delayed, yfinance)",
    "filing": "Exchange filings",
    "rbi": "RBI releases",
    "news": "News RSS",
}
SNAPSHOT_SUFFIX = " (snapshot)"
PRICE_REASON = "Computed by us from NSE closing prices (delayed)."
FILING_REASON = "Filed by the company with the stock exchange."
RBI_REASON = "Published by the Reserve Bank of India."


@dataclass(frozen=True)
class Fetchers:
    """The live fetchers a pack uses; each returns `FetchResult(items, from_fixture)`. Swappable for offline runs."""

    filings: Callable[[str], FetchResult] = filings.fetch_filings
    news: Callable[[str], FetchResult] = news.fetch_news
    rbi: Callable[[], FetchResult] = rbi.fetch_rbi


def _fixture_filings(ticker: str) -> FetchResult:
    return FetchResult(filings.load_fixture(ticker), from_fixture=True)


def _fixture_news(ticker: str) -> FetchResult:
    return FetchResult(load_items([fixture_path("news", file_key(ticker))]), from_fixture=True)


def _fixture_rbi() -> FetchResult:
    return FetchResult(load_items([fixture_path("rbi", rbi.FIXTURE)]), from_fixture=True)


LIVE = Fetchers()  # the real fetchers, each with its snapshot fallback
OFFLINE = Fetchers(filings=_fixture_filings, news=_fixture_news, rbi=_fixture_rbi)  # bundled snapshots only


# ---------- prices: one batch for the run ----------


@dataclass(frozen=True)
class Quote:
    """A stock's last close and its 1-day change, the ledger's base price."""

    close: float
    change_pct: float


@dataclass(frozen=True)
class PriceBook:
    """Price cards and base closes for a run, from one yfinance batch (snapshot per missing symbol)."""

    cards: dict[str, Item]
    quotes: dict[str, Quote]
    nifty_close: float
    from_fixture: bool


def _quote(closes: Sequence[prices.Close]) -> Quote | None:
    if not closes:
        return None
    change = prices.pct_return(closes, 1) if len(closes) > 1 else 0.0
    return Quote(close=closes[-1]["close"], change_pct=change)


def warm_prices(
    tickers: Sequence[str], download: Callable[[Sequence[str]], dict[str, list[prices.Close]]] | None = None
) -> PriceBook:
    """One batch download for `tickers` and NIFTY 50; any symbol without enough history uses its snapshot."""
    symbols = [universe.get(t).yf for t in tickers] + [prices.BENCHMARK]
    try:
        live = (download or prices.download_history)(symbols)
    except Exception:  # yfinance raises many network and parse errors; the snapshot takes over
        logger.warning("price batch download failed; using bundled snapshots")
        live = {}
    nifty = live.get(prices.BENCHMARK, [])
    snapshot = len(nifty) < prices.MIN_CLOSES
    if snapshot:
        nifty = prices.load_fixture_closes(prices.BENCHMARK_KEY)
    cards: dict[str, Item] = {}
    quotes: dict[str, Quote] = {}
    for ticker in tickers:
        closes = live.get(universe.get(ticker).yf, [])
        stale = len(closes) < prices.MIN_CLOSES
        if stale:
            closes = prices.load_fixture_closes(file_key(ticker))
        snapshot = snapshot or stale
        if (quote := _quote(closes)) is not None:
            quotes[ticker] = quote
        try:
            cards[ticker] = prices.card_item(ticker, closes, nifty, from_fixture=stale)
        except ValueError:  # not enough history for a card: the stock simply has no price passage
            continue
    nifty_close = nifty[-1]["close"] if nifty else 0.0
    result = FetchResult(list(cards.values()), from_fixture=snapshot or not cards)
    report(prices.STATUS_KEY, prices.STATUS_LABEL, result)
    return PriceBook(cards=cards, quotes=quotes, nifty_close=nifty_close, from_fixture=result.from_fixture)


# ---------- the pack ----------


@dataclass(frozen=True)
class StockPack:
    """What one stock's agents may read: verified passages (ranked, capped), their sources, excluded notes."""

    ticker: str
    passages: tuple[StoredPassage, ...]
    sources: tuple[Source, ...]
    excluded: tuple[ExcludedItem, ...] = ()
    price_card_id: str | None = None
    snapshot_kinds: frozenset[str] = field(default_factory=frozenset)
    quarantined: int = 0  # items the scanner dropped while building this pack

    def docs(self) -> list[DocPassage]:
        """The passages as prompt material (id, kind, date, text)."""
        by_id = {s.id: s for s in self.sources}
        out: list[DocPassage] = []
        for p in self.passages:
            source = by_id[p["source_id"]]
            out.append(DocPassage(id=p["id"], text=p["text"], kind=source.kind, date=source.published_at[:10]))
        return out

    def verifier_pack(self, keep: set[str] | None = None) -> Pack:
        """The citation pack for the Verifier: these passages (or only `keep`), their sources, the company names."""
        stock = universe.get(self.ticker)
        passages = [p for p in self.passages if keep is None or p["id"] in keep]
        return Pack.build(passages, self.sources, (stock.name, stock.ticker, *stock.aliases))


def _slug(item: Item) -> str:
    return f"{item.kind}_{item.published_at[:10]}_{item.title}"


def _news_reason(item: Item) -> str:
    reason = f"Reported by {item.publisher}, a trusted news outlet."
    return reason + " Bundled snapshot." if item.from_fixture else reason


def _trust_reason(item: Item) -> str | None:
    """Why the item is verified, or None when it may not become a source (news off the outlet allowlist)."""
    if item.kind == "news":
        return _news_reason(item) if news.outlet_group(item.publisher) else None
    if item.from_fixture:
        return item.trust_reason or SNAPSHOT_REASON
    return {"prices": PRICE_REASON, "filing": FILING_REASON, "rbi": RBI_REASON}[item.kind]


def _quarantine(item: Item, ticker: str, text: str) -> None:
    """Record a scanner hit as a `feed` row with trust "injection" (once per document); nothing else is kept."""
    result = scan_text(text)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    with session() as conn:
        if feed_repo.find_by_sha(conn, digest) is not None:
            return
        feed_repo.insert(
            conn,
            FeedItem(
                id="",
                received_at=universe.now_ist().isoformat(timespec="seconds"),
                origin="rbi" if item.kind == "rbi" else "rss",
                title=item.title,
                body_preview="",
                claimed_source=item.publisher or None,
                url=item.url,
                tickers=[ticker] if item.kind == "news" else [],
                trust="injection",
                trust_reason=INJECTION_REASON,
                reasons=injection_reasons(result),
                injection=result.injection(),
            ),
            digest,
        )
    logger.warning("pack %s: %s item quarantined by the injection scanner", ticker, item.kind)


def _scanned_out(item: Item, ticker: str) -> bool:
    """Scan a news or RBI body before anything is stored; a hit is quarantined and the item dropped."""
    text = "\n\n".join(item.pages)
    if item.kind not in ("news", "rbi") or not scan_text(text).hit:
        return False
    _quarantine(item, ticker, text)
    return True


def _store(item: Item) -> Source | None:
    """Store a verified source, or None when the item may not become one."""
    text = "\n\n".join(item.pages)
    reason = _trust_reason(item)
    if reason is None or not text.strip():
        return None
    kind: SourceKind = item.kind
    return add_source(
        kind=kind,
        issuer=item.issuer,
        slug=_slug(item),
        title=item.title,
        publisher=item.publisher,
        url=item.url,
        published_at=item.published_at,
        pages=item.pages,
        trust="verified",
        trust_reason=reason,
        paged=item.paged,
        fetched_at=item.fetched_at,
    )


def _excluded(ticker: str) -> list[ExcludedItem]:
    """Feed items naming `ticker` that were not verified: title and our reason only (pipeline.md §2.4)."""
    with session() as conn:
        items = feed_repo.list_items(conn, trusts=EXCLUDED_TRUSTS, tickers=[ticker], limit=MAX_EXCLUDED)
    return [
        ExcludedItem(
            feed_id=i.id,
            trust=i.trust,
            title=i.title,
            reason=i.trust_reason or (i.reasons[0].text if i.reasons else "Not verified"),
        )
        for i in items
    ]


def rank(passages_by_kind: dict[PackKind, list[StoredPassage]], cap: int = MAX_PASSAGES) -> list[StoredPassage]:
    """The pack's passages in `KIND_ORDER`, cut at `cap`: the price card and RBI first, filings fill the rest."""
    out: list[StoredPassage] = []
    for kind in KIND_ORDER:
        out.extend(passages_by_kind.get(kind, [])[: cap - len(out)])
    return out


def _passages_for(kind: PackKind, source: Source) -> list[StoredPassage]:
    passages = get_passages(source.id, for_agents=True)
    limit = {"rbi": RBI_PASSAGES, "news": NEWS_PASSAGES}.get(kind)
    return passages[:limit] if limit is not None else passages


def build_pack(ticker: str, price_card: Item | None, fetchers: Fetchers | None = None) -> StockPack:
    """Fetch, scan, store and read back one stock's verified passages (pipeline.md §2). Blocking."""
    fetchers = fetchers or LIVE
    fetched: list[tuple[PackKind, FetchResult, int]] = [
        ("filing", fetchers.filings(ticker), MAX_FILINGS),
        ("rbi", fetchers.rbi(), MAX_RBI),
        ("news", fetchers.news(ticker), MAX_NEWS),
    ]
    if price_card is not None:
        fetched.insert(0, ("prices", FetchResult([price_card], price_card.from_fixture), 1))
    sources: list[Source] = []
    by_kind: dict[PackKind, list[StoredPassage]] = {}
    snapshots: set[str] = set()
    dropped = 0
    price_id: str | None = None
    for kind, result, limit in fetched:
        kept = 0
        for item in result.items:
            if kept >= limit:
                break
            with _store_lock:
                if _scanned_out(item, ticker):
                    dropped += 1
                    continue
                source = _store(item)
            if source is None:
                continue
            kept += 1
            if item.from_fixture:
                snapshots.add(kind)
            passages = _passages_for(kind, source)
            if kind == "prices" and passages:
                price_id = passages[0]["id"]
            sources.append(source)
            by_kind.setdefault(kind, []).extend(passages)
    return StockPack(
        ticker=ticker,
        passages=tuple(rank(by_kind)),
        sources=tuple(sources),
        excluded=tuple(_excluded(ticker)),
        price_card_id=price_id,
        snapshot_kinds=frozenset(snapshots),
        quarantined=dropped,
    )


def data_sources(snapshot_kinds: set[str], price_snapshot: bool) -> list[str]:
    """`Run.data_sources`: one label per kind, "(snapshot)" where a bundled snapshot was used."""
    kinds = set(snapshot_kinds) | ({"prices"} if price_snapshot else set())
    return [label + (SNAPSHOT_SUFFIX if kind in kinds else "") for kind, label in SOURCE_LABELS.items()]
