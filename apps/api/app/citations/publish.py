"""Publishing checked claims: turn text, receipt labels, receipts, the Judge's input and its verdict check.

Spec: design/dost/logic/citations.md §3 (receipts and labels) and §5 (what gets published).

- Turn text loses the sentences of `cut` claims; `reworded` sentences become their `new_text` (§5.1).
- Receipt labels `S1`, `S2`, ... follow first use and never change across versions; new passages append
  (§3). `[p:<passage_id>]` markers in text become `[S1]`.
- Cut claims stay in the claims list with `support="cut"` but never reach the Judge (§5.2, §5.3).
- The Judge's `cited_claim_ids` are filtered to published claims, and a verdict sentence holding a number
  that no published claim states is removed after one retry (§5.4).
- `support_summary` is counted from the claims themselves, never hard-coded.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from pydantic import BaseModel

from app.citations.verifier import (
    Figure,
    Pack,
    Verified,
    extract_figures,
    figure_in,
    sentence_spans,
)
from app.domain.models import Agent, Bilingual, Claim, Passage, Receipt, Source, Support, SupportSummary, Turn

LABEL_PREFIX = "S"
OUT_OF = 100.0  # chances are written "out of 100", so 100 is never a stray number in a verdict

# Agents cite passages in prose as [p:<passage_id>] (pipeline.md §4).
_MARKER = re.compile(r"\s*\[p:([^\]\s]+)\]")
_LABEL = re.compile(rf"^{LABEL_PREFIX}(\d+)$")
_END_PUNCT = re.compile(r"^(?P<body>.*?)(?P<end>[.?!।]*)$", re.DOTALL)
_SPACES = re.compile(r"[ \t]{2,}")
_QUARTER = re.compile(r"\b(Q[1-4])\b", re.IGNORECASE)


class HasSupport(Protocol):
    """Anything with a support status: a contract `Claim` or a `Verified` claim."""

    @property
    def support(self) -> Support: ...


def support_summary(claims: Iterable[HasSupport]) -> SupportSummary:
    """The support counts of these claims (findings plus debate claims, citations.md §4)."""
    counts = Counter(c.support for c in claims)
    return SupportSummary(
        total=sum(counts.values()),
        supported=counts["supported"],
        reworded=counts["reworded"],
        opinion=counts["opinion"],
        cut=counts["cut"],
    )


# ---------- labels (§3) ----------


def label_number(label: str) -> int:
    """3 for "S3". Raises ValueError for anything that is not a receipt label."""
    m = _LABEL.match(label)
    if m is None:
        raise ValueError(f"not a receipt label: {label!r}")
    return int(m.group(1))


def assign_labels(passage_ids: Iterable[str], previous: Mapping[str, str] | None = None) -> dict[str, str]:
    """Labels for passages in first-use order, keeping every earlier label; new passages append (S7, S8...)."""
    labels = dict(previous or {})
    next_number = max((label_number(v) for v in labels.values()), default=0) + 1
    for pid in passage_ids:
        if pid not in labels:
            labels[pid] = f"{LABEL_PREFIX}{next_number}"
            next_number += 1
    return labels


def cited_in_order(verified: Iterable[Verified]) -> list[str]:
    """Passage ids of published claims with a receipt, in first-use order."""
    ids = [v.passage_id for v in verified if v.support in ("supported", "reworded") and v.passage_id]
    return list(dict.fromkeys(ids))


# ---------- turn text (§5.1) ----------


def strip_markers(text: str) -> str:
    """Text with every [p:...] marker removed."""
    return _MARKER.sub("", text).strip()


def label_markers(text: str, labels: Mapping[str, str]) -> str:
    """`[p:id]` becomes `[S1]`; markers for passages without a receipt in this version are dropped."""

    def sub(m: re.Match[str]) -> str:
        label = labels.get(m.group(1))
        return f" [{label}]" if label else ""

    return _SPACES.sub(" ", _MARKER.sub(sub, text)).strip()


def _with_marker(sentence: str, passage_id: str | None) -> str:
    """`sentence` citing `passage_id` (marker placed before the closing punctuation if it is missing)."""
    sentence = sentence.strip()
    if passage_id is None or f"[p:{passage_id}]" in sentence:
        return sentence
    m = _END_PUNCT.match(sentence)
    body, end = (m["body"], m["end"]) if m else (sentence, "")
    return f"{body.rstrip()} [p:{passage_id}]{end}"


def _sentence_for(claim: Verified, written: str) -> str | None:
    """What a claim's sentence becomes in the turn: dropped (cut), swapped (reworded) or kept."""
    if claim.support == "cut":
        return None
    if claim.support == "reworded":
        return _with_marker(claim.text, claim.passage_id)
    if claim.support == "opinion":
        return strip_markers(written)
    return _with_marker(written, claim.passage_id)


def rewrite_turn(text: str, claims: Sequence[Verified]) -> str:
    """§5.1: one sentence per claim in order. If the counts differ, rebuild from the surviving claims."""
    spans = sentence_spans(text)
    if len(spans) == len(claims):
        sentences = [_sentence_for(c, text[a:b]) for c, (a, b) in zip(claims, spans, strict=True)]
    else:
        sentences = [_sentence_for(c, c.claim.text) for c in claims]
    return " ".join(s for s in sentences if s)


# ---------- receipts (§3) ----------


def _day(published_at: str) -> str:
    """'2026-12-08...' -> '8 Dec'; anything unparsable is shown as given."""
    try:
        d = date.fromisoformat(published_at[:10])
    except ValueError:
        return published_at[:10]
    return f"{d.day} {d:%b}"


def chip_for(source: Source, page: int | None) -> str:
    """The short receipt chip: "Q2 results, p.4", "RBI policy, 5 Dec", "Business news, 8 Dec"..."""
    on_page = f", p.{page}" if page else ""
    if source.kind == "filing":
        quarter = _QUARTER.search(source.title)
        return f"{quarter.group(1).upper()} results{on_page}" if quarter else f"Results filing{on_page}"
    if source.kind == "rbi":
        return f"RBI policy, {_day(source.published_at)}"
    if source.kind == "news":
        return f"Business news, {_day(source.published_at)}"
    if source.kind == "prices":
        return "NSE prices, 20 days"
    if source.kind == "transcript":
        return f"Analyst call{on_page}"
    return "Your text"


def default_plain(source: Source) -> Bilingual:
    """A neutral one-line description until the Explainer writes `Receipt.plain` (shortcut 5)."""
    return {"en": f"The exact words from {source.publisher}.", "hi": f"{source.publisher} के सटीक शब्द।"}


def build_receipts(
    verified: Sequence[Verified],
    labels: Mapping[str, str],
    pack: Pack,
    *,
    new_labels: Collection[str] = (),
    plain: Mapping[str, Bilingual] | None = None,
) -> list[Receipt]:
    """One receipt per cited passage, in label order. The quote is the first published claim's exact quote.

    `used_in` counts the published (supported or reworded) claims citing the passage.
    """
    first: dict[str, Verified] = {}
    used = Counter[str]()
    for v in verified:
        if v.support in ("supported", "reworded") and v.passage_id:
            first.setdefault(v.passage_id, v)
            used[v.passage_id] += 1
    receipts: list[Receipt] = []
    for pid, v in first.items():
        passage = pack.passages[pid]
        source = pack.source_of(passage)
        start, end = v.quote_start or 0, v.quote_end or 0
        label = labels[pid]
        receipts.append(
            Receipt(
                label=label,
                chip=chip_for(source, passage.page),
                passage=Passage(
                    id=pid,
                    source_id=passage.source_id,
                    page=passage.page,
                    text=passage.text,
                    quote=passage.text[start:end],
                    quote_start=start,
                    quote_end=end,
                ),
                source=source,
                plain=(plain or {}).get(pid) or default_plain(source),
                used_in=used[pid],
                is_new=True if label in new_labels else None,
            )
        )
    return sorted(receipts, key=lambda r: label_number(r.label))


# ---------- claims ----------


def claim_ids(verified: Sequence[Verified]) -> dict[str, str]:
    """Claim ids `c_01`, `c_02`, ... by position, keyed by the verifier ref."""
    return {v.ref: f"c_{i:02d}" for i, v in enumerate(verified, start=1)}


def to_claim(v: Verified, claim_id: str, labels: Mapping[str, str]) -> Claim:
    """The contract `Claim` for a checked claim (citations.md §4 mapping table)."""
    if v.support == "cut":
        written = strip_markers(v.claim.text)
        return Claim(
            id=claim_id, agent=v.agent, text=written, original_text=written, support="cut", support_note=v.note
        )
    receipts = [labels[v.passage_id]] if v.support != "opinion" and v.passage_id else []
    return Claim(
        id=claim_id,
        agent=v.agent,
        text=strip_markers(v.text),
        original_text=strip_markers(v.original_text) if v.original_text else None,
        support=v.support,
        support_note=v.note if v.support == "reworded" else None,
        receipts=receipts,
    )


# ---------- the Judge (§5.3, §5.4) ----------


class JudgeClaim(BaseModel):
    """One claim as the Judge sees it: only supported, reworded (its new text) and opinion claims."""

    id: str
    support: Support
    text: str
    receipts: list[str]


def judge_input(claims: Iterable[Claim]) -> list[JudgeClaim]:
    """§5.3: the published claims for the Judge prompt. Cut claims never reach it."""
    return [
        JudgeClaim(id=c.id, support=c.support, text=c.text, receipts=list(c.receipts))
        for c in claims
        if c.support != "cut"
    ]


class JudgeDraft(Protocol):
    """The two Judge output fields this module checks."""

    @property
    def text(self) -> str: ...

    @property
    def cited_claim_ids(self) -> list[str]: ...


@dataclass(frozen=True, slots=True)
class VerdictCheck:
    """The checked verdict: text without stray-number sentences, known claim ids and their receipts."""

    text: str
    cited_claim_ids: list[str]
    receipts: list[str]
    dropped_ids: list[str] = field(default_factory=list)
    removed_sentences: list[str] = field(default_factory=list)
    retried: bool = False


def stray_sentences(text: str, claims: Iterable[Claim], allowed_numbers: Collection[float] = ()) -> list[str]:
    """Verdict sentences holding a number that no published claim states and that is not an allowed number.

    Allowed numbers are the probability, the suggested weight and the horizon (and 100, as in "55 in 100").
    """
    pool: list[Figure] = [f for c in claims if c.support != "cut" for f in extract_figures(c.text)]
    pool += [Figure(float(n), "plain", 0.0) for n in (*allowed_numbers, OUT_OF)]
    bad: list[str] = []
    for start, end in sentence_spans(text):
        sentence = text[start:end]
        if any(not figure_in(f, pool) for f in extract_figures(sentence)):
            bad.append(sentence)
    return bad


def check_verdict(
    draft: JudgeDraft, claims: Sequence[Claim], *, allowed_numbers: Collection[float] = (), retried: bool = False
) -> VerdictCheck:
    """§5.4: drop unknown or cut claim ids, take the union of their receipts, remove stray-number sentences."""
    published = {c.id: c for c in claims if c.support != "cut"}
    cited = list(dict.fromkeys(draft.cited_claim_ids))
    kept = [i for i in cited if i in published]
    labels = {label for i in kept for label in published[i].receipts}
    stray = stray_sentences(draft.text, published.values(), allowed_numbers)
    text = draft.text
    for sentence in stray:
        text = text.replace(sentence, "")
    return VerdictCheck(
        text=_SPACES.sub(" ", text).strip(),
        cited_claim_ids=kept,
        receipts=sorted(labels, key=label_number),
        dropped_ids=[i for i in cited if i not in published],
        removed_sentences=stray,
        retried=retried,
    )


async def settle_judge[J: JudgeDraft](
    run: Callable[[], Awaitable[J]], claims: Sequence[Claim], *, allowed_numbers: Collection[float] = ()
) -> tuple[J, VerdictCheck]:
    """Run the Judge; if its text holds a stray number, run it once more, then remove the offending sentences.

    `run` must send a fresh request each time (`isolated_call` does: each call has a new nonce).
    """
    out = await run()
    published = [c for c in claims if c.support != "cut"]
    if not stray_sentences(out.text, published, allowed_numbers):
        return out, check_verdict(out, claims, allowed_numbers=allowed_numbers)
    out = await run()
    return out, check_verdict(out, claims, allowed_numbers=allowed_numbers, retried=True)


# ---------- the whole document ----------


@dataclass(frozen=True, slots=True)
class TurnDraft:
    """A debate turn as an agent wrote it, with the refs of its claims in sentence order."""

    id: str
    agent: Agent
    round: int
    text: str
    claim_refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Published:
    """Everything one stock's research document needs from the citation check."""

    findings: list[Claim]
    claims: list[Claim]
    turns: list[Turn]
    receipts: list[Receipt]
    labels: dict[str, str]
    support: SupportSummary
    judge_input: list[JudgeClaim]
    audit: dict[str, int]


def _audit(verified: Sequence[Verified]) -> dict[str, int]:
    """§6 self-audit numbers for `runs.cost_json`."""
    summary = support_summary(verified).model_dump()
    summary["quote_repairs"] = sum(v.repaired for v in verified)
    summary["downgrades"] = sum(v.downgraded for v in verified)
    return summary


def publish(
    verified: Sequence[Verified],
    turns: Sequence[TurnDraft],
    pack: Pack,
    *,
    previous_labels: Mapping[str, str] | None = None,
    mark_new: bool = False,
    plain: Mapping[str, Bilingual] | None = None,
) -> Published:
    """Build the published claims, turns and receipts from verified claims (§5).

    `previous_labels` (passage id -> label) are the labels of the last version, kept as they are.
    `mark_new` sets `is_new` on receipts whose label is new in this version (a Market Shock).
    """
    by_ref = {v.ref: v for v in verified}
    ids = claim_ids(verified)
    labels = assign_labels(cited_in_order(verified), previous_labels)
    new_labels = {labels[p] for p in labels if p not in (previous_labels or {})} if mark_new else set()
    receipts = build_receipts(verified, labels, pack, new_labels=new_labels, plain=plain)
    active = {r.passage.id: r.label for r in receipts}
    all_claims = [to_claim(v, ids[v.ref], labels) for v in verified]
    out_turns: list[Turn] = []
    for t in turns:
        text = label_markers(rewrite_turn(t.text, [by_ref[r] for r in t.claim_refs]), active)
        used = list(dict.fromkeys(re.findall(rf"\[({LABEL_PREFIX}\d+)\]", text)))
        out_turns.append(
            Turn(
                id=t.id,
                agent=t.agent,
                round=t.round,
                text=text,
                claim_ids=[ids[r] for r in t.claim_refs],
                receipts=used,
            )
        )
    return Published(
        findings=[c for c in all_claims if c.agent == "research"],
        claims=[c for c in all_claims if c.agent != "research"],
        turns=out_turns,
        receipts=receipts,
        labels=labels,
        support=support_summary(all_claims),
        judge_input=judge_input(all_claims),
        audit=_audit(verified),
    )
