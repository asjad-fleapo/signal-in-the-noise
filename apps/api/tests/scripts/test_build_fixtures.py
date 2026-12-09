"""scripts/build_fixtures.py: argument parsing, host checks and document extraction (no network)."""

from __future__ import annotations

import pytest

from app.data import universe
from app.data.fetch import FetchError
from scripts import build_fixtures as bf

RELEASE_HTML = """<html><head><style>p{}</style></head><body><div>Menu</div>
<table><tr><td>Date : Dec 04, 2026</td></tr><tr><td><p>Monetary Policy Statement</p>
<p>The MPC voted to increase the policy repo rate by 50 bps to 6.00 per cent.</p>
<p class="head">Press Release: 2026-2027/1638</p></td></tr></table><div>Footer links</div></body></html>"""


def test_parse_args_defaults_and_lists() -> None:
    args = bf.parse_args([])
    assert len(args.tickers) == 40
    assert args.kinds == list(bf.KINDS)
    args = bf.parse_args(["--tickers", "hdfcbank, M&M", "--kinds", "filings,PRICES"])
    assert args.tickers == ["HDFCBANK", "M&M"]
    assert args.kinds == ["filings", "prices"]


def test_parse_args_rejects_unknown_values() -> None:
    with pytest.raises(SystemExit):
        bf.parse_args(["--tickers", "NOPE"])
    with pytest.raises(SystemExit):
        bf.parse_args(["--kinds", "tweets"])


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://nsearchives.nseindia.com/corporate/x.pdf", True),
        ("https://www.bseindia.com/xml-data/corpfiling/AttachLive/x.pdf", True),
        ("https://www.tcs.com/x.pdf", True),
        ("https://investors.tcs.com/x.pdf", True),
        ("http://www.tcs.com/x.pdf", False),
        ("https://tcs.com.evil.example/x.pdf", False),
        ("https://www.infosys.com/x.pdf", False),
    ],
)
def test_official_pdf_host(url: str, ok: bool) -> None:
    assert bf.official_pdf_host(url, "TCS") is ok


def test_every_listed_results_doc_is_on_an_official_host() -> None:
    assert set(bf.RESULTS_DOCS) == set(universe.TICKERS)
    assert all(bf.official_pdf_host(doc.url, t) for t, doc in bf.RESULTS_DOCS.items())


def test_release_text_keeps_only_the_body() -> None:
    text = bf.release_text(RELEASE_HTML)
    assert text.startswith("Date : Dec 04, 2026")
    assert text.endswith("Press Release: 2026-2027/1638")
    assert "Menu" not in text
    assert "Footer" not in text
    assert "\n\nThe MPC voted" in text


def test_release_text_without_a_body() -> None:
    with pytest.raises(FetchError):
        bf.release_text("<p>nothing here</p>")


def test_release_item() -> None:
    item = bf.release_item(bf.RBI_RELEASES[0], RELEASE_HTML)
    assert item.kind == "rbi"
    assert item.url == bf.RBI_RELEASES[0].url
    assert item.publisher == "Reserve Bank of India"


def test_build_results_skips_unlisted_or_unofficial(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bf, "RESULTS_DOCS", {"TCS": bf.ResultsDoc("https://evil.example/x.pdf", "t", "2026-10-01")})
    assert bf.build_results("TCS") is False
    assert bf.build_results("INFY") is False
