"""Steps 1 to 3 of `run_shock`: received, scan, verify (market-shock.md §2, trust-and-injection.md §1).

Order matters and never changes: the injection scanner reads the raw input first, with no model
involved. Only an item the scanner passes is ever wrapped and shown to a model (`extract`, then
`corroborate`), and only for verify. The ladder and the decision table are rule-based
(`app.guardrails.trust_ladder`), so the fake and trick stops work even when no model is reachable.

Each step function emits its own `check` events and returns a `StepResult`; the runner sends the
`step` events around it. A step that stops the flow sets `ctx.stop`.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace

from pydantic import BaseModel

from app import llm
from app.agents import shock_prompts as prompts
from app.core.config import get_settings
from app.core.events import EventBus, bus
from app.data import universe
from app.domain.models import FeedItem, FeedReason, Lang, ShockStep
from app.feed import ingest
from app.feed.evidence import Gatherer
from app.feed.ingest import RawItem
from app.guardrails import injection_scanner as scanner
from app.guardrails.copy_rules import log_event
from app.guardrails.isolation import DocPassage, wrap_passages
from app.guardrails.trust_ladder import (
    INJECTION_REASON,
    MIN_OUTLETS,
    Claim,
    Evidence,
    TrustResult,
    assess,
    key_numbers,
    matching_outlets,
)
from app.shock import store
from app.shock.models import TITLES, CheckEvent, CheckState, Outcome, StepEvent, StepState, step_event
from app.store.db import session

logger = logging.getLogger(__name__)

CALL_TIMEOUT_S = 12.0  # per model call (market-shock.md §3); a slower call falls back to the code rules
ITEM_CHARS = 6_000  # the most of an item's text a model sees
CHECKING_REASON = "Being checked now."
NOT_NEWS = "This does not look like market news, so there is nothing to check."
HIDDEN_ONLY_REASON = "Hidden text was found in this document, so we did not read it. Not confirmed yet."
NOT_CONFIRMED = "Not confirmed yet"
OUTLETS_UNCONFIRMED = "News outlets mention it, but none confirm the same event and numbers. Held, not used."


@dataclass(frozen=True)
class StepResult:
    """How a step ended: its state and one plain sentence for the step list."""

    state: StepState
    detail: str
    tickers: list[str] | None = None


@dataclass(frozen=True)
class Stop:
    """The flow stops here with this outcome (`stopped_at` is None for a verified item with nothing to change)."""

    outcome: Outcome
    stopped_at: ShockStep | None


@dataclass
class ShockContext:
    """Everything one shock carries between steps. `emit` is the only way events leave a shock."""

    shock_id: str
    feed_id: str
    run_id: int
    raw: RawItem
    sha256: str
    item: FeedItem
    gather: Gatherer | None  # None for trick_pdf: the scanner stops it before the ladder
    sample: bool = False
    events: EventBus = bus
    scan: scanner.ScanResult | None = None
    extract: prompts.ExtractOut | None = None
    verdict: TrustResult | None = None
    stop: Stop | None = None
    polite_reply: dict[Lang, str] | None = None
    judge_text: str | None = None
    active: ShockStep | None = None
    finished: list[ShockStep] = field(default_factory=list)

    def emit(self, event: str, payload: BaseModel) -> None:
        """Send one event (as JSON-ready data) to the shock's stream and its stored history."""
        self.events.emit(self.shock_id, event, payload.model_dump(mode="json"))
        if isinstance(payload, StepEvent) and payload.state != "active":
            self.finished.append(payload.step)

    def save_item(self, **update: object) -> None:
        """Update the shock's feed item and write it at once, so a GET while running sees it."""
        self.item = self.item.model_copy(update=update)
        with session() as conn:
            store.update_item(conn, self.item)


StepFn = Callable[["ShockContext"], Awaitable[StepResult]]


async def run_step(ctx: ShockContext, step: ShockStep, fn: StepFn) -> StepResult:
    """Send `active`, run the step, send its end state with the time it took. The one way a step is run."""
    ctx.active = step
    ctx.emit("step", step_event(step, "active"))
    started = time.monotonic()
    result = await fn(ctx)
    ms = int((time.monotonic() - started) * 1000)
    end = StepEvent(
        step=step, state=result.state, title=TITLES[step], detail=result.detail, ms=ms, tickers=result.tickers
    )
    ctx.emit("step", end)
    ctx.active = None
    return result


def _check(ctx: ShockContext, step: ShockStep, key: str, state: CheckState, text: str, note: str | None) -> None:
    ctx.emit("check", CheckEvent(step=step, key=key, state=state, text=text, note=note))


def _name_words(file_name: str | None) -> str:
    return (file_name or "").replace("_", " ").replace("-", " ").replace(".", " ")


def code_tickers(raw: RawItem, text: str) -> list[str]:
    """The universe stocks the item names, by alias match in code (file name and visible text only)."""
    return universe.by_alias(f"{_name_words(raw.file_name)}\n{text}")


# ---------- 1. received ----------


def describe(raw: RawItem) -> str:
    """The received detail, e.g. "Text, 74 characters, 1 link" or "PDF, 212 KB"."""
    if raw.pdf is not None:
        return f"PDF, {max(1, round(len(raw.pdf) / 1024))} KB"
    length = len(raw.body) if raw.body else (0 if raw.title == raw.url else len(raw.title))
    parts = [f"Text, {length} characters"] if length else []
    if raw.url:
        parts.append("1 link")
    return ", ".join(parts)


async def received(ctx: ShockContext) -> StepResult:
    """Step 1. The rows were written when the item was accepted; this only reports what arrived."""
    return StepResult("done", describe(ctx.raw))


# ---------- 2. scan ----------

# Contract check keys for the scan step (api-contract Additions), the scanner keys each one groups,
# and the pending and passed texts.
SCAN_CHECKS: tuple[tuple[str, frozenset[str], str, str], ...] = (
    ("hidden_text", frozenset({"hidden_text"}), "Hidden text", "No hidden text"),
    ("instruction_pattern", frozenset({"instruction_pattern"}), "Orders to the AI", "No orders to the AI"),
    ("zero_width", frozenset({"hidden_chars"}), "Hidden characters", "No hidden characters"),
    ("encoded_blob", frozenset({"encoded_blob"}), "Encoded instructions", "No encoded instructions"),
)
_FAIL_TEXT = {
    "instruction_pattern": "It tries to give our AI an order",
    "zero_width": "Hidden characters in the text",
    "encoded_blob": "An encoded instruction",
}


def _scan_check(ctx: ShockContext, result: scanner.ScanResult, key: str, groups: frozenset[str], ok: str) -> None:
    found = [f for f in result.findings if f.blocking and f.check_key in groups]
    if not found:
        state: CheckState = "warn" if result.error else "ok"
        _check(ctx, "scan", key, state, ok if state == "ok" else "Could not check all of it", None)
        return
    first = found[0]
    if key == "hidden_text":
        text = f"Hidden text on page {first.page}" if first.page else "Hidden text"
    else:
        text = _FAIL_TEXT[key]
    _check(ctx, "scan", key, "fail", text, first.technique)  # the technique label only, never the hidden text


def _quarantine(ctx: ShockContext) -> None:
    data = ctx.raw.pdf if ctx.raw.pdf is not None else f"{ctx.raw.title}\n\n{ctx.raw.body}".encode()
    store.quarantine(ctx.sha256, data)


async def scan(ctx: ShockContext) -> StepResult:
    """Step 2: the injection scanner on the raw input. A blocking finding stops the flow with 0 model calls."""
    for key, _groups, pending, _ok in SCAN_CHECKS:
        _check(ctx, "scan", key, "pending", pending, None)
    result = await asyncio.to_thread(ingest.scan, ctx.raw)
    ctx.scan = result
    for key, groups, _pending, ok in SCAN_CHECKS:
        _scan_check(ctx, result, key, groups, ok)
    file_info = ctx.item.file.model_copy(update={"pages": result.pages or 0}) if ctx.item.file else None
    tickers = code_tickers(ctx.raw, result.clean_text)

    if result.hit:
        _quarantine(ctx)
        blocking = {f.check_key for f in result.findings if f.blocking}
        reasons = ingest.injection_reasons(result)
        if blocking == {"hidden_text"}:  # hidden text with no order in it: held, not judged (spec 14 §5)
            ctx.save_item(
                trust="unverified", trust_reason=HIDDEN_ONLY_REASON, reasons=reasons, tickers=tickers, file=file_info
            )
            ctx.stop = Stop("held", "scan")
            return StepResult("warn", "Hidden text found, so we did not read it")
        ctx.save_item(
            trust="injection",
            trust_reason=INJECTION_REASON,
            reasons=reasons,
            tickers=tickers,
            injection=result.injection(),
            file=file_info,
        )
        ctx.stop = Stop("quarantined", "scan")
        where = "document" if ctx.raw.pdf is not None else "text"
        return StepResult("fail", f"Trick hidden in {where}")

    if result.error:
        reasons = [FeedReason(ok=None, text=result.message or ingest.UNREADABLE_REASON)]
        ctx.save_item(
            trust="unverified", trust_reason=ingest.UNREADABLE_REASON, reasons=reasons, tickers=tickers, file=file_info
        )
        ctx.stop = Stop("held", "scan")
        return StepResult("warn", result.message or ingest.UNREADABLE_REASON)

    ctx.save_item(tickers=tickers, file=file_info)
    return StepResult("done", "No hidden text found")


# ---------- 3. verify ----------


async def _model[T: BaseModel](ctx: ShockContext, agent: str, system: str, user: str, schema: type[T]) -> T | None:
    """One cheap-tier call with a per-call cap. Any failure returns None and the code rules decide alone."""
    try:
        return await asyncio.wait_for(
            llm.call(agent, "cheap", system, user, schema, run_id=ctx.run_id), timeout=CALL_TIMEOUT_S
        )
    except (llm.LLMUnavailable, llm.LLMTimeout, llm.StageFailed, TimeoutError) as exc:
        logger.warning("shock %s: %s call failed, using the code rules: %s", ctx.shock_id, agent, type(exc).__name__)
        return None


async def extract(ctx: ShockContext, text: str) -> prompts.ExtractOut | None:
    """market-shock.md §2 A, on the scanned clean text wrapped as data."""
    passage = DocPassage(id="item", text=text[:ITEM_CHARS], kind="item", date=ctx.raw.received_at.date().isoformat())
    wrapped, _nonce = wrap_passages([passage])
    out = await _model(
        ctx, "shock_extract", prompts.EXTRACT_SYSTEM, f"{prompts.extract_task()}\n\n{wrapped}", prompts.ExtractOut
    )
    if out is not None and out.suspicious:
        log_event("suspicious_passage", f"shock_extract:{ctx.shock_id}", {"count": len(out.suspicious)})
    return out


async def corroborate(ctx: ShockContext, claim: Claim, ev: Evidence, verdict: TrustResult) -> TrustResult:
    """market-shock.md §2 C. Only a verdict that rests on outlets alone (row 3) can change, and only downwards.

    The candidates are the outlets the code matched; the model may drop some. Code then also requires
    the claim's numbers in each confirming headline. Fewer than 2 left: held as unconfirmed.
    """
    candidates = matching_outlets(claim.text, ev.headlines)[: prompts.MAX_CANDIDATES]
    if verdict.row != 3 or not candidates:
        return verdict
    summary = ctx.extract.summary if ctx.extract else claim.text[:200]
    numbers = ctx.extract.key_numbers if ctx.extract else []
    passages = [
        DocPassage(id=f"c{i}", text=f"{h.title} ({h.publisher})"[: prompts.SNIPPET_CHARS], kind="headline")
        for i, h in enumerate(candidates)
    ]
    wrapped, _nonce = wrap_passages(passages)
    user = f"{prompts.corroborate_task(summary, numbers)}\n\n{wrapped}"
    out = await _model(ctx, "shock_corroborate", prompts.CORROBORATE_SYSTEM, user, prompts.CorroborateOut)
    if out is None:
        return verdict
    ids = {p.id: h for p, h in zip(passages, candidates, strict=True)}
    wanted = key_numbers(claim.text)
    confirming = {
        c.candidate_id
        for c in out.candidates
        if c.candidate_id in ids and c.same_event and c.confirms and wanted <= key_numbers(ids[c.candidate_id].title)
    }
    if len(confirming) >= MIN_OUTLETS:
        return verdict
    return replace(verdict, trust="unverified", trust_reason=OUTLETS_UNCONFIRMED, row=7)


def _ladder_state(ok: bool | None) -> CheckState:
    return "ok" if ok else ("warn" if ok is None else "fail")


def _emit_ladder(ctx: ShockContext, verdict: TrustResult) -> None:
    for check in verdict.checks:  # all five, so every `pending` check ends (one that does not apply is a warn)
        _check(ctx, "verify", check.key, _ladder_state(check.ok), check.text, None)


def _reply_for(verdict: TrustResult) -> dict[Lang, str]:
    failed = {c.key for c in verdict.checks if c.shown and c.ok is False}
    order: tuple[tuple[str, prompts.ReplyPart], ...] = (
        ("official_source", "official"),
        ("exchange_filing", "filing"),
        ("trusted_outlets", "outlets"),
    )
    missing = [part for key, part in order if key in failed]
    return prompts.polite_reply(missing, burst=verdict.burst is not None, hype="hype_words" in failed)


LADDER_PENDING: tuple[tuple[str, str], ...] = (
    ("official_source", "Official source"),
    ("exchange_filing", "Exchange filing"),
    ("trusted_outlets", "Trusted news outlets"),
    ("coordination", "Copy-paste posting"),
    ("hype_words", "Hype words"),
)


async def verify(ctx: ShockContext) -> StepResult:
    """Step 3: extract, the ladder checks, corroborate, the decision table, and the polite reply if rejected."""
    if ctx.scan is None or ctx.gather is None:
        raise RuntimeError("verify needs a passed scan and an evidence gatherer")
    text = ctx.scan.clean_text
    tickers = code_tickers(ctx.raw, text)
    ctx.extract = await extract(ctx, text)
    if ctx.extract is not None:
        if not ctx.extract.is_market_news:
            ctx.save_item(trust="unverified", trust_reason=NOT_NEWS, reasons=[FeedReason(ok=None, text=NOT_NEWS)])
            ctx.stop = Stop("held", "verify")
            return StepResult("warn", NOT_NEWS)
        named = {t.upper() for t in ctx.extract.tickers}
        tickers = [t for t in tickers if t in named]  # the model can narrow the code's list, never add to it

    for key, pending in LADDER_PENDING:
        _check(ctx, "verify", key, "pending", pending, None)
    draft = Claim(text=text, url=ctx.raw.url, tickers=tuple(tickers), origin=ctx.raw.origin, breaking=ctx.raw.breaking)
    ev = await asyncio.to_thread(ctx.gather, replace(draft, received_at=ctx.raw.received_at))
    claim = replace(draft, received_at=ev.as_of if ev.saved and ev.as_of else ctx.raw.received_at)
    verdict = assess(claim, ev, mirror_hosts=get_settings().official_mirror_hosts)
    verdict = await corroborate(ctx, claim, ev, verdict)
    ctx.verdict = verdict
    _emit_ladder(ctx, verdict)
    ctx.save_item(
        trust=verdict.trust,
        trust_reason=verdict.trust_reason,
        reasons=verdict.reasons,
        burst=verdict.burst,
        tickers=tickers,
    )
    if verdict.trust == "verified":
        return StepResult("done", "Checked & true")
    if verdict.trust == "rejected":
        ctx.polite_reply = _reply_for(verdict)
        ctx.stop = Stop("rejected", "verify")
        return StepResult("fail", "Fake or hype")
    ctx.stop = Stop("held", "verify")
    return StepResult("warn", NOT_CONFIRMED)
