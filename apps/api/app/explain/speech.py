"""TTS-ready speech text for Explain cards (design/dost/logic/explain-i18n-voice.md §6).

`speech_text = paragraphs + opposite line + learning line + the two-sentence spoken guardrail`, each
sentence normalised so an en-IN or hi-IN voice (and a screen reader) reads it well: rupee amounts get
Indian unit words, `%` and `bps` are spelled, abbreviations are spaced into letters, receipt labels
and symbols are removed. Normalising never adds or removes a sentence end, so the client can map
spoken sentence *i* to shown sentence *i* (the last two are the guardrail).

The rules are data tables, applied in order; `normalise()` is the only logic.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Literal

from app.data import universe
from app.domain.models import Lang

SpeechLang = Literal["en-IN", "hi-IN"]
SPEECH_LANG: dict[Lang, SpeechLang] = {"en": "en-IN", "hi": "hi-IN"}

LEARNING_LINE: dict[Lang, str] = {
    "en": "This is for learning, not a tip.",
    "hi": "यह सीखने के लिए है, कोई टिप नहीं।",
}
SPOKEN_GUARDRAIL: dict[Lang, str] = {
    "en": "This is education, not investment advice. These are practice trades only.",
    "hi": "यह शिक्षा के लिए है, निवेश की सलाह नहीं। ये सिर्फ़ अभ्यास के सौदे हैं।",
}

CRORE = frozenset({"crore", "करोड़"})
RUPEE = {"en": "rupees", "hi": "रुपये"}
UNITS: dict[Lang, tuple[str, str, str]] = {"en": ("crore", "lakh", "thousand"), "hi": ("करोड़", "लाख", "हज़ार")}
ORDINAL_QUARTER: dict[Lang, dict[str, str]] = {
    "en": {"1": "first", "2": "second", "3": "third", "4": "fourth"},
    "hi": {"1": "पहली", "2": "दूसरी", "3": "तीसरी", "4": "चौथी"},
}
HI_LETTERS = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        [
            "ए",
            "बी",
            "सी",
            "डी",
            "ई",
            "एफ़",
            "जी",
            "एच",
            "आई",
            "जे",
            "के",
            "एल",
            "एम",
            "एन",
            "ओ",
            "पी",
            "क्यू",
            "आर",
            "एस",
            "टी",
            "यू",
            "वी",
            "डब्ल्यू",
            "एक्स",
            "वाई",
            "ज़ेड",
        ],
        strict=True,
    )
)
# All-caps words that are read as words, not spelled out.
READ_AS_WORD = {"NIFTY": "Nifty", "SENSEX": "Sensex", "VIX": "Vix"}
HI_WORDS = {"Bank": "बैंक", "Nifty": "निफ़्टी", "Sensex": "सेंसेक्स", "Vix": "विक्स", "fifty": "फ़िफ़्टी"}

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_MINUS = "−–-"  # true minus, en dash, hyphen


def indian_amount(digits: str, lang: Lang) -> str:
    """'1001240' -> '10 lakh 1 thousand 240' (crore, lakh, thousand, remainder; zero parts skipped)."""
    whole, _, frac = digits.partition(".")
    n = int(whole)
    crore, rest = divmod(n, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1000)
    names = UNITS[lang]
    parts = [f"{v} {name}" for v, name in zip((crore, lakh, thousand), names, strict=True) if v]
    if rest or frac or not parts:
        parts.append(str(rest) + (f".{frac}" if frac else ""))
    return " ".join(parts)


def _rupees(lang: Lang) -> Callable[[re.Match[str]], str]:
    """'₹10,01,240' -> '10 lakh 1 thousand 240 rupees'; '₹3,573.62 crore' -> '3 thousand 573.62 crore rupees'."""

    def say(m: re.Match[str]) -> str:
        amount = indian_amount(m.group(1).replace(",", ""), lang)
        unit = m.group(2)
        scale = f" {UNITS[lang][0] if unit.lower() in CRORE else UNITS[lang][1]}" if unit else ""
        return f"{amount}{scale} {RUPEE[lang]}"

    return say


def _spell(lang: Lang) -> Callable[[re.Match[str]], str]:
    def spell(m: re.Match[str]) -> str:
        word = m.group(0)
        if word in READ_AS_WORD:
            return READ_AS_WORD[word]
        letters = [HI_LETTERS[c] if lang == "hi" else c for c in word if c.isalpha()]
        return " ".join(letters)

    return spell


def _quarter(lang: Lang) -> Callable[[re.Match[str]], str]:
    def say(m: re.Match[str]) -> str:
        q, fy = ORDINAL_QUARTER[lang][m.group(1)], m.group(2)
        return f"{q} quarter of financial year {fy}" if lang == "en" else f"वित्त वर्ष {fy} की {q} तिमाही"

    return say


Rule = tuple[re.Pattern[str], str | Callable[[re.Match[str]], str]]


def _rules(lang: Lang) -> tuple[Rule, ...]:
    """The normalisation table for `lang`, applied top to bottom."""
    en = lang == "en"
    return (
        (re.compile(r"\s*\[S\d+\]"), ""),  # receipt labels
        (re.compile(r"[\U0001F300-\U0001FAFF☀-➿️]"), ""),  # emoji and pictographs
        (re.compile(r"\s*·\s*"), " "),
        (re.compile(r"\s*→\s*"), " to " if en else " से "),
        (re.compile(r"₹\s?(\d[\d,]*(?:\.\d+)?)(?:\s?(crore|lakh|करोड़|लाख)(?![A-Za-z]))?", re.I), _rupees(lang)),
        (re.compile(rf"(?<!\w)[{_MINUS}](?=\d+(?:\.\d+)?\s?%)"), "minus " if en else "माइनस "),
        (re.compile(r"(\d+(?:\.\d+)?)\s?%"), r"\1 percent" if en else r"\1 प्रतिशत"),
        (re.compile(r"(\d+)\s?bps\b", re.I), r"\1 basis points" if en else r"\1 बेसिस पॉइंट"),
        (re.compile(r"\b(\d+)w\b"), r"\1 weeks" if en else r"\1 हफ़्ते"),
        (re.compile(r"\bQ([1-4])\s?FY(\d{2})\b"), _quarter(lang)),
        (re.compile(r"\bFY(\d{2})\b"), r"financial year \1" if en else r"वित्त वर्ष \1"),
        (re.compile(r"\bNIFTY\s?50\b", re.I), "Nifty fifty"),
        (re.compile(r"\b[A-Z]{2,6}\b"), _spell(lang)),
        (re.compile(r"\s+([.,?!।])"), r"\1"),
        (re.compile(r"\s{2,}"), " "),
    )


_TICKER = re.compile(r"\b(" + "|".join(re.escape(t) for t in sorted(universe.TICKERS, key=len, reverse=True)) + r")\b")
_HI_WORD = re.compile(r"\b(" + "|".join(HI_WORDS) + r")\b")


def normalise(text: str, lang: Lang) -> str:
    """One displayed sentence (or block) rewritten for the voice in `lang`."""
    out = text.translate(_DEVANAGARI_DIGITS)
    out = _TICKER.sub(lambda m: universe.get(m.group(1)).name, out)
    for pattern, repl in _rules(lang):
        out = pattern.sub(repl, out)
    if lang == "hi":
        out = _HI_WORD.sub(lambda m: HI_WORDS[m.group(1)], out)
    return out.strip()


def build(paragraphs: Sequence[str], opposite_line: str, lang: Lang) -> str:
    """The card's speech text: shown blocks, learning line, then the spoken guardrail, all normalised."""
    blocks = [*paragraphs, opposite_line, LEARNING_LINE[lang], SPOKEN_GUARDRAIL[lang]]
    return " ".join(normalise(b, lang) for b in blocks if b.strip())
