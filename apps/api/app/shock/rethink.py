"""After a verified item: research → debate → judge → risk (design/dost/logic/market-shock.md §2, §3, §5, §8).

`rethink(ctx)` runs only for an item that passed scan and verify (`ctx.verdict.trust == "verified"`; this is
asserted). It re-thinks only the stocks the item touches, on top of the research already published:

- research: store the item as a verified `Source` (`citations.store.add_source`, after the scanner already
  read it), announce its receipt with the next free label, and pick the affected stocks: code builds the
  candidates (named tickers, the sector map, the biggest holdings) and the cheap `select` call may only
  choose among them. At most `MAX_STOCKS`, so a shock stays small and cheap (verify's 1-2 calls, 1 select, 4 per stock).
- debate: per stock, in parallel, one Bull ∥ Bear update round that sees the new passage wrapped as data;
  then the Verifier checks the new claims only. The Skeptic is not re-run; its earlier turn goes to the Judge.
- judge: per stock, the Judge updates (not restarts), the number is calibrated (`forecast.calibrate`) and a
  move over `JUMP_POINTS` gets a second Judge call (the result closer to the old number is kept). Stocks that
  moved are written in ONE transaction: ledger version N+1 with a reason like "RBI shock 15:42" plus the
  research document for that version. Any failure rolls all of it back and the shock ends `failed`.
- risk: `portfolio.sizing.resize_after_shock` only ever trims (good news waits for the next full run), the
  sector weights are recomputed against the limit and the four stress presets are re-run on the new book.

Receipt labels never change: earlier labels stay as they are and the new passage gets the next free label,
shared across the affected stocks. The English explain cards refresh lazily on the next read.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections.abc import Callable, Coroutine, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app import llm
from app.agents import shock_update_prompts as prompts
from app.agents.judge import JUDGE_SUPPORT, claims_section
from app.agents.prompts import build_task, to_json
from app.agents.schemas import RebuttalOut
from app.citations.publish import (
    Published,
    TurnDraft,
    VerdictCheck,
    chip_for,
    default_plain,
    label_number,
    publish,
    settle_judge,
)
from app.citations.store import StoredPassage, add_source, get_passages, registrable_domain
from app.citations.verifier import ClaimIn, Pack, sentence_spans, verify
from app.data import universe
from app.domain.models import (
    Agent,
    Claim,
    Forecast,
    Passage,
    Receipt,
    Research,
    SectorChange,
    ShockDiff,
    ShockPortfolio,
    Source,
    SupportSummary,
    Turn,
    Verdict,
    WeightChange,
)
from app.forecast.calibrate import Shrink, load_shrink
from app.forecast.calibrate import publish as calibrated
from app.guardrails.copy_rules import log_event
from app.guardrails.isolation import DocPassage, isolated_call
from app.portfolio import book, limits, sizing, stress
from app.services import portfolio as portfolio_service
from app.services import stress as stress_service
from app.services.research import calibration_note
from app.shock.steps import CALL_TIMEOUT_S, ShockContext, StepResult, run_step
from app.store import ledger, research_repo
from app.store.db import session

logger = logging.getLogger(__name__)

NO_CHANGE = "Checked & true, and it does not change our view."
NOT_TOUCHED = "Real, but it does not touch our 40 stocks."
MAX_STOCKS = 4  # market-shock.md allows 6; 4 keeps the live shock under a minute and inside the small budget
MAX_CANDIDATES = 12
TOP_HOLDINGS = 5
PEERS = 3  # a named company brings up to 3 same-sector peers
JUMP_POINTS = 15  # trust-and-injection.md §6: a bigger move needs a second Judge call
STOCK_BUDGET_S = 35.0  # debate + judge for every stock must end by then, so the ledger write starts well before 50 s
COST_TICK_S = 2.0
VERDICT_NUMBERS = (4, 20, 50)  # horizon weeks, trading days, base rate (as in the full run)
PUBLISHED_FACT = frozenset({"supported", "reworded"})
TIMED_OUT = "Ran out of time, left as it was."
NO_TURNS = "The team could not re-think it, so it was left as it was."
NO_NEW_FACT = "No new checked fact for this stock, so it was left as it was."
SIZE_ORDER = {"large": 0, "medium": 1, "small": 2}
NO_SUPPORT = SupportSummary(total=0, supported=0, reworded=0, opinion=0, cut=0)
_CLAIM_ID = re.compile(r"^c_(\d+)$")

# market-shock.md §2 `select`: trigger words → candidate sectors.
SECTOR_TRIGGERS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("repo", "rate hike", "rate cut", "crr", "liquidity", "policy", "rbi"),
        ("Banking", "Financials", "Auto", "Capital goods"),
    ),
    (("rupee", "usd/inr", "dollar"), ("IT", "Pharma", "Energy")),
    (("crude", "oil", "opec"), ("Energy", "Auto", "Consumer")),
    (("tariff", "export", "us visa"), ("IT", "Pharma", "Metals")),
)


@dataclass(frozen=True)
class Rethought:
    """What the re-think produced. `held` means verified but nothing changed (no diffs, no ledger rows)."""

    outcome: Literal["changed", "held"]
    judge_text: str | None = None
    diffs: list[ShockDiff] = field(default_factory=list)
    new_receipts: list[Receipt] = field(default_factory=list)
    portfolio: ShockPortfolio | None = None
    ledger_rows_written: int = 0
    stocks_rethought: int = 0


# ---------- SSE payloads for the debate (api-contract Additions: `turn` typing form) ----------


class TypingTurn(BaseModel):
    """The turn that is being written: who, and which round."""

    id: str
    agent: Agent
    round: int


class TypingEvent(BaseModel):
    """`event: turn` sent first, while the agent writes: `{ticker, state: "typing", turn: {id, agent, round}}`."""

    ticker: str
    state: Literal["typing"] = "typing"
    turn: TypingTurn


class TurnEvent(BaseModel):
    """`event: turn` with the full published turn (after the Verifier), same id as its typing event."""

    ticker: str
    turn: Turn


# ---------- one affected stock ----------


@dataclass(frozen=True)
class Prior:
    """An affected stock as it stood before the shock: its current forecast and research (if any)."""

    forecast: Forecast
    research: Research | None

    @property
    def ticker(self) -> str:
        return self.forecast.ticker

    @property
    def claims(self) -> list[Claim]:
        """Findings, then debate claims, as published."""
        return [*self.research.findings, *self.research.claims] if self.research else []

    @property
    def max_label(self) -> int:
        return max((label_number(r.label) for r in self.research.receipts), default=0) if self.research else 0

    @property
    def max_claim(self) -> int:
        numbers = (_CLAIM_ID.match(c.id) for c in self.claims)
        return max((int(m.group(1)) for m in numbers if m), default=0)

    @property
    def max_round(self) -> int:
        return max((t.round for t in self.research.turns), default=0) if self.research else 0

    def last_turn(self, agent: Agent) -> Turn | None:
        turns = [t for t in self.research.turns if t.agent == agent] if self.research else []
        return turns[-1] if turns else None


@dataclass(frozen=True)
class Ruling:
    """The Judge's update for one stock, after the verdict check and the jump check."""

    judge: prompts.JudgeUpdateOut
    check: VerdictCheck

    @property
    def p_raw(self) -> int:
        return self.judge.p_raw


@dataclass
class Work:
    """One stock through the re-think. `dropped` says why it was left as it was."""

    prior: Prior
    p_bull: int | None = None
    p_bear: int | None = None
    claims: list[Claim] = field(default_factory=list)  # the new claims, renumbered after the old ones
    turns: list[Turn] = field(default_factory=list)  # the new turns
    receipts: list[Receipt] = field(default_factory=list)  # receipts the new claims cite
    ruling: Ruling | None = None
    dropped: str | None = None

    @property
    def ticker(self) -> str:
        return self.prior.ticker


# ---------- small pure helpers ----------


def candidates(named: Sequence[str], text: str, holdings: Sequence[tuple[str, float]], known: set[str]) -> list[str]:
    """market-shock.md §2 `select` candidates, built in code: named tickers (plus up to 3 same-sector peers),
    the sector map for the item's words, then the 5 biggest holdings. Only stocks with a forecast; at most 12."""
    out: list[str] = list(named)
    for ticker in named:
        sector = universe.get(ticker).sector
        out += [s.ticker for s in universe.UNIVERSE if s.sector == sector and s.ticker != ticker][:PEERS]
    words = text.lower()
    for triggers, sectors in SECTOR_TRIGGERS:
        if any(t in words for t in triggers):
            out += [s.ticker for sector in sectors for s in universe.UNIVERSE if s.sector == sector]
    out += [t for t, _ in sorted(holdings, key=lambda h: -h[1])[:TOP_HOLDINGS]]
    return [t for t in dict.fromkeys(out) if t in known][:MAX_CANDIDATES]


def choose(
    picks: Sequence[prompts.Pick] | None, cands: Sequence[str], named: Sequence[str], held: dict[str, float]
) -> list[str]:
    """Keep at most `MAX_STOCKS` picks: named tickers, then holdings by weight, then by size. `flat` only if held.

    With no `select` answer (the call failed) the code candidates are used, in their own order.
    """
    if picks is None:
        return list(cands[:MAX_STOCKS])
    allowed = set(cands)
    kept = {p.ticker: p for p in picks if p.ticker in allowed and (p.direction != "flat" or p.ticker in held)}

    def rank(ticker: str) -> tuple[int, float, int, int]:
        named_first = 0 if ticker in named else 1
        return named_first, -held.get(ticker, 0.0), SIZE_ORDER[kept[ticker].size], cands.index(ticker)

    return sorted(kept, key=rank)[:MAX_STOCKS]


def shock_label(claim_class: str | None, url: str | None, named: Sequence[str]) -> str:
    """The ledger reason's label (market-shock.md §2 "Ledger write"): RBI for policy items, else the first
    named ticker, else News."""
    if claim_class == "policy" or registrable_domain(url) == "rbi.org.in":
        return "RBI"
    return named[0] if named else "News"


def renumber(claims: Sequence[Claim], turns: Sequence[Turn], offset: int) -> tuple[list[Claim], list[Turn]]:
    """New claim ids continue after the old ones (`c_07` follows `c_06`), in claims and turns alike."""

    def new_id(cid: str) -> str:
        m = _CLAIM_ID.match(cid)
        return f"c_{int(m.group(1)) + offset:02d}" if m else cid

    out_claims = [c.model_copy(update={"id": new_id(c.id)}) for c in claims]
    out_turns = [t.model_copy(update={"claim_ids": [new_id(i) for i in t.claim_ids]}) for t in turns]
    return out_claims, out_turns


def merge_receipts(old: Sequence[Receipt], new: Sequence[Receipt], new_ids: set[str]) -> list[Receipt]:
    """Old receipts keep their labels (`used_in` grows when a new claim cites them); new passages append."""
    added = {r.passage.id: r for r in new}
    merged = [
        r.model_copy(update={"used_in": r.used_in + added[r.passage.id].used_in}) if r.passage.id in added else r
        for r in old
    ]
    known = {r.passage.id for r in old}
    merged += [
        r.model_copy(update={"is_new": True}) for r in new if r.passage.id in new_ids and r.passage.id not in known
    ]
    return sorted(merged, key=lambda r: label_number(r.label))


def plural(n: int, one: str, many: str) -> str:
    """'1 stock' / '3 stocks'."""
    return f"{n} {one if n == 1 else many}"


async def gather_all[T](items: Iterable[T], fn: Callable[[T], Coroutine[Any, Any, None]]) -> None:
    """Run `fn` for every item at once. The first failure cancels the rest and is raised as itself."""
    try:
        async with asyncio.TaskGroup() as group:
            for item in items:
                group.create_task(fn(item))
    except ExceptionGroup as errors:
        raise errors.exceptions[0] from None


# ---------- the re-think ----------


class _Rethink:
    """State shared by the four steps of one shock's re-think."""

    def __init__(self, ctx: ShockContext) -> None:
        self.ctx = ctx
        self.deadline = time.monotonic() + STOCK_BUDGET_S
        self.k: Shrink = load_shrink()
        self.source: Source | None = None
        self.passages: list[StoredPassage] = []
        self.labels: dict[str, str] = {}  # new passage id -> its shared label
        self.announced: Receipt | None = None
        self.work: list[Work] = []
        self.diffs: list[ShockDiff] = []
        self.reason = ""
        self.held_text: str | None = None
        self.portfolio: ShockPortfolio | None = None

    def left(self) -> float:
        """Seconds left for the per-stock work (never below a tenth, so a late stock fails fast)."""
        return max(0.1, self.deadline - time.monotonic())

    @property
    def named(self) -> list[str]:
        return list(self.ctx.item.tickers)

    def docs(self) -> list[DocPassage]:
        """The new passages as prompt material (wrapped with a nonce by `isolated_call`)."""
        kind = self.source.kind if self.source else "user"
        date = self.source.published_at[:10] if self.source else ""
        return [DocPassage(id=p["id"], text=p["text"], kind=kind, date=date) for p in self.passages]

    def pack(self, ticker: str) -> Pack:
        """The Verifier's pack: only the new passages, so only new claims about the new fact are checked."""
        stock = universe.get(ticker)
        sources = [self.source] if self.source else []
        return Pack.build(self.passages, sources, (stock.name, stock.ticker, *stock.aliases))

    # ----- research -----

    def _store_item(self) -> Source:
        ctx = self.ctx
        if ctx.verdict is None or ctx.verdict.trust != "verified":
            raise RuntimeError("only a verified item may become a source")
        text = (ctx.scan.clean_text if ctx.scan else "").strip() or ctx.item.title
        domain = registrable_domain(ctx.raw.url)
        official = domain == "rbi.org.in"
        return add_source(
            kind="rbi" if official else "user",
            issuer="rbi" if official else "shock",
            slug=f"{ctx.shock_id}_{ctx.item.title}",
            title=ctx.item.title,
            publisher="Reserve Bank of India" if official else (domain if ctx.raw.url else "Sent to the desk"),
            url=ctx.raw.url,
            published_at=ctx.raw.received_at.isoformat(timespec="seconds"),
            pages=[text],
            trust="verified",
            trust_reason=ctx.verdict.trust_reason,
        )

    def _announce(self) -> Receipt | None:
        """The receipt for the first new passage, quoting its first sentence (market-shock.md §5, S7)."""
        if not self.passages or self.source is None:
            return None
        first = self.passages[0]
        spans = sentence_spans(first["text"])
        start, end = spans[0] if spans else (0, len(first["text"]))
        passage = Passage(
            id=first["id"],
            source_id=first["source_id"],
            page=first["page"],
            text=first["text"],
            quote=first["text"][start:end],
            quote_start=start,
            quote_end=end,
        )
        return Receipt(
            label=self.labels[first["id"]],
            chip=chip_for(self.source, first["page"]),
            passage=passage,
            source=self.source,
            plain=default_plain(self.source),
            used_in=0,
            is_new=True,
        )

    async def _select(self, cands: list[str], held: dict[str, float]) -> list[prompts.Pick] | None:
        rows = [
            {"ticker": t, "name": universe.get(t).name, "sector": universe.get(t).sector, "held_pct": held.get(t, 0.0)}
            for t in cands
        ]
        task = f"<task>\nPick the stocks the new fact touches.\n</task>\n\n<candidates>\n{to_json(rows)}\n</candidates>"
        try:
            out, _check = await asyncio.wait_for(
                isolated_call(
                    "shock_select", "cheap", prompts.SELECT_SYSTEM, task, self.docs(), prompts.SelectOut,
                    run_id=self.ctx.run_id,
                ),
                timeout=CALL_TIMEOUT_S,
            )  # fmt: skip
        except (llm.StageFailed, llm.LLMTimeout, TimeoutError) as exc:
            logger.warning("shock %s: select failed, using the code candidates: %s", self.ctx.shock_id, exc)
            return None
        return out.picks

    async def research(self, _ctx: ShockContext) -> StepResult:
        """Step 4: store the item, announce its receipt, pick the affected stocks (1 cheap call)."""
        self.source = await asyncio.to_thread(self._store_item)
        self.passages = await asyncio.to_thread(get_passages, self.source.id, for_agents=True)
        held = await asyncio.to_thread(_held_weights)
        with session() as conn:
            current = {f.ticker: f for f in ledger.current_forecasts(conn) if f.status == "open"}
        text = f"{self.ctx.item.title}\n{self.ctx.scan.clean_text if self.ctx.scan else ''}"
        cands = candidates(self.named, text, list(held.items()), set(current))
        picked = choose(await self._select(cands, held) if cands else [], cands, self.named, held)
        if not picked:
            self.held_text = NOT_TOUCHED
            return StepResult("warn", NOT_TOUCHED, tickers=[])
        with session() as conn:
            self.work = [Work(Prior(current[t], research_repo.get_research(conn, t))) for t in picked]
        top = max(w.prior.max_label for w in self.work)
        self.labels = {p["id"]: f"S{top + i}" for i, p in enumerate(self.passages, start=1)}
        self.announced = self._announce()
        if self.announced is not None:
            self.ctx.emit("receipt", self.announced)
        return StepResult("done", f"{plural(len(picked), 'stock', 'stocks')} affected", tickers=picked)

    # ----- debate -----

    async def _side(self, w: Work, side: prompts.UpdateSide, turn_id: str) -> RebuttalOut | None:
        last = w.prior.last_turn(side)
        sections: dict[str, object] = {
            "new_passage_ids": [p["id"] for p in self.passages],
            "published_claims": [
                {**row, "receipts": c.receipts}
                for row, c in zip(claims_section(w.prior.claims), _judgeable(w.prior.claims), strict=True)
            ],
            "your_last_turn": {"text": last.text} if last else None,
        }
        typing = TypingTurn(id=turn_id, agent=side, round=w.prior.max_round + 1)
        self.ctx.emit("turn", TypingEvent(ticker=w.ticker, turn=typing))
        try:
            out, check = await isolated_call(
                side, "cheap", prompts.update_system(side), build_task(w.ticker, sections), self.docs(), RebuttalOut,
                run_id=self.ctx.run_id, ticker=w.ticker,
            )  # fmt: skip
        except llm.StageFailed:
            return None
        return out.without_refs(check.unknown_refs)

    async def _debate_one(self, w: Work) -> None:
        round_no = w.prior.max_round + 1
        ids = {side: f"{w.ticker.lower()}_{side}_{round_no}" for side in ("bull", "bear")}
        bull, bear = await asyncio.wait_for(
            asyncio.gather(self._side(w, "bull", ids["bull"]), self._side(w, "bear", ids["bear"])), self.left()
        )
        answered: tuple[tuple[prompts.UpdateSide, RebuttalOut | None], ...] = (("bull", bull), ("bear", bear))
        sides = [(side, out) for side, out in answered if out is not None]
        if not sides:
            w.dropped = NO_TURNS
            return
        items: list[ClaimIn] = []
        drafts: list[TurnDraft] = []
        for side, out in sides:
            refs = [f"{side}#{i}" for i in range(1, len(out.claims) + 1)]
            items += [ClaimIn(r, side, c) for r, c in zip(refs, out.claims, strict=True)]
            drafts.append(TurnDraft(ids[side], side, round_no, out.text, tuple(refs)))
        pack = self.pack(w.ticker)
        verified = await asyncio.wait_for(verify(items, pack, run_id=self.ctx.run_id, ticker=w.ticker), self.left())
        previous = {r.passage.id: r.label for r in w.prior.research.receipts} if w.prior.research else {}
        published: Published = publish(verified, drafts, pack, previous_labels={**self.labels, **previous})
        w.claims, w.turns = renumber(published.claims, published.turns, w.prior.max_claim)
        w.receipts = published.receipts
        w.p_bull, w.p_bear = bull.p_estimate if bull else None, bear.p_estimate if bear else None
        for turn in w.turns:
            self.ctx.emit("turn", TurnEvent(ticker=w.ticker, turn=turn))

    async def _debate_guarded(self, w: Work) -> None:
        try:
            await self._debate_one(w)
        except (TimeoutError, llm.LLMTimeout):
            w.dropped = TIMED_OUT

    async def debate(self, _ctx: ShockContext) -> StepResult:
        """Step 5: per stock in parallel, Bull ∥ Bear update, then the Verifier on the new claims only."""
        await gather_all(self.work, self._debate_guarded)
        done = [w for w in self.work if w.dropped is None]
        detail = f"{plural(len(done), 'stock', 'stocks')} re-thought"
        if len(done) < len(self.work):
            detail += (
                f", {len(self.work) - len(done)} left as {'it was' if len(self.work) - len(done) == 1 else 'they were'}"
            )
        return StepResult("done" if done else "warn", detail)

    # ----- judge -----

    async def _ask_judge(self, w: Work) -> Ruling:
        shown = [c for c in w.claims if c.support in JUDGE_SUPPORT]
        research = w.prior.research
        skeptic = w.prior.last_turn("skeptic")
        sections: dict[str, object] = {
            "previous": {
                "verdict": research.verdict.text if research and research.verdict else "",
                "p_raw": w.prior.forecast.p_raw,
            },
            "skeptic_notes": [skeptic.text] if skeptic else [],
            "claims": claims_section(shown),
            "turns": [{"agent": t.agent, "text": t.text} for t in w.turns],
        }
        task = build_task(w.ticker, sections)
        ids = {c.id for c in shown}

        async def once() -> prompts.JudgeUpdateOut:
            out, _check = await isolated_call(
                "judge", "strong", prompts.JUDGE_UPDATE_SYSTEM, task, self.docs(), prompts.JudgeUpdateOut,
                run_id=self.ctx.run_id, ticker=w.ticker, judge=True,
            )  # fmt: skip
            return out.model_copy(
                update={"cited_claim_ids": [i for i in dict.fromkeys(out.cited_claim_ids) if i in ids]}
            )

        judge, check = await settle_judge(once, w.claims, allowed_numbers=VERDICT_NUMBERS)
        return Ruling(judge, check)

    def _calibrated(self, w: Work, p_raw: int) -> int:
        return calibrated(p_raw, w.p_bull, w.p_bear, self.source_count(w), self.k).p_yes

    def source_count(self, w: Work) -> int:
        """The stock's evidence count plus the new passages its new claims cite."""
        return w.prior.forecast.source_count + sum(1 for r in w.receipts if r.passage.id in self.labels)

    async def _judge_one(self, w: Work) -> None:
        if not any(c.support in PUBLISHED_FACT for c in w.claims):
            w.dropped = NO_NEW_FACT
            return
        before = w.prior.forecast.p_yes
        ruling = await asyncio.wait_for(self._ask_judge(w), self.left())
        first = self._calibrated(w, ruling.p_raw)
        if abs(first - before) > JUMP_POINTS:  # trust-and-injection.md §6: ask again, keep the closer answer
            second = await asyncio.wait_for(self._ask_judge(w), self.left())
            log_event(
                "shock_jump", f"judge:{w.ticker}", {"before": before, "first": ruling.p_raw, "second": second.p_raw}
            )
            if abs(self._calibrated(w, second.p_raw) - before) < abs(first - before):
                ruling = second
        if self._calibrated(w, ruling.p_raw) == before:
            w.dropped = NO_CHANGE
            return
        w.ruling = ruling

    async def _judge_guarded(self, w: Work) -> None:
        if w.dropped is not None:
            return
        try:
            await self._judge_one(w)
        except (TimeoutError, llm.LLMTimeout, llm.StageFailed):
            w.dropped = TIMED_OUT

    async def judge(self, _ctx: ShockContext) -> StepResult:
        """Step 6: Judge update per stock, calibrate, jump check, then one transaction for every change."""
        await gather_all(self.work, self._judge_guarded)
        changed = [(w, w.ruling) for w in self.work if w.dropped is None and w.ruling is not None]
        if not changed:
            return StepResult("done", "No forecast moved")
        at = universe.now_ist()
        label = shock_label(self.ctx.extract.claim_class if self.ctx.extract else None, self.ctx.raw.url, self.named)
        self.reason = f"{label} shock {at.astimezone(universe.IST):%H:%M}"
        self.diffs = await asyncio.to_thread(self._commit, changed, at)
        for diff in self.diffs:
            self.ctx.emit("diff", diff)
        return StepResult("done", f"{plural(len(self.diffs), 'forecast', 'forecasts')} revised, ledger updated")

    def _commit(self, changed: Sequence[tuple[Work, Ruling]], at: datetime) -> list[ShockDiff]:
        """ONE transaction: ledger version N+1 and the research document for it, for every changed stock."""
        stamp = ledger.ist_iso(at)
        with session() as conn:
            for w, ruling in changed:
                ledger.insert_revision(
                    conn, w.prior.forecast.id, run_id=self.ctx.run_id, p_raw=ruling.p_raw, p_bull=w.p_bull,
                    p_bear=w.p_bear, source_count=self.source_count(w), reason=self.reason, k=self.k, committed_at=at,
                )  # fmt: skip
            current = {f.ticker: f for f in ledger.current_forecasts(conn)}
            diffs: list[ShockDiff] = []
            for w, ruling in changed:
                forecast = current[w.ticker]
                research_repo.put_research(conn, self._research_doc(w, ruling, forecast, stamp))
                diffs.append(self._diff(w, ruling, forecast))
        return diffs

    def _research_doc(self, w: Work, ruling: Ruling, forecast: Forecast, stamp: str) -> Research:
        """The research document for the new version: old turns + new turns, old receipts + the new one."""
        old = w.prior.research
        stock = universe.get(w.ticker)
        judge, check = ruling.judge, ruling.check
        doc = Research(
            ticker=w.ticker,
            name=stock.name,
            sector=stock.sector,
            price=old.price if old else forecast.price,
            change_pct=old.change_pct if old else forecast.change_pct,
            run_id=self.ctx.run_id,
            status="ready",
            generated_at=stamp,
            findings=old.findings if old else [],
            turns=[*(old.turns if old else []), *w.turns],
            claims=[*(old.claims if old else []), *w.claims],
            verdict=Verdict(
                text=check.text or judge.text,
                receipts=check.receipts,
                for_points=judge.for_points,
                against_points=judge.against_points,
                suggested_weight_pct=sizing.size(forecast.p_yes),
                suggested_weight_reason=sizing.size_reason(forecast.p_yes),
            ),
            forecast=forecast,
            receipts=merge_receipts(old.receipts if old else [], w.receipts, set(self.labels)),
            support=NO_SUPPORT,
            excluded_items=old.excluded_items if old else [],
            calibration_note=calibration_note(forecast),
        )
        return doc.model_copy(update={"support": research_repo.support_summary(doc)})

    def _diff(self, w: Work, ruling: Ruling, forecast: Forecast) -> ShockDiff:
        cited = {*ruling.check.receipts, *(label for t in w.turns for label in t.receipts)}
        return ShockDiff(
            ticker=w.ticker,
            name=forecast.name,
            before=w.prior.forecast.p_yes,
            after=forecast.p_yes,
            band_before=w.prior.forecast.band,
            band_after=forecast.band,
            why=ruling.judge.why,
            receipts=sorted(cited, key=label_number),
            forecast_id=forecast.id,
            version=forecast.version,
        )

    # ----- risk -----

    async def risk(self, _ctx: ShockContext) -> StepResult:
        """Step 7: trims only, sector weights against the limit, the four stress presets re-run (no model)."""
        try:
            portfolio, trims = await asyncio.to_thread(resize, self.diffs, self.reason, universe.now_ist())
        except Exception:  # the forecasts are saved; a book that cannot be read now catches up on the next run
            logger.exception("shock %s: the portfolio re-check failed", self.ctx.shock_id)
            self.portfolio = ShockPortfolio(changes=[], sector=[], stress_rerun=False)
            self.ctx.emit("portfolio", self.portfolio)
            return StepResult("warn", "Could not re-check the practice portfolio now")
        self.portfolio = portfolio
        self.ctx.emit("portfolio", portfolio)
        if not trims:
            return StepResult("done", "No position needed a cut")
        return StepResult("done", f"{plural(trims, 'position', 'positions')} trimmed, stress tests re-run")

    # ----- result -----

    def result(self, stocks: int) -> Rethought:
        if not self.diffs:
            return Rethought(outcome="held", judge_text=self.held_text or NO_CHANGE, stocks_rethought=stocks)
        new = {
            r.passage.id: r for w in self.work if w.dropped is None for r in w.receipts if r.passage.id in self.labels
        }
        receipts = [r.model_copy(update={"is_new": True}) for r in new.values()] or (
            [self.announced] if self.announced else []
        )
        revised = plural(len(self.diffs), "forecast", "forecasts")
        return Rethought(
            outcome="changed",
            judge_text=f"Checked & true: {revised} revised. The earlier numbers stay in the ledger.",
            diffs=self.diffs,
            new_receipts=receipts,
            portfolio=self.portfolio,
            ledger_rows_written=len(self.diffs),
            stocks_rethought=stocks,
        )


def _judgeable(claims: Sequence[Claim]) -> list[Claim]:
    """The claims `claims_section` keeps, in the same order (so receipts can be zipped back on)."""
    return [c for c in claims if c.support in JUDGE_SUPPORT]


def _held_weights() -> dict[str, float]:
    """Current weights of the paper book, queued trades included (empty if it cannot be read)."""
    try:
        book_now = portfolio_service.get_portfolio()
    except Exception:  # no book yet, or no prices: selection then goes by the sector map alone
        logger.warning("shock: the paper book could not be read for selection", exc_info=True)
        return {}
    with session() as conn:
        weights, _cash = book.effective_weights(conn, {h.ticker: h.weight_pct for h in book_now.holdings})
    return weights


def resize(diffs: Sequence[ShockDiff], label: str, at: datetime) -> tuple[ShockPortfolio, int]:
    """portfolio-and-risk.md §3 after a shock: queue trims (never adds), recompute sectors, re-run stress.

    Returns the `portfolio` event and how many trims were queued.
    """
    book_now = portfolio_service.get_portfolio()
    with session() as conn:
        weights, _cash = book.effective_weights(conn, {h.ticker: h.weight_pct for h in book_now.holdings})
        changes = [
            sizing.ShockChange(d.ticker, d.before, d.after, weights[d.ticker]) for d in diffs if d.ticker in weights
        ]
        trims = sizing.resize_after_shock(changes, label)
        ids = {d.ticker: d.forecast_id for d in diffs}
        for trim in trims:
            book.queue_trade(conn, trim, at=at, forecast_id=ids[trim.ticker])
    after = {**weights, **{t.ticker: t.to_pct for t in trims}}
    before_s, after_s = limits.sector_weights(weights), limits.sector_weights(after)
    touched = dict.fromkeys(universe.get(d.ticker).sector for d in diffs if d.ticker in weights)
    sectors = [
        SectorChange(
            name=s, from_pct=round(before_s.get(s, 0.0), 1), to_pct=round(after_s.get(s, 0.0), 1),
            limit_pct=limits.SECTOR_LIMIT_PCT,
        )
        for s in touched
    ]  # fmt: skip
    betas = stress_service.betas()
    positions = [stress.Position(t, universe.get(t).sector, w, stress.beta_of(t, betas)) for t, w in after.items()]
    stress.run_presets(positions, cash_pct=round(100 - sum(after.values()), 2), drawdown_pct=book_now.drawdown_pct)
    moves = [WeightChange(ticker=t.ticker, from_pct=t.from_pct, to_pct=t.to_pct) for t in trims]
    return ShockPortfolio(changes=moves, sector=sectors, stress_rerun=True), len(trims)


async def _cost_ticker(ctx: ShockContext) -> None:
    """A `cost` event every 2 s while the re-think runs (market-shock.md §3), from `llm_calls`."""
    while True:
        await asyncio.sleep(COST_TICK_S)
        ctx.emit("cost", await asyncio.to_thread(llm.cost_for, ctx.run_id))


def _has_forecasts() -> bool:
    with session() as conn:
        return ledger.latest_run_id(conn) is not None


async def rethink(ctx: ShockContext) -> Rethought:
    """Re-think the stocks a verified item touches (market-shock.md §2). Before the first run there is
    nothing to revise, so the item is held without a step. A provider error propagates: the runner ends the
    shock `failed`, and because the ledger is written in one transaction at the end, nothing has changed."""
    if ctx.verdict is None or ctx.verdict.trust != "verified":
        raise RuntimeError("only a verified item may be re-thought")
    if not await asyncio.to_thread(_has_forecasts):
        return Rethought(outcome="held", judge_text=NO_CHANGE)
    state = _Rethink(ctx)
    ticker = asyncio.create_task(_cost_ticker(ctx))
    try:
        await run_step(ctx, "research", state.research)
        if not state.work:
            return state.result(0)
        await run_step(ctx, "debate", state.debate)
        await run_step(ctx, "judge", state.judge)
        if state.diffs:
            await run_step(ctx, "risk", state.risk)
        return state.result(len(state.work))
    finally:
        ticker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await ticker
