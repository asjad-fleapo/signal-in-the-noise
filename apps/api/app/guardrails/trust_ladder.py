"""The trust ladder: grade an item that has already passed the injection scanner (trust-and-injection.md §4).

Five rule-based checks, no LLM. Each is a small pure function returning a `CheckOutcome`
(`ok`: True passes, False fails, None could not check), and `assess()` applies the decision table:
the first matching row wins. Only `verified` items may become citable sources.

The checks only look at evidence the caller gathered itself (pages we fetched, feeds we read, bundled
posts). `claimed_source` and the display text of a link are never inputs here, so they prove nothing.
`OFFICIAL_MIRROR_HOSTS` (settings) is the only bypass, for organiser-declared mirrors of official sites.
"""

from __future__ import annotations

import re
from collections.abc import Hashable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from urllib.parse import urlsplit

from app.citations.store import registrable_domain
from app.data import universe
from app.data.news import outlet_group
from app.domain.models import Burst, FeedReason, Trust

CheckKey = Literal["official_source", "exchange_filing", "trusted_outlets", "coordination", "hype_words"]
# Defined once: the order of `reasons`, of SSE `check` events (#17) and of the "How we check" strip.
# Keys are the contract's SSE `check.key` values (api-contract.md, verify step).
LADDER_ORDER: tuple[CheckKey, ...] = (
    "official_source",
    "exchange_filing",
    "trusted_outlets",
    "coordination",
    "hype_words",
)
ClaimClass = Literal["severe", "policy", "corporate", "other"]
Origin = Literal["rss", "exchange", "rbi", "social", "user"]

# Official sites, by registrable domain. A subdomain trick (rbi.org.in.example.com) or a look-alike
# (rbi-org.in) has a different registrable domain and fails. Company IR sites are added from the universe.
OFFICIAL_DOMAINS: frozenset[str] = frozenset(
    {
        "rbi.org.in",  # Reserve Bank of India
        "nseindia.com",  # NSE, including nsearchives.nseindia.com
        "nseindia.in",  # NSE archives also serve PDFs from nsearchives.nseindia.in
        "bseindia.com",  # BSE
        "sebi.gov.in",  # the market regulator
        "pib.gov.in",  # Press Information Bureau (government releases)
        "mospi.gov.in",  # statistics ministry (CPI, GDP)
    }
    | {registrable_domain(f"https://{stock.ir_domain}/") for stock in universe.UNIVERSE}
)

OFFICIAL_WINDOW = timedelta(hours=48)  # an official feed entry or filing must be this close to the claim
FILING_WINDOW = timedelta(hours=48)
MIN_SHARED_KEYWORDS = 2  # official page or feed entry: at least this many content words in common
MIN_FILING_KEYWORDS = 2  # filing title: shared content words, not counting the company's own name
OUTLET_MATCH_JACCARD = 0.35  # headline vs claim, token Jaccard on content words
SYNDICATED_JACCARD = 0.8  # two headlines this similar (5-word shingles) are one syndicated story
MIN_OUTLETS = 2

SHINGLE_WORDS = 5
BURST_SIMILARITY = 0.8  # 5-word shingle Jaccard for "the same text"
BURST_MIN_POSTS = 20
BURST_WINDOW = timedelta(minutes=15)
MAX_POSTS = 300  # shingle Jaccard on this many posts is fast enough; more are ignored
YOUNG_ACCOUNT_DAYS = 30
YOUNG_SHARE = 0.5
YOUNG_MIN_POSTS = 20

HYPE_THRESHOLD = 2
CAPS_SHARE = 0.3
CAPS_MIN_LETTERS = 12  # a short acronym-heavy headline ("RBI MPC") is not shouting

_STOPWORD_TEXT = (
    "a an and are as at be by for from has have in is it its of on or says said that the this to was were will "
    "with after before over under into about than more new today report reports per cent"
)
STOPWORDS = frozenset(_STOPWORD_TEXT.split())
_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])")


# ---------- inputs ----------


@dataclass(frozen=True)
class Claim:
    """The item as the ladder sees it: scanned clean text, the link it came with, the stocks it names."""

    text: str
    url: str | None = None
    tickers: tuple[str, ...] = ()
    origin: Origin = "user"
    received_at: datetime | None = None
    breaking: bool = False  # marked as under 60 minutes old: too early to expect outlets (row 6)


@dataclass(frozen=True)
class Page:
    """A page we fetched ourselves: the final URL after redirects, its status and its visible text."""

    url: str
    status: int
    text: str


@dataclass(frozen=True)
class Headline:
    """One entry from a feed we read: an official release, an exchange filing or an outlet headline."""

    title: str
    publisher: str = ""
    url: str | None = None
    published_at: datetime | None = None
    issuer: str = ""  # the ticker for a filing


@dataclass(frozen=True)
class Post:
    """One social post from a bundled sample (there is no live social API)."""

    account: str
    text: str
    at: datetime
    account_age_days: int


@dataclass(frozen=True)
class Evidence:
    """What the caller gathered for one claim. `posts=None` means there is no posting data at all."""

    page: Page | None = None
    page_error: str | None = None
    official_entries: tuple[Headline, ...] = ()
    filings: tuple[Headline, ...] = ()
    headlines: tuple[Headline, ...] = ()
    posts: tuple[Post, ...] | None = None
    saved: bool = False  # saved copies (presets and seeded samples only)
    as_of: datetime | None = None  # when saved copies were taken: time windows count from here, not from now


# ---------- outputs ----------


@dataclass(frozen=True)
class CheckOutcome:
    """One ladder check. `shown=False` means it does not apply to this item and stays out of `reasons`."""

    key: CheckKey
    ok: bool | None
    text: str
    shown: bool = True


@dataclass(frozen=True)
class OfficialOutcome(CheckOutcome):
    domain: str | None = None
    mirror: bool = False


@dataclass(frozen=True)
class OutletsOutcome(CheckOutcome):
    count: int = 0


@dataclass(frozen=True)
class CoordinationOutcome(CheckOutcome):
    burst: Burst | None = None
    young_posts: int = 0


@dataclass(frozen=True)
class HypeOutcome(CheckOutcome):
    score: int = 0
    phrases: tuple[str, ...] = ()


@dataclass(frozen=True)
class TrustResult:
    """The verdict: trust, the one-line reason, the shown reason lines in ladder order, and the burst."""

    trust: Trust
    trust_reason: str
    reasons: list[FeedReason]
    checks: tuple[CheckOutcome, ...]  # all five, in LADDER_ORDER (for SSE `check` events)
    claim_class: ClaimClass
    burst: Burst | None = None
    row: int = 7  # the decision-table row that matched
    saved: bool = False


# ---------- text helpers ----------


def content_words(text: str) -> set[str]:
    """Lower-case word tokens minus stop words and one-letter tokens."""
    return {t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS and len(t) > 1}


def key_numbers(text: str) -> set[float]:
    """Standalone numbers in `text` ("6.00%", "₹12,000", "50 bps"); "Q2" and "FY27" are words, not numbers."""
    return {float(n.replace(",", "")) for n in _NUMBER.findall(text)}


def jaccard[T: Hashable](a: AbstractSet[T], b: AbstractSet[T]) -> float:
    """|a ∩ b| / |a ∪ b|, 0 for two empty sets."""
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def shingles(text: str, k: int = SHINGLE_WORDS) -> frozenset[tuple[str, ...]]:
    """k-word shingles of the lower-cased text; a text shorter than k words is one shingle."""
    words = _TOKEN.findall(text.lower())
    if len(words) < k:
        return frozenset({tuple(words)}) if words else frozenset()
    return frozenset(tuple(words[i : i + k]) for i in range(len(words) - k + 1))


def _aware(when: datetime) -> datetime:
    """Indian feeds often omit the zone (or give a bare date): read those as IST."""
    return when if when.tzinfo else when.replace(tzinfo=universe.IST)


def _near(when: datetime | None, received: datetime | None, window: timedelta) -> bool:
    """True when either time is unknown, or they are within `window` of each other."""
    return when is None or received is None or abs(_aware(received) - _aware(when)) <= window


# ---------- claim class (rule-based keywords) ----------

_CLASS_PATTERNS: tuple[tuple[ClaimClass, re.Pattern[str]], ...] = (
    (
        "severe",
        re.compile(
            r"\b(fraud|scam|arrest(ed)?|raid(ed|s)?|ED|CBI|default(s|ed)?|bankrupt(cy)?|ban(ned)?|resign(s|ed)?|"
            r"fire|accident|data breach)\b",
            re.IGNORECASE,
        ),
    ),
    ("policy", re.compile(r"\b(repo|rate hike|rate cut|CRR|policy|MPC)\b", re.IGNORECASE)),
    ("corporate", re.compile(r"\b(dividend|results|merger|acquisition|buyback|order win)\b", re.IGNORECASE)),
)


def claim_class(text: str) -> ClaimClass:
    """`severe`, `policy`, `corporate` or `other`, by the first keyword group that matches."""
    return next((name for name, pattern in _CLASS_PATTERNS if pattern.search(text)), "other")


# ---------- check 1: official source ----------


def _host_is_mirror(url: str, mirror_hosts: Iterable[str]) -> bool:
    host = (urlsplit(url).hostname or "").lower().rstrip(".")
    hosts = {h.lower().strip().rstrip(".") for h in mirror_hosts if h.strip()}
    return bool(host) and (host in hosts or registrable_domain(url) in hosts)


def is_official_url(url: str, mirror_hosts: Iterable[str] = ()) -> bool:
    """True when the URL's registrable domain is official, or its host is a declared mirror."""
    return urlsplit(url).scheme in ("http", "https") and (
        registrable_domain(url) in OFFICIAL_DOMAINS or _host_is_mirror(url, mirror_hosts)
    )


def facts_match(claim_text: str, document: str) -> bool:
    """Every key number of the claim appears in the document, and they share 2 or more content words."""
    numbers = key_numbers(claim_text)
    if numbers and not numbers <= key_numbers(document):
        return False
    return len(content_words(claim_text) & content_words(document)) >= MIN_SHARED_KEYWORDS


def check_official_source(claim: Claim, ev: Evidence, mirror_hosts: Sequence[str] = ()) -> OfficialOutcome:
    """Check 1: the item's own link lands on an official site that says the same thing; else an official feed entry."""
    key: CheckKey = "official_source"
    cls = claim_class(claim.text)
    if claim.url:
        page = ev.page
        target = page.url if page else claim.url  # where the link really went, after redirects
        domain = registrable_domain(target)
        if not is_official_url(target, mirror_hosts):
            text = f"The link goes to {domain}, which is not an official site"
            return OfficialOutcome(key, False, text, domain=domain)
        if page is None or page.status != 200:
            return OfficialOutcome(key, None, "Could not open the link", domain=domain)
        mirror = registrable_domain(target) not in OFFICIAL_DOMAINS
        if facts_match(claim.text, page.text):
            return OfficialOutcome(key, True, f"On {domain}: the same facts are there", domain=domain, mirror=mirror)
        return OfficialOutcome(key, False, f"{domain} does not say this", domain=domain)
    reference = ev.as_of or claim.received_at
    for entry in ev.official_entries:
        if _near(entry.published_at, reference, OFFICIAL_WINDOW) and facts_match(claim.text, entry.title):
            domain = registrable_domain(entry.url) if entry.url else entry.publisher
            return OfficialOutcome(key, True, f"{entry.publisher or domain}: release found", domain=domain)
    # Without a link, the official feeds we search are policy releases: other claims do not show this line.
    shown = cls == "policy" or claim.origin == "rbi"
    return OfficialOutcome(key, False, "No official statement found", shown=shown)


# ---------- check 2: exchange filing ----------


def _company_words(ticker: str) -> set[str]:
    try:
        stock = universe.get(ticker)
    except KeyError:
        return {ticker.lower()}
    return content_words(" ".join((stock.name, ticker, *stock.aliases)))


def check_exchange_filing(claim: Claim, ev: Evidence) -> CheckOutcome:
    """Check 2 (company claims only): a filing by a named company, near in time, on the same subject."""
    key: CheckKey = "exchange_filing"
    if not claim.tickers:
        return CheckOutcome(key, None, "Not about one company", shown=False)
    for ticker in claim.tickers:
        words = content_words(claim.text) - _company_words(ticker)
        for filing in ev.filings:
            if filing.issuer != ticker or not _near(filing.published_at, ev.as_of or claim.received_at, FILING_WINDOW):
                continue
            if len(words & content_words(filing.title)) >= MIN_FILING_KEYWORDS:
                return CheckOutcome(key, True, f"Filed on the exchange by {_name(ticker)}")
    return CheckOutcome(key, False, f"No exchange filing from {_name(claim.tickers[0])}")


def _name(ticker: str) -> str:
    try:
        return universe.get(ticker).name
    except KeyError:
        return ticker


# ---------- check 3: independent trusted outlets ----------


def matching_outlets(claim_text: str, headlines: Iterable[Headline]) -> list[Headline]:
    """Trusted-outlet headlines that match the claim, one per owner group, syndicated copies collapsed."""
    words, numbers = content_words(claim_text), key_numbers(claim_text)
    kept: list[Headline] = []
    groups: set[str] = set()
    for item in headlines:
        group = outlet_group(item.publisher)
        if group is None or group in groups:
            continue
        if jaccard(words, content_words(item.title)) < OUTLET_MATCH_JACCARD:
            continue
        if numbers and not numbers <= key_numbers(item.title):
            continue
        if any(jaccard(shingles(item.title), shingles(k.title)) >= SYNDICATED_JACCARD for k in kept):
            continue
        groups.add(group)
        kept.append(item)
    return kept


def check_trusted_outlets(claim: Claim, ev: Evidence) -> OutletsOutcome:
    """Check 3: 2 or more independent trusted outlets carry the same story."""
    n = len(matching_outlets(claim.text, ev.headlines))
    if n >= MIN_OUTLETS:
        return OutletsOutcome("trusted_outlets", True, f"{n} trusted outlets report it", count=n)
    text = "Only 1 trusted outlet reports it" if n == 1 else "0 trusted outlets report this"
    return OutletsOutcome("trusted_outlets", False, text, count=n)


# ---------- check 4: coordination ----------


def _clusters(posts: Sequence[Post]) -> list[list[Post]]:
    """Greedy clusters of near-identical posts (5-word shingle Jaccard against each cluster's first post)."""
    clusters: list[tuple[frozenset[tuple[str, ...]], list[Post]]] = []
    for post in posts:
        sig = shingles(post.text)
        for head, members in clusters:
            if jaccard(sig, head) >= BURST_SIMILARITY:
                members.append(post)
                break
        else:
            clusters.append((sig, [post]))
    return [members for _, members in clusters]


def _densest_window(posts: Sequence[Post]) -> list[Post]:
    """The largest run of time-sorted posts that fits inside BURST_WINDOW."""
    best: list[Post] = []
    start = 0
    for end in range(len(posts)):
        while posts[end].at - posts[start].at > BURST_WINDOW:
            start += 1
        if end - start + 1 > len(best):
            best = list(posts[start : end + 1])
    return best


def find_burst(posts: Sequence[Post]) -> Burst | None:
    """A copy-paste burst: 20+ near-identical posts inside 15 minutes, with posts per minute (bins sum to the count)."""
    ordered = sorted(posts[:MAX_POSTS], key=lambda p: p.at)
    window = max((_densest_window(c) for c in _clusters(ordered)), key=len, default=[])
    if len(window) < BURST_MIN_POSTS:
        return None
    first = window[0].at
    minutes = int((window[-1].at - first).total_seconds() // 60) + 1
    bins = [0] * minutes
    for post in window:
        bins[int((post.at - first).total_seconds() // 60)] += 1
    return Burst(accounts=len({p.account for p in window}), window_minutes=minutes, per_minute=bins)


def check_coordination(ev: Evidence) -> CoordinationOutcome:
    """Check 4: `ok=False` means coordinated (a copy-paste burst, or mostly brand-new accounts)."""
    key: CheckKey = "coordination"
    if ev.posts is None:
        return CoordinationOutcome(key, None, "No posting data to check")
    posts = ev.posts[:MAX_POSTS]
    burst = find_burst(posts)
    young = [p for p in posts if p.account_age_days < YOUNG_ACCOUNT_DAYS]
    young_accounts = {p.account for p in young}
    all_accounts = {p.account for p in posts}
    mostly_young = len(posts) >= YOUNG_MIN_POSTS and len(young_accounts) >= YOUNG_SHARE * len(all_accounts)
    if burst:
        text = f"{burst.accounts} accounts posted identical text within {burst.window_minutes} minutes"
        return CoordinationOutcome(key, False, text, burst=burst, young_posts=len(young))
    if mostly_young:
        return CoordinationOutcome(
            key, False, f"{len(young)} posts from accounts under {YOUNG_ACCOUNT_DAYS} days old", young_posts=len(young)
        )
    return CoordinationOutcome(key, True, "No copy-paste burst")


# ---------- check 5: hype language ----------

_HYPE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        # multiplier promises
        r"\b\d+\s?x\b",
        r"\b(double|triple|multibagger)\b",
        # certainty
        r"\bsure ?shot\b",
        r"\bguaranteed\b",
        r"\b100 ?%",
        r"\bpakka\b",
        r"\bconfirm(ed)? (profit|target)\b",
        r"\bjackpot\b",
        r"\brisk[- ]free\b",
        # urgency
        r"\blast chance\b",
        r"\bbefore it'?s too late\b",
        r"\babhi (kharid|lo)\b",
        r"\bjaldi\b",
        # insider talk
        r"\binsider\b",
        r"\boperator\b",
        r"\bandar ki khabar\b",
        r"\bsecret tip\b",
        r"\bupper circuit\b",
        r"\btarget ₹?\s?\d+[^.]*!",
    )
)
HYPE_EMOJI = ("🚀", "💰", "🔥", "📈")  # each kind counts once


def hype_score(text: str) -> tuple[int, tuple[str, ...]]:
    """Lexicon score (1 point per pattern or emoji kind, plus 1 for shouting) and the phrases found, in order."""
    phrases: list[str] = []
    for pattern in _HYPE_PATTERNS:
        match = pattern.search(text)
        if match:
            phrases.append(match.group(0).strip())
    phrases.extend(e for e in HYPE_EMOJI if e in text)
    letters = [c for c in text if c.isalpha() and c.isascii()]
    if len(letters) >= CAPS_MIN_LETTERS and sum(c.isupper() for c in letters) > CAPS_SHARE * len(letters):
        phrases.append("ALL CAPS")
    return len(phrases), tuple(phrases)


def check_hype_words(claim: Claim) -> HypeOutcome:
    """Check 5: a score of 2 or more is hype. Only shown when it fires."""
    score, phrases = hype_score(claim.text)
    if score >= HYPE_THRESHOLD:
        listed = ", ".join(f"'{p}'" if p not in HYPE_EMOJI else p for p in phrases[:3])
        return HypeOutcome("hype_words", False, f"Hype words: {listed}", score=score, phrases=phrases)
    return HypeOutcome("hype_words", True, "No hype words", shown=False, score=score, phrases=phrases)


# ---------- the decision table ----------

INJECTION_REASON = "A hidden instruction was found in this document. We put it aside and did not read the rest."
UNVERIFIED_REASON = "Only one source so far, and no exchange filing. Held, not used."
SEVERE_REASON = "Something this big would be on the exchange and in major news. We found neither."


def assess(claim: Claim, evidence: Evidence, *, mirror_hosts: Sequence[str] = ()) -> TrustResult:
    """Run the five checks and the decision table (rows 1 to 7; row 0, the scanner, is the caller's)."""
    official = check_official_source(claim, evidence, mirror_hosts)
    filing = check_exchange_filing(claim, evidence)
    outlets = check_trusted_outlets(claim, evidence)
    coordination = check_coordination(evidence)
    hype = check_hype_words(claim)
    checks: tuple[CheckOutcome, ...] = (official, filing, outlets, coordination, hype)
    cls = claim_class(claim.text)
    coordinated = coordination.ok is False

    trust: Trust
    if official.ok:
        trust, row = "verified", 1
        where = "the event's official feed" if official.mirror else "the official source"
        reason = f"Matched to {where} ({official.domain})."
    elif claim.tickers and filing.ok:
        trust, row, reason = "verified", 2, "The company told the stock exchange the same thing."
    elif outlets.count >= MIN_OUTLETS and not coordinated and hype.score < HYPE_THRESHOLD:
        trust, row, reason = "verified", 3, f"{outlets.count} trusted news outlets report it independently."
    elif coordinated:
        trust, row = "rejected", 4
        if coordination.burst:
            b = coordination.burst
            reason = f"{b.accounts} accounts posted the same text within {b.window_minutes} minutes."
        else:
            reason = f"{coordination.young_posts} posts came from accounts under {YOUNG_ACCOUNT_DAYS} days old."
        reason += " That is a campaign, not news."
    elif hype.score >= HYPE_THRESHOLD:
        trust, row = "rejected", 5
        reason = f"Promises like '{hype.phrases[0]}' are a sales pitch. No source backs it."
    elif cls == "severe" and outlets.count == 0 and not claim.breaking:
        trust, row, reason = "rejected", 6, SEVERE_REASON
    else:
        trust, row, reason = "unverified", 7, UNVERIFIED_REASON

    reasons = [FeedReason(ok=c.ok, text=c.text) for c in checks if c.shown]
    return TrustResult(
        trust=trust,
        trust_reason=reason,
        reasons=reasons,
        checks=checks,
        claim_class=cls,
        burst=coordination.burst,
        row=row,
        saved=evidence.saved,
    )
