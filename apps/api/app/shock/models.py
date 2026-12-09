"""The step order, step titles and typed SSE payloads for Market Shock (api-contract §14, market-shock.md §2 and §4).

The order is defined once here (`STEPS`) and shared by the runner, the rethink handoff and the replay.
"""

from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, SerializerFunctionWrapHandler, model_serializer

from app.domain.models import ShockResult, ShockStep

STEPS: tuple[ShockStep, ...] = get_args(ShockStep)  # received → scan → verify → research → debate → judge → risk

# market-shock.md §2, "UI title". Short plain words: the live list reads them aloud verbatim.
TITLES: dict[ShockStep, str] = {
    "received": "Got it",
    "scan": "Scanning for tricks",
    "verify": "Is it real?",
    "research": "Reading fresh sources",
    "debate": "Team re-thinks",
    "judge": "Judge updates",
    "risk": "Risk check",
}

StepState = Literal["active", "done", "fail", "warn", "skip"]
CheckState = Literal["pending", "ok", "fail", "warn"]
Outcome = Literal["changed", "rejected", "quarantined", "held"]
Status = Literal["running", "done", "failed"]

SAMPLE_NOTE = "Sample item, checked against saved copies"
REPLAY_NOTE = "Replay of a recorded run"
ALREADY_COUNTED = "Already counted"


class StepEvent(BaseModel):
    """`event: step`. `tickers` is sent only by the research step (the affected stocks)."""

    step: ShockStep
    state: StepState
    title: str
    detail: str | None = None
    ms: int | None = None
    tickers: list[str] | None = None

    @model_serializer(mode="wrap")
    def _drop_missing_tickers(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if data.get("tickers") is None:
            data.pop("tickers", None)
        return data


class CheckEvent(BaseModel):
    """`event: check`: one scanner or ladder check, `pending` first, then `ok | fail | warn`."""

    step: ShockStep
    key: str
    state: CheckState
    text: str
    note: str | None = None


class ErrorEvent(BaseModel):
    """`event: error`: something broke mid-run; `done` with `status: "failed"` follows."""

    code: str
    detail: str


class ShockView(ShockResult):
    """`ShockResult` plus two labels the screens must show: the sample tag and the replay banner.

    Both are additive and optional, so a client that reads only the contract fields is unaffected.
    """

    sample_note: str | None = None
    replay_note: str | None = None


class Submitted(BaseModel):
    """POST /api/shock: the shock to follow. `note` is "Already counted" for a repeat of an earlier item."""

    shock_id: str
    feed_id: str | None = None
    note: str | None = None


def step_event(step: ShockStep, state: StepState, detail: str | None = None, ms: int | None = None) -> StepEvent:
    """A `step` event with its fixed title (detail and ms are always sent, as null when unknown)."""
    return StepEvent(step=step, state=state, title=TITLES[step], detail=detail, ms=ms)
