"""Evidence for the trust ladder: gathered live for real input, or read from saved copies for presets and samples.

Live (`live_evidence`): our own fetch of the item's link when it points at an official site (any other domain
fails the official check without being fetched), RBI releases, exchange filings and outlet headlines for the
named stocks. The lookups run in parallel inside a 5 s budget; anything slower or failing counts as not found.
There is no live social API, so live evidence never has posts (`coordination` reads "No posting data").

Saved (`load_preset`, `saved_evidence`): `app/store/fixtures/trust/{preset}.json` and the seeded samples.
Only the preset and seed paths call these, so text pasted free-form is always checked live.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, get_args

from app.data import fetch as data_fetch
from app.data import filings, news, rbi, url_fetch
from app.data.fetch import Item
from app.guardrails.trust_ladder import Claim, Evidence, Headline, Origin, Page, Post, is_official_url

logger = logging.getLogger(__name__)

TRUST_FIXTURES = Path(__file__).resolve().parents[1] / "store" / "fixtures" / "trust"
PRESETS = ("rate_hike", "fake_fraud")
Preset = Literal["rate_hike", "fake_fraud"]
BUDGET_S = 5.0
MAX_TICKERS = 3  # lookups per item; a post naming 10 stocks does not get 30 fetches
PAGE_CHARS = 20_000  # only the start of a fetched page is compared with the claim

Gatherer = Callable[[Claim], Evidence]


def _time(raw: str | None) -> datetime | None:
    return datetime.fromisoformat(raw) if raw else None


def _headline(item: Item) -> Headline:
    return Headline(
        title=item.title,
        publisher=item.publisher,
        url=item.url,
        published_at=_time(item.published_at),
        issuer=item.issuer.upper() if item.kind == "filing" else "",
    )


def _page_text(fetched: url_fetch.Fetched) -> str:
    if "html" in fetched.content_type:
        return data_fetch.html_to_text(fetched.text(), blocks=True)[:PAGE_CHARS]
    return fetched.text()[:PAGE_CHARS]


def _fetch_page(url: str, mirror_hosts: Sequence[str]) -> tuple[Page | None, str | None]:
    if not is_official_url(url, mirror_hosts):
        return None, None  # not an official site: the ladder fails it on the domain alone
    try:
        fetched = url_fetch.fetch(url)
    except url_fetch.UrlRefusedError as exc:
        return None, exc.message
    return Page(url=fetched.url, status=fetched.status, text=_page_text(fetched)), None


def live_evidence(claim: Claim, *, mirror_hosts: Sequence[str] = ()) -> Evidence:
    """Gather evidence for `claim` from live sources, in parallel, within BUDGET_S."""
    tickers = claim.tickers[:MAX_TICKERS]
    pool = ThreadPoolExecutor(max_workers=4 + 2 * len(tickers))
    page_job = pool.submit(_fetch_page, claim.url, mirror_hosts) if claim.url else None
    rbi_job = pool.submit(rbi.fetch_rbi)
    outlet_job = pool.submit(news.fetch_outlet_feeds)
    filing_jobs = [pool.submit(filings.fetch_filings, t) for t in tickers]
    news_jobs = [pool.submit(news.fetch_news, t) for t in tickers]
    jobs: list[Future[Any]] = [j for j in (page_job, rbi_job, outlet_job, *filing_jobs, *news_jobs) if j is not None]
    wait(jobs, timeout=BUDGET_S)
    pool.shutdown(wait=False, cancel_futures=True)

    def items(job: Future[Any]) -> list[Item]:
        if not job.done() or job.exception() is not None:
            if job.done():
                logger.warning("evidence lookup failed: %r", job.exception())
            return []
        return list(job.result().items)

    page, page_error = (None, None)
    if page_job is not None:
        if page_job.done() and page_job.exception() is None:
            page, page_error = page_job.result()
        else:
            page_error = "Could not open the link in time"
    return Evidence(
        page=page,
        page_error=page_error,
        official_entries=tuple(_headline(i) for i in items(rbi_job)),
        filings=tuple(_headline(i) for job in filing_jobs for i in items(job)),
        headlines=tuple(_headline(i) for job in (outlet_job, *news_jobs) for i in items(job)),
        posts=None,
    )


# ---------- saved copies (presets and seeded samples only) ----------


def _saved_headline(row: dict[str, Any]) -> Headline:
    return Headline(
        title=str(row["title"]),
        publisher=str(row.get("publisher", "")),
        url=row.get("url"),
        published_at=_time(row.get("published_at")),
        issuer=str(row.get("issuer", "")),
    )


def saved_evidence(data: dict[str, Any]) -> Evidence:
    """Evidence from a saved-copies object (the `evidence` part of a preset or seed entry)."""
    page = data.get("page")
    posts = data.get("posts")
    return Evidence(
        page=Page(url=page["url"], status=int(page["status"]), text=page["text"]) if page else None,
        official_entries=tuple(_saved_headline(r) for r in data.get("official_entries", [])),
        filings=tuple(_saved_headline(r) for r in data.get("filings", [])),
        headlines=tuple(_saved_headline(r) for r in data.get("headlines", [])),
        posts=None
        if posts is None
        else tuple(
            Post(
                account=str(p["account"]),
                text=str(p["text"]),
                at=datetime.fromisoformat(p["at"]),
                account_age_days=int(p["account_age_days"]),
            )
            for p in posts
        ),
        saved=True,
        as_of=_time(data.get("as_of")),
    )


@dataclass(frozen=True)
class PresetItem:
    """A bundled sample item and the saved evidence it is checked against."""

    origin: Origin
    title: str
    body: str
    url: str | None
    claimed_source: str | None
    evidence: Evidence


def load_preset(name: str) -> PresetItem:
    """The preset's sample item and saved evidence. Raises KeyError for an unknown preset name."""
    if name not in PRESETS:
        raise KeyError(name)
    data = json.loads((TRUST_FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    item = data["item"]
    origin = item["origin"]
    if origin not in get_args(Origin):
        raise ValueError(f"preset {name} has an unknown origin {origin!r}")
    return PresetItem(
        origin=origin,
        title=item["title"],
        body=item.get("body", ""),
        url=item.get("url"),
        claimed_source=item.get("claimed_source"),
        evidence=saved_evidence(data["evidence"]),
    )
