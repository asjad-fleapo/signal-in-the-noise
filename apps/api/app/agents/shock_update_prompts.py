"""Market Shock re-think prompts: `select`, the Bull / Bear update and the Judge update (market-shock.md §2).

All three run only after an item passed the scanner and the trust ladder as `verified`. The item reaches
a model only as passages wrapped by `app.guardrails.isolation` (nonce-tagged `<doc-…>` blocks), and every
section of the user message is quoted JSON from `app.agents.prompts.build_task`.

The system prompts are constants built on the debate desk's `SYSTEM_PREFIX`, so they are byte-identical
for every stock and every shock: no ticker, time or nonce goes in them, and a provider that caches
prompt prefixes can reuse them. The model can only narrow what code decided: `select` picks from the
candidates code built, the debate cites only the passages it was shown (the Verifier checks every new
claim), and the Judge's number is calibrated, jump-checked and written by code.

The wording follows the copy rules (guardrails.md §1), so `copy_rules.audit_static(ALL_PROMPT_TEXT)`
finds nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.agents.prompts import BRIEFS, SYSTEM_PREFIX
from app.agents.schemas import MAX_SUSPICIOUS, JudgeOut, word_count

Direction = Literal["up", "down", "flat"]
Size = Literal["small", "medium", "large"]
UpdateSide = Literal["bull", "bear"]

MAX_PICKS = 12  # never more picks than candidates (code keeps at most 4 of them)
MAX_MECHANISM_WORDS = 25
MAX_WHY_WORDS = 25  # ShockDiff.why: one plain sentence the result screen reads aloud

SELECT_SYSTEM = "\n".join(
    (
        SYSTEM_PREFIX,
        "Your role: Selector. One new fact has been checked and is true; it is in the <doc- passage. "
        "<candidates> lists stocks it might touch. For each candidate the fact plausibly affects over "
        "the next 4 weeks, give the ticker, the direction of the effect on its chance of beating the "
        "index (up, down or flat), its size (small, medium or large) and the mechanism in at most 25 "
        "plain words. Use only tickers from <candidates>. Leave out stocks the fact does not touch.",
    )
)

UPDATE_INSTRUCTION = (
    "Update round: one new fact arrived. It is in the passages whose ids are in <new_passage_ids>. "
    "<published_claims> are your desk's checked claims from before, and <your_last_turn> is what you said. "
    "In at most 40 words say how the new fact changes your case. Cite the new passage where you use it, "
    "as [p:<passage id>], and put every factual sentence in `claims`. Give your updated chance in "
    "`p_estimate`."
)

JUDGE_UPDATE_INSTRUCTION = (
    "Update round: one new fact arrived. <previous> holds your earlier verdict and raw chance, "
    "<skeptic_notes> what the Skeptic said, <claims> the new checked claims and <turns> both sides' "
    "updated turns. The new fact itself is in the <doc- passage, for context only. Update, do not restart. "
    "Move from your previous number only as far as the new evidence justifies. "
    "If the new fact does not matter for this company over 4 weeks, keep the number. "
    "Put in `why` one plain sentence of at most 25 words that says why the chance moved or stayed, "
    "with no numbers in it."
)

_UPDATE_SYSTEMS: Mapping[UpdateSide, str] = {
    side: f"{SYSTEM_PREFIX}\n\n{BRIEFS[side]}\n\n{UPDATE_INSTRUCTION}" for side in ("bull", "bear")
}
JUDGE_UPDATE_SYSTEM = f"{SYSTEM_PREFIX}\n\n{BRIEFS['judge']}\n\n{JUDGE_UPDATE_INSTRUCTION}"

ALL_PROMPT_TEXT: Mapping[str, str] = {
    "select": SELECT_SYSTEM,
    "update": UPDATE_INSTRUCTION,
    "judge_update": JUDGE_UPDATE_INSTRUCTION,
}


def update_system(side: UpdateSide) -> str:
    """The Bull or Bear update prompt: the shared prefix, the side's brief, then the update instruction."""
    return _UPDATE_SYSTEMS[side]


def _short(value: str, limit: int, what: str) -> str:
    if word_count(value) > limit:
        raise ValueError(f"{what} must be at most {limit} words")
    return value.strip()


class Pick(BaseModel):
    """One stock the new fact touches, as the Selector sees it (code keeps or drops it afterwards)."""

    model_config = ConfigDict(extra="forbid")

    ticker: str
    direction: Direction
    size: Size
    mechanism: str

    @field_validator("ticker")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("mechanism")
    @classmethod
    def _mechanism_short(cls, value: str) -> str:
        return _short(value, MAX_MECHANISM_WORDS, "mechanism")


class SelectOut(BaseModel):
    """market-shock.md §2 `select`: the stocks the fact touches, and any instruction-like text it saw."""

    model_config = ConfigDict(extra="forbid")

    picks: list[Pick]
    suspicious: list[str]

    @model_validator(mode="after")
    def _bounded(self) -> Self:
        if len(self.picks) > MAX_PICKS:
            raise ValueError(f"give at most {MAX_PICKS} picks")
        if len(self.suspicious) > MAX_SUSPICIOUS:
            raise ValueError(f"list at most {MAX_SUSPICIOUS} suspicious items")
        return self


class JudgeUpdateOut(JudgeOut):
    """The Judge update: a full `JudgeOut` plus `why`, the one sentence shown as `ShockDiff.why`."""

    why: str

    @field_validator("why")
    @classmethod
    def _why_short(cls, value: str) -> str:
        return _short(value, MAX_WHY_WORDS, "why")
