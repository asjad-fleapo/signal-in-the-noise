"""Skeptic agent: attacks both sides and names the items we excluded (design/dost/logic/pipeline.md §3 step 3).

Strong tier. It sees every debate turn, the verified passages, and the excluded feed items as title
and reason only, never a body (trust-and-injection.md §5). Quarantined documents are never named: the
Skeptic gets one fixed line with their count.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.agents.bull import Side
from app.agents.prompts import QUARANTINE_LINE, AgentName, build_task, system_for
from app.agents.schemas import AgentResult, DebateOut, RunCtx, SkepticOut
from app.domain.models import ExcludedItem
from app.guardrails.copy_rules import log_event
from app.guardrails.isolation import DocPassage, isolated_call
from app.llm import Tier

AGENT: AgentName = "skeptic"
TIER: Tier = "strong"
MAX_NOTE_CHARS = 160  # of an excluded title or reason shown to the Skeptic

Turn = tuple[Side, int, DebateOut]


def _clip(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_NOTE_CHARS else text[: MAX_NOTE_CHARS - 1] + "…"


def excluded_section(excluded: Sequence[ExcludedItem]) -> list[str]:
    """What the Skeptic may see of excluded items: "title (reason)" each, then one line for quarantined ones.

    Only the title and our own reason are used. Bodies are never passed in, and injection items are
    reduced to a count, so their text never reaches a prompt.
    """
    lines = [f"{_clip(item.title)} (excluded: {_clip(item.reason)})" for item in excluded if item.trust != "injection"]
    quarantined = sum(1 for item in excluded if item.trust == "injection")
    if quarantined:
        lines.append(QUARANTINE_LINE.format(n=quarantined))
    return lines


def turns_section(turns: Sequence[Turn]) -> list[dict[str, object]]:
    """The debate turns as JSON, each claim labelled with the `claim_ref` the Skeptic should use."""
    counters: dict[str, int] = {}
    out: list[dict[str, object]] = []
    for side, round_no, turn in turns:
        claims: list[dict[str, object]] = []
        for claim in turn.claims:
            counters[side] = counters.get(side, 0) + 1
            claims.append({"ref": f"{side}#{counters[side]}", **claim.model_dump()})
        out.append(
            {"side": side, "round": round_no, "text": turn.text, "p_estimate": turn.p_estimate, "claims": claims}
        )
    return out


async def run_skeptic(
    turns: Sequence[Turn],
    passages: Sequence[DocPassage],
    excluded_notes: Sequence[ExcludedItem],
    ctx: RunCtx,
) -> AgentResult[SkepticOut]:
    """Ask the Skeptic to attack the turns. `excluded_seen` is set to the number of items actually shown."""
    sections: dict[str, object] = {"turns": turns_section(turns), "excluded": excluded_section(excluded_notes)}
    out, check = await isolated_call(
        AGENT,
        TIER,
        system_for(AGENT),
        build_task(ctx.ticker, sections),
        passages,
        SkepticOut,
        run_id=ctx.run_id,
        ticker=ctx.ticker,
    )
    shown = len(excluded_notes)  # every item is shown: by title, or counted in the quarantine line
    if out.excluded_seen != shown:
        log_event("excluded_count", f"{AGENT}:{ctx.ticker}", {"reported": out.excluded_seen, "shown": shown})
    out = out.without_refs(check.unknown_refs).model_copy(update={"excluded_seen": shown})
    return AgentResult(out, check.quarantine_ids)
