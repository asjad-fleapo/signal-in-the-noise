"""Shared plumbing for the source fetchers (prices, filings, RBI, news).

Rules from design/dost/logic/pipeline.md §2:
1. Every fetcher has a 6 s timeout and returns `FetchResult(items, from_fixture)`.
2. When the live source fails, it serves the bundled snapshot in `app/store/fixtures/<kind>/`, and
   each fixture item carries `trust_reason = SNAPSHOT_REASON` so the receipt says it is a snapshot.

Only hosts on a fetcher's allowlist are requested (no user-supplied URLs), bodies are capped in size,
and everything fetched is parsed as data, never rendered or evaluated.
"""

from __future__ import annotations

import calendar
import email.utils
import json
import logging
import re
import time
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Literal, NamedTuple
from urllib.parse import urlsplit

import feedparser  # type: ignore[import-untyped]  # ships no type information
import httpx

from app.data import source_status

logger = logging.getLogger(__name__)

FETCH_TIMEOUT_S = 6.0
MAX_BODY_BYTES = 3_000_000  # an RSS feed or announcements JSON is far smaller; anything bigger is refused
# Identifies the project, carries no personal data. NSE and BSE need a browser-like one (see filings.py).
USER_AGENT = "Mozilla/5.0 (compatible; DostResearchDesk/0.1; +education project, paper trades only)"
FIXTURES_DIR = Path(__file__).resolve().parents[1] / "store" / "fixtures"
SNAPSHOT_REASON = "Bundled snapshot of an official document"

Kind = Literal["prices", "filing", "rbi", "news"]
Status = Literal["ok", "stale", "fixture", "down"]


class FetchError(Exception):
    """A live fetch failed (network, status, size, host or parse). The caller falls back to fixtures."""


@dataclass(frozen=True)
class Item:
    """One fetched document, ready for `citations.store.add_source`.

    `pages` holds text per page (PDF) or a single page (RSS title + summary, a price card).
    `issuer` is the ticker for company documents, "rbi" for RBI, "news" for news.
    """

    kind: Kind
    issuer: str
    title: str
    publisher: str
    url: str | None
    published_at: str
    fetched_at: str
    pages: list[str]
    paged: bool = False
    from_fixture: bool = False
    trust_reason: str = ""
    tickers: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        """The fixture-file shape (the snapshot flags are added back on load)."""
        data = asdict(self)
        del data["from_fixture"], data["trust_reason"]
        return data


class FetchResult(NamedTuple):
    """What every fetcher returns: unpacks as `items, from_fixture = fetch_x(...)`."""

    items: list[Item]
    from_fixture: bool


class TTLCache:
    """A small in-memory cache of fetch results, keyed by string, each entry kept for `ttl_s` seconds."""

    def __init__(self, ttl_s: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl_s = ttl_s
        self.clock = clock
        self._entries: dict[str, tuple[float, FetchResult]] = {}

    def get(self, key: str) -> FetchResult | None:
        """The cached result for `key` if it is younger than the TTL, else None."""
        hit = self._entries.get(key)
        if hit is None or self.clock() - hit[0] > self.ttl_s:
            return None
        return hit[1]

    def put(self, key: str, value: FetchResult) -> None:
        """Store `value` under `key`, stamped now."""
        self._entries[key] = (self.clock(), value)

    def clear(self) -> None:
        """Forget everything (tests, and after a full run)."""
        self._entries.clear()


def now_iso() -> str:
    """Current UTC time, ISO 8601 to the second."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def host_allowed(url: str, hosts: Iterable[str]) -> bool:
    """True when `url` is https and its host is one of `hosts` exactly (no suffix tricks like rbi.org.in.evil.com)."""
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "") in set(hosts)


def new_client(headers: dict[str, str] | None = None, *, timeout: float = FETCH_TIMEOUT_S) -> httpx.Client:
    """An httpx client with the fetch timeout (6 s unless a script asks for more), redirects on, our User-Agent."""
    return httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, **(headers or {})},
    )


def client_scope(
    client: httpx.Client | None, headers: dict[str, str] | None = None
) -> AbstractContextManager[httpx.Client]:
    """Use the caller's client as is (tests inject a mock transport), or open and later close a new one."""
    return nullcontext(client) if client is not None else new_client(headers)


def get_bytes(
    client: httpx.Client,
    url: str,
    hosts: Iterable[str],
    *,
    params: dict[str, str] | None = None,
    max_bytes: int = MAX_BODY_BYTES,
) -> bytes:
    """GET `url` (allowlisted host only) and return the body, refusing anything over `max_bytes`.

    Raises FetchError for a host off the list, a non-200 status, an oversized body or a network error.
    """
    if not host_allowed(url, hosts):
        raise FetchError(f"host not allowed: {urlsplit(url).hostname}")
    try:
        with client.stream("GET", url, params=params) as resp:
            if resp.status_code != httpx.codes.OK:
                raise FetchError(f"status {resp.status_code} from {urlsplit(url).hostname}")
            if not host_allowed(str(resp.url), hosts):
                raise FetchError(f"redirected off the allowlist to {resp.url.host}")
            body = bytearray()
            for chunk in resp.iter_bytes():
                body.extend(chunk)
                if len(body) > max_bytes:
                    raise FetchError(f"body over {max_bytes} bytes")
            return bytes(body)
    except httpx.HTTPError as exc:
        raise FetchError(f"{type(exc).__name__} for {urlsplit(url).hostname}") from exc


def fixture_path(kind_dir: str, name: str) -> Path:
    """Path of a fixture file; `name` is made filesystem-safe ("M&M" becomes "M_M")."""
    return FIXTURES_DIR / kind_dir / f"{file_key(name)}.json"


def file_key(name: str) -> str:
    """Filesystem-safe form of a ticker or name: letters, digits, '-' and '_' only."""
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)


def load_items(paths: Iterable[Path]) -> list[Item]:
    """Read fixture files (each a JSON object or a list of them) as snapshot items. Missing files are skipped."""
    items: list[Item] = []
    for path in paths:
        if not path.is_file():
            continue
        raw = json.loads(path.read_text(encoding="utf-8"))
        for row in raw if isinstance(raw, list) else [raw]:
            items.append(Item(**row, from_fixture=True, trust_reason=SNAPSHOT_REASON))
    return items


def write_items(path: Path, items: list[Item]) -> None:
    """Write items as a fixture file (pretty JSON, stable key order, trailing newline)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [item.to_json() for item in items]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def report(key: str, label: str, result: FetchResult, note: str | None = None) -> FetchResult:
    """Tell /health how a source did (ok, fixture or down) and pass the result through."""
    if result.from_fixture:
        status: Status = "fixture" if result.items else "down"
        note = note or ("Using the bundled snapshot" if result.items else "Live source and snapshot both unavailable")
    else:
        status = "ok"
    source_status.record(key, label, status, note)
    return result


@dataclass(frozen=True)
class FeedEntry:
    """One RSS item reduced to plain text. `publisher` is the item's <source> (Google News) or ''."""

    title: str
    summary: str
    link: str
    published: datetime | None
    publisher: str


SKIP_TAGS = frozenset({"script", "style", "noscript", "template"})
BLOCK_TAGS = frozenset({"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"})


class _TextOnly(HTMLParser):
    """Collects text nodes and drops every tag, so HTML is read as data and never rendered.

    Script and style contents are skipped. With `blocks`, block-level tags become paragraph breaks.
    """

    def __init__(self, *, blocks: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks = blocks
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            self._skipping += 1
        elif self.blocks and tag in BLOCK_TAGS:
            self.parts.append("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS:
            self._skipping = max(0, self._skipping - 1)
        elif self.blocks and tag in BLOCK_TAGS:
            self.parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)


def html_to_text(html: str, *, blocks: bool = False) -> str:
    """Plain text of an HTML fragment: spaces collapsed, and with `blocks`, one blank line between blocks."""
    parser = _TextOnly(blocks=blocks)
    parser.feed(html)
    parser.close()
    text = "".join(parser.parts) if blocks else " ".join(parser.parts)
    if not blocks:
        return re.sub(r"\s+", " ", text).strip()
    paragraphs = (re.sub(r"\s+", " ", para).strip() for para in re.split(r"\n\s*\n", text))
    return "\n\n".join(p for p in paragraphs if p)


FEED_LOCAL_TZ = timezone(timedelta(hours=5, minutes=30))  # IST: Indian feeds that omit the zone (RBI's does)


def entry_time(raw: dict[str, Any]) -> datetime | None:
    """An entry's publish time in UTC. A date without a zone is read as IST; an unreadable one gives None."""
    # dict.get reads the stored keys only: feedparser's own lookups alias `updated` with a DeprecationWarning.
    stamp = dict.get(raw, "published_parsed") or dict.get(raw, "updated_parsed")
    if stamp:
        return datetime.fromtimestamp(calendar.timegm(stamp), UTC)
    text = str(dict.get(raw, "published") or dict.get(raw, "updated") or "")
    try:
        parsed = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=FEED_LOCAL_TZ)).astimezone(UTC)


def parse_feed(body: bytes) -> list[FeedEntry]:
    """Parse RSS/Atom bytes (already fetched by us: feedparser never touches the network here)."""
    parsed = feedparser.parse(body)
    entries: list[FeedEntry] = []
    for raw in parsed.entries:
        source = raw.get("source") or {}
        entries.append(
            FeedEntry(
                title=html_to_text(str(raw.get("title", ""))),
                summary=html_to_text(str(raw.get("summary", ""))),
                link=str(raw.get("link", "")),
                published=entry_time(raw),
                publisher=str(source.get("title", "")),
            )
        )
    return entries
