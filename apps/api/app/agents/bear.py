"""Bear agent, and the debate rounds: Bull and Bear in parallel, then a rebuttal round on disagreement.

pipeline.md §3 steps 2 and 2b: both sides run concurrently; when |p_bull - p_bear| > 15 each side
answers the other's round-1 turn, again concurrently. A side that fails twice (`StageFailed`) is left
out and the debate goes on without it (pipeline.md §9); timeouts and an unavailable provider propagate
to the orchestrator.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass, field

from app.agents.bull import Side, needs_round_two, run_side
from app.agents.schemas import AgentResult, DebateOut, RawClaim, RunCtx
from app.guardrails.isolation import DocPassage
from app.llm import StageFailed

MISSING_SIDE_GAP = 15  # disagreement assumed when one side is missing (pipeline.md §9)


async def run_bear(
    findings: Sequence[RawClaim],
    passages: Sequence[DocPassage],
    ctx: RunCtx,
    rebuttal_of: DebateOut | None = None,
) -> AgentResult[DebateOut]:
    """The Bear turn: the strongest honest case that the stock does not beat the index."""
    return await run_side("bear", findings, passages, ctx, rebuttal_of)


@dataclass(slots=True)
class Debate:
    """Each side's turns in round order (empty if the side failed), and passages flagged on the way."""

    bull: list[DebateOut] = field(default_factory=list)
    bear: list[DebateOut] = field(default_factory=list)
    quarantine_ids: list[str] = field(default_factory=list)

    def turns(self) -> list[tuple[Side, int, DebateOut]]:
        """(side, round, turn) for every turn, round by round, Bull first."""
        rounds = max(len(self.bull), len(self.bear))
        out: list[tuple[Side, int, DebateOut]] = []
        for i in range(rounds):
            if i < len(self.bull):
                out.append(("bull", i + 1, self.bull[i]))
            if i < len(self.bear):
                out.append(("bear", i + 1, self.bear[i]))
        return out

    @property
    def disagreement(self) -> int:
        """D = |p_bull - p_bear| from the latest round; 15 when a side is missing."""
        if not (self.bull and self.bear):
            return MISSING_SIDE_GAP
        return abs(self.bull[-1].p_estimate - self.bear[-1].p_estimate)


async def _guarded(turn: Awaitable[AgentResult[DebateOut]]) -> AgentResult[DebateOut] | None:
    """The side's result, or None when it failed twice (`StageFailed`)."""
    try:
        return await turn
    except StageFailed:
        return None


async def _pair(
    findings: Sequence[RawClaim],
    passages: Sequence[DocPassage],
    ctx: RunCtx,
    against: tuple[DebateOut, DebateOut] | None = None,
) -> tuple[AgentResult[DebateOut] | None, AgentResult[DebateOut] | None]:
    """Bull and Bear concurrently. With `against` = (bull turn, bear turn), each answers the other."""
    bull_vs, bear_vs = (against[1], against[0]) if against else (None, None)
    bull, bear = await asyncio.gather(
        _guarded(run_side("bull", findings, passages, ctx, bull_vs)),
        _guarded(run_side("bear", findings, passages, ctx, bear_vs)),
    )
    return bull, bear


async def run_debate(findings: Sequence[RawClaim], passages: Sequence[DocPassage], ctx: RunCtx) -> Debate:
    """Round 1 (Bull ∥ Bear), then round 2 only when both sides answered and differ by more than 15."""
    debate = Debate()

    def keep(side: list[DebateOut], result: AgentResult[DebateOut] | None) -> None:
        if result is not None:
            side.append(result.out)
            debate.quarantine_ids.extend(result.quarantine_ids)

    bull, bear = await _pair(findings, passages, ctx)
    keep(debate.bull, bull)
    keep(debate.bear, bear)
    if bull and bear and needs_round_two(bull.out.p_estimate, bear.out.p_estimate):
        bull2, bear2 = await _pair(findings, passages, ctx, against=(bull.out, bear.out))
        keep(debate.bull, bull2)
        keep(debate.bear, bear2)
    return debate
