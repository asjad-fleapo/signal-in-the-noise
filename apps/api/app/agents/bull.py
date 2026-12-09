"""Bull agent, and the side runner Bull and Bear share (design/dost/logic/pipeline.md §3 step 2, §5).

Both sides see the same findings and passages; only the brief in the system prompt differs, so both
prompts stay stable per side across every stock. In round 2 a side also sees the other side's turn
and answers in at most 40 words (`RebuttalOut`).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from app.agents.prompts import build_task, system_for
from app.agents.schemas import AgentResult, DebateOut, RawClaim, RebuttalOut, RunCtx
from app.guardrails.isolation import DocPassage, isolated_call
from app.llm import Tier

Side = Literal["bull", "bear"]
TIER: Tier = "cheap"
ROUND_TWO_GAP = 15  # run a rebuttal round when the two sides differ by more than this many points


def needs_round_two(p_bull: int, p_bear: int) -> bool:
    """True when the sides disagree by more than 15 points (|p_bull - p_bear| > 15)."""
    return abs(p_bull - p_bear) > ROUND_TWO_GAP


def _turn_json(turn: DebateOut) -> dict[str, object]:
    return {"text": turn.text, "claims": [c.model_dump() for c in turn.claims], "p_estimate": turn.p_estimate}


async def run_side(
    side: Side,
    findings: Sequence[RawClaim],
    passages: Sequence[DocPassage],
    ctx: RunCtx,
    rebuttal_of: DebateOut | None = None,
) -> AgentResult[DebateOut]:
    """One Bull or Bear turn. With `rebuttal_of` (the other side's turn) it is a round-2 rebuttal."""
    sections: dict[str, object] = {"findings": [f.model_dump() for f in findings]}
    schema: type[DebateOut] = DebateOut
    if rebuttal_of is not None:
        sections["other_turn"] = _turn_json(rebuttal_of)
        schema = RebuttalOut
    task = build_task(ctx.ticker, sections, round_two=rebuttal_of is not None)
    out, check = await isolated_call(
        side, TIER, system_for(side), task, passages, schema, run_id=ctx.run_id, ticker=ctx.ticker
    )
    return AgentResult(out.without_refs(check.unknown_refs), check.quarantine_ids)


async def run_bull(
    findings: Sequence[RawClaim],
    passages: Sequence[DocPassage],
    ctx: RunCtx,
    rebuttal_of: DebateOut | None = None,
) -> AgentResult[DebateOut]:
    """The Bull turn: the strongest honest case that the stock beats the index."""
    return await run_side("bull", findings, passages, ctx, rebuttal_of)
