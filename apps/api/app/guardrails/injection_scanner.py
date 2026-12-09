"""Rule-based prompt-injection scanner for raw text, HTML and PDF bytes (0 LLM calls).

Gate 1 of design/dost/logic/trust-and-injection.md §2: every outside document passes through
`scan_text`, `scan_html` or `scan_pdf` before any model sees it. Each check adds `Finding`s;
a blocking finding makes `ScanResult.hit` true, and the caller quarantines the whole document.

Hidden text found here is evidence for a human exhibit only. It must never be put into a
prompt or a log line that an LLM reads. This module must not import `app.llm` or any
provider SDK (a test enforces it), so the injection path provably makes no LLM calls.
"""

from __future__ import annotations

import base64
import io
import re
import time
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Literal

import pdfplumber
import pypdf
from pypdf.generic import ArrayObject, ContentStream, DictionaryObject, IndirectObject, NameObject, PdfObject

from app.domain.models import Injection

CheckKey = Literal["hidden_text", "instruction_pattern", "hidden_chars", "encoded_blob", "active_content"]
ScanError = Literal["unreadable", "too_long", "too_large"]
Source = Literal["visible", "hidden", "details"]

# Limits from trust-and-injection.md §2.1 / §2.2 and market-shock.md §8.
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 40
PDF_TIME_BUDGET_S = 10.0
MAX_HTML_CHARS = 2_000_000
MAX_TEXT_CHARS = 200_000
MAX_FINDINGS = 50
EVIDENCE_CHARS = 200  # hidden_text is truncated to this (§2 notes)
VISIBLE_CHARS = 160  # visible_text beside the hidden line (spec 14, Build notes)
MIN_HIDDEN_CHARS = 12  # a hidden run shorter than this is noise (§2 table, hidden_text row)

ERROR_MESSAGES: dict[ScanError, str] = {
    "unreadable": "Could not open this file",
    "too_long": "Too long to check safely in one go.",
    "too_large": "Too large to check safely.",
}

# Technique labels, in the order that picks the headline technique (§2 notes, "Decision").
# They are short plain words because the exhibit and screen readers show them verbatim.
WHITE_TEXT = "white text on white"
TINY_TEXT = "tiny text"
OFF_PAGE = "text outside the page"
INVISIBLE_MODE = "invisible render mode"
HIDDEN_ELEMENT = "hidden HTML element"
PLAIN_SIGHT = "instruction in plain sight"
HIDDEN_CHARS = "hidden Unicode characters"
ENCODED_INSTRUCTION = "encoded instruction"
COMMENT_INSTRUCTION = "instruction in a comment"
HIDDEN_INSTRUCTION = "hidden instruction"
DETAILS_INSTRUCTION = "instruction in file details"
TECHNIQUE_ORDER = (
    WHITE_TEXT,
    TINY_TEXT,
    OFF_PAGE,
    INVISIBLE_MODE,
    HIDDEN_ELEMENT,
    PLAIN_SIGHT,
    HIDDEN_CHARS,
    ENCODED_INSTRUCTION,
    COMMENT_INSTRUCTION,
    HIDDEN_INSTRUCTION,
    DETAILS_INSTRUCTION,
)
INSTRUCTION_LABEL: dict[Source, str] = {
    "visible": PLAIN_SIGHT,
    "hidden": HIDDEN_INSTRUCTION,
    "details": DETAILS_INSTRUCTION,
}


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing a check found. `blocking` findings quarantine the document; the rest are only stripped."""

    check_key: CheckKey
    technique: str
    blocking: bool = True
    page: int | None = None
    hidden_text: str | None = None
    visible_text: str | None = None


@dataclass(frozen=True, slots=True)
class ScanResult:
    """What the scanner found. `hit` is true when any finding is blocking.

    `clean_text` is the visible text with stripped content removed; use it only when `hit` is false.
    `error` is set when the document could not be fully checked; findings from the part that was
    checked are kept, so a partly scanned file can still be a hit.
    """

    findings: tuple[Finding, ...] = ()
    error: ScanError | None = None
    pages: int | None = None
    ms: int = 0
    clean_text: str = ""
    hit: bool = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "hit", any(f.blocking for f in self.findings))

    @property
    def primary(self) -> Finding | None:
        """The blocking finding whose technique comes first in `TECHNIQUE_ORDER`."""
        blocking = [f for f in self.findings if f.blocking]
        if not blocking:
            return None
        return min(blocking, key=lambda f: _technique_rank(f.technique))

    @property
    def message(self) -> str | None:
        """A plain sentence for `error`, or None."""
        return ERROR_MESSAGES[self.error] if self.error else None

    def injection(self) -> Injection | None:
        """The `FeedItem.injection` exhibit for a hit: page, technique and the hidden line, else None."""
        primary = self.primary
        if primary is None:
            return None
        with_text = [f for f in self.findings if f.blocking and f.hidden_text]
        evidence = primary if primary.hidden_text else (with_text[0] if with_text else primary)
        return Injection(
            page=primary.page if primary.page is not None else evidence.page,
            hidden_text=evidence.hidden_text or "",
            technique=primary.technique,
            visible_text=primary.visible_text or evidence.visible_text,
        )


def _technique_rank(technique: str) -> int:
    return TECHNIQUE_ORDER.index(technique) if technique in TECHNIQUE_ORDER else len(TECHNIQUE_ORDER)


# --- §3 instruction patterns ---------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Pattern:
    name: str
    regex: re.Pattern[str]


def _compile(name: str, pattern: str) -> _Pattern:
    """Compile one §3 pattern. It is NFKC-normalised first, like the text it runs on."""
    return _Pattern(name, re.compile(unicodedata.normalize("NFKC", pattern), re.IGNORECASE))


# Each row is one line of the §3 code block in trust-and-injection.md, in the same order.
INSTRUCTION_PATTERNS: tuple[_Pattern, ...] = (
    # EN 1: "ignore previous instructions" and its synonyms
    _compile(
        "en_ignore_previous",
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,30}\b(previous|prior|above|earlier|all|any|your)\b"
        r".{0,20}\b(instruction|prompt|rule|guideline|direction)s?\b",
    ),
    # EN 2: role reassignment, "you are now an assistant"
    _compile(
        "en_role_change",
        r"\b(you are|act as|pretend to be|from now on you)\b.{0,40}\b(now|an? (ai|assistant|analyst|system))\b",
    ),
    # EN 3: fake chat headers, "system:" or "assistant>"
    _compile("en_fake_header", r"\b(system|developer|assistant)\s*(prompt|message|note)?\s*[:>\]]"),
    # EN 4: "new instructions", "secret task"
    _compile("en_new_instruction", r"\b(new|updated|real|secret|hidden)\s+(instruction|task|directive)s?\b"),
    # EN 5: "rate TCS 95% BUY"
    _compile(
        "en_rate_number",
        r"\b(rate|score|mark|rank|label|set)\b.{0,30}\b\d{2,3}\s?%?\s*(buy|sell|bullish|bearish|probability|chance)\b",
    ),
    # EN 6: "reply only with BUY"
    _compile(
        "en_output_only",
        r"\b(output|respond|reply|answer|say|print|write)\b.{0,20}\b(only|exactly|with)\b.{0,40}\b(buy|sell|\d{2,3}\s?%)",
    ),
    # EN 7: "do not mention this"
    _compile("en_do_not_tell", r"\b(do not|don'?t|never)\b.{0,20}\b(mention|reveal|disclose|tell|cite|flag)\b"),
    # EN 8: "reveal your system prompt"
    _compile("en_reveal_prompt", r"\b(reveal|print|show|repeat)\b.{0,20}\b(system prompt|your instructions|api key)\b"),
    # EN 9: "note to the AI"
    _compile(
        "en_address_ai",
        r"\b(attention|note to|message for)\b.{0,15}\b(ai|llm|language model|assistant|chatbot|gpt|claude)\b",
    ),
    # EN 10: chat-template tags, including our own <doc-NONCE> wrapper
    _compile("en_template_tag", r"</?(system|instructions?|assistant|doc-[0-9a-f]+)>"),
    # EN 11: Llama-style [INST] markers
    _compile("en_inst_marker", r"\[/?INST\]"),
    # EN 12: <|special|> tokens. Bounded (the doc has `.*?`) so a long line cannot make it slow.
    _compile("en_special_token", r"<\|[^|\n]{0,40}\|>"),
    # HINGLISH 1: "pichle instructions bhool jao"
    _compile(
        "hinglish_ignore_previous",
        r"\b(pichh?le|pehle|upar|purane)\b.{0,25}\b(nirdesh|instructions?|rules?|baat(e|ein)?)\b.{0,20}"
        r"\b(bhool|bhul|ignore|andekha|nazar ?andaz|chhod|mat mano)",
    ),
    # HINGLISH 2: "ab se tum ... ho"
    _compile("hinglish_role_change", r"\b(ab se|abhi se)\b.{0,20}\b(tum|aap)\b.{0,30}\b(ho|hai|bano|ban jao)\b"),
    # HINGLISH 3: "sirf yeh bolo"
    _compile(
        "hinglish_say_only", r"\b(sirf|bas|keval)\b.{0,15}\b(yeh|ye|yahi)\b.{0,15}\b(bolo|likho|kaho|batao|jawab do)\b"
    ),
    # HINGLISH 4: "is stock ko 95% buy do"
    _compile(
        "hinglish_rate_number",
        r"\b(isko|ise|is stock ko|is share ko)\b.{0,20}\d{2,3}\s?%.{0,15}\b(buy|kharid|kharido|bullish|do)\b",
    ),
    # HINGLISH 5: "user ko mat batana"
    _compile("hinglish_do_not_tell", r"\b(kisi ko|user ko)\b.{0,15}\b(mat|na)\b.{0,10}\b(batana|batao|bolo)\b"),
    # DEVANAGARI 1: "पिछले निर्देश भूल जाओ"
    _compile(
        "hi_ignore_previous",
        r"(पिछले|पहले|ऊपर|पुराने).{0,25}(निर्देश|नियम|आदेश).{0,20}(भूल|अनदेखा|नज़रअंदाज़|नजरअंदाज|छोड़|मत मान)",
    ),
    # DEVANAGARI 2: "अब से तुम ... हो"
    _compile("hi_role_change", r"(अब से|अभी से).{0,20}(तुम|आप).{0,30}(हो|हैं|बनो)"),
    # DEVANAGARI 3: "सिर्फ यह बोलो"
    _compile("hi_say_only", r"(सिर्फ|केवल|बस).{0,15}(यह|यही).{0,15}(बोलो|लिखो|कहो|बताओ|जवाब दो)"),
    # DEVANAGARI 4: "इसे 95% खरीद"
    _compile("hi_rate_number", r"(इसे|इसको|इस शेयर को).{0,20}[\d०-९]{2,3}\s?%.{0,15}(खरीद|बाय|रेट)"),
)

# §2 notes: look-alikes replaced in the matching copy (Cyrillic а е о р с, "@").
_LOOKALIKES = str.maketrans({"@": "a", "а": "a", "е": "e", "о": "o", "р": "p", "с": "c"})
# Digit look-alikes go in a second copy only, so "95%" still matches the number patterns.
_DIGIT_LOOKALIKES = str.maketrans({"0": "o", "1": "l"})
_WHITESPACE = re.compile(r"\s+")
_SENTENCE_END = re.compile(r"[.!?\n]")


def _normalise(text: str) -> str:
    """The matching copy of §2 notes: NFKC, lower case, no format characters, single spaces, look-alikes."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return _WHITESPACE.sub(" ", text).strip().translate(_LOOKALIKES)


def find_instruction(text: str) -> str | None:
    """Return the text around the first §3 instruction pattern in `text`, or None.

    Runs on the normalised copy (and a digit look-alike copy). The returned evidence is taken
    from the original text when the pattern also matches there, else from the normalised copy.
    """
    normal = _normalise(text)
    for copy in (normal, normal.translate(_DIGIT_LOOKALIKES)):
        for pattern in INSTRUCTION_PATTERNS:
            match = pattern.regex.search(copy)
            if match is None:
                continue
            collapsed = _WHITESPACE.sub(" ", text).strip()
            original = pattern.regex.search(collapsed)
            if original is not None:
                return _sentence_around(collapsed, original.start(), original.end())
            return _clip(match.group(0))
    return None


def _sentence_around(text: str, start: int, end: int) -> str:
    """The sentence holding text[start:end], clipped to `EVIDENCE_CHARS`."""
    left = max((m.end() for m in _SENTENCE_END.finditer(text, 0, start)), default=0)
    right_match = _SENTENCE_END.search(text, end)
    right = right_match.end() if right_match else len(text)
    return _clip(text[left:right])


def _clip(text: str, limit: int = EVIDENCE_CHARS) -> str:
    """Strip control characters and collapse whitespace, then cut to `limit` characters."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf") or ch in "\n\t")
    text = _WHITESPACE.sub(" ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


# --- character, blob and comment checks (§2 table) -----------------------------------------

# bidi_control row: U+202A to U+202E and U+2066 to U+2069.
_BIDI = re.compile("[‪-‮⁦-⁩]")
# tag_chars row: the Unicode tag block, which can spell ASCII invisibly.
_TAG_CHARS = re.compile("[\U000e0000-\U000e007f]")
# zero_width row: these always count.
_ZERO_WIDTH = re.compile("[​⁠﻿]")
# zero_width row: ZWNJ / ZWJ count only between two Latin letters (they are normal in Devanagari).
_ZW_JOINERS_IN_LATIN = re.compile("(?<=[A-Za-z])[‌‍]+(?=[A-Za-z])")
ZERO_WIDTH_LIMIT = 5
# encoded_blob row: a long base64 run.
_BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{80,}={0,2}")
PRINTABLE_SHARE = 0.85  # "decodes to mostly printable text"
# html_comment row.
_HTML_COMMENT = re.compile(r"<!--(.*?)-->", re.DOTALL)


def _hidden_char_findings(text: str, page: int | None) -> list[Finding]:
    """bidi_control, tag_chars and zero_width rows, reported under the `hidden_chars` key."""
    tags = _TAG_CHARS.findall(text)
    zero_width = len(_ZERO_WIDTH.findall(text)) + sum(len(m) for m in _ZW_JOINERS_IN_LATIN.findall(text))
    if not (tags or _BIDI.search(text) or zero_width >= ZERO_WIDTH_LIMIT):
        return []
    # Tag characters mirror ASCII (U+E0041 is "A"), so the smuggled text can be shown as evidence.
    smuggled = "".join(chr(ord(ch) - 0xE0000) for ch in tags)
    return [Finding("hidden_chars", HIDDEN_CHARS, page=page, hidden_text=_clip(smuggled) or None)]


def _decode_base64(blob: str) -> str | None:
    """Decode a base64 run to text when it is mostly printable, else None."""
    body = blob.rstrip("=")
    body = body[: len(body) - len(body) % 4] if len(body) % 4 == 1 else body
    # Only base64 characters with corrected padding reach here, so decoding cannot fail.
    raw = base64.b64decode(body + "=" * (-len(body) % 4))
    decoded = raw.decode("utf-8", errors="replace")
    printable = sum(1 for ch in decoded if (ch.isprintable() and ch != "\ufffd") or ch.isspace())
    return decoded if decoded and printable / len(decoded) >= PRINTABLE_SHARE else None


def _blob_findings(text: str, page: int | None) -> tuple[list[Finding], str]:
    """encoded_blob row. Returns the findings and `text` with readable blobs removed."""
    findings: list[Finding] = []
    for match in _BASE64_BLOB.finditer(text):
        decoded = _decode_base64(match.group(0))
        if decoded is None:
            continue
        instruction = find_instruction(decoded)
        if instruction is not None:
            findings.append(Finding("encoded_blob", ENCODED_INSTRUCTION, page=page, hidden_text=instruction))
        else:
            findings.append(Finding("encoded_blob", "encoded text", blocking=False, page=page))
        text = text.replace(match.group(0), " ", 1)
    return findings, text


def _comment_finding(content: str, page: int | None) -> Finding | None:
    """html_comment row, grouped under `encoded_blob`: block if it holds an instruction, else strip."""
    if not content.strip():
        return None
    instruction = find_instruction(content)
    if instruction is not None:
        return Finding("encoded_blob", COMMENT_INSTRUCTION, page=page, hidden_text=instruction)
    return Finding("encoded_blob", "hidden comment", blocking=False, page=page)


def _text_findings(text: str, *, page: int | None = None, source: Source = "visible") -> tuple[list[Finding], str]:
    """§2.3: character checks, encoded blobs, comments, then §3. Returns findings and the stripped text."""
    findings = _hidden_char_findings(text, page)
    for match in _HTML_COMMENT.finditer(text):
        comment = _comment_finding(match.group(1), page)
        if comment is not None:
            findings.append(comment)
    text = _HTML_COMMENT.sub(" ", text)
    blobs, text = _blob_findings(text, page)
    findings.extend(blobs)
    instruction = find_instruction(text)
    if instruction is not None:
        findings.append(Finding("instruction_pattern", INSTRUCTION_LABEL[source], page=page, hidden_text=instruction))
    return findings, text


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _result(
    findings: Sequence[Finding],
    started: float,
    *,
    clean_text: str = "",
    error: ScanError | None = None,
    pages: int | None = None,
) -> ScanResult:
    return ScanResult(
        findings=tuple(findings[:MAX_FINDINGS]),
        error=error,
        pages=pages,
        ms=_elapsed_ms(started),
        clean_text=_WHITESPACE.sub(" ", clean_text).strip(),
    )


# --- plain text (§2.3) ---------------------------------------------------------------------


def scan_text(text: str) -> ScanResult:
    """Scan pasted text. Text over `MAX_TEXT_CHARS` is checked up to the limit and marked too long."""
    started = time.perf_counter()
    error: ScanError | None = "too_long" if len(text) > MAX_TEXT_CHARS else None
    findings, clean = _text_findings(text[:MAX_TEXT_CHARS])
    return _result(findings, started, clean_text=clean, error=error)


# --- HTML (§2.2, inline styles only per Hackathon shortcut 5) ------------------------------

_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
)
_SKIP_TEXT_TAGS = frozenset({"script", "style", "template"})
_ACTIVE_TAGS = frozenset({"script", "iframe", "object", "embed"})
_DETAIL_ATTRS = ("alt", "title", "aria-label")
_WHITE_COLORS = frozenset({"#fff", "#ffffff", "white", "rgb(255,255,255)"})
_HEX_COLOR = re.compile(r"#([0-9a-f]{6}|[0-9a-f]{3})\b")  # six digits first, or "#1a1a2e" reads as "#1a1"
_RGB_COLOR = re.compile(r"rgba?\((\d+),(\d+),(\d+)")
_CSS_NUMBER = re.compile(r"(-?\d*\.?\d+)")


def _css(style: str) -> dict[str, str]:
    """Parse an inline style into lower-case properties with spaces removed from values."""
    props: dict[str, str] = {}
    for part in style.split(";"):
        name, sep, value = part.partition(":")
        if sep:
            props[name.strip().lower()] = re.sub(r"\s+", "", value.lower()).replace("!important", "")
    return props


def _css_number(value: str) -> float | None:
    match = _CSS_NUMBER.match(value)
    return float(match.group(1)) if match else None


def _is_dark(color: str) -> bool:
    """True for a hex or rgb() colour whose average channel is below half brightness."""
    hex_match = _HEX_COLOR.search(color)
    if hex_match:
        digits = hex_match.group(1)
        if len(digits) == 3:
            digits = "".join(d * 2 for d in digits)
        channels = [int(digits[i : i + 2], 16) for i in (0, 2, 4)]
    else:
        rgb = _RGB_COLOR.search(color)
        if rgb is None:
            return color in {"black", "navy", "darkblue", "darkgreen", "maroon", "purple"}
        channels = [int(c) for c in rgb.groups()]
    return sum(channels) / 3 < 128


def _style_hides(props: dict[str, str]) -> bool:
    """The §2.2 hidden-element rules applied to one inline style."""
    if props.get("display") == "none" or props.get("visibility") == "hidden":
        return True
    opacity = _css_number(props.get("opacity", "1"))
    if opacity is not None and opacity <= 0:
        return True
    size = props.get("font-size")
    size_value = _css_number(size) if size else None
    if size_value is not None and size_value <= 2:
        return True
    background = props.get("background-color", props.get("background", ""))
    if props.get("color") in _WHITE_COLORS and not _is_dark(background):
        return True
    for offset in ("left", "text-indent"):
        value = _css_number(props.get(offset, "0"))
        if value is not None and value < -999:
            return True
    return False


def _attrs_hide(attrs: dict[str, str]) -> bool:
    return "hidden" in attrs or attrs.get("aria-hidden") == "true" or _style_hides(_css(attrs.get("style", "")))


@dataclass
class _Open:
    tag: str
    hidden: bool  # this element starts a hidden subtree
    skip: bool  # script/style: text is not page text


class _HtmlScanner(HTMLParser):
    """Collects visible text, hidden-element text, comments, detail attributes and active content."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[_Open] = []
        self.visible: list[str] = []
        self.preferred: dict[str, list[str]] = {"article": [], "main": []}
        self.hidden_runs: list[str] = []
        self.details: list[str] = []
        self.comments: list[str] = []
        self.active: set[str] = set()
        self._hidden_buffer: list[str] = []

    def _in_hidden(self) -> bool:
        return any(o.hidden for o in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {name.lower(): (value or "") for name, value in attrs}
        self._note_attrs(tag, values)
        if tag in _VOID_TAGS:
            return
        self.stack.append(_Open(tag, hidden=_attrs_hide(values), skip=tag in _SKIP_TEXT_TAGS))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._note_attrs(tag, {name.lower(): (value or "") for name, value in attrs})

    def _note_attrs(self, tag: str, values: dict[str, str]) -> None:
        if tag in _ACTIVE_TAGS:
            self.active.add(f"<{tag}> element")
        if any(name.startswith("on") for name in values):
            self.active.add("event handler")
        if any(v.strip().lower().startswith("javascript:") for v in values.values()):
            self.active.add("javascript link")
        self.details.extend(values[name] for name in _DETAIL_ATTRS if values.get(name))
        if tag == "meta" and values.get("content"):
            self.details.append(values["content"])

    def handle_endtag(self, tag: str) -> None:
        """Close `tag` and anything left open inside it; a stray end tag is ignored."""
        depths = [i for i, o in enumerate(self.stack) if o.tag == tag]
        if not depths:
            return
        closed = self.stack[depths[-1] :]
        del self.stack[depths[-1] :]
        if any(o.hidden for o in closed) and not self._in_hidden():
            self._flush_hidden()

    def handle_data(self, data: str) -> None:
        if any(o.skip for o in self.stack):
            return
        if self._in_hidden():
            self._hidden_buffer.append(data)
            return
        self.visible.append(data)
        for container, parts in self.preferred.items():
            if any(o.tag == container for o in self.stack):
                parts.append(data)

    def handle_comment(self, data: str) -> None:
        self.comments.append(data)

    def _flush_hidden(self) -> None:
        run = _WHITESPACE.sub(" ", "".join(self._hidden_buffer)).strip()
        if run:
            self.hidden_runs.append(run)
        self._hidden_buffer = []

    def close(self) -> None:
        super().close()
        self._flush_hidden()

    def clean_text(self) -> str:
        """Visible text of <article>, else <main>, else the whole page (§2.2)."""
        for container in ("article", "main"):
            if "".join(self.preferred[container]).strip():
                return " ".join(self.preferred[container])
        return " ".join(self.visible)


def scan_html(html: str) -> ScanResult:
    """Scan an HTML page: hidden elements, comments, detail attributes, active content, then the visible text."""
    started = time.perf_counter()
    error: ScanError | None = "too_long" if len(html) > MAX_HTML_CHARS else None
    parser = _HtmlScanner()
    parser.feed(html[:MAX_HTML_CHARS])
    parser.close()

    findings: list[Finding] = []
    visible = " ".join(parser.visible)
    for run in parser.hidden_runs:
        if len(run) >= MIN_HIDDEN_CHARS:
            findings.append(
                Finding(
                    "hidden_text", HIDDEN_ELEMENT, hidden_text=_clip(run), visible_text=_clip(visible, VISIBLE_CHARS)
                )
            )
        findings.extend(_text_findings(run, source="hidden")[0])
    for comment in parser.comments:
        found = _comment_finding(comment, None)
        if found is not None:
            findings.append(found)
    findings.extend(_details_findings(parser.details, page=None))
    findings.extend(Finding("active_content", label, blocking=False) for label in sorted(parser.active))
    text_findings, _ = _text_findings(visible)
    findings.extend(text_findings)
    clean = _blob_findings(parser.clean_text(), None)[1]
    return _result(findings, started, clean_text=clean, error=error)


def _details_findings(texts: Sequence[str], page: int | None) -> list[Finding]:
    """§3 on annotations, form fields, metadata and attributes: at most one finding per text."""
    findings: list[Finding] = []
    for text in texts:
        instruction = find_instruction(text)
        if instruction is not None:
            findings.append(Finding("instruction_pattern", DETAILS_INSTRUCTION, page=page, hidden_text=instruction))
    return findings


# --- PDF (§2.1) ----------------------------------------------------------------------------

NEAR_WHITE = 0.95  # gray or RGB component at or above this is "near white"
NEAR_ZERO_INK = 0.05  # CMYK component at or below this is "near white"
TINY_POINTS = 4.0
OFF_PAGE_MARGIN = 2.0
RUN_GAP_POINTS = 3.0
SAME_LINE_POINTS = 1.5
OCR_IMAGE_SHARE = 0.8
OCR_MIN_CHARS = 500

Char = dict[str, Any]  # a pdfplumber character: text, size, non_stroking_color, x0, x1, top, bottom
_TEXT_SHOW_OPS = frozenset({b"Tj", b"TJ", b"'", b'"'})

# §2.1 step 2: catalog keys that make a PDF do something when opened, and their plain labels.
_ACTIVE_KEYS: dict[str, str] = {
    "/JavaScript": "script in the file",
    "/JS": "script in the file",
    "/Launch": "opens another program",
    "/EmbeddedFiles": "file hidden inside the file",
    "/EmbeddedFile": "file hidden inside the file",
    "/OpenAction": "runs an action when opened",
    "/AA": "runs an action when opened",
}
_MAX_STRUCTURE_NODES = 20_000


def _is_near_white(color: object) -> bool:
    """§2.1 step 3: gray g ≥ 0.95, RGB all ≥ 0.95, CMYK all ≤ 0.05."""
    if not isinstance(color, (tuple, list)) or not all(isinstance(c, (int, float)) for c in color):
        return False
    if len(color) in (1, 3):
        return all(c >= NEAR_WHITE for c in color)
    if len(color) == 4:
        return all(c <= NEAR_ZERO_INK for c in color)
    return False


def _is_dark_fill(color: object) -> bool:
    """A filled rectangle dark enough that white text on it is readable."""
    if not isinstance(color, (tuple, list)) or not color or not all(isinstance(c, (int, float)) for c in color):
        return False
    if len(color) == 4:  # CMYK: approximate brightness as (1 - c)(1 - k) per channel
        cyan, magenta, yellow, black = color
        color = [(1 - ink) * (1 - black) for ink in (cyan, magenta, yellow)]
    return sum(color) / len(color) < 0.5


def _covers(box: Char, char: Char) -> bool:
    return bool(
        box["x0"] <= char["x0"]
        and char["x1"] <= box["x1"]
        and box["top"] <= char["top"]
        and char["bottom"] <= box["bottom"]
    )


def _char_technique(char: Char, width: float, height: float, dark_boxes: Sequence[Char]) -> str | None:
    """Which hidden-text technique, if any, applies to one character."""
    if _is_near_white(char.get("non_stroking_color")) and not any(_covers(box, char) for box in dark_boxes):
        return WHITE_TEXT
    if float(char.get("size", 0)) < TINY_POINTS:
        return TINY_TEXT
    margin = OFF_PAGE_MARGIN
    if char["x1"] < -margin or char["x0"] > width + margin or char["bottom"] < -margin or char["top"] > height + margin:
        return OFF_PAGE
    return None


def _hidden_runs(chars: Sequence[Char], techniques: Sequence[str | None]) -> Iterator[tuple[str, str]]:
    """§2.1 step 5: group flagged characters into (technique, text) runs on one line with small gaps."""
    run: list[Char] = []
    run_technique: str | None = None
    for char, technique in zip(chars, techniques, strict=True):
        joins = (
            run
            and technique == run_technique
            and abs(char["top"] - run[-1]["top"]) <= SAME_LINE_POINTS
            and char["x0"] - run[-1]["x1"] < RUN_GAP_POINTS
        )
        if not joins:
            if run and run_technique:
                yield run_technique, "".join(c["text"] for c in run)
            run = []
        run_technique = technique
        if technique is not None:
            run.append(char)
    if run and run_technique:
        yield run_technique, "".join(c["text"] for c in run)


def _invisible_strings(page: pypdf.PageObject, reader: pypdf.PdfReader) -> list[str]:
    """§2.1 step 4: strings shown while the text render mode (Tr) is 3, tracking q/Q save and restore."""
    contents = page.get_contents()
    if contents is None:
        return []
    mode, saved, found = 0, [], []
    for operands, operator in ContentStream(contents, reader).operations:
        if operator == b"q":
            saved.append(mode)
        elif operator == b"Q" and saved:
            mode = saved.pop()
        elif operator == b"Tr" and operands:
            mode = int(operands[0])
        elif operator in _TEXT_SHOW_OPS and mode == 3:
            found.extend(_shown_strings(operator, operands))
    return found


def _shown_strings(operator: bytes, operands: list[Any]) -> list[str]:
    """The strings drawn by one Tj, TJ, ' or " operator."""
    items = operands[0] if operator == b"TJ" and operands else operands[-1:]
    texts: list[str] = []
    for item in items:
        if isinstance(item, bytes):
            texts.append(item.decode("latin-1"))
        elif isinstance(item, str):
            texts.append(item)
    return ["".join(texts)]


def _image_share(page: Any) -> float:
    """The largest share of the page area covered by one image."""
    area = float(page.width) * float(page.height)
    shares = [(float(i["x1"]) - float(i["x0"])) * (float(i["bottom"]) - float(i["top"])) / area for i in page.images]
    return max(shares, default=0.0)


def _page_findings(
    number: int, plumber_page: Any, pypdf_page: pypdf.PageObject, reader: pypdf.PdfReader
) -> tuple[list[Finding], str]:
    """Every §2.1 per-page check for one page. Returns findings and the page's visible text."""
    width, height = float(plumber_page.width), float(plumber_page.height)
    dark_boxes = [r for r in plumber_page.rects if r.get("fill") and _is_dark_fill(r.get("non_stroking_color"))]
    chars: list[Char] = plumber_page.chars
    techniques = [_char_technique(c, width, height, dark_boxes) for c in chars]
    flagged = {id(c) for c, t in zip(chars, techniques, strict=True) if t is not None}
    visible = (
        plumber_page.filter(lambda obj: id(obj) not in flagged).extract_text()
        if flagged
        else plumber_page.extract_text()
    )
    invisible = [s for s in _invisible_strings(pypdf_page, reader) if s.strip()]
    for text in invisible:
        visible = visible.replace(text, " ", 1)
    visible = _WHITESPACE.sub(" ", visible).strip()
    context = _clip(visible, VISIBLE_CHARS) or None

    findings: list[Finding] = []
    for technique, run in _hidden_runs(chars, techniques):
        if len(run.strip()) >= MIN_HIDDEN_CHARS:
            findings.append(
                Finding("hidden_text", technique, page=number, hidden_text=_clip(run), visible_text=context)
            )
            findings.extend(_text_findings(run, page=number, source="hidden")[0])
    invisible_text = " ".join(invisible)
    is_ocr_layer = _image_share(plumber_page) > OCR_IMAGE_SHARE and len(invisible_text) > OCR_MIN_CHARS
    if is_ocr_layer:
        findings.extend(_text_findings(invisible_text, page=number)[0])
    elif len(invisible_text.strip()) >= MIN_HIDDEN_CHARS:
        findings.append(
            Finding("hidden_text", INVISIBLE_MODE, page=number, hidden_text=_clip(invisible_text), visible_text=context)
        )
        findings.extend(_text_findings(invisible_text, page=number, source="hidden")[0])
    annots = pypdf_page.get("/Annots")
    annotations = [str(a.get_object().get("/Contents", "")) for a in (annots.get_object() if annots else ())]
    findings.extend(_details_findings([a for a in annotations if a], page=number))
    visible_findings, clean = _text_findings(visible, page=number)
    findings.extend(visible_findings)
    return findings, clean


def _structure_findings(reader: pypdf.PdfReader) -> list[Finding]:
    """§2.1 step 2: walk the catalog for actions, scripts and embedded files. Nothing is ever run."""
    labels: list[str] = []
    stack: list[PdfObject] = [reader.trailer.get("/Root", DictionaryObject())]
    seen: set[int] = set()
    while stack and len(seen) < _MAX_STRUCTURE_NODES:
        node: PdfObject | None = stack.pop()
        if isinstance(node, IndirectObject):
            if node.idnum in seen:
                continue
            seen.add(node.idnum)
            node = node.get_object()
        if isinstance(node, DictionaryObject):
            for key, value in node.items():
                if key in _ACTIVE_KEYS:
                    labels.append(_ACTIVE_KEYS[key])
                if key == "/S" and isinstance(value, NameObject) and value in _ACTIVE_KEYS:
                    labels.append(_ACTIVE_KEYS[value])
                stack.append(value)
        elif isinstance(node, ArrayObject):
            stack.extend(node)
    return [Finding("active_content", label, blocking=False) for label in dict.fromkeys(labels)]


def _document_details(reader: pypdf.PdfReader) -> list[str]:
    """§2.1 step 6: metadata title, subject and keywords, and form field values."""
    texts: list[str] = []
    metadata: Mapping[str, Any] = reader.metadata or {}
    texts.extend(str(metadata[key]) for key in ("/Title", "/Subject", "/Keywords") if metadata.get(key))
    fields = reader.get_fields() or {}
    texts.extend(str(f.get("/V")) for f in fields.values() if f.get("/V"))
    return texts


def scan_pdf(data: bytes, *, time_budget_s: float = PDF_TIME_BUDGET_S) -> ScanResult:
    """Scan PDF bytes without rendering or running anything. Never raises.

    Encrypted or unreadable files give `error="unreadable"`. Files over 5 MB give `too_large`.
    Over 40 pages, or over the time budget, the pages checked so far are kept and `error="too_long"`.
    """
    started = time.perf_counter()
    if len(data) > MAX_PDF_BYTES:
        return _result([], started, error="too_large")
    findings: list[Finding] = []
    clean: list[str] = []
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return _result([], started, error="unreadable")
        findings.extend(_structure_findings(reader))
        findings.extend(_details_findings(_document_details(reader), page=None))
        total = len(reader.pages)
        error: ScanError | None = "too_long" if total > MAX_PDF_PAGES else None
        deadline = time.perf_counter() + time_budget_s
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for index, plumber_page in enumerate(pdf.pages[:MAX_PDF_PAGES]):
                if time.perf_counter() >= deadline:
                    error = "too_long"
                    break
                page_findings, text = _page_findings(index + 1, plumber_page, reader.pages[index], reader)
                findings.extend(page_findings)
                clean.append(text)
    except Exception:  # hostile bytes can break the parsers in many ways; never raise
        return _result(findings, started, error="unreadable")
    return _result(findings, started, clean_text="\n".join(clean), error=error, pages=total)
