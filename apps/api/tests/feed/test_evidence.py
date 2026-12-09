"""Evidence: live lookups (all faked here), the 5 s budget, and saved copies gated to presets."""

from __future__ import annotations

import threading
from datetime import datetime

import pytest

from app.data import filings, news, rbi, url_fetch
from app.data.fetch import FetchResult, Item, Kind
from app.feed import evidence
from app.guardrails.trust_ladder import Claim

T0 = datetime.fromisoformat("2026-12-09T15:00:00+05:30")
RBI_URL = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=64116"


def doc(kind: Kind, issuer: str, title: str, publisher: str = "Pub") -> Item:
    return Item(
        kind=kind,
        issuer=issuer,
        title=title,
        publisher=publisher,
        url=None,
        published_at="2026-12-09T10:00:00+05:30",
        fetched_at="2026-12-09T10:00:00+05:30",
        pages=[title],
    )


@pytest.fixture
def fake_sources(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def record(name: str, items: list[Item]) -> object:
        def fn(*args: object, **_kw: object) -> FetchResult:
            calls.append(f"{name}{args}")
            return FetchResult(items, from_fixture=False)

        return fn

    monkeypatch.setattr(rbi, "fetch_rbi", record("rbi", [doc("rbi", "rbi", "RBI raises repo rate")]))
    monkeypatch.setattr(news, "fetch_outlet_feeds", record("outlets", [doc("news", "news", "Markets", "Mint")]))
    monkeypatch.setattr(news, "fetch_news", record("news", [doc("news", "news", "TCS story", "Reuters")]))
    monkeypatch.setattr(filings, "fetch_filings", record("filings", [doc("filing", "TCS", "TCS results")]))
    return calls


def test_live_evidence_gathers_every_lookup(fake_sources: list[str]) -> None:
    ev = evidence.live_evidence(Claim(text="TCS news", tickers=("TCS",), received_at=T0))
    assert [h.title for h in ev.official_entries] == ["RBI raises repo rate"]
    assert [h.issuer for h in ev.filings] == ["TCS"]
    assert {h.publisher for h in ev.headlines} == {"Mint", "Reuters"}
    assert ev.posts is None
    assert ev.saved is False
    assert ev.page is None


def test_lookups_are_capped_at_three_tickers(fake_sources: list[str]) -> None:
    evidence.live_evidence(Claim(text="x", tickers=("TCS", "INFY", "ITC", "SBIN", "HDFCBANK")))
    assert sum(c.startswith("filings") for c in fake_sources) == 3


def test_official_link_is_fetched_with_the_safe_fetcher(
    fake_sources: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    fetched: list[str] = []

    def fake_fetch(url: str) -> url_fetch.Fetched:
        fetched.append(url)
        return url_fetch.Fetched(url=url, status=200, content_type="text/html", body=b"<p>repo up 50 bps</p>")

    monkeypatch.setattr(url_fetch, "fetch", fake_fetch)
    ev = evidence.live_evidence(Claim(text="repo", url=RBI_URL))
    assert fetched == [RBI_URL]
    assert ev.page is not None
    assert "repo up 50 bps" in ev.page.text


def test_plain_text_page_is_kept_as_is(fake_sources: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        url_fetch, "fetch", lambda url: url_fetch.Fetched(url=url, status=200, content_type="text/plain", body=b"hi")
    )
    page = evidence.live_evidence(Claim(text="x", url=RBI_URL)).page
    assert page is not None
    assert page.text == "hi"


def test_non_official_links_are_never_fetched(fake_sources: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    def must_not(_url: str) -> url_fetch.Fetched:
        raise AssertionError("a non-official link must not be fetched")

    monkeypatch.setattr(url_fetch, "fetch", must_not)
    ev = evidence.live_evidence(Claim(text="x", url="https://rbi.org.in.example.com/x"))
    assert ev.page is None
    assert ev.page_error is None


def test_mirror_hosts_are_fetched(fake_sources: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        url_fetch, "fetch", lambda url: url_fetch.Fetched(url=url, status=200, content_type="", body=b"ok")
    )
    ev = evidence.live_evidence(Claim(text="x", url="https://feed.organiser.dev/a"), mirror_hosts=["organiser.dev"])
    assert ev.page is not None


def test_a_refused_fetch_becomes_a_page_error(fake_sources: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(_url: str) -> url_fetch.Fetched:
        raise url_fetch.UrlRefusedError("timeout", "The website took too long to answer.")

    monkeypatch.setattr(url_fetch, "fetch", refuse)
    ev = evidence.live_evidence(Claim(text="x", url=RBI_URL))
    assert ev.page is None
    assert ev.page_error == "The website took too long to answer."


def test_failing_and_slow_lookups_count_as_not_found(fake_sources: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    release = threading.Event()

    def boom(*_a: object, **_k: object) -> FetchResult:
        raise RuntimeError("feed down")

    def slow(*_a: object, **_k: object) -> FetchResult:
        release.wait(5)
        return FetchResult([], from_fixture=False)

    def slow_page(_url: str) -> url_fetch.Fetched:
        release.wait(5)
        raise AssertionError("never used")

    monkeypatch.setattr(rbi, "fetch_rbi", boom)
    monkeypatch.setattr(news, "fetch_outlet_feeds", slow)
    monkeypatch.setattr(url_fetch, "fetch", slow_page)
    monkeypatch.setattr(evidence, "BUDGET_S", 0.05)
    try:
        ev = evidence.live_evidence(Claim(text="x", url=RBI_URL))
    finally:
        release.set()
    assert ev.official_entries == ()
    assert ev.page is None
    assert ev.page_error == "Could not open the link in time"


def test_presets_load_with_saved_copies() -> None:
    hike = evidence.load_preset("rate_hike")
    assert hike.evidence.saved
    assert hike.evidence.page is not None
    assert hike.url == hike.evidence.page.url
    fraud = evidence.load_preset("fake_fraud")
    assert fraud.evidence.posts is not None
    assert len(fraud.evidence.posts) == 144
    assert fraud.origin == "social"
    assert fraud.url is None


def test_unknown_preset_is_refused() -> None:
    with pytest.raises(KeyError):
        evidence.load_preset("../../etc/passwd")


def test_preset_with_a_bad_origin_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    from pathlib import Path

    folder = Path(str(tmp_path))
    (folder / "rate_hike.json").write_text('{"item": {"origin": "carrier pigeon", "title": "x"}, "evidence": {}}')
    monkeypatch.setattr(evidence, "TRUST_FIXTURES", folder)
    with pytest.raises(ValueError, match="unknown origin"):
        evidence.load_preset("rate_hike")


def test_saved_evidence_defaults() -> None:
    ev = evidence.saved_evidence({})
    assert ev.saved
    assert ev.page is None
    assert ev.posts is None
    assert ev.as_of is None
