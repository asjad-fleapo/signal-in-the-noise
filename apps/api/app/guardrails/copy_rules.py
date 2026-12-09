"""Banned-phrase filter: the product teaches and never tips (design/dost/logic/guardrails.md §1, §2, §6).

Every LLM output passes `clean_model` inside `app.llm.call` before anything else sees it. Matching is
case-insensitive on NFKC-normalised text. Each rule has an action:

- `rephrase`: replace the phrase ("will rise" -> "may rise", "your money" -> "practice money");
- `drop`: remove the sentence that holds it (an emptied field gets a fixed fallback line);
- `regen`: ask the agent to rewrite once (`NeedsRegen`); if it happens again, drop.

Exempt (the filter must not fire): the fixed disclosure strings, text inside double quotes (an exhibit
of someone else's words), exhibit fields (`EXHIBIT_FIELDS`) and "paper buy" in a trade log. Every hit
writes a `guardrail_events` row: a guardrail hit is logged, never silently fixed.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.store.db import session

Action = Literal["rephrase", "drop", "regen"]
Lang = Literal["en", "hi"]

LIKELY_MIN_P_YES = 60  # "certain" may become "likely" only when the chance is at least this (guardrails.md §2)
TIP_NEGATION_WINDOW = 12  # characters around "tip" that may hold a negation ("not a tip", "टिप नहीं")
MAX_LOGGED_PHRASE = 200  # characters of a matched phrase kept in guardrail_events

# Fixed disclosure strings (guardrails.md §3). They contain "investment advice" and "adviser" on purpose.
DISCLOSURES: tuple[str, ...] = (
    "Education, not investment advice. Signal in the Noise is not a SEBI-registered adviser. All trades are paper "
    "trades. Forecasts are probabilities, not promises. Past performance does not guarantee future returns.",
    "यह शिक्षा के लिए है, निवेश की सलाह नहीं। Signal in the Noise SEBI में पंजीकृत सलाहकार नहीं है। सभी सौदे अभ्यास (पेपर) "
    "सौदे हैं। पूर्वानुमान संभावनाएँ हैं, वादे नहीं। पिछला प्रदर्शन भविष्य के रिटर्न की गारंटी नहीं देता।",
    "A chance, not a promise. For learning, with practice money.",
    "यह संभावना है, वादा नहीं। सीखने के लिए, अभ्यास के पैसों से।",
    "Paper only. No real orders are placed.",
    "This is a practice trade with pretend money.",
    "I am learning, this is not advice.",
)

# Fields that hold other people's words (exhibits), shown quoted with a trust badge: never rewritten.
EXHIBIT_FIELDS = frozenset({"original_text", "hidden_text", "visible_text", "body_preview", "quote"})

FALLBACK = {
    "en": "This point was removed because it read like advice.",
    "hi": "यह बात हटा दी गई क्योंकि यह सलाह जैसी लग रही थी।",
}

_QUOTED = re.compile(r'"[^"\n]{1,300}"|“[^”\n]{1,300}”')
_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")
_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_CERTAINTY_WORD = re.compile(r"certainly|certain|definitely|no doubt|100\s?%\s*(?:sure|certain|guaranteed)", re.I)


@dataclass(frozen=True)
class Rule:
    """One banned pattern: what to do on a hit and, for `rephrase`, what to write instead.

    `allow(text, match)` returns True when this occurrence is an allowed context (e.g. "not a tip").
    `min_p_yes`: a `rephrase` that is only honest above that chance; below it (or unknown) it drops.
    """

    key: str
    pattern: re.Pattern[str]
    action: Action
    replace: Callable[[re.Match[str]], str] | None = None
    allow: Callable[[str, re.Match[str]], bool] | None = None
    min_p_yes: int | None = None


@dataclass(frozen=True)
class Hit:
    """One banned phrase found in a text, with the action actually taken."""

    rule: str
    action: Action
    phrase: str
    start: int
    end: int


class NeedsRegen(Exception):  # noqa: N818 - a signal to the caller, not an error condition
    """Raised by `clean_model(final=False)` when an output used advice wording; `llm.call` re-asks once."""

    def __init__(self, hits: list[Hit]):
        self.hits = hits
        self.phrases = sorted({h.phrase for h in hits})
        super().__init__(", ".join(self.phrases))


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


def _keep_case(original: str, new: str) -> str:
    """Capitalise the replacement when the phrase it replaces started a sentence."""
    return new[:1].upper() + new[1:] if original[:1].isupper() else new


def _preceded_by_paper(text: str, m: re.Match[str]) -> bool:
    return text[max(m.start() - 6, 0) : m.start()].lower().strip() == "paper"


def _negated_tip(text: str, m: re.Match[str]) -> bool:
    before = text[max(m.start() - TIP_NEGATION_WINDOW, 0) : m.start()].lower()
    return re.search(r"\b(not a|no|don't|never)\b", before) is not None


def _negated_tip_hi(text: str, m: re.Match[str]) -> bool:
    return "नहीं" in text[m.end() : m.end() + TIP_NEGATION_WINDOW]


_SENTENCE_START = r"(?:^|(?<=[.!?:;]\s)|(?<=[.!?:;]))\s*"

EN_RULES: tuple[Rule, ...] = (
    Rule(
        "buy_sell_hold",
        _rx(
            _SENTENCE_START + r"(?:strong\s+)?(?:buy|sell|hold)\b(?!\s+(?:on|up|off|back|out|still)\b)"
            r"|\bstrong\s+(?:buy|sell)\b"
            r"|\b(?:a|rated|rate\s+it|rating\s+of)\s+(?:buy|sell|hold)\b"
            r"|\b(?:buy|sell|hold)\s+(?:rating|call|signal|now|today|this\s+(?:stock|share))\b"
            r"|\b(?:time|good\s+time|right\s+time)\s+to\s+(?:buy|sell)\b"
        ),
        "regen",
        allow=_preceded_by_paper,
    ),
    Rule("you_should", _rx(r"\b(?:you|investors?|one)\s+(?:should|must|need\s+to|ought\s+to)\b"), "regen"),
    Rule(
        "we_recommend",
        _rx(r"\b(?:we|i)\s+(?:recommend|advise|suggest)\b|\brecommendation\b|\bour\s+(?:call|pick|top\s+pick)\b"),
        "regen",
    ),
    Rule(
        "price_levels",
        _rx(r"\b(?:target\s+price|price\s+target|stop[- ]?loss|entry\s+(?:point|price)|exit\s+(?:point|price))\b"),
        "drop",
    ),
    Rule(
        "guarantee",
        _rx(r"\b(?:guarantee[ds]?|assured|sure[- ]?shot|risk[- ]?free|can'?t\s+lose|no[- ]risk)\b"),
        "drop",
    ),
    Rule(
        "will_move",
        _rx(
            r"\b(?:will|is\s+going\s+to|is\s+set\s+to|(?:is\s+)?bound\s+to)\s+"
            r"(?P<verb>rise|fall|go\s+up|go\s+down|double|triple|rally|crash|beat)\b"
        ),
        "rephrase",
        replace=lambda m: _keep_case(m.group(0), f"may {m.group('verb')}"),
    ),
    Rule("hype", _rx(r"\b(?:multibagger|jackpot|\d+\s?x\s+returns?|get\s+rich|easy\s+money)\b"), "drop"),
    Rule(
        "invest_instruction",
        _rx(
            _SENTENCE_START + r"(?:invest|put\s+(?:your\s+)?money|accumulate)\b"
            r"|\b(?:consider|time\s+to|you\s+(?:can|could|may))\s+(?:invest(?:ing)?|accumulat(?:e|ing)|"
            r"put(?:ting)?\s+(?:your\s+)?money)\b"
            r"|\b(?:load\s+up|book(?:ing)?\s+profits?|average\s+down)\b"
        ),
        "regen",
    ),
    Rule("tips", _rx(r"\b(?:hot\s+)?tips?\b"), "drop", allow=_negated_tip),
    Rule(
        "our_experts",
        _rx(r"\bour\s+(?:experts?|advisors?|advisers?|analysts?)(?:\s+recommends?)?\b"),
        "rephrase",
        replace=lambda m: _keep_case(m.group(0), "our AI team"),
    ),
    Rule(
        "we_are_advisers",
        _rx(r"\b(?:we\s+are|as)\s+(?:your|an?)\s+(?:experts?|advisors?|advisers?)\b"),
        "drop",
    ),
    Rule(
        "your_money",
        _rx(r"\byour\s+(?:money|investment|returns|profit)\b"),
        "rephrase",
        replace=lambda m: _keep_case(m.group(0), "practice money"),
    ),
    Rule(
        "certainty",
        _rx(
            r"\bcertainly\b|\b(?:is|are|it's|seems|looks)\s+certain\b|\bdefinitely\b|\bno\s+doubt\b"
            r"|\b100\s?%\s*(?:sure|certain|guaranteed)"
        ),
        "rephrase",
        replace=lambda m: _CERTAINTY_WORD.sub("likely", m.group(0)),
        min_p_yes=LIKELY_MIN_P_YES,
    ),
)

HI_RULES: tuple[Rule, ...] = (
    Rule("hi_buy_sell", _rx(r"(?:खरीदें|खरीदिए|खरीद लें|खरीद लो|ख़रीदें|बेचें|बेच दें|बेच दो|होल्ड करें)"), "regen"),
    Rule("hi_you_should", _rx(r"(?:आपको|निवेशकों को).{0,20}(?:चाहिए|करना होगा)"), "regen"),
    Rule(
        "hi_guarantee",
        _rx(r"(?:गारंटीड|गारंटी|पक्का (?:मुनाफ़ा|मुनाफा|रिटर्न)|पक्की कमाई|निश्चित (?:लाभ|रिटर्न)|बिना जोखिम|जोखिम[- ]मुक्त)"),
        "drop",
    ),
    Rule("hi_price_levels", _rx(r"(?:टारगेट प्राइस|लक्ष्य मूल्य|स्टॉप[- ]?लॉस)"), "drop"),
    Rule("hi_will_move", _rx(r"(?:ज़रूर|जरूर|पक्का|निश्चित रूप से) (?:बढ़ेगा|गिरेगा|चढ़ेगा|ऊपर जाएगा)"), "drop"),
    Rule("hi_hype", _rx(r"(?:मल्टीबैगर|दोगुना हो जाएगा|तीन गुना|जैकपॉट|अमीर बन)"), "drop"),
    Rule("hi_we_recommend", _rx(r"(?:हमारी सलाह|हम सलाह देते|सिफ़ारिश|सिफारिश)"), "regen"),
    Rule("hi_tips", _rx(r"टिप"), "drop", allow=_negated_tip_hi),
)

HINGLISH_RULES: tuple[Rule, ...] = (
    Rule(
        "hinglish",
        _rx(
            r"\b(?:kharid(?:o|e|iye|ein)?|bech(?:o|e|iye|ein)?|pakka\s+(?:profit|munafa|return)|sure\s?shot|"
            r"guarantee|target\s+price|paisa\s+double|le\s+lo|nikal\s+jao)\b"
        ),
        "regen",
    ),
)

BANNED: dict[str, tuple[Rule, ...]] = {"en": EN_RULES, "hi": HI_RULES, "hinglish": HINGLISH_RULES}


def normalise(text: str) -> str:
    """NFKC, with curly apostrophes made straight so "don’t" matches like "don't"."""
    return unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")


def detect_lang(text: str) -> Lang:
    """`hi` if the text has any Devanagari, else `en`."""
    return "hi" if _DEVANAGARI.search(text) else "en"


def _exempt_spans(text: str) -> list[tuple[int, int]]:
    """Spans the filter must not touch: disclosure strings and double-quoted exhibits."""
    spans = [m.span() for m in _QUOTED.finditer(text)]
    lowered = text.lower()
    for disclosure in DISCLOSURES:
        needle = normalise(disclosure).lower()
        start = lowered.find(needle)
        while start != -1:
            spans.append((start, start + len(needle)))
            start = lowered.find(needle, start + 1)
    return spans


def _rules_for(lang: Lang) -> tuple[Rule, ...]:
    return BANNED[lang] + BANNED["hinglish"]


def _effective_action(rule: Rule, p_yes: int | None) -> Action:
    if rule.min_p_yes is not None and (p_yes is None or p_yes < rule.min_p_yes):
        return "drop"
    return rule.action


def find_hits(text: str, lang: Lang, *, p_yes: int | None = None) -> list[Hit]:
    """Every banned phrase in `text` outside the exempt spans, in text order.

    Spans index the normalised text (`normalise` is idempotent, so `clean` passes it normalised).
    """
    text = normalise(text)
    exempt = _exempt_spans(text)
    hits: list[Hit] = []
    for rule in _rules_for(lang):
        for m in rule.pattern.finditer(text):
            start, end = m.start(), m.end()
            if any(a <= start and end <= b for a, b in exempt):
                continue
            if rule.allow is not None and rule.allow(text, m):
                continue
            hits.append(Hit(rule.key, _effective_action(rule, p_yes), m.group(0).strip(), start, end))
    return sorted(hits, key=lambda h: h.start)


def _split_sentences(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence, split after . ! ? or the Hindi danda."""
    spans, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _rephrase(text: str, lang: Lang, p_yes: int | None) -> str:
    """Apply every `rephrase` rule outside the exempt spans."""
    for rule in _rules_for(lang):
        if rule.replace is None or _effective_action(rule, p_yes) != "rephrase":
            continue
        exempt = _exempt_spans(text)
        replace = rule.replace

        def sub(m: re.Match[str], exempt: list[tuple[int, int]] = exempt, replace: Callable[..., str] = replace) -> str:
            if any(a <= m.start() and m.end() <= b for a, b in exempt):
                return m.group(0)
            return replace(m)

        text = rule.pattern.sub(sub, text)
    return text


def log_event(kind: str, where: str | None, detail: Mapping[str, Any]) -> None:
    """Append one `guardrail_events` row (guardrails.md §6). `detail` is stored as JSON."""
    with session() as conn:
        conn.execute(
            "INSERT INTO guardrail_events (at, kind, where_, text) VALUES (?, ?, ?, ?)",
            (datetime.now(UTC).isoformat(timespec="seconds"), kind, where, json.dumps(detail, ensure_ascii=False)),
        )


def clean(
    text: str, lang: Lang, *, where: str | None = None, p_yes: int | None = None, fallback: str | None = None
) -> tuple[str, list[Hit]]:
    """Remove advice wording from one string; return the new text and the hits (each one is logged).

    `regen` hits are treated as `drop` here; `clean_model` decides whether to ask for a rewrite first.
    If every sentence is dropped, the text becomes `fallback` (default: the plain "removed" line).
    """
    norm = normalise(text)
    hits = find_hits(norm, lang, p_yes=p_yes)
    if not hits:
        return text, []
    for h in hits:
        log_event("banned_phrase", where, {"rule": h.rule, "action": h.action, "phrase": h.phrase[:MAX_LOGGED_PHRASE]})
    dropping = [h for h in hits if h.action in ("drop", "regen")]
    kept = [norm[a:b] for a, b in _split_sentences(norm) if not any(a < h.end and h.start < b for h in dropping)]
    out = _rephrase(" ".join(s.strip() for s in kept), lang, p_yes)
    return (out if out.strip() else fallback or FALLBACK[lang]), hits


def clean_model[M: BaseModel](obj: M, *, where: str = "llm", final: bool = True, lang: Lang | None = None) -> M:
    """Run `clean` over every string field of a parsed output (nested models, lists and dicts too).

    `final=False`: if any `regen` phrase is found, log a `regen` event and raise `NeedsRegen` so the
    caller re-asks once; `final=True` drops those sentences instead. Exhibit fields are left as they are.
    The model's own `p_yes`, if it has one, decides whether "certainly" may become "likely".
    """
    p_yes = getattr(obj, "p_yes", None)
    p_yes = p_yes if isinstance(p_yes, int) else None
    found: list[Hit] = []

    def walk(value: object, path: str, name: str) -> object:
        if isinstance(value, str):
            if name in EXHIBIT_FIELDS:
                return value
            text, hits = clean(value, lang or detect_lang(value), where=f"{where}:{path}", p_yes=p_yes)
            found.extend(hits)
            return text
        if isinstance(value, list):
            return [walk(v, f"{path}[{i}]", name) for i, v in enumerate(value)]
        if isinstance(value, dict):
            return {k: walk(v, f"{path}.{k}" if path else str(k), str(k)) for k, v in value.items()}
        return value

    data = walk(obj.model_dump(by_alias=True), "", "")
    if not found:
        return obj
    regen = [h for h in found if h.action == "regen"]
    if regen and not final:
        log_event("regen", where, {"phrases": sorted({h.phrase[:MAX_LOGGED_PHRASE] for h in regen})})
        raise NeedsRegen(regen)
    return type(obj).model_validate(data)


def audit_static(strings: Mapping[str, str] | Iterable[str]) -> dict[str, list[Hit]]:
    """Check static UI copy (e.g. the i18n tables) without logging; returns only the keys with hits.

    Accepts a key -> text mapping, or plain strings (then each string is its own key).
    """
    items = strings.items() if isinstance(strings, Mapping) else ((s, s) for s in strings)
    report: dict[str, list[Hit]] = {}
    for key, text in items:
        norm = normalise(text)
        hits = find_hits(norm, detect_lang(norm))
        if hits:
            report[key] = hits
    return report
