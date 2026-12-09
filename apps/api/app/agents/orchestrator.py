"""The run orchestrator: one stock's agent graph, and the bounded, budgeted scheduler for a full run.

design/dost/logic/pipeline.md
- §3 agent graph, per stock: Research → Bull ∥ Bear (→ round 2) → Skeptic → Verifier → Judge. The
  Verifier runs before the Judge, and the Judge sees only published claims (never a cut one) plus the
  Skeptic's notes and the price card. Excluded feed items reach the Skeptic as title + reason only.
- §8 scheduler: `STOCK_SEM` stocks at a time, a 150 s limit per stock and 45 s per stage, blocking work
  (prices, fetchers, sqlite) in threads, progress events on the bus, a `cost` event every 2 s.
- §9 failures: under 3 verified passages, a Verifier that cut everything or a Judge that failed twice
  gives the 50 fallback; a missing side or Skeptic is carried; a stock timeout is an `error` plus the
  fallback; the budget stop starts no new stock; 3 provider failures in a row before any stock worked
  ends the run `failed` with nothing written.

This module computes results only. Committing them to the ledger, the research table and the book is
`app.services.runs`, which owns the transaction.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal, Protocol

from app.agents import pack as packs
from app.agents.bear import Debate, run_debate
from app.agents.judge import run_judge
from app.agents.research import run_research
from app.agents.schemas import AgentResult, Discount, JudgeOut, RawClaim, RunCtx, SkepticOut
from app.agents.skeptic import run_skeptic
from app.citations.publish import Published, TurnDraft, VerdictCheck, publish, settle_judge
from app.citations.verifier import ClaimIn, verify
from app.data import universe
from app.domain.models import Cost, Excluded, ExcludedItem, LogLine, Stage, Turn
from app.forecast.calibrate import Shrink, load_shrink
from app.forecast.calibrate import publish as calibrated
from app.guardrails.isolation import DocPassage
from app.llm import LLMTimeout, LLMUnavailable, RunBudget, StageFailed, cost_for
from app.store.db import session

logger = logging.getLogger(__name__)

STOCK_SEM = 3  # stocks researched at the same time (6 hit gateway rate limits on the first live run)
STOCK_TIMEOUT_S = 150.0
STAGE_TIMEOUT_S = 45.0
DEBATE_TIMEOUT_S = 2 * STAGE_TIMEOUT_S  # two rounds
MIN_PASSAGES = 3
FALLBACK_P = 50
FALLBACK_TEXT = "Not enough checked evidence today."
SKIPPED_TEXT = "Not researched in this run: it stopped at its cost limit."
QUARANTINED_TITLE = "A quarantined document"  # never the title of an injection item
ERROR_TEXT = "We could not finish this stock in this run."
PARTIAL_FALLBACKS = 5  # this many fallbacks (or any error) make the run "partial"
PROVIDER_DOWN_FAILURES = 3
COST_TICK_S = 2.0
LOG_LINES = 50
VERDICT_NUMBERS = (4, 20, 50)  # horizon weeks, trading days, base rate: numbers a verdict may use freely
PUBLISHED_FACT = frozenset({"supported", "reworded"})

Outcome = Literal["ok", "fallback", "error", "skipped"]
RunStatus = Literal["done", "partial", "failed"]
Emit = Callable[[str, Any], None]


# ---------- results ----------


@dataclass(frozen=True)
class StockResult:
    """One stock's raw forecast numbers and published research, or a fallback with its reason."""

    ticker: str
    outcome: Outcome
    p_raw: int = FALLBACK_P
    p_bull: int | None = None
    p_bear: int | None = None
    source_count: int = 0
    published: Published | None = None
    judge: JudgeOut | None = None
    verdict: VerdictCheck | None = None
    excluded: tuple[ExcludedItem, ...] = ()
    note: str = FALLBACK_TEXT
    error_code: str | None = None
    snapshot_kinds: frozenset[str] = frozenset()

    @property
    def is_fallback(self) -> bool:
        """True for every stock that got the 50 (fallback, error or not run)."""
        return self.outcome != "ok"


@dataclass(frozen=True)
class RunOutcome:
    """What a run produced, before it is committed."""

    status: RunStatus
    results: list[StockResult]
    prices: packs.PriceBook | None
    budget_stopped: bool = False
    data_sources: list[str] = field(default_factory=list)

    @property
    def stocks_done(self) -> int:
        """Stocks the run actually worked on (everything but the ones the budget stop skipped)."""
        return sum(1 for r in self.results if r.outcome != "skipped")


def run_status(results: Sequence[StockResult], *, budget_stopped: bool) -> RunStatus:
    """§9: "partial" on the budget stop, any stock error, or 5+ fallbacks; else "done"."""
    errors = any(r.outcome == "error" for r in results)
    fallbacks = sum(1 for r in results if r.is_fallback)
    return "partial" if budget_stopped or errors or fallbacks >= PARTIAL_FALLBACKS else "done"


def fallback(ticker: str, outcome: Outcome = "fallback", **extra: Any) -> StockResult:
    """The 50 fallback: p_raw 50, no sides, no evidence, which publishes as 50 in [42, 57]."""
    return StockResult(ticker=ticker, outcome=outcome, **extra)


# ---------- recording: stages, log, events ----------


def _calls_by_agent(run_id: int, ticker: str) -> dict[str, tuple[int, int]]:
    """{agent: (calls, cached calls)} for one stock of a run, from `llm_calls`."""
    with session() as conn:
        rows = conn.execute(
            "SELECT agent, COUNT(*) AS n, COALESCE(SUM(cached), 0) AS c FROM llm_calls"
            " WHERE run_id = ? AND ticker = ? GROUP BY agent",
            (run_id, ticker),
        ).fetchall()
    return {r["agent"]: (int(r["n"]), int(r["c"])) for r in rows}


def _all_calls(run_id: int) -> dict[tuple[str, str], tuple[int, int]]:
    """{(agent, ticker): (calls, cached calls)} for a whole run, from `llm_calls`."""
    with session() as conn:
        rows = conn.execute(
            "SELECT agent, ticker, COUNT(*) AS n, COALESCE(SUM(cached), 0) AS c FROM llm_calls"
            " WHERE run_id = ? GROUP BY agent, ticker",
            (run_id,),
        ).fetchall()
    return {(r["agent"], r["ticker"] or ""): (int(r["n"]), int(r["c"])) for r in rows}


@dataclass(frozen=True)
class _Mark:
    agent: str
    ticker: str
    started_ms: int
    ms: int


class Recorder:
    """One run's progress: SSE events (through `emit`), stage timings and a 50-line log (pipeline.md §8)."""

    def __init__(self, run_id: int, emit: Emit, clock: Callable[[], float] = time.monotonic) -> None:
        self.run_id = run_id
        self.emit = emit
        self.clock = clock
        self.started = clock()
        self.marks: list[_Mark] = []
        self.log: deque[LogLine] = deque(maxlen=LOG_LINES)
        self.finished = 0  # stocks with a result so far

    def say(self, text: str) -> None:
        """Add a plain line to the run log (and the server log)."""
        self.log.append(LogLine(at=universe.now_ist().isoformat(timespec="seconds"), text=text))
        logger.info("run %s: %s", self.run_id, text)

    def elapsed_s(self) -> float:
        """Wall-clock seconds since the run started."""
        return round(self.clock() - self.started, 1)

    def _done(
        self, ticker: str, agents: Sequence[str], t0: float, stock_t0: float, counts: dict[str, tuple[int, int]]
    ) -> None:
        ms = int((self.clock() - t0) * 1000)
        for agent in agents:
            self.marks.append(_Mark(agent, ticker, int((t0 - stock_t0) * 1000), ms))
            calls, cached = counts.get(agent, (0, 0))
            self.emit(
                "stage",
                {"ticker": ticker, "agent": agent, "state": "done", "ms": ms, "cached": calls > 0 and cached == calls},
            )

    async def timed[T](
        self, ticker: str, agents: Sequence[str], stock_t0: float, work: Awaitable[T], timeout_s: float
    ) -> T:
        """Run one stage under its time limit, emitting `stage` start and done for each agent in it."""
        for agent in agents:
            self.emit("stage", {"ticker": ticker, "agent": agent, "state": "start", "ms": 0, "cached": False})
        t0 = self.clock()
        try:
            out = await asyncio.wait_for(work, timeout_s)
        except BaseException:
            self._done(ticker, agents, t0, stock_t0, {})
            raise
        self._done(ticker, agents, t0, stock_t0, await asyncio.to_thread(_calls_by_agent, self.run_id, ticker))
        return out

    def stages(self) -> list[Stage]:
        """Every recorded stage, with calls and cache hits counted from `llm_calls` (never typed in)."""
        counts = _all_calls(self.run_id)
        out: list[Stage] = []
        for m in self.marks:
            calls, cached = counts.get((m.agent, m.ticker), (0, 0))
            hit = calls > 0 and cached == calls
            out.append(Stage(agent=m.agent, ticker=m.ticker, started_ms=m.started_ms, ms=m.ms, calls=calls, cached=hit))
        return out

    def cost(self) -> Cost:
        """The running cost from `llm_calls`, with wall-clock seconds."""
        return cost_for(self.run_id).model_copy(update={"seconds": self.elapsed_s()})


# ---------- one stock ----------


class _Quarantining(Protocol):
    @property
    def quarantine_ids(self) -> Sequence[str]: ...


@dataclass
class _Docs:
    """The passages a stock's agents still see; quarantined ones are removed for every later stage."""

    docs: list[DocPassage]

    def drop(self, ids: Sequence[str]) -> None:
        gone = set(ids)
        self.docs = [d for d in self.docs if d.id not in gone]

    @property
    def ids(self) -> set[str]:
        return {d.id for d in self.docs}


async def _without_quarantined[R: _Quarantining](docs: _Docs, run: Callable[[list[DocPassage]], Awaitable[R]]) -> R:
    """Run an agent; when it flagged passages, drop them and run it once more without them (#8 contract)."""
    result = await run(docs.docs)
    if result.quarantine_ids:
        docs.drop(result.quarantine_ids)
        result = await run(docs.docs)
        docs.drop(result.quarantine_ids)
    return result


def _claims(
    findings: Sequence[RawClaim], debate: Debate, skeptic: SkepticOut | None, ticker: str
) -> tuple[list[ClaimIn], list[TurnDraft]]:
    """Verifier inputs and turn drafts. Refs: `research#N`, `bull#N` / `bear#N` (per side, across rounds,
    as the Skeptic was shown them), `skeptic#N`."""
    items = [ClaimIn(f"research#{i}", "research", c) for i, c in enumerate(findings, start=1)]
    drafts: list[TurnDraft] = []
    counters: dict[str, int] = {}
    last_round = 1
    for side, round_no, turn in debate.turns():
        refs: list[str] = []
        for claim in turn.claims:
            counters[side] = counters.get(side, 0) + 1
            refs.append(f"{side}#{counters[side]}")
            items.append(ClaimIn(refs[-1], side, claim))
        drafts.append(TurnDraft(f"{ticker.lower()}_{side}_{round_no}", side, round_no, turn.text, tuple(refs)))
        last_round = round_no
    if skeptic is not None:
        refs = [f"skeptic#{i}" for i in range(1, len(skeptic.claims) + 1)]
        items += [ClaimIn(r, "skeptic", c) for r, c in zip(refs, skeptic.claims, strict=True)]
        drafts.append(TurnDraft(f"{ticker.lower()}_skeptic", "skeptic", last_round, skeptic.text, tuple(refs)))
    return items, drafts


def _with_excluded(turns: list[Turn], excluded: Sequence[ExcludedItem]) -> list[Turn]:
    """The Skeptic's turn lists what was left out (`Turn.excluded`), titles of quarantined items withheld."""
    shown = [Excluded(trust=e.trust, text=e.title if e.trust != "injection" else QUARANTINED_TITLE) for e in excluded]
    return [t.model_copy(update={"excluded": shown}) if t.agent == "skeptic" and shown else t for t in turns]


async def run_stock(run_id: int, pack: packs.StockPack, rec: Recorder) -> StockResult:
    """The agent graph for one stock (pipeline.md §3), with the §9 fallbacks. LLM errors propagate."""
    ticker = pack.ticker
    ctx = RunCtx(run_id=run_id, ticker=ticker)
    t0 = rec.clock()
    docs = _Docs(pack.docs())
    base = fallback(ticker, excluded=pack.excluded, snapshot_kinds=pack.snapshot_kinds)
    if len(docs.docs) < MIN_PASSAGES:
        rec.say(f"{ticker}: {len(docs.docs)} checked passages, too few for a debate; chance set to 50.")
        return base
    try:
        research = await rec.timed(
            ticker, ("research",), t0, _without_quarantined(docs, lambda d: run_research(d, ctx)), STAGE_TIMEOUT_S
        )
    except StageFailed:
        rec.say(f"{ticker}: research failed twice; chance set to 50.")
        return base
    findings = research.out.findings
    debate_run = _without_quarantined(docs, lambda d: run_debate(findings, d, ctx))
    debate = await rec.timed(ticker, ("bull", "bear"), t0, debate_run, DEBATE_TIMEOUT_S)
    skeptic: SkepticOut | None = None
    try:
        skeptic_run = _without_quarantined(docs, lambda d: run_skeptic(debate.turns(), d, pack.excluded, ctx))
        skeptic = (await rec.timed(ticker, ("skeptic",), t0, skeptic_run, STAGE_TIMEOUT_S)).out
    except StageFailed:
        rec.say(f"{ticker}: the Skeptic failed twice; going on without it.")
    items, drafts = _claims(findings, debate, skeptic, ticker)
    citation_pack = pack.verifier_pack(docs.ids)
    verified = await rec.timed(
        ticker, ("verifier",), t0, verify(items, citation_pack, run_id=run_id, ticker=ticker), STAGE_TIMEOUT_S
    )
    published = publish(verified, drafts, citation_pack)
    published = replace(published, turns=_with_excluded(published.turns, pack.excluded))
    for turn in published.turns:
        rec.emit("turn", {"ticker": ticker, "turn": turn.model_dump(mode="json")})
    p_bull = debate.bull[-1].p_estimate if debate.bull else None
    p_bear = debate.bear[-1].p_estimate if debate.bear else None
    if not any(c.support in PUBLISHED_FACT for c in [*published.findings, *published.claims]):
        rec.say(f"{ticker}: no claim passed the citation check; chance set to 50.")
        return replace(base, published=published)
    notes: list[Discount] = skeptic.discount if skeptic else []
    claims = [*published.findings, *published.claims]
    price = next((d for d in docs.docs if d.id == pack.price_card_id), None)

    async def judge_once() -> JudgeOut:
        result: AgentResult[JudgeOut] = await run_judge(claims, notes, price, ctx)
        return result.out

    try:
        judge, check = await rec.timed(
            ticker, ("judge",), t0, settle_judge(judge_once, claims, allowed_numbers=VERDICT_NUMBERS), STAGE_TIMEOUT_S
        )
    except StageFailed:
        rec.say(f"{ticker}: the Judge failed twice; chance set to 50.")
        return replace(base, published=published)
    return replace(
        base,
        outcome="ok",
        p_raw=judge.p_raw,
        p_bull=p_bull,
        p_bear=p_bear,
        source_count=len(published.receipts),
        published=published,
        judge=judge,
        verdict=check,
    )


# ---------- the scheduler ----------


class ProviderDownError(Exception):
    """3 stocks in a row failed on the provider before any stock worked: the run is abandoned."""


@dataclass
class _ProviderGuard:
    """Counts provider failures in a row until the first stock succeeds (pipeline.md §9 last row)."""

    seen_ok: bool = False
    in_a_row: int = 0

    def note(self, result: StockResult) -> None:
        if result.outcome == "ok":
            self.seen_ok, self.in_a_row = True, 0
        elif result.error_code in ("llm_unavailable", "llm_timeout"):
            self.in_a_row += 1
            if not self.seen_ok and self.in_a_row >= PROVIDER_DOWN_FAILURES:
                raise ProviderDownError(f"{self.in_a_row} provider failures in a row")


def _error(ticker: str, code: str, detail: str, rec: Recorder, kinds: frozenset[str] = frozenset()) -> StockResult:
    rec.emit("error", {"ticker": ticker, "code": code, "detail": detail})
    rec.say(f"{ticker}: {detail} ({code}); chance set to 50.")
    return fallback(ticker, "error", note=ERROR_TEXT, error_code=code, snapshot_kinds=kinds)


async def _cost_ticker(rec: Recorder) -> None:
    """Emit the running cost every 2 s until cancelled."""
    while True:
        await asyncio.sleep(COST_TICK_S)
        rec.emit("cost", (await asyncio.to_thread(rec.cost)).model_dump(mode="json"))


@dataclass
class _Scheduler:
    run_id: int
    tickers: Sequence[str]
    rec: Recorder
    fetchers: packs.Fetchers
    k: Shrink
    prices: packs.PriceBook
    sem: asyncio.Semaphore = field(default_factory=lambda: asyncio.Semaphore(STOCK_SEM))
    guard: _ProviderGuard = field(default_factory=_ProviderGuard)
    started: int = 0
    budget_stopped: bool = False

    async def one(self, ticker: str) -> StockResult:
        async with self.sem:
            budget = RunBudget.for_run(self.run_id)
            if self.budget_stopped or await asyncio.to_thread(budget.exceeded):
                if not self.budget_stopped:
                    self.rec.say(f"Cost limit of ₹{budget.limit_inr:g} reached: no new stock starts.")
                self.budget_stopped = True
                return fallback(ticker, "skipped", note=SKIPPED_TEXT)
            self.started += 1
            self.rec.emit("stock_start", {"ticker": ticker, "index": self.started, "total": len(self.tickers)})
            result = await self._attempt(ticker)
            self.rec.finished += 1
            self.guard.note(result)
            if result.outcome != "error":
                pub = calibrated(result.p_raw, result.p_bull, result.p_bear, result.source_count, self.k)
                self.rec.emit("stock_done", {"ticker": ticker, "p_yes": pub.p_yes, "band": list(pub.band)})
            return result

    async def _attempt(self, ticker: str) -> StockResult:
        try:
            pack = await asyncio.to_thread(packs.build_pack, ticker, self.prices.cards.get(ticker), self.fetchers)
        except Exception:
            logger.exception("run %s %s: building the source pack failed", self.run_id, ticker)
            return _error(ticker, "source_fetch_failed", "Its sources could not be read", self.rec)
        try:
            return await asyncio.wait_for(run_stock(self.run_id, pack, self.rec), STOCK_TIMEOUT_S)
        except (TimeoutError, LLMTimeout):
            return _error(ticker, "llm_timeout", "The AI model took too long", self.rec, pack.snapshot_kinds)
        except LLMUnavailable:
            return _error(ticker, "llm_unavailable", "The AI model was not available", self.rec, pack.snapshot_kinds)
        except Exception:
            logger.exception("run %s %s: the stock failed", self.run_id, ticker)
            return _error(ticker, "stock_failed", "Something went wrong with this stock", self.rec, pack.snapshot_kinds)


async def run_full(
    run_id: int,
    tickers: Sequence[str],
    rec: Recorder,
    *,
    fetchers: packs.Fetchers | None = None,
    k: Shrink | None = None,
) -> RunOutcome:
    """Research every ticker (pipeline.md §8): prices in one batch, then `STOCK_SEM` stocks at a time.

    Results keep the order of `tickers`. Raises nothing for a stock; a provider that is down from the
    start gives status "failed" and no results.
    """
    rec.say(f"Run started: {len(tickers)} stocks, {STOCK_SEM} at a time.")
    book = await asyncio.to_thread(packs.warm_prices, tickers)
    sched = _Scheduler(run_id, tickers, rec, fetchers or packs.LIVE, k or load_shrink(), book)
    ticker_task = asyncio.create_task(_cost_ticker(rec))
    provider_down = False
    try:
        async with asyncio.TaskGroup() as group:
            tasks = [group.create_task(sched.one(t)) for t in tickers]
    except* ProviderDownError:
        provider_down = True
    finally:
        ticker_task.cancel()
    if provider_down:
        rec.emit("error", {"ticker": None, "code": "llm_unavailable", "detail": "The AI model is not reachable."})
        rec.say("The AI model failed 3 stocks in a row at the start: run stopped, nothing saved.")
        return RunOutcome(status="failed", results=[], prices=book)
    results = [t.result() for t in tasks]
    kinds = set().union(*(r.snapshot_kinds for r in results)) if results else set()
    status = run_status(results, budget_stopped=sched.budget_stopped)
    ok = sum(1 for r in results if r.outcome == "ok")
    rec.say(f"Research finished: {ok} of {len(results)} stocks fully debated; run {status}.")
    return RunOutcome(
        status=status,
        results=results,
        prices=book,
        budget_stopped=sched.budget_stopped,
        data_sources=packs.data_sources(kinds, book.from_fixture),
    )
