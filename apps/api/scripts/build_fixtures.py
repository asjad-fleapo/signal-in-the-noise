"""Fetch real documents and write them as bundled snapshots in app/store/fixtures/ (pipeline.md §2).

Run from apps/api (needs network):
    ../../scripts/py -m scripts.build_fixtures --tickers HDFCBANK --kinds filings,prices

Kinds:
- prices:  one year of daily closes for each ticker and for ^NSEI (one yfinance batch).
- filings: the latest results document (a PDF from the exchange or the company's own site, listed in
           RESULTS_DOCS, text extracted per page) plus the latest exchange announcement when NSE or BSE answer.
- news:    the company's news items from trusted outlets, as the live fetcher selects them.
- rbi:     the latest RBI policy press releases.

Idempotent: every file name is fixed by ticker and kind, so a re-run replaces the same files. A kind
whose live fetch fails keeps the snapshot already on disk. Nothing here is invented: every file holds
fetched text with its original URL and `fetched_at`.
"""

from __future__ import annotations

import argparse
import io
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.data import filings, news, prices, rbi, universe
from app.data.fetch import (
    FIXTURES_DIR,
    FetchError,
    Item,
    file_key,
    fixture_path,
    get_bytes,
    html_to_text,
    new_client,
    now_iso,
    write_items,
)

logger = logging.getLogger("build_fixtures")

KINDS = ("prices", "filings", "news", "rbi")
MAX_PDF_BYTES = 25_000_000
PDF_TIMEOUT_S = 90.0  # some results PDFs are 10 to 20 MB on slow hosts
MAX_PDF_PAGES = 4  # the press-release pages that carry the headline numbers
MAX_PAGE_CHARS = 4_000  # keeps the repo small: about 16 KB of text per results filing
MAX_NEWS = 5
EXCHANGE_HOSTS = ("nsearchives.nseindia.com", "nsearchives.nseindia.in", "www.bseindia.com")


@dataclass(frozen=True)
class ResultsDoc:
    """Where a company's latest results document lives (an official PDF) and what it is."""

    url: str
    title: str
    published_at: str


@dataclass(frozen=True)
class RbiRelease:
    """An RBI press release page (rbi.org.in) to bundle, with its title and date as published."""

    url: str
    title: str
    published_at: str


# The latest monetary-policy releases. The press-release RSS keeps only the last 10 items, which are often
# auction results, so the policy statement itself is fetched from its page.
RBI_RELEASES: tuple[RbiRelease, ...] = (
    RbiRelease(
        url="https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=64116",
        title="Monetary Policy Statement, 2026-27: Resolution of the Monetary Policy Committee, December 2 to 4, 2026",
        published_at="2026-12-04T10:00:00+05:30",
    ),
    RbiRelease(
        url="https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=64118",
        title="Statement on Developmental and Regulatory Policies, December 4, 2026",
        published_at="2026-12-04T10:00:00+05:30",
    ),
)
RBI_HOSTS = ("www.rbi.org.in",)

# Latest quarterly results documents, checked by hand before the deadline. Add or update entries here.
RESULTS_DOCS: dict[str, ResultsDoc] = {
    "HDFCBANK": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachHis/f5d5fb37-aa66-401c-85d6-58ccd3982828.pdf",
        "HDFC Bank Q2 FY27 results with press release",
        "2026-10-17",
    ),
    "ICICIBANK": ResultsDoc(
        "https://www.icici.bank.in/content/dam/icicibank/india/managed-assets/docs/about-us/2027/performance-review-for-quarter-ended-sep-30-2026.pdf",
        "ICICI Bank Q2 FY27 performance review",
        "2026-10-17",
    ),
    "RELIANCE": ResultsDoc(
        "https://www.ril.com/sites/default/files/2026-10/30102026_Media%20Release_RIL_Q2_FY2026-27_Financial_and_Operational_Performance.pdf",
        "Reliance Industries Q2 FY27 media release",
        "2026-10-30",
    ),
    "TCS": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachLive/0983e81a-ceb5-4d48-a97e-44fae5f8586b.pdf",
        "TCS Q2 FY27 results press release",
        "2026-10-08",
    ),
    "INFY": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachHis/7982fc61-7765-4981-ab3d-6aec36ba2137.pdf",
        "Infosys Q2 FY27 press conference and earnings call transcripts",
        "2026-10-28",
    ),
    "BHARTIARTL": ResultsDoc(
        "https://assets.airtel.in/static-assets/cms/investor/docs/quarterly_results/2026-27/Q2/Press-Release.pdf",
        "Bharti Airtel Q2 FY27 results press release",
        "2026-11-03",
    ),
    "ITC": ResultsDoc(
        "https://itcportal.com/content/dam/itc-corporate/pdfs/financial-result/quarterly-results-2026-2027/september-2026/ITC-Press-Release-Q2-FY2027.pdf",
        "ITC Q2 FY27 results press release",
        "2026-11-02",
    ),
    "SUNPHARMA": ResultsDoc(
        "https://sunpharma.com/wp-content/uploads/2026/10/Press-Release-Sun-Pharma-Q2FY27-Financial-Result.pdf",
        "Sun Pharma Q2 FY27 results press release",
        "2026-10-30",
    ),
    "LT": ResultsDoc(
        "https://investors.larsentoubro.com/upload/Quarterly/FY2027QuarterlyLnTResultsSeptember2026.pdf",
        "L&T Q2 FY27 consolidated financial results",
        "2026-10-27",
    ),
    "SBIN": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/SBIN_03112026135813_PressRelease.pdf",
        "SBI Q2 FY27 results press release",
        "2026-11-03",
    ),
    "AXISBANK": ResultsDoc(
        "https://www.axis.bank.in/docs/default-source/shareholders/financial-results-and-other-information/quarterly-result/2026-2027/axis-bank-announces-financial-results-for-the-quarter-ended-30th-september-2026.pdf?sfvrsn=eae3df8c_8",
        "Axis Bank Q2 FY27 results press release",
        "2026-10-17",
    ),
    "KOTAKBANK": ResultsDoc(
        "https://www.kotak.bank.in/content/dam/Kotak/investor-relation/Financial-Result/QuarterlyReport/FY-2027/q2/PressRelease/Q2FY27-Press-Release.pdf",
        "Kotak Mahindra Bank Q2 FY27 press release",
        "2026-10-25",
    ),
    "HINDUNILVR": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachLive/71a8a780-7e2e-4c6a-90fd-a387ae1fe0da.pdf",
        "HUL Q2 FY27 board meeting outcome with financial results",
        "2026-10-28",
    ),
    "BAJFINANCE": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/BAJFINANCE_30072026153210_InvestorPPTIntimation.pdf",
        "Bajaj Finance Q1 FY27 investor presentation",
        "2026-07-30",
    ),
    "MARUTI": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/MARUTI_31072026164958_STxIntimation_PressRelease_Results_Q1_FY2026_27.pdf",
        "Maruti Suzuki Q1 FY27 results press release",
        "2026-07-31",
    ),
    "M&M": ResultsDoc(
        "https://www.mahindra.com/print/pdf/node/7998",
        "M&M Q2 FY27 results press release",
        "2026-11-05",
    ),
    "NTPC": ResultsDoc(
        "https://www.ntpc.co.in/sites/default/files/announcement/2026/2026-07/20260724_outcomeofbod_0.pdf",
        "NTPC Q1 FY27 board outcome with unaudited financial results",
        "2026-07-24",
    ),
    "POWERGRID": ResultsDoc(
        "https://www.powergrid.in/sites/default/files/press_document/Press%20release_Q2FY27%20-%20Final_01Nov2026.pdf",
        "POWERGRID Q2 FY27 results press release",
        "2026-11-01",
    ),
    "TITAN": ResultsDoc(
        "https://www.titancompany.in/sites/default/files/2026-11/Q2FY27%20-%20Financial%20Results.pdf",
        "Titan Company Q2 FY27 financial results with press release",
        "2026-11-05",
    ),
    "ASIANPAINT": ResultsDoc(
        "https://www.asianpaints.com/content/dam/asianpaints/website/secondary-navigation/press-releases/2026-2027/Asian-Paints-Press-Release-Q2-and-H1-FY27.pdf",
        "Asian Paints Q2 and H1 FY27 results press release",
        "2026-10-29",
    ),
    "ULTRACEMCO": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/ULTRACEMCO1_19102026140819_Outcome_of_BM_-_Financial_Results.pdf",
        "UltraTech Cement Q2 FY27 board outcome: financial results and press release",
        "2026-10-19",
    ),
    "TATASTEEL": ResultsDoc(
        "https://www.tatasteel.com/media/26626/2qfy2027-press-release.pdf",
        "Tata Steel Q2 FY27 results press release",
        "2026-11-07",
    ),
    "JSWSTEEL": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachLive/1ab0208d-2f15-414e-a9a8-d72a5e36fb56.pdf",
        "JSW Steel Q2 FY27 board meeting outcome with results",
        "2026-10-23",
    ),
    "HCLTECH": ResultsDoc(
        "https://www.hcltech.com/sites/default/files/documents/investor-reports/HCLTech_Q1_FY27_Investor_Release.pdf",
        "HCLTech Q1 FY27 investor release",
        "2026-07-13",
    ),
    "WIPRO": ResultsDoc(
        "https://www.wipro.com/content/dam/nexus/en/investor/quarterly-results/2026-2027/q2fy27/press-release-q2fy27.pdf",
        "Wipro Q2 FY27 results press release",
        "2026-10-15",
    ),
    "TECHM": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/TECHM_15102026165627_Outcome_FINAL_Signed.pdf",
        "Tech Mahindra Q2 FY27 board outcome: results for quarter ended 30 Sep 2026 with press release",
        "2026-10-15",
    ),
    "NESTLEIND": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/NESTLEIND1_15102026124531_BSENSEOutcomeResults15102026signed.pdf",
        "Nestle India Q2 FY27 board outcome and unaudited results, quarter ended 30 Sep 2026",
        "2026-10-15",
    ),
    "DRREDDY": ResultsDoc(
        "https://www.drreddys.com/cms/sites/default/files/2026-10/FINAL_EarningsRelease_Q2FY27_231026.pdf",
        "Dr. Reddy's Q2 FY27 earnings release",
        "2026-10-23",
    ),
    "CIPLA": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/CIPLA_27102026133323_SE_Intimation_Press_Release_20261027_Signed.pdf",
        "Cipla Q2 FY27 results press release",
        "2026-10-27",
    ),
    "ONGC": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/ONGC_05112026180527_PR05112026.pdf",
        "ONGC Q2 FY27 results press release",
        "2026-11-05",
    ),
    "COALINDIA": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/COALINDIA_29102026181236_Result.pdf",
        "Coal India unaudited results, quarter ended 30 Sep 2026",
        "2026-10-29",
    ),
    "BAJAJFINSV": ResultsDoc(
        "https://nsearchives.nseindia.com/corporate/BAJAJFINSV_31072026115610_SEIntimationsjuly2026.pdf",
        "Bajaj Finserv Q1 FY27 board outcome: results for quarter ended 30 Jun 2026 with press release",
        "2026-07-31",
    ),
    "ADANIPORTS": ResultsDoc(
        "https://www.adaniports.com/-/media/project/ports/investor/investor-downloads/quarterly-results/q2-fy27.pdf",
        "Adani Ports Q2 FY27 board outcome and unaudited results, quarter ended 30 Sep 2026",
        "2026-10-28",
    ),
    "GRASIM": ResultsDoc(
        "https://www.grasim.com/Upload/PDF/grasim-financial-results-q2fy27.pdf",
        "Grasim Industries Q2 FY27 financial results",
        "2026-11-13",
    ),
    "HINDALCO": ResultsDoc(
        "https://www.hindalco.com/Upload/PDF/hindalco-financial-results-q2fy27.pdf",
        "Hindalco Q2 FY27 board outcome and financial results",
        "2026-11-06",
    ),
    "EICHERMOT": ResultsDoc(
        "https://www.eicher.in/content/dam/eicher-motors/investor/financial-and-reports/quarterly-results/press-release-november-13-2026.pdf",
        "Eicher Motors Q2 FY27 results press release",
        "2026-11-13",
    ),
    "HEROMOTOCO": ResultsDoc(
        "https://www.heromotocorp.com/content/dam/hero-aem-website/in/en-in/company-section/investors/annual-report/quarterly-reports/2025-2026/Q2FY27_ResultsPressRelease.pdf",
        "Hero MotoCorp Q2 FY27 results press release",
        "2026-10-28",
    ),
    "TATACONSUM": ResultsDoc(
        "https://www.tataconsumer.com/sites/g/files/gfwrlq316/files/2026-10/102626_TCPL_Q2FY27%20Press%20Release.pdf",
        "Tata Consumer Products Q2 FY27 press release",
        "2026-10-26",
    ),
    "BPCL": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachHis/e84e2b25-4c3b-4ac9-bff3-99ca57a32d21.pdf",
        "BPCL Q2 FY27 investor handout",
        "2026-10-23",
    ),
    "INDUSINDBK": ResultsDoc(
        "https://www.bseindia.com/xml-data/corpfiling/AttachLive/0a7ebe38-53eb-4137-956d-90c102c72ba0.pdf",
        "IndusInd Bank Q2 FY27 results press release",
        "2026-10-23",
    ),
}


def official_pdf_host(url: str, ticker: str) -> bool:
    """True for https URLs on an exchange archive or the company's domain (any subdomain of it)."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    domain = universe.get(ticker).ir_domain
    return parts.scheme == "https" and (host in EXCHANGE_HOSTS or host == domain or host.endswith(f".{domain}"))


def pdf_pages(data: bytes, max_pages: int = MAX_PDF_PAGES, max_chars: int = MAX_PAGE_CHARS) -> list[str]:
    """Text of the first `max_pages` pages, each cut to `max_chars` at a line break."""
    from pypdf import PdfReader  # only this script reads PDFs; the API itself never needs it

    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    for page in reader.pages[:max_pages]:
        text = (page.extract_text() or "").strip()
        if len(text) > max_chars:
            text = text[:max_chars].rsplit("\n", 1)[0]
        pages.append(text)
    return pages


def results_item(ticker: str, doc: ResultsDoc, data: bytes) -> Item:
    """The results document as a paged filing item."""
    return Item(
        kind="filing",
        issuer=ticker,
        title=doc.title,
        publisher=universe.get(ticker).name,
        url=doc.url,
        published_at=doc.published_at,
        fetched_at=now_iso(),
        pages=pdf_pages(data),
        paged=True,
        tickers=[ticker],
    )


def build_results(ticker: str) -> bool:
    """Download and write `filings/<T>/results.json`. False when there is no document or the fetch fails."""
    doc = RESULTS_DOCS.get(ticker)
    if doc is None or not official_pdf_host(doc.url, ticker):
        logger.warning("%s: no official results document listed", ticker)
        return False
    domain = universe.get(ticker).ir_domain
    hosts = (urlsplit(doc.url).hostname or "", domain, f"www.{domain}", *EXCHANGE_HOSTS)  # redirects stay official
    try:
        with new_client(timeout=PDF_TIMEOUT_S) as client:
            data = get_bytes(client, doc.url, hosts, max_bytes=MAX_PDF_BYTES)
    except FetchError as exc:
        logger.warning("%s: results PDF not fetched (%s)", ticker, exc)
        return False
    item = results_item(ticker, doc, data)
    if not any(page.strip() for page in item.pages):
        logger.warning("%s: results PDF has no extractable text", ticker)
        return False
    write_items(FIXTURES_DIR / "filings" / file_key(ticker) / "results.json", [item])
    return True


def build_announcement(ticker: str) -> bool:
    """Write the latest live exchange announcement to `filings/<T>/announcement.json`, when NSE or BSE answer."""
    found, from_fixture = filings.fetch_filings(ticker)
    if from_fixture or not found:
        logger.info("%s: exchanges did not answer, announcement snapshot kept", ticker)
        return False
    write_items(FIXTURES_DIR / "filings" / file_key(ticker) / "announcement.json", found[:1])
    return True


def build_prices(tickers: Sequence[str]) -> int:
    """Write a year of closes per ticker and for the benchmark. Returns how many files were written."""
    symbols = [universe.get(t).yf for t in tickers] + [prices.BENCHMARK]
    history = prices.download_history(symbols)
    written = 0
    for name, symbol in [*((t, universe.get(t).yf) for t in tickers), (prices.BENCHMARK_KEY, prices.BENCHMARK)]:
        closes = history.get(symbol, [])
        if len(closes) < prices.MIN_CLOSES:
            logger.warning("%s: only %d closes, snapshot kept", name, len(closes))
            continue
        path = fixture_path("prices", name)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = prices.fixture_payload(symbol, closes)
        path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
        written += 1
    return written


def build_news(ticker: str) -> bool:
    """Write the ticker's live news selection (at most 5 items)."""
    news.reset_cache()
    items, from_fixture = news.fetch_news(ticker)
    if from_fixture or not items:
        logger.info("%s: no live news, snapshot kept", ticker)
        return False
    write_items(fixture_path("news", file_key(ticker)), items[:MAX_NEWS])
    return True


def release_text(page_html: str) -> str:
    """The body of an RBI press-release page: from its "Date :" line to its "Press Release: YYYY-YYYY/N" line."""
    text = html_to_text(page_html, blocks=True)
    start = text.find("Date :")
    marker = text.find("Press Release: ", max(start, 0))
    end = text.find("\n", marker) if marker >= 0 else -1
    if start < 0 or marker < 0:
        raise FetchError("press release body not found")
    return text[start : end if end >= 0 else len(text)].strip()


def release_item(release: RbiRelease, page_html: str) -> Item:
    """An RBI press release page as an item."""
    return Item(
        kind="rbi",
        issuer="rbi",
        title=release.title,
        publisher=rbi.PUBLISHER,
        url=release.url,
        published_at=release.published_at,
        fetched_at=now_iso(),
        pages=[release_text(page_html)],
    )


def build_rbi() -> bool:
    """Write the listed policy releases plus any policy items in the live RSS feed."""
    items: list[Item] = []
    with new_client() as client:
        for release in RBI_RELEASES:
            try:
                items.append(
                    release_item(release, get_bytes(client, release.url, RBI_HOSTS).decode("utf-8", "replace"))
                )
            except FetchError as exc:
                logger.warning("rbi: %s not fetched (%s)", release.url, exc)
    rbi.reset_cache()
    live, from_fixture = rbi.fetch_rbi()
    listed = {i.url for i in items}
    items += [] if from_fixture else [i for i in live if i.url not in listed]
    if not items:
        logger.info("rbi: nothing fetched, snapshot kept")
        return False
    write_items(fixture_path("rbi", rbi.FIXTURE), sorted(items, key=lambda i: i.published_at, reverse=True))
    return True


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """`--tickers A,B` (default: the whole universe) and `--kinds prices,filings,news,rbi` (default: all)."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--tickers", default=",".join(universe.TICKERS))
    parser.add_argument("--kinds", default=",".join(KINDS))
    args = parser.parse_args(argv)
    args.tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    args.kinds = [k.strip().lower() for k in args.kinds.split(",") if k.strip()]
    unknown = [t for t in args.tickers if t not in universe.TICKERS] + [k for k in args.kinds if k not in KINDS]
    if unknown:
        parser.error(f"unknown tickers or kinds: {', '.join(unknown)}")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    """Build the requested snapshots and log a one-line summary per kind."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    for noisy in ("pypdf", "httpx"):  # malformed-PDF notices and one line per request
        logging.getLogger(noisy).setLevel(logging.ERROR)
    args = parse_args(argv)
    if "prices" in args.kinds:
        logger.info("prices: %d files written", build_prices(args.tickers))
    if "filings" in args.kinds:
        results = sum(build_results(t) for t in args.tickers)
        announcements = sum(build_announcement(t) for t in args.tickers)
        logger.info("filings: %d results documents, %d announcements written", results, announcements)
    if "news" in args.kinds:
        logger.info("news: %d files written", sum(build_news(t) for t in args.tickers))
    if "rbi" in args.kinds:
        logger.info("rbi: %s", "written" if build_rbi() else "kept")
    return 0


if __name__ == "__main__":
    sys.exit(main())
