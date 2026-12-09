"""Split a document's pages into passages with stable ids (design/dost/logic/citations.md §2).

Passage id: `{source_id}:p{page}:c{chunk}`. Page is 1-based for paged documents (PDFs) and 0 for
documents without pages; chunk is 1-based within its page.

Rules:
1. Paragraphs split on blank lines. Table rows (short lines of mostly numbers, 3 or more) stay together with
   their header line, and a table that needs more than one chunk repeats the header in each.
2. Sentences split after ". ? ! ।" followed by space and a capital, digit, quote or Devanagari letter,
   so "3.46%" never splits, and never after an abbreviation such as "Rs." or "Dr.".
3. Sentences pack into chunks of at most 600 characters, with no overlap, so a quote lives in exactly
   one chunk. A single sentence longer than 600 characters is its own chunk.
4. Chunks shorter than 40 characters are dropped unless they hold a number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_CHARS = 600
MIN_CHARS = 40
MIN_TABLE_NUMBERS = 3
MIN_TABLE_NUMERIC_SHARE = 0.3  # share of whitespace-separated cells holding a digit
MAX_TABLE_ROW_CHARS = 300
SENTENCE_BREAK = re.compile(r"(?<=[.?!।])\s+(?=[A-Z0-9\"“अ-ह])")
PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# Sentence ends that are really abbreviations: never split after these.
ABBREVIATION_END = re.compile(
    r"(?:^|\s)(?:Rs|Dr|Mr|Mrs|Ms|No|Nos|Ltd|Co|Inc|vs|approx|St|Jr|e\.g|i\.e)\.$", re.IGNORECASE
)


@dataclass(frozen=True)
class Chunk:
    """One passage: its id, its page (0 when the document has no pages) and its text."""

    id: str
    page: int
    text: str


def passage_id(source_id: str, page: int, chunk: int) -> str:
    """`{source_id}:p{page}:c{chunk}`, the contract's passage id."""
    return f"{source_id}:p{page}:c{chunk}"


def is_table_row(line: str) -> bool:
    """A table row: 3 or more numbers, mostly numeric cells, no sentence ending, and short.

    The extra conditions keep a prose sentence that quotes several numbers out of table handling.
    """
    tokens = line.split()
    numeric = sum(1 for t in tokens if any(ch.isdigit() for ch in t))
    return (
        len(NUMBER.findall(line)) >= MIN_TABLE_NUMBERS
        and numeric / len(tokens) >= MIN_TABLE_NUMERIC_SHARE
        and len(line) <= MAX_TABLE_ROW_CHARS
        and not line.rstrip().endswith((".", "?", "!", "।"))
    )


def split_sentences(paragraph: str) -> list[str]:
    """Sentences of one paragraph (whitespace already collapsed), re-joining splits made after abbreviations."""
    pieces = [p for p in SENTENCE_BREAK.split(paragraph.strip()) if p]
    sentences: list[str] = []
    for piece in pieces:
        if sentences and ABBREVIATION_END.search(sentences[-1]):
            sentences[-1] = f"{sentences[-1]} {piece}"
        else:
            sentences.append(piece)
    return sentences


def pack(units: list[str], joiner: str = " ", prefix: str = "") -> list[str]:
    """Greedily join units into chunks of at most MAX_CHARS (a lone over-long unit becomes its own chunk).

    `prefix` (a table header) starts every chunk.
    """
    chunks: list[str] = []
    current = prefix
    for unit in units:
        candidate = f"{current}{joiner}{unit}" if current else unit
        if len(candidate) <= MAX_CHARS or current in ("", prefix):
            current = candidate
            continue
        chunks.append(current)
        current = f"{prefix}{joiner}{unit}" if prefix else unit
    if current and current != prefix:
        chunks.append(current)
    return chunks


def _blocks(paragraph: str) -> list[str]:
    """Chunk texts for one paragraph: prose packed by sentence, tables packed by row under their header."""
    lines = [ln.strip() for ln in paragraph.splitlines() if ln.strip()]
    out: list[str] = []
    prose: list[str] = []
    i = 0
    while i < len(lines):
        if not is_table_row(lines[i]):
            prose.append(lines[i])
            i += 1
            continue
        header = prose.pop() if prose else ""
        if prose:
            out += pack(split_sentences(" ".join(prose)))
            prose = []
        rows: list[str] = []
        while i < len(lines) and is_table_row(lines[i]):
            rows.append(lines[i])
            i += 1
        out += pack(rows, joiner="\n", prefix=header)
    if prose:
        out += pack(split_sentences(" ".join(prose)))
    return out


def keep(text: str) -> bool:
    """Drop fragments under 40 characters unless they carry a number."""
    return len(text) >= MIN_CHARS or bool(NUMBER.search(text))


def chunk(pages: list[str], source_id: str, *, paged: bool) -> list[Chunk]:
    """All passages of a document, in reading order. `paged` numbers pages from 1, otherwise every page is 0."""
    out: list[Chunk] = []
    counters: dict[int, int] = {}
    for index, page_text in enumerate(pages):
        page = index + 1 if paged else 0
        for text in (t for para in PARAGRAPH_BREAK.split(page_text) for t in _blocks(para) if keep(t)):
            counters[page] = counters.get(page, 0) + 1
            out.append(Chunk(passage_id(source_id, page, counters[page]), page, text))
    return out
