"""The fixed 40-stock universe and the NSE market calendar.

Universe: design/dost/logic/pipeline.md §1. The order is part of the contract: it gives every
stock its forecast id, and every stock is forecast on every run (no cherry-picking).
Calendar: the holiday list is hard-coded (spec 20 allows it). Verify against the NSE
holiday circular before relying on it for resolution dates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import cache

UNIVERSE_SIZE = 40
SECTORS = (
    "Banking",
    "Financials",
    "IT",
    "Energy",
    "Telecom",
    "FMCG",
    "Pharma",
    "Auto",
    "Capital goods",
    "Power",
    "Metals",
    "Consumer",
    "Cement",
)


@dataclass(frozen=True)
class Stock:
    """One universe member. `yf` is the yfinance symbol, `bse_code` the BSE scrip code (filings fallback)."""

    ticker: str
    name: str
    sector: str
    aliases: tuple[str, ...]
    ir_domain: str
    bse_code: str

    @property
    def yf(self) -> str:
        """yfinance symbol: the NSE ticker plus ".NS"."""
        return f"{self.ticker}.NS"


# (ticker, name, sector, aliases, investor-relations domain, BSE scrip code), in pipeline.md §1 order.
_ROWS: tuple[tuple[str, str, str, tuple[str, ...], str, str], ...] = (
    ("HDFCBANK", "HDFC Bank", "Banking", ("HDFC Bank",), "hdfcbank.com", "500180"),
    ("ICICIBANK", "ICICI Bank", "Banking", ("ICICI Bank",), "icici.bank.in", "532174"),
    ("RELIANCE", "Reliance Industries", "Energy", ("Reliance Industries", "RIL"), "ril.com", "500325"),
    ("TCS", "Tata Consultancy Services", "IT", ("Tata Consultancy Services", "TCS"), "tcs.com", "532540"),
    ("INFY", "Infosys", "IT", ("Infosys",), "infosys.com", "500209"),
    ("BHARTIARTL", "Bharti Airtel", "Telecom", ("Bharti Airtel", "Airtel"), "airtel.in", "532454"),
    ("ITC", "ITC", "FMCG", ("ITC",), "itcportal.com", "500875"),
    (
        "SUNPHARMA",
        "Sun Pharmaceutical Industries",
        "Pharma",
        ("Sun Pharma", "Sun Pharmaceutical"),
        "sunpharma.com",
        "524715",
    ),
    (
        "LT",
        "Larsen & Toubro",
        "Capital goods",
        ("Larsen & Toubro", "Larsen and Toubro", "L&T"),
        "larsentoubro.com",
        "500510",
    ),
    ("SBIN", "State Bank of India", "Banking", ("State Bank of India", "SBI"), "sbi.bank.in", "500112"),
    ("AXISBANK", "Axis Bank", "Banking", ("Axis Bank",), "axis.bank.in", "532215"),
    ("KOTAKBANK", "Kotak Mahindra Bank", "Banking", ("Kotak Mahindra Bank", "Kotak Bank"), "kotak.bank.in", "500247"),
    ("HINDUNILVR", "Hindustan Unilever", "FMCG", ("Hindustan Unilever", "HUL"), "hul.co.in", "500696"),
    ("BAJFINANCE", "Bajaj Finance", "Financials", ("Bajaj Finance",), "bajajfinserv.in", "500034"),
    ("MARUTI", "Maruti Suzuki India", "Auto", ("Maruti Suzuki", "Maruti"), "marutisuzuki.com", "532500"),
    (
        "M&M",
        "Mahindra & Mahindra",
        "Auto",
        ("Mahindra & Mahindra", "Mahindra and Mahindra", "M&M"),
        "mahindra.com",
        "500520",
    ),
    ("NTPC", "NTPC", "Power", ("NTPC",), "ntpc.co.in", "532555"),
    ("POWERGRID", "Power Grid Corporation of India", "Power", ("Power Grid", "POWERGRID"), "powergrid.in", "532898"),
    ("TITAN", "Titan Company", "Consumer", ("Titan Company", "Titan"), "titancompany.in", "500114"),
    ("ASIANPAINT", "Asian Paints", "Consumer", ("Asian Paints",), "asianpaints.com", "500820"),
    ("ULTRACEMCO", "UltraTech Cement", "Cement", ("UltraTech Cement", "UltraTech"), "ultratechcement.com", "532538"),
    ("TATASTEEL", "Tata Steel", "Metals", ("Tata Steel",), "tatasteel.com", "500470"),
    ("JSWSTEEL", "JSW Steel", "Metals", ("JSW Steel",), "jsw.in", "500228"),
    ("HCLTECH", "HCLTech", "IT", ("HCLTech", "HCL Technologies", "HCL Tech"), "hcltech.com", "532281"),
    ("WIPRO", "Wipro", "IT", ("Wipro",), "wipro.com", "507685"),
    ("TECHM", "Tech Mahindra", "IT", ("Tech Mahindra",), "techmahindra.com", "532755"),
    ("NESTLEIND", "Nestle India", "FMCG", ("Nestle India", "Nestlé India"), "nestle.in", "500790"),
    (
        "DRREDDY",
        "Dr. Reddy's Laboratories",
        "Pharma",
        ("Dr. Reddy's", "Dr Reddy's", "Dr Reddys"),
        "drreddys.com",
        "500124",
    ),
    ("CIPLA", "Cipla", "Pharma", ("Cipla",), "cipla.com", "500087"),
    (
        "ONGC",
        "Oil and Natural Gas Corporation",
        "Energy",
        ("Oil and Natural Gas Corporation", "ONGC"),
        "ongcindia.com",
        "500312",
    ),
    ("COALINDIA", "Coal India", "Energy", ("Coal India",), "coalindia.in", "533278"),
    ("BAJAJFINSV", "Bajaj Finserv", "Financials", ("Bajaj Finserv",), "bajajfinserv.in", "532978"),
    ("ADANIPORTS", "Adani Ports and SEZ", "Capital goods", ("Adani Ports", "APSEZ"), "adaniports.com", "532921"),
    ("GRASIM", "Grasim Industries", "Cement", ("Grasim",), "grasim.com", "500300"),
    ("HINDALCO", "Hindalco Industries", "Metals", ("Hindalco",), "hindalco.com", "500440"),
    ("EICHERMOT", "Eicher Motors", "Auto", ("Eicher Motors", "Royal Enfield"), "eicher.in", "505200"),
    ("HEROMOTOCO", "Hero MotoCorp", "Auto", ("Hero MotoCorp",), "heromotocorp.com", "500182"),
    (
        "TATACONSUM",
        "Tata Consumer Products",
        "FMCG",
        ("Tata Consumer Products", "Tata Consumer"),
        "tataconsumer.com",
        "500800",
    ),
    ("BPCL", "Bharat Petroleum", "Energy", ("Bharat Petroleum", "BPCL"), "bharatpetroleum.in", "500547"),
    ("INDUSINDBK", "IndusInd Bank", "Banking", ("IndusInd Bank",), "indusind.bank.in", "532187"),
)

UNIVERSE: tuple[Stock, ...] = tuple(
    Stock(ticker=t, name=n, sector=s, aliases=a, ir_domain=d, bse_code=b) for t, n, s, a, d, b in _ROWS
)
TICKERS: tuple[str, ...] = tuple(s.ticker for s in UNIVERSE)
_BY_TICKER: dict[str, Stock] = {s.ticker: s for s in UNIVERSE}
_INDEX: dict[str, int] = {t: i for i, t in enumerate(TICKERS)}


def get(ticker: str) -> Stock:
    """The universe entry for `ticker`. Raises KeyError for a ticker outside the universe."""
    return _BY_TICKER[ticker]


def forecast_id(run_id: int, ticker: str) -> str:
    """Stable forecast id `F-{run_id*40 + index + 1:04d}` (pipeline.md §1): run 7, HDFCBANK gives F-0281."""
    return f"F-{run_id * UNIVERSE_SIZE + _INDEX[ticker] + 1:04d}"


def _alias_pattern(alias: str) -> re.Pattern[str]:
    """Whole-word matcher. Acronyms (all capitals, like "SBI" or "L&T") match case-sensitively, names do not."""
    flags = 0 if alias.upper() == alias else re.IGNORECASE
    return re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)", flags)


@cache
def _matchers() -> tuple[tuple[str, tuple[re.Pattern[str], ...]], ...]:
    return tuple((s.ticker, tuple(_alias_pattern(a) for a in (*s.aliases, s.ticker) if len(a) > 2)) for s in UNIVERSE)


def by_alias(text: str) -> list[str]:
    """Tickers whose name or alias appears in `text` as a whole word, in universe order.

    Used by the trust ladder and Market Shock to find which stocks a news item or post names.
    "HDFC Bank" matches HDFCBANK; "HDFC Life" and "Airtelx" match nothing.
    """
    return [ticker for ticker, patterns in _matchers() if any(p.search(text) for p in patterns)]


IST = timezone(timedelta(hours=5, minutes=30))
MARKET_OPEN = time(9, 15)  # IST
MARKET_CLOSE = time(15, 30)  # IST

NSE_HOLIDAYS: set[date] = {
    date(2026, 1, 26),
    date(2026, 3, 3),
    date(2026, 3, 26),
    date(2026, 3, 31),
    date(2026, 4, 3),
    date(2026, 4, 14),
    date(2026, 5, 1),
    date(2026, 5, 28),
    date(2026, 6, 26),
    date(2026, 9, 14),
    date(2026, 10, 2),
    date(2026, 10, 20),
    date(2026, 11, 10),
    date(2026, 11, 24),
    date(2026, 12, 25),
    date(2027, 1, 26),
}


def now_ist() -> datetime:
    """Current time in IST."""
    return datetime.now(IST)


def is_trading_day(d: date) -> bool:
    """Weekday and not an NSE holiday."""
    return d.weekday() < 5 and d not in NSE_HOLIDAYS


def is_market_open(at: datetime | None = None) -> bool:
    """True during 09:15-15:30 IST on a trading day (default: now)."""
    at = (at or now_ist()).astimezone(IST)
    return is_trading_day(at.date()) and MARKET_OPEN <= at.time() < MARKET_CLOSE


def last_close(at: datetime | None = None) -> datetime:
    """The most recent 15:30 IST close at or before `at`."""
    at = (at or now_ist()).astimezone(IST)
    d = at.date()
    if not (is_trading_day(d) and at.time() >= MARKET_CLOSE):
        d -= timedelta(days=1)
        while not is_trading_day(d):
            d -= timedelta(days=1)
    return datetime.combine(d, MARKET_CLOSE, tzinfo=IST)
