"""The source fetchers: shared plumbing, prices, filings, RBI and news (pipeline.md §2).

No live calls: httpx clients get a MockTransport fed from saved bodies in tests/fixtures/data/,
and yfinance.download is monkeypatched. Fallback tests read the real bundled snapshots.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.data import fetch, filings, news, prices, rbi, source_status, universe
from app.data.fetch import (
    SNAPSHOT_REASON,
    FetchError,
    FetchResult,
    Item,
    TTLCache,
    entry_time,
    get_bytes,
    host_allowed,
    html_to_text,
    load_items,
    parse_feed,
    write_items,
)

SAVED = Path(__file__).resolve().parents[1] / "fixtures" / "data"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
Handler = Callable[[httpx.Request], httpx.Response]


def saved(name: str) -> bytes:
    return (SAVED / name).read_bytes()


def client_for(handler: Handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def offline(_request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("network blocked in tests")


def by_host(routes: dict[str, bytes | int]) -> Handler:
    """Answer each host with a saved body (200) or a bare status code; unknown hosts are offline."""

    def handle(request: httpx.Request) -> httpx.Response:
        answer = routes.get(request.url.host)
        if answer is None:
            return offline(request)
        if isinstance(answer, int):
            return httpx.Response(answer)
        return httpx.Response(200, content=answer)

    return handle


@pytest.fixture(autouse=True)
def status_log(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, str]]]:
    """Capture what the fetchers report to /health, and start each test with empty caches."""
    calls: list[tuple[str, str]] = []
    real_record = source_status.record

    def spy(key: str, label: str, status: source_status.Status, note: str | None = None) -> source_status.SourceStatus:
        calls.append((key, status))
        return real_record(key, label, status, note)

    monkeypatch.setattr(source_status, "record", spy)
    source_status.reset()
    rbi.reset_cache()
    news.reset_cache()
    yield calls
    rbi.reset_cache()
    news.reset_cache()


# ---------- shared plumbing ----------


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://www.rbi.org.in/x.xml", True),
        ("http://www.rbi.org.in/x.xml", False),  # https only
        ("https://www.rbi.org.in.example.com/x", False),
        ("https://rbi-org.in/x", False),
        ("not a url", False),
    ],
)
def test_host_allowed(url: str, ok: bool) -> None:
    assert host_allowed(url, ["www.rbi.org.in"]) is ok


def test_get_bytes_returns_body() -> None:
    with client_for(lambda _r: httpx.Response(200, content=b"hello")) as c:
        assert get_bytes(c, "https://a.example/x", ["a.example"]) == b"hello"


@pytest.mark.parametrize(
    ("handler", "url", "max_bytes", "message"),
    [
        (lambda _r: httpx.Response(200, content=b"x"), "https://evil.example/x", 10, "host not allowed"),
        (lambda _r: httpx.Response(403), "https://a.example/x", 10, "status 403"),
        (lambda _r: httpx.Response(200, content=b"x" * 50), "https://a.example/x", 10, "body over 10 bytes"),
        (offline, "https://a.example/x", 10, "ConnectError"),
    ],
)
def test_get_bytes_failures(handler: Handler, url: str, max_bytes: int, message: str) -> None:
    with client_for(handler) as c, pytest.raises(FetchError, match=message):
        get_bytes(c, url, ["a.example"], max_bytes=max_bytes)


def test_get_bytes_refuses_redirect_off_the_allowlist() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.host == "a.example":
            return httpx.Response(302, headers={"Location": "https://evil.example/y"})
        return httpx.Response(200, content=b"bad")

    with client_for(handle) as c, pytest.raises(FetchError, match="redirected off the allowlist"):
        get_bytes(c, "https://a.example/x", ["a.example"])


def test_new_client_settings() -> None:
    with fetch.new_client({"Accept": "x"}, timeout=2.0) as c:
        assert c.timeout.read == 2.0
        assert c.headers["Accept"] == "x"
        assert "DostResearchDesk" in c.headers["User-Agent"]


def test_ttl_cache_expires() -> None:
    clock = [0.0]
    cache = TTLCache(10, clock=lambda: clock[0])
    result = FetchResult([], from_fixture=False)
    cache.put("k", result)
    clock[0] = 10.0
    assert cache.get("k") is result
    clock[0] = 10.5
    assert cache.get("k") is None
    cache.put("k", result)
    cache.clear()
    assert cache.get("k") is None


def _item(**overrides: Any) -> Item:
    base: dict[str, Any] = {
        "kind": "news",
        "issuer": "news",
        "title": "A title",
        "publisher": "Mint",
        "url": "https://www.livemint.com/a",
        "published_at": "2026-12-08T00:00:00+00:00",
        "fetched_at": "2026-12-09T00:00:00+00:00",
        "pages": ["Some text about HDFC Bank and its deposits."],
    }
    return Item(**{**base, **overrides})


def test_fixture_round_trip_marks_snapshots(tmp_path: Path) -> None:
    path = tmp_path / "news" / "X.json"
    write_items(path, [_item(), _item(title="B", from_fixture=True, trust_reason="ignored")])
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert all("from_fixture" not in row and "trust_reason" not in row for row in on_disk)
    loaded = load_items([path, tmp_path / "missing.json"])
    assert [i.title for i in loaded] == ["A title", "B"]
    assert all(i.from_fixture and i.trust_reason == SNAPSHOT_REASON for i in loaded)


def test_load_items_accepts_a_single_object(tmp_path: Path) -> None:
    path = tmp_path / "one.json"
    path.write_text(json.dumps(_item().to_json()), encoding="utf-8")
    assert len(load_items([path])) == 1


@pytest.mark.parametrize(
    ("result", "status"),
    [
        (FetchResult([], from_fixture=False), "ok"),
        (FetchResult([_item()], from_fixture=True), "fixture"),
        (FetchResult([], from_fixture=True), "down"),
    ],
)
def test_report_status(result: FetchResult, status: str, status_log: list[tuple[str, str]]) -> None:
    assert fetch.report("news", "News RSS", result) is result
    assert status_log == [("news", status)]


def test_file_key() -> None:
    assert fetch.file_key("M&M") == "M_M"
    assert fetch.file_key("../etc") == "___etc"


def test_html_to_text_drops_tags_and_scripts() -> None:
    html = "<p>Repo <b>6.00%</b></p><script>alert('x')</script><style>p{}</style><p>Second &amp; last</p>"
    assert html_to_text(html) == "Repo 6.00% Second & last"
    assert html_to_text(html, blocks=True) == "Repo 6.00%\n\nSecond & last"
    assert html_to_text("<script>never closed") == ""


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"published": "Fri, 04 Dec 2026 10:00:00"}, datetime(2026, 12, 4, 4, 30, tzinfo=UTC)),  # no zone: IST
        ({"published": "Tue, 08 Dec 2026 08:00:00 GMT"}, datetime(2026, 12, 8, 8, 0, tzinfo=UTC)),
        ({"published": "not a date"}, None),
        ({}, None),
    ],
)
def test_entry_time(raw: dict[str, Any], expected: datetime | None) -> None:
    assert entry_time(raw) == expected


def test_parse_feed_reads_google_news_source() -> None:
    entries = parse_feed(saved("google_news.xml"))
    assert entries[0].publisher == "Business Standard"
    assert entries[0].published == datetime(2026, 12, 8, 8, 0, tzinfo=UTC)
    assert "<a" not in entries[0].summary


# ---------- prices ----------


def series(start: float, step: float, n: int = 260) -> list[prices.Close]:
    day0 = date(2025, 12, 1)
    return [{"date": (day0 + timedelta(days=i)).isoformat(), "close": round(start + step * i, 2)} for i in range(n)]


def test_pct_return_and_errors() -> None:
    closes = series(100, 1, 11)
    assert prices.pct_return(closes, 5) == round((110 / 105 - 1) * 100, 2)
    with pytest.raises(ValueError, match="need 12 closes"):
        prices.pct_return(closes, 11)


def test_volatility() -> None:
    flat = series(100, 0, 30)
    assert prices.volatility(flat) == 0.0
    zigzag: list[prices.Close] = [{"date": str(i), "close": 100.0 if i % 2 else 110.0} for i in range(30)]
    assert prices.volatility(zigzag) > 100
    with pytest.raises(ValueError, match="at least 3"):
        prices.volatility(flat[:2])


def test_price_card_numbers_and_text() -> None:
    stock = series(100, 1)  # steady climb: last close is the 52-week high
    nifty = series(1000, 0)  # flat index
    card = prices.price_card("HDFCBANK", stock, nifty)
    assert card["last_close"] == 359.0
    assert card["returns"][5] == round((359 / 354 - 1) * 100, 2)
    assert card["nifty_returns"] == {5: 0.0, 20: 0.0, 60: 0.0}
    assert card["pos_52w"] == 100
    assert card["low_52w"] == 108.0  # only the last 252 closes count
    assert card["text"].startswith("HDFCBANK closed at ₹359.00 on ")
    assert "5-day return +1.4% vs NIFTY 50 +0.0%." in card["text"]
    assert "52-week range ₹108.00 to ₹359.00; the last close sits at 100% of that range." in card["text"]


def test_price_card_flat_range_and_short_history() -> None:
    assert prices.price_card("TCS", series(50, 0), series(50, 0))["pos_52w"] == 50
    with pytest.raises(ValueError, match="need 61 closes"):
        prices.price_card("TCS", series(50, 1, 30), series(50, 0))


def _download_frame(data: dict[str, list[float]]) -> pd.DataFrame:
    index = pd.to_datetime(
        [f"2026-{(i // 28) % 12 + 1:02d}-{i % 28 + 1:02d}" for i in range(len(next(iter(data.values()))))]
    )
    return pd.concat({sym: pd.DataFrame({"Close": closes}, index=index) for sym, closes in data.items()}, axis=1)


def test_download_history_batches_and_skips_nan(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    def fake_download(symbols: list[str], **kwargs: Any) -> pd.DataFrame:
        calls.append({"symbols": symbols, **kwargs})
        return _download_frame({"TCS.NS": [1.0, float("nan"), 3.0], "^NSEI": [float("nan")] * 3})

    monkeypatch.setattr("yfinance.download", fake_download)
    out = prices.download_history(["TCS.NS", "^NSEI", "GONE.NS"])
    assert [c["close"] for c in out["TCS.NS"]] == [1.0, 3.0]
    assert "^NSEI" not in out
    assert "GONE.NS" not in out
    assert len(calls) == 1
    assert calls[0]["period"] == "1y"
    assert calls[0]["auto_adjust"] is True


def test_download_history_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("yfinance.download", lambda *_a, **_k: pd.DataFrame())
    assert prices.download_history(["TCS.NS"]) == {}


def test_fetch_prices_live(monkeypatch: pytest.MonkeyPatch, status_log: list[tuple[str, str]]) -> None:
    climb = [100.0 + i for i in range(100)]
    monkeypatch.setattr("yfinance.download", lambda *_a, **_k: _download_frame({"TCS.NS": climb, "^NSEI": climb}))
    items, from_fixture = prices.fetch_prices(["TCS"])
    assert from_fixture is False
    assert items[0].kind == "prices"
    assert items[0].trust_reason == ""
    assert items[0].tickers == ["TCS"]
    assert items[0].url == "https://finance.yahoo.com/quote/TCS.NS"
    assert status_log == [("prices", "ok")]


def test_fetch_prices_falls_back_per_ticker(monkeypatch: pytest.MonkeyPatch) -> None:
    climb = [100.0 + i for i in range(100)]
    monkeypatch.setattr("yfinance.download", lambda *_a, **_k: _download_frame({"TCS.NS": climb, "^NSEI": climb}))
    items, from_fixture = prices.fetch_prices(["TCS", "HDFCBANK"])
    assert from_fixture is True
    assert [(i.issuer, i.from_fixture) for i in items] == [("TCS", False), ("HDFCBANK", True)]
    assert items[1].trust_reason == SNAPSHOT_REASON


def test_fetch_prices_offline_uses_snapshots(
    monkeypatch: pytest.MonkeyPatch, status_log: list[tuple[str, str]]
) -> None:
    def broken(*_a: object, **_k: object) -> pd.DataFrame:
        raise RuntimeError("yfinance is down")

    monkeypatch.setattr("yfinance.download", broken)
    items, from_fixture = prices.fetch_prices(["HDFCBANK", "M&M"])
    assert from_fixture is True
    assert [i.issuer for i in items] == ["HDFCBANK", "M&M"]
    assert all(i.from_fixture for i in items)
    assert status_log == [("prices", "fixture")]


def test_fetch_prices_without_any_data(monkeypatch: pytest.MonkeyPatch, status_log: list[tuple[str, str]]) -> None:
    monkeypatch.setattr("yfinance.download", lambda *_a, **_k: pd.DataFrame())
    monkeypatch.setattr(prices, "load_fixture_closes", lambda _name: [])
    assert prices.fetch_prices(["TCS"]) == FetchResult([], from_fixture=True)
    assert status_log == [("prices", "down")]


# ---------- RBI ----------


def test_parse_releases_keeps_recent_policy_items() -> None:
    items = rbi.parse_releases(saved("rbi_rss.xml"), now=NOW)
    assert [i.title for i in items] == [
        "Result of the 14-day Variable Rate Repo (VRR) auction",
        "Monetary Policy Statement, 2026-27 Resolution of the Monetary Policy Committee December 2 to 4, 2026",
    ]
    policy = items[1]
    assert policy.published_at == "2026-12-04T04:30:00+00:00"
    assert "6.00 per cent" in policy.pages[0]
    assert "alert" not in policy.pages[0]
    assert policy.publisher == "Reserve Bank of India"


def test_fetch_rbi_live_and_cached(status_log: list[tuple[str, str]]) -> None:
    hits: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hits.append(str(request.url))
        return httpx.Response(200, content=saved("rbi_rss.xml"))

    first = rbi.fetch_rbi(client_for(handle), now=NOW)
    second = rbi.fetch_rbi(client_for(handle), now=NOW)
    assert first.from_fixture is False
    assert len(first.items) == 2
    assert second is first
    assert hits == [rbi.RSS_URL]
    assert status_log == [("rbi", "ok")]


def test_fetch_rbi_offline_uses_snapshot(status_log: list[tuple[str, str]]) -> None:
    items, from_fixture = rbi.fetch_rbi(client_for(offline), now=NOW)
    assert from_fixture is True
    assert items
    assert all(i.kind == "rbi" and i.url and i.url.startswith("https://www.rbi.org.in/") for i in items)
    assert all(i.trust_reason == SNAPSHOT_REASON for i in items)
    assert status_log == [("rbi", "fixture")]


def test_fetch_rbi_with_no_policy_items_uses_snapshot() -> None:
    later = NOW + timedelta(days=60)
    assert rbi.fetch_rbi(
        client_for(lambda _r: httpx.Response(200, content=saved("rbi_rss.xml"))), now=later
    ).from_fixture


# ---------- news ----------


@pytest.mark.parametrize(
    ("publisher", "group"),
    [
        ("Moneycontrol.com", "network18"),
        ("CNBC TV18", "network18"),
        ("The Economic Times", "times"),
        ("bfsi.economictimes.indiatimes.com", "times"),
        ("Mint", "ht"),
        ("The Hindu BusinessLine", "hindu"),
        ("Business Standard", "business-standard"),
        ("Random Blog", None),
        ("economictimes-fake.example", None),
    ],
)
def test_outlet_group(publisher: str, group: str | None) -> None:
    assert news.outlet_group(publisher) == group


def test_relevance() -> None:
    assert news.relevance("HDFC Bank raises rates", "HDFCBANK") == 2
    assert news.relevance("Private banks see deposit growth", "HDFCBANK") == 1
    assert news.relevance("Steel output climbs", "HDFCBANK") == 0


def test_to_items_filters_publisher_and_age() -> None:
    items = news.to_items(parse_feed(saved("google_news.xml")), default_publisher="", now=NOW)
    assert [(i.title, i.publisher) for i in items] == [
        ("HDFC Bank deposits rise 15% in Q2", "Business Standard"),
        ("HDFC Bank deposits rise 15% in Q2", "Moneycontrol.com"),
    ]  # the blog is not allowlisted and the Mint story is older than 7 days
    assert items[0].tickers == ["HDFCBANK"]
    assert items[0].pages == ["HDFC Bank deposits rise 15% in Q2"]  # summary only repeated the title
    assert items[1].pages == ["HDFC Bank deposits rise 15% in Q2\n\nSyndicated copy"]


def test_select_for_ranks_company_items_first_and_dedupes() -> None:
    company = news.to_items(parse_feed(saved("google_news.xml")), default_publisher="", now=NOW)
    outlet = news.to_items(parse_feed(saved("outlet_feed.xml")), default_publisher="Mint", now=NOW)
    picked = news.select_for("HDFCBANK", outlet + company)
    assert [i.title for i in picked] == [
        "HDFC Bank deposits rise 15% in Q2",
        "Private banks see deposit growth outpace loans",
    ]


def test_select_for_caps_items() -> None:
    many = [_item(title=f"HDFC Bank story {i}", published_at=f"2026-12-0{i % 9 + 1}") for i in range(15)]
    assert len(news.select_for("HDFCBANK", many)) == news.MAX_ITEMS


NEWS_ROUTES: dict[str, bytes | int] = {
    "news.google.com": saved("google_news.xml"),
    "www.livemint.com": saved("outlet_feed.xml"),
    "www.moneycontrol.com": 503,
}


def test_fetch_news_live(status_log: list[tuple[str, str]]) -> None:
    result = news.fetch_news("HDFCBANK", client_for(by_host(NEWS_ROUTES)), now=NOW)
    assert result.from_fixture is False
    assert [i.publisher for i in result.items] == ["Business Standard", "Mint"]
    assert news.fetch_news("HDFCBANK", client_for(offline), now=NOW) is result  # cached for 5 minutes
    assert status_log == [("news", "ok")]


def test_fetch_news_sends_the_documented_query() -> None:
    seen: list[httpx.URL] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return offline(request)

    news.fetch_news("M&M", client_for(handle), now=NOW)
    google = next(u for u in seen if u.host == "news.google.com")
    assert google.params["q"] == '"Mahindra & Mahindra" when:7d'
    assert (google.params["hl"], google.params["gl"], google.params["ceid"]) == ("en-IN", "IN", "IN:en")


def test_fetch_news_offline_uses_snapshot(status_log: list[tuple[str, str]]) -> None:
    items, from_fixture = news.fetch_news("HDFCBANK", client_for(offline), now=NOW)
    assert from_fixture is True
    assert items
    assert all(i.from_fixture and i.trust_reason == SNAPSHOT_REASON for i in items)
    assert status_log == [("news", "fixture")]


def test_outlet_feeds_cache_only_when_something_answered() -> None:
    assert news.fetch_outlet_feeds(client_for(offline), now=NOW).items == []
    live = news.fetch_outlet_feeds(client_for(by_host(NEWS_ROUTES)), now=NOW)
    assert len(live.items) == 2
    assert news.fetch_outlet_feeds(client_for(offline), now=NOW) is live


# ---------- filings ----------


def test_parse_nse() -> None:
    items = filings.parse_nse(json.loads(saved("nse_announcements.json")), "HDFCBANK")
    assert [i.title for i in items] == [
        "HDFC Bank Limited: Shareholders meeting",
        "HDFC Bank Limited: Financial Results",
    ]
    assert items[0].published_at == "2026-12-09T16:08:37+05:30"
    assert items[0].url
    assert items[0].url.startswith("https://nsearchives.nseindia.com/")
    assert items[1].url is None
    assert items[1].pages == ["Financial Results"]  # no attachment text: the subject stands in
    with pytest.raises(FetchError):
        filings.parse_nse({"not": "a list"}, "HDFCBANK")


def test_parse_bse() -> None:
    items = filings.parse_bse(json.loads(saved("bse_announcements.json")), "HDFCBANK")
    assert [i.title for i in items] == ["HDFC Bank Ltd: Board Meeting Intimation", "HDFCBANK: Press Release"]
    assert items[0].url == "https://www.bseindia.com/xml-data/corpfiling/AttachLive/abc123.pdf"
    assert items[0].published_at == "2026-12-08T11:20:31+05:30"
    assert items[1].url is None
    with pytest.raises(FetchError):
        filings.parse_bse([], "HDFCBANK")


def test_fetch_filings_nse_first(status_log: list[tuple[str, str]]) -> None:
    hosts: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hosts.append(f"{request.url.host}{request.url.path}")
        if request.url.path == "/":
            return httpx.Response(200, headers={"Set-Cookie": "nsit=abc; Path=/"}, content=b"<html></html>")
        assert request.headers.get("Cookie") == "nsit=abc"  # the homepage cookie rides along
        return httpx.Response(200, content=saved("nse_announcements.json"))

    items, from_fixture = filings.fetch_filings("HDFCBANK", client_for(handle))
    assert from_fixture is False
    assert items[0].publisher == "NSE"
    assert hosts == ["www.nseindia.com/", "www.nseindia.com/api/corporate-announcements"]
    assert status_log == [("filings", "ok")]


def test_fetch_filings_nse_blocked_then_bse() -> None:
    seen: list[httpx.URL] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return by_host({"www.nseindia.com": 403, "api.bseindia.com": saved("bse_announcements.json")})(request)

    items, from_fixture = filings.fetch_filings("HDFCBANK", client_for(handle), today=date(2026, 12, 9))
    assert from_fixture is False
    assert items[0].publisher == "BSE"
    bse = seen[-1]
    assert bse.params["strScrip"] == "500180"
    assert (bse.params["strPrevDate"], bse.params["strToDate"]) == ("20260910", "20261209")


def test_fetch_filings_non_json_and_empty_fall_through() -> None:
    routes: dict[str, bytes | int] = {"www.nseindia.com": b"<html>blocked</html>", "api.bseindia.com": b'{"Table": []}'}
    items, from_fixture = filings.fetch_filings("TCS", client_for(by_host(routes)))
    assert from_fixture is True
    assert items[0].kind == "filing"


def test_fetch_filings_offline_uses_snapshot(status_log: list[tuple[str, str]]) -> None:
    items, from_fixture = filings.fetch_filings("M&M", client_for(offline))
    assert from_fixture is True
    assert items[0].paged is True
    assert all(i.trust_reason == SNAPSHOT_REASON for i in items)
    assert status_log == [("filings", "fixture")]


def test_fetch_filings_rejects_tickers_outside_the_universe() -> None:
    with pytest.raises(KeyError):
        filings.fetch_filings("../../etc", client_for(offline))


def test_load_fixture_for_a_missing_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(filings, "FIXTURES_DIR", tmp_path)
    assert filings.load_fixture("TCS") == []


# ---------- the bundled snapshots themselves ----------


@pytest.mark.parametrize("ticker", universe.TICKERS)
def test_every_stock_has_a_price_snapshot_and_a_real_filing(ticker: str) -> None:
    closes = prices.load_fixture_closes(fetch.file_key(ticker))
    assert len(closes) >= prices.MIN_CLOSES
    docs = filings.load_fixture(ticker)
    assert docs, f"{ticker} has no bundled filing"
    for doc in docs:
        assert doc.url
        assert doc.url.startswith("https://")
        assert doc.fetched_at
        assert any(len(page) > 200 for page in doc.pages)


def test_benchmark_snapshot_exists() -> None:
    assert len(prices.load_fixture_closes(prices.BENCHMARK_KEY)) >= prices.MIN_CLOSES
    assert prices.load_fixture_closes("NOT_A_FILE") == []


def test_fixture_payload_records_where_and_when() -> None:
    payload = prices.fixture_payload("TCS.NS", series(1, 1, 2))
    assert payload["symbol"] == "TCS.NS"
    assert payload["source"] == prices.PUBLISHER
    assert payload["fetched_at"]


def test_every_fetcher_serves_snapshots_with_the_network_blocked(
    monkeypatch: pytest.MonkeyPatch, status_log: list[tuple[str, str]]
) -> None:
    def broken(*_a: object, **_k: object) -> pd.DataFrame:
        raise OSError("blocked")

    monkeypatch.setattr("yfinance.download", broken)
    results = [
        prices.fetch_prices(["HDFCBANK"]),
        filings.fetch_filings("HDFCBANK", client_for(offline)),
        rbi.fetch_rbi(client_for(offline), now=NOW),
        news.fetch_news("HDFCBANK", client_for(offline), now=NOW),
    ]
    assert all(r.from_fixture and r.items for r in results)
    assert sorted(status_log) == [
        ("filings", "fixture"),
        ("news", "fixture"),
        ("prices", "fixture"),
        ("rbi", "fixture"),
    ]


def test_health_reports_snapshot_sources(client: TestClient) -> None:
    filings.fetch_filings("HDFCBANK", client_for(offline))
    rows = {row["key"]: row for row in client.get("/health").json()["data_sources"]}
    assert rows["filings"]["status"] == "fixture"
    assert rows["filings"]["label"] == "Exchange filings"
    assert rows["filings"]["note"] == "Using the bundled snapshot"
