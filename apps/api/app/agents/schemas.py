"""Strict output schemas for the debate agents, plus the small typed inputs they share.

Shapes follow design/dost/logic/pipeline.md §4. Every model forbids extra keys and keeps its JSON schema
plain (no defaults, no numeric or length keywords), so it passes as a strict structured-output schema
on any provider behind `app.llm`. The rules live in Python validators instead: a breach raises a
`ValidationError`, which `app.llm.call` turns into one repair retry and then `StageFailed`.

Every output also carries `suspicious`: instruction-like text the model saw inside a quoted document
and reported instead of obeying (trust-and-injection.md §6.2).
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.llm.cost import RunId

P_MIN, P_MAX = 1, 99  # every chance is a whole number from 1 to 99 (forecast-and-calibration.md)
MAX_CLAIM_WORDS = 40  # one sentence, one fact or one opinion
MAX_QUOTE_WORDS = 40  # "a short exact quote"
_FIRST_QUOTE_WORDS = re.compile(rf"\s*(?:\S+\s+){{{MAX_QUOTE_WORDS - 1}}}\S+")
MAX_TURN_WORDS = 60  # Bull, Bear and Skeptic turns (pipeline.md §4)
MAX_REBUTTAL_WORDS = 40  # round-2 answers (pipeline.md §5)
MAX_JUDGE_WORDS = 70  # the Judge's verdict text
MAX_POINT_WORDS = 30  # one for / against point, or the main risk
# The prompt asks for 5 to 7 findings; a thin pack may support fewer, and 3 is the floor below which the
# debate is skipped (pipeline.md §9). Never more than 7.
MIN_FINDINGS, MAX_FINDINGS = 1, 7  # thin evidence gives fewer facts; the Verifier still checks each one
MIN_POINTS, MAX_POINTS = 2, 3  # Judge for / against points
MAX_SUSPICIOUS = 10

_PASSAGE_MARKER = re.compile(r"\s*\[p:([^\]\s]+)\]")


def word_count(text: str) -> int:
    """Words in `text`, split on whitespace."""
    return len(text.split())


def _within(text: str, limit: int, what: str) -> str:
    if not text.strip():
        raise ValueError(f"{what} is empty")
    if word_count(text) > limit:
        raise ValueError(f"{what} has {word_count(text)} words; the limit is {limit}")
    return text


def trim_quote(quote: str) -> str:
    """Keep the first `MAX_QUOTE_WORDS` words of an over-long quote.

    The cut is a prefix of the original text (its own spacing kept), so a quote copied exactly from a
    passage is still an exact substring of it and the Verifier can match it.
    """
    match = _FIRST_QUOTE_WORDS.match(quote)
    return match.group(0).strip() if match and word_count(quote) > MAX_QUOTE_WORDS else quote


def _chance(value: int, what: str) -> int:
    if not P_MIN <= value <= P_MAX:
        raise ValueError(f"{what} must be a whole number from {P_MIN} to {P_MAX}, got {value}")
    return value


class _Strict(BaseModel):
    """Base for every agent output: no extra keys, so the schema is strict."""

    model_config = ConfigDict(extra="forbid")


class RawClaim(_Strict):
    """One sentence an agent says, before the Verifier sees it.

    A fact names at least one passage id and copies a short exact quote from the first one. An opinion
    names no passage and has no quote.
    """

    text: str
    kind: Literal["fact", "opinion"]
    passage_ids: list[str]
    quote: str | None

    @field_validator("text")
    @classmethod
    def _text_short(cls, value: str) -> str:
        return _within(value, MAX_CLAIM_WORDS, "claim text")

    @model_validator(mode="after")
    def _evidence_matches_kind(self) -> Self:
        if self.kind == "fact":
            if not [p for p in self.passage_ids if p.strip()]:
                raise ValueError("a fact needs at least one passage id")
            if self.quote is None or not self.quote.strip():
                raise ValueError("a fact needs an exact quote from its first passage")
            self.quote = trim_quote(self.quote)
        elif self.passage_ids or self.quote:
            # An opinion carries no receipt: drop stray evidence instead of failing the whole stage.
            self.passage_ids, self.quote = [], None
        return self


class _WithClaims(_Strict):
    """Shared by outputs that carry claims and a free-text turn."""

    suspicious: list[str]

    @field_validator("suspicious")
    @classmethod
    def _few_suspicious(cls, value: list[str]) -> list[str]:
        if len(value) > MAX_SUSPICIOUS:
            raise ValueError(f"list at most {MAX_SUSPICIOUS} suspicious items")
        return value


def drop_refs(claims: list[RawClaim], unknown: Collection[str]) -> list[RawClaim]:
    """Remove passage ids that were not in the input (§6.4 reference check).

    A fact left with no passage is dropped: it has no receipt, so it cannot be said.
    """
    if not unknown:
        return claims
    kept: list[RawClaim] = []
    for claim in claims:
        ids = [p for p in claim.passage_ids if p not in unknown]
        if claim.kind == "fact" and not ids:
            continue
        kept.append(claim.model_copy(update={"passage_ids": ids}))
    return kept


def strip_markers(text: str, unknown: Collection[str]) -> str:
    """Remove `[p:id]` markers whose id was not in the input."""
    if not unknown:
        return text
    return _PASSAGE_MARKER.sub(lambda m: "" if m.group(1) in unknown else m.group(0), text)


class ResearchOut(_Strict):
    """Research: the facts from the passages that matter most for the next 4 weeks. Facts only."""

    findings: list[RawClaim]
    suspicious: list[str]

    @field_validator("findings")
    @classmethod
    def _facts_in_range(cls, value: list[RawClaim]) -> list[RawClaim]:
        if not MIN_FINDINGS <= len(value) <= MAX_FINDINGS:
            raise ValueError(f"give {MIN_FINDINGS} to {MAX_FINDINGS} findings, got {len(value)}")
        if any(c.kind != "fact" for c in value):
            raise ValueError("every finding must be a fact")
        return value

    def without_refs(self, unknown: Collection[str]) -> ResearchOut:
        """This output with unknown passage ids removed."""
        return self.model_copy(update={"findings": drop_refs(self.findings, unknown)})


class DebateOut(_WithClaims):
    """Bull or Bear: a short turn, the claims it makes, and the side's own chance (1 to 99)."""

    text: str
    claims: list[RawClaim]
    p_estimate: int

    @field_validator("text")
    @classmethod
    def _turn_short(cls, value: str) -> str:
        return _within(value, MAX_TURN_WORDS, "turn text")

    @field_validator("p_estimate")
    @classmethod
    def _p_in_range(cls, value: int) -> int:
        return _chance(value, "p_estimate")

    def without_refs(self, unknown: Collection[str]) -> Self:
        """This output with unknown passage ids removed from claims and text."""
        return self.model_copy(
            update={"claims": drop_refs(self.claims, unknown), "text": strip_markers(self.text, unknown)}
        )


class RebuttalOut(DebateOut):
    """A round-2 turn: the same shape, answering the other side in at most 40 words."""

    @field_validator("text")
    @classmethod
    def _rebuttal_short(cls, value: str) -> str:
        return _within(value, MAX_REBUTTAL_WORDS, "rebuttal text")


class Discount(_Strict):
    """A claim the Skeptic says should count for less, and why."""

    claim_ref: str  # e.g. "bull#2": side, then the 1-based claim number in that turn
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_short(cls, value: str) -> str:
        return _within(value, MAX_CLAIM_WORDS, "discount reason")


class SkepticOut(_WithClaims):
    """Skeptic: attacks both sides, names claims to discount, and counts the excluded items it was shown."""

    text: str
    claims: list[RawClaim]
    discount: list[Discount]
    excluded_seen: int

    @field_validator("text")
    @classmethod
    def _turn_short(cls, value: str) -> str:
        return _within(value, MAX_TURN_WORDS, "skeptic text")

    @field_validator("excluded_seen")
    @classmethod
    def _not_negative(cls, value: int) -> int:
        if value < 0:
            raise ValueError("excluded_seen cannot be negative")
        return value

    def without_refs(self, unknown: Collection[str]) -> SkepticOut:
        """This output with unknown passage ids removed from claims and text."""
        return self.model_copy(
            update={"claims": drop_refs(self.claims, unknown), "text": strip_markers(self.text, unknown)}
        )


class JudgeOut(_Strict):
    """Judge: the raw chance (before calibration), a short verdict, and the claim ids it relied on."""

    p_raw: int
    text: str
    for_points: list[str]
    against_points: list[str]
    cited_claim_ids: list[str]
    main_risk: str
    suspicious: list[str]

    @field_validator("p_raw")
    @classmethod
    def _p_in_range(cls, value: int) -> int:
        return _chance(value, "p_raw")

    @field_validator("text")
    @classmethod
    def _verdict_short(cls, value: str) -> str:
        return _within(value, MAX_JUDGE_WORDS, "verdict text")

    @field_validator("main_risk")
    @classmethod
    def _risk_short(cls, value: str) -> str:
        return _within(value, MAX_POINT_WORDS, "main risk")

    @field_validator("for_points", "against_points")
    @classmethod
    def _points(cls, value: list[str]) -> list[str]:
        if not MIN_POINTS <= len(value) <= MAX_POINTS:
            raise ValueError(f"give {MIN_POINTS} to {MAX_POINTS} points, got {len(value)}")
        return [_within(v, MAX_POINT_WORDS, "point") for v in value]


@dataclass(frozen=True, slots=True)
class RunCtx:
    """Who an agent call belongs to: the run (for cost rows) and the stock."""

    run_id: RunId
    ticker: str


@dataclass(frozen=True, slots=True)
class AgentResult[M: BaseModel]:
    """An agent's checked output, plus passages to quarantine (the caller re-runs without them)."""

    out: M
    quarantine_ids: tuple[str, ...] = ()
