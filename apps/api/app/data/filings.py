"""Exchange filings for one company (pipeline.md §2, "filing" row).

Order of tries:
1. NSE corporate announcements JSON. NSE only answers after a homepage visit has set its cookies,
   so one client makes both requests. NSE often refuses automated clients; we do not try to get round that.
2. BSE announcements JSON for the company's scrip code.
3. The bundled snapshot in `fixtures/filings/<TICKER>/*.json`: the latest results filing text,
   fetched by scripts/build_fixtures.py from the exchange or the company's own site.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

import httpx

from app.data import universe
from app.data.fetch import (
    FIXTURES_DIR,
    FetchError,
    FetchResult,
    Item,
    client_scope,
    file_key,
    get_bytes,
    load_items,
    now_iso,
    report,
)
from app.data.universe import IST

NSE_HOME = "https://www.nseindia.com/"
NSE_ANNOUNCEMENTS = "https://www.nseindia.com/api/corporate-announcements"
NSE_HOSTS = ("www.nseindia.com",)
BSE_ANNOUNCEMENTS = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
BSE_HOSTS = ("api.bseindia.com",)
BSE_ATTACHMENT = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/{name}"
JSON_HEADERS = {"Accept": "application/json, text/plain, */*", "Accept-Language": "en-IN,en;q=0.9"}
LOOKBACK_DAYS = 90
MAX_FILINGS = 5
NSE_TIME_FORMAT = "%d-%b-%Y %H:%M:%S"
STATUS_KEY, STATUS_LABEL = "filings", "Exchange filings"


def _nse_time(raw: str) -> str:
    return datetime.strptime(raw, NSE_TIME_FORMAT).replace(tzinfo=IST).isoformat()


def _bse_time(raw: str) -> str:
    return datetime.fromisoformat(raw.split(".")[0]).replace(tzinfo=IST).isoformat()


def parse_nse(rows: Any, ticker: str) -> list[Item]:
    """NSE announcement rows ({desc, attchmntText, attchmntFile, an_dt, sm_name}) as filing items, newest first."""
    if not isinstance(rows, list):
        raise FetchError("NSE answered with something other than a list")
    fetched_at = now_iso()
    items: list[Item] = []
    for row in rows:
        try:
            text = str(row.get("attchmntText") or "").strip()
            title = str(row["desc"]).strip()
            published = _nse_time(str(row["an_dt"]))
        except (AttributeError, KeyError, ValueError):
            continue
        items.append(
            Item(
                kind="filing",
                issuer=ticker,
                title=f"{row.get('sm_name') or ticker}: {title}",
                publisher="NSE",
                url=str(row.get("attchmntFile") or "") or None,
                published_at=published,
                fetched_at=fetched_at,
                pages=[text or title],
                tickers=[ticker],
            )
        )
    items.sort(key=lambda i: i.published_at, reverse=True)
    return items[:MAX_FILINGS]


def parse_bse(payload: Any, ticker: str) -> list[Item]:
    """BSE rows ({NEWSSUB, HEADLINE, MORE, NEWS_DT, ATTACHMENTNAME, SLONGNAME}) as filing items, newest first."""
    rows = payload.get("Table") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise FetchError("BSE answered without a Table list")
    fetched_at = now_iso()
    items: list[Item] = []
    for row in rows:
        try:
            title = str(row["NEWSSUB"]).strip()
            published = _bse_time(str(row["NEWS_DT"]))
        except (AttributeError, KeyError, ValueError):
            continue
        body = " ".join(str(row.get(k) or "").strip() for k in ("HEADLINE", "MORE")).strip()
        attachment = str(row.get("ATTACHMENTNAME") or "")
        items.append(
            Item(
                kind="filing",
                issuer=ticker,
                title=f"{row.get('SLONGNAME') or ticker}: {title}",
                publisher="BSE",
                url=BSE_ATTACHMENT.format(name=attachment) if attachment else None,
                published_at=published,
                fetched_at=fetched_at,
                pages=[body or title],
                tickers=[ticker],
            )
        )
    items.sort(key=lambda i: i.published_at, reverse=True)
    return items[:MAX_FILINGS]


def _json(body: bytes) -> Any:
    try:
        return json.loads(body)
    except ValueError as exc:
        raise FetchError("response was not JSON") from exc


def fetch_nse(client: httpx.Client, ticker: str) -> list[Item]:
    """NSE announcements: homepage first (sets the cookies NSE checks), then the API on the same client."""
    get_bytes(client, NSE_HOME, NSE_HOSTS)
    params = {"index": "equities", "symbol": ticker}
    return parse_nse(_json(get_bytes(client, NSE_ANNOUNCEMENTS, NSE_HOSTS, params=params)), ticker)


def fetch_bse(client: httpx.Client, ticker: str, *, today: date) -> list[Item]:
    """BSE announcements for the company's scrip code over the last 90 days."""
    params = {
        "pageno": "1",
        "strCat": "-1",
        "strPrevDate": (today - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d"),
        "strScrip": universe.get(ticker).bse_code,
        "strSearch": "P",
        "strToDate": today.strftime("%Y%m%d"),
        "strType": "C",
        "subcategory": "-1",
    }
    return parse_bse(_json(get_bytes(client, BSE_ANNOUNCEMENTS, BSE_HOSTS, params=params)), ticker)


def load_fixture(ticker: str) -> list[Item]:
    """Bundled filings for `ticker`, newest first."""
    folder = FIXTURES_DIR / "filings" / file_key(ticker)
    items = load_items(sorted(folder.glob("*.json"))) if folder.is_dir() else []
    return sorted(items, key=lambda i: i.published_at, reverse=True)


def fetch_filings(ticker: str, client: httpx.Client | None = None, *, today: date | None = None) -> FetchResult:
    """Recent filings for `ticker`: NSE, then BSE, then the bundled snapshot. Blocking: use asyncio.to_thread."""
    universe.get(ticker)  # KeyError for a ticker outside the universe: no arbitrary symbols go to the exchanges
    day = today or datetime.now(IST).date()
    with client_scope(client, JSON_HEADERS) as http:
        for source in ("nse", "bse"):
            try:
                items = fetch_nse(http, ticker) if source == "nse" else fetch_bse(http, ticker, today=day)
            except FetchError:
                continue
            if items:
                return report(STATUS_KEY, STATUS_LABEL, FetchResult(items, from_fixture=False))
    return report(STATUS_KEY, STATUS_LABEL, FetchResult(load_fixture(ticker), from_fixture=True))
