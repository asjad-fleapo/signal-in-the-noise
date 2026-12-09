"""The static EN/HI glossary for Explain cards (design/dost/logic/explain-i18n-voice.md §3).

Every term and meaning here was written and reviewed by a person. Nothing in this table is generated
at request time: the Explainer may only *name* keys from it (`ExplainOut.glossary_terms`), and the
card's glossary is then built from this table by `pick()`.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import cache

from app.domain.models import Bilingual, GlossaryEntry, Lang

MAX_ENTRIES = 4  # chips on one card (§3)


@dataclass(frozen=True)
class Term:
    """One glossary entry: the term and its plain meaning in both languages, and the patterns that spot it."""

    key: str
    term: Bilingual
    meaning: Bilingual
    match: tuple[str, ...]


def _t(key: str, en: str, hi: str, meaning_en: str, meaning_hi: str, *match: str) -> Term:
    return Term(key, {"en": en, "hi": hi}, {"en": meaning_en, "hi": meaning_hi}, match)


TERMS: tuple[Term, ...] = (
    _t(
        "nim",
        "Net interest margin",
        "नेट ब्याज मार्जिन",
        "what the bank earns on loans minus what it pays on deposits",
        "बैंक लोन पर जो कमाता है और जमा पर जो देता है, उसका फ़र्क़",
        r"net interest margins?",
        r"\bNIM\b",
    ),
    _t(
        "npa",
        "NPA",
        "NPA (फँसा कर्ज़)",
        "loans not being repaid",
        "ऐसे कर्ज़ जो लौटाए नहीं जा रहे",
        r"\bNPAs?\b",
        r"non[- ]performing",
        r"bad loans?",
    ),
    _t(
        "beat_nifty",
        "Beat the Nifty",
        "निफ़्टी से बेहतर",
        "do better than India's top-50 index",
        "भारत की 50 बड़ी कंपनियों के सूचकांक से बेहतर करना",
        r"beat(?:s|ing)? the nifty",
        r"better than the (?:overall )?market",
    ),
    _t(
        "repo_rate",
        "Repo rate",
        "रेपो रेट",
        "the rate at which RBI lends to banks",
        "वह दर जिस पर RBI बैंकों को पैसा देता है",
        r"repo rate",
    ),
    _t(
        "basis_point",
        "Basis point",
        "बेसिस पॉइंट",
        "one hundredth of one percent",
        "एक प्रतिशत का सौवां हिस्सा",
        r"basis points?",
        r"\bbps\b",
    ),
    _t(
        "drawdown",
        "Drawdown",
        "ड्रॉडाउन",
        "how far the portfolio has fallen from its highest value",
        "पोर्टफोलियो अपने सबसे ऊँचे स्तर से कितना गिरा",
        r"drawdowns?",
    ),
    _t(
        "paper_trade",
        "Paper trade",
        "पेपर ट्रेड",
        "a pretend trade with practice money",
        "अभ्यास के पैसों से किया गया नकली सौदा",
        r"paper trades?",
    ),
    _t(
        "calibration",
        "Calibration",
        "कैलिब्रेशन",
        'whether "60 in 100" really happens about 60 times in 100',
        '"100 में 60" कहने पर क्या सच में लगभग 60 बार होता है',
        r"calibrat\w*",
    ),
    _t(
        "band",
        "Band",
        "दायरा",
        "the range the chance could reasonably sit in",
        "वह दायरा जिसमें संभावना हो सकती है",
        r"\bband\b",
    ),
    _t(
        "ldr",
        "Loan-to-deposit ratio",
        "लोन-डिपॉज़िट अनुपात",
        "how much of its deposits a bank has lent out",
        "बैंक ने अपनी जमा राशि का कितना हिस्सा कर्ज़ में दिया है",
        r"loan[- ]to[- ]deposit",
        r"credit[- ]deposit ratio",
    ),
    _t(
        "sector",
        "Sector",
        "सेक्टर",
        "a group of companies in the same line of business",
        "एक ही तरह का काम करने वाली कंपनियों का समूह",
        r"\bsectors?\b",
    ),
    _t(
        "index",
        "Index",
        "सूचकांक",
        "a basket of stocks used to track the market",
        "शेयरों की एक टोकरी, जिससे बाज़ार का हाल देखा जाता है",
        r"\bindex\b",
        r"\bindices\b",
    ),
    _t(
        "volatility",
        "Volatility",
        "उतार-चढ़ाव",
        "how much a price swings up and down",
        "भाव कितना ऊपर-नीचे होता है",
        r"volatil\w*",
    ),
    _t(
        "india_vix",
        "India VIX",
        "इंडिया VIX",
        "a number that shows how jumpy traders expect the market to be",
        "एक अंक जो बताता है कि बाज़ार में कितनी घबराहट की उम्मीद है",
        r"india vix",
        r"\bVIX\b",
    ),
    _t(
        "sharpe",
        "Sharpe ratio",
        "शार्प रेशियो",
        "return earned for each unit of ups and downs taken on",
        "हर इकाई उतार-चढ़ाव के बदले कितना रिटर्न मिला",
        r"sharpe",
    ),
    _t(
        "stress_test",
        "Stress test",
        "स्ट्रेस टेस्ट",
        "checking how the practice portfolio would do in a bad market day",
        "बुरे दिन में अभ्यास पोर्टफोलियो का क्या होता, इसकी जाँच",
        r"stress tests?",
    ),
    _t(
        "filing",
        "Exchange filing",
        "एक्सचेंज फ़ाइलिंग",
        "an official report a company must send to the stock exchange",
        "वह आधिकारिक जानकारी जो कंपनी को स्टॉक एक्सचेंज को देनी होती है",
        r"exchange filings?",
        r"\bfilings?\b",
    ),
    _t(
        "quarter",
        "Quarter",
        "तिमाही",
        "a three-month period; Q2 FY27 is July to September 2026",
        "तीन महीने का समय; Q2 FY27 यानी जुलाई से सितंबर 2026",
        r"\bquarters?\b",
        r"\bQ[1-4]\s?FY\d{2}\b",
    ),
    _t(
        "total_return",
        "Total return",
        "कुल रिटर्न",
        "the price change plus any dividends paid",
        "भाव में बदलाव और मिला हुआ डिविडेंड, दोनों मिलाकर",
        r"total returns?",
    ),
    _t(
        "deposits",
        "Deposits",
        "जमा राशि",
        "money people keep with the bank",
        "वह पैसा जो लोग बैंक में रखते हैं",
        r"\bdeposits?\b",
    ),
    _t(
        "margin",
        "Margin",
        "मार्जिन",
        "the share of sales left as profit",
        "बिक्री में से मुनाफ़े के रूप में बचा हिस्सा",
        r"(?<!interest )\bmargins?\b",
    ),
    _t(
        "revenue",
        "Revenue",
        "आमदनी",
        "the money a company earns from sales",
        "बिक्री से कंपनी को मिलने वाला पैसा",
        r"\brevenues?\b",
    ),
    _t(
        "dividend",
        "Dividend",
        "डिविडेंड",
        "a share of profit paid to shareholders",
        "मुनाफ़े का वह हिस्सा जो शेयरधारकों को दिया जाता है",
        r"\bdividends?\b",
    ),
    _t(
        "inflation",
        "Inflation",
        "महंगाई",
        "prices rising across the economy",
        "पूरी अर्थव्यवस्था में चीज़ों के दाम बढ़ना",
        r"\binflation\b",
    ),
    _t(
        "rupee",
        "Rupee value",
        "रुपये की कीमत",
        "how many rupees one US dollar costs",
        "एक अमेरिकी डॉलर कितने रुपये का है",
        r"rupee (?:fell|rose|weak|strong)\w*",
        r"\bUSD/?INR\b",
    ),
    _t(
        "order_book",
        "Order book",
        "ऑर्डर बुक",
        "work a company has won but not yet delivered",
        "वह काम जो कंपनी को मिल चुका है पर अभी पूरा नहीं हुआ",
        r"order books?",
    ),
)

BY_KEY: dict[str, Term] = {t.key: t for t in TERMS}
KEYS: tuple[str, ...] = tuple(BY_KEY)


@cache
def _patterns(key: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in BY_KEY[key].match)


def first_hit(key: str, text: str) -> int | None:
    """Where in `text` a term's pattern first matches, or None."""
    starts = [m.start() for p in _patterns(key) if (m := p.search(text))]
    return min(starts) if starts else None


def select(named: Iterable[str], text: str, limit: int = MAX_ENTRIES) -> list[str]:
    """Glossary keys for a card: named keys plus pattern hits in `text`, by first appearance, at most `limit`.

    Unknown names (the model may invent one) are ignored. A named key that never appears in the text
    comes after every key that does.
    """
    named_known = [k for k in named if k in BY_KEY]
    found: dict[str, int] = {}
    for key in KEYS:
        at = first_hit(key, text)
        if at is not None:
            found[key] = at
    end = len(text) + 1
    ranked = sorted(set(found) | set(named_known), key=lambda k: (found.get(k, end), KEYS.index(k)))
    return ranked[:limit]


def entries(keys: Sequence[str], lang: Lang) -> list[GlossaryEntry]:
    """The contract glossary rows for `keys` in `lang`."""
    return [GlossaryEntry(term=BY_KEY[k].term[lang], meaning=BY_KEY[k].meaning[lang]) for k in keys]


def keys_for(entries_: Sequence[GlossaryEntry], lang: Lang) -> list[str]:
    """The keys behind a card's glossary rows (rows whose term is not in the table are skipped)."""
    by_term = {t.term[lang]: t.key for t in TERMS}
    return [by_term[e.term] for e in entries_ if e.term in by_term]


def all_strings() -> list[str]:
    """Every term and meaning, both languages (for the copy-rules audit)."""
    return [s for t in TERMS for s in (*t.term.values(), *t.meaning.values())]
