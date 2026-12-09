"""The orchestrator (pipeline.md §3, §8, §9): agent graph per stock, failure table, budget stop, events."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from app.agents import orchestrator as orch
from app.agents import pack as packs
from app.agents.orchestrator import Recorder, StockResult, run_full, run_status, run_stock
from app.domain.models import FeedItem
from app.feed import repo as feed_repo
from app.llm import LLMTimeout, LLMUnavailable
from app.llm.providers import ProviderRequest, set_provider
from app.store.db import session
from tests.fakes import Reply
from tests.fixtures.runs.desk import DeskFake, go_offline

RUN = 1
Events = list[tuple[str, Any]]


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    go_offline(monkeypatch)


@pytest.fixture
def desk() -> Iterator[DeskFake]:
    fake = DeskFake()
    set_provider(fake)
    yield fake
    set_provider(None)


def recorder(events: Events) -> Recorder:
    return Recorder(RUN, lambda name, data: events.append((name, data)))


def stock(ticker: str = "HDFCBANK", events: Events | None = None) -> StockResult:
    pack = packs.build_pack(ticker, packs.warm_prices([ticker]).cards.get(ticker))
    return asyncio.run(run_stock(RUN, pack, recorder([] if events is None else events)))


def full(tickers: list[str], events: Events | None = None) -> orch.RunOutcome:
    return asyncio.run(run_full(RUN, tickers, recorder([] if events is None else events)))


def user_of(request: ProviderRequest) -> str:
    return request.messages[0].content


# ---------- one stock ----------


def test_happy_stock_debates_checks_and_judges(desk: DeskFake) -> None:
    events: Events = []
    result = stock(events=events)
    assert result.outcome == "ok"
    assert (result.p_raw, result.p_bull, result.p_bear) == (62, 60, 48)
    assert result.published is not None
    assert result.verdict is not None
    assert result.source_count == len(result.published.receipts) > 0
    assert [a for a in ("research", "bull", "bear", "skeptic", "verifier", "judge") if desk.calls_for(a)] == [
        "research", "bull", "bear", "skeptic", "verifier", "judge",
    ]  # fmt: skip
    stages = [(d["agent"], d["state"]) for name, d in events if name == "stage"]
    assert stages[:2] == [("research", "start"), ("research", "done")]
    assert stages[-1] == ("judge", "done")
    turns = [d["turn"] for name, d in events if name == "turn"]
    assert [t["agent"] for t in turns] == ["bull", "bear", "skeptic"]
    assert all("[S" in t["text"] for t in turns[:2])


def test_round_two_runs_when_the_sides_are_far_apart(desk: DeskFake) -> None:
    desk.p_bull, desk.p_bear = 75, 40
    result = stock()
    assert len(desk.calls_for("bull")) == 2
    assert result.published is not None
    assert [(t.agent, t.round) for t in result.published.turns] == [
        ("bull", 1), ("bear", 1), ("bull", 2), ("bear", 2), ("skeptic", 2),
    ]  # fmt: skip


def test_too_few_verified_passages_gives_the_50_fallback_without_calling_the_model(desk: DeskFake) -> None:
    pack = packs.build_pack("HDFCBANK", None)
    thin = packs.StockPack("HDFCBANK", pack.passages[:2], pack.sources)
    result = asyncio.run(run_stock(RUN, thin, recorder([])))
    assert (result.outcome, result.p_raw, result.note) == ("fallback", 50, orch.FALLBACK_TEXT)
    assert desk.requests == []


def test_research_failing_twice_falls_back(desk: DeskFake) -> None:
    desk.script("research", "not json", "still not json")
    assert stock().outcome == "fallback"


def test_a_side_failing_twice_is_left_out(desk: DeskFake) -> None:
    desk.script("bear", "not json", "still not json")
    result = stock()
    assert result.outcome == "ok"
    assert (result.p_bull, result.p_bear) == (60, None)


def test_a_failed_skeptic_is_carried(desk: DeskFake) -> None:
    desk.script("skeptic", "not json", "still not json")
    result = stock()
    assert result.outcome == "ok"
    assert result.published is not None
    assert "skeptic" not in [t.agent for t in result.published.turns]


def test_everything_cut_falls_back_and_never_calls_the_judge(desk: DeskFake) -> None:
    desk.verdicts = {"": "cut"}
    result = stock()
    assert result.outcome == "fallback"
    assert result.published is not None
    assert desk.calls_for("judge") == []


def test_judge_failing_twice_falls_back(desk: DeskFake) -> None:
    desk.script("judge", "not json", "still not json")
    result = stock()
    assert result.outcome == "fallback"
    assert result.judge is None


def test_judge_sees_no_cut_claim_and_no_excluded_feed_content(desk: DeskFake) -> None:
    title = "HDFC Bank secret merger rumour"
    with session() as conn:
        feed_repo.insert(
            conn,
            FeedItem(
                id="", received_at="2026-12-09T10:00:00+05:30", origin="social", title=title,
                body_preview="secret body", tickers=["HDFCBANK"], trust="unverified", trust_reason="One source only.",
            ),
            hashlib.sha256(b"rumour").hexdigest(),
        )  # fmt: skip
    desk.verdicts = {"bear#": "cut"}
    result = stock()
    assert result.published is not None
    cut = [c for c in result.published.claims if c.support == "cut"]
    assert cut
    judge_user = user_of(desk.calls_for("judge")[0])
    shown = desk_section(judge_user)
    assert shown
    assert all(c["support"] != "cut" for c in shown)
    assert not {c.id for c in cut} & {c["id"] for c in shown}
    assert title not in judge_user
    assert "secret body" not in judge_user
    assert title in user_of(desk.calls_for("skeptic")[0])
    assert "secret body" not in user_of(desk.calls_for("skeptic")[0])
    skeptic_turn = next(t for t in result.published.turns if t.agent == "skeptic")
    assert skeptic_turn.excluded
    assert skeptic_turn.excluded[0].text == title


def desk_section(user: str) -> list[dict[str, Any]]:
    from tests.fixtures.runs.desk import section

    return list(section(user, "claims") or [])


def test_a_quarantined_passage_is_dropped_and_the_agent_rerun(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.agents.schemas import AgentResult

    from app.agents.research import run_research as real
    seen: list[int] = []

    async def flagging(docs: list[Any], ctx: Any) -> AgentResult[Any]:
        result = await real(docs, ctx)
        seen.append(len(docs))
        return AgentResult(result.out, (docs[1].id,)) if len(seen) == 1 else result

    monkeypatch.setattr(orch, "run_research", flagging)
    assert stock().outcome == "ok"
    assert seen[1] == seen[0] - 1


# ---------- the scheduler ----------


def test_three_stocks_emit_progress_in_order(desk: DeskFake) -> None:
    events: Events = []
    outcome = full(["HDFCBANK", "TCS", "ITC"], events)
    assert outcome.status == "done"
    assert [r.ticker for r in outcome.results] == ["HDFCBANK", "TCS", "ITC"]
    assert outcome.stocks_done == 3
    for ticker in ("HDFCBANK", "TCS", "ITC"):
        names = [n for n, d in events if isinstance(d, dict) and d.get("ticker") == ticker]
        assert names[0] == "stock_start"
        assert names[-1] == "stock_done"
        assert names.index("turn") > names.index("stage")
    starts = [d for n, d in events if n == "stock_start"]
    assert sorted(d["index"] for d in starts) == [1, 2, 3]
    assert {d["total"] for d in starts} == {3}
    done = next(d for n, d in events if n == "stock_done")
    assert set(done) == {"ticker", "p_yes", "band"}
    assert done["band"][0] <= done["p_yes"] <= done["band"][1]
    assert "Exchange filings (snapshot)" in outcome.data_sources


def test_one_failing_stock_does_not_fail_the_run(desk: DeskFake) -> None:
    desk.fail = {"ITC": LLMTimeout()}
    events: Events = []
    outcome = full(["HDFCBANK", "TCS", "ITC"], events)
    assert outcome.status == "partial"
    itc = outcome.results[2]
    assert (itc.outcome, itc.error_code, itc.p_raw) == ("error", "llm_timeout", 50)
    assert ("error", {"ticker": "ITC", "code": "llm_timeout", "detail": "The AI model took too long"}) in events
    assert [r.outcome for r in outcome.results[:2]] == ["ok", "ok"]


def test_a_stock_over_its_time_limit_is_an_error(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orch, "STOCK_TIMEOUT_S", 0.05)
    desk.script("research", Reply({"findings": [], "suspicious": []}, delay_s=1.0))
    outcome = full(["HDFCBANK"])
    assert outcome.results[0].error_code == "llm_timeout"


def test_other_failures_are_contained(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_pack(*_a: object) -> packs.StockPack:
        raise RuntimeError("disk full")

    desk.fail = {"TCS": RuntimeError("boom")}
    outcome = full(["TCS"])
    assert outcome.results[0].error_code == "stock_failed"
    monkeypatch.setattr(packs, "build_pack", broken_pack)
    outcome = full(["TCS"])
    assert outcome.results[0].error_code == "source_fetch_failed"


def test_provider_down_at_start_fails_the_run_with_no_results(desk: DeskFake) -> None:
    tickers = ["HDFCBANK", "TCS", "ITC", "INFY"]
    desk.fail = {t: LLMUnavailable() for t in tickers}
    events: Events = []
    outcome = full(tickers, events)
    assert (outcome.status, outcome.results) == ("failed", [])
    assert any(n == "error" and d["ticker"] is None for n, d in events)


def test_provider_failures_after_a_success_do_not_abort(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orch, "STOCK_SEM", 1)
    tickers = ["HDFCBANK", "TCS", "ITC", "INFY"]
    desk.fail = {t: LLMUnavailable() for t in tickers[1:]}
    outcome = full(tickers)
    assert outcome.status == "partial"
    assert [r.outcome for r in outcome.results] == ["ok", "error", "error", "error"]


def test_budget_stop_starts_no_new_stock(
    desk: DeskFake, monkeypatch: pytest.MonkeyPatch, set_env: Callable[..., None]
) -> None:
    set_env(RUN_BUDGET_INR="0.01")
    monkeypatch.setattr(orch, "STOCK_SEM", 1)
    events: Events = []
    outcome = full(["HDFCBANK", "TCS", "ITC"], events)
    assert outcome.status == "partial"
    assert outcome.budget_stopped
    assert [r.outcome for r in outcome.results] == ["ok", "skipped", "skipped"]
    assert outcome.stocks_done == 1
    assert [d["ticker"] for n, d in events if n == "stock_start"] == ["HDFCBANK"]
    assert outcome.results[1].note == orch.SKIPPED_TEXT


def test_cost_ticks_every_interval(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orch, "COST_TICK_S", 0.01)
    desk.script("research", Reply(desk._research("", ""), delay_s=0.2))
    events: Events = []
    full(["HDFCBANK"], events)
    costs = [d for n, d in events if n == "cost"]
    assert costs
    assert {"llm_calls", "inr", "seconds"} <= set(costs[0])


def test_run_status_rules() -> None:
    ok = StockResult("A", "ok")
    fb = StockResult("B", "fallback")
    err = StockResult("C", "error")
    assert run_status([ok, fb, fb, fb, fb], budget_stopped=False) == "done"
    assert run_status([fb] * 5, budget_stopped=False) == "partial"
    assert run_status([ok, err], budget_stopped=False) == "partial"
    assert run_status([ok], budget_stopped=True) == "partial"


def test_recorder_stages_count_calls_from_llm_calls(desk: DeskFake) -> None:
    rec = recorder([])
    pack = packs.build_pack("TCS", None)
    asyncio.run(run_stock(RUN, pack, rec))
    stages = {s.agent: s for s in rec.stages()}
    assert stages["research"].calls == 1
    assert not stages["research"].cached
    assert stages["bull"].started_ms == stages["bear"].started_ms
    assert stages["judge"].started_ms >= stages["verifier"].started_ms
    assert rec.cost().llm_calls == sum(s.calls for s in stages.values()) > 0
