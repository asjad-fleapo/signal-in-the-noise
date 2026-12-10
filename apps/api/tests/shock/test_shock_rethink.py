"""app/shock/rethink.py: the `changed` path (market-shock.md §2, §5, §8) with a fake desk, no live model.

`ShockDesk` answers every agent from its own prompt (as the full-run tests do), so the real scanner,
ladder, verifier, publisher, calibration, ledger and book all run on the seeded demo database.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.agents.shock_update_prompts import Pick
from app.core.events import Event
from app.domain.models import Claim, Passage, Receipt, Source, Turn
from app.forecast.calibrate import load_shrink
from app.forecast.calibrate import publish as calibrated
from app.guardrails import trust_ladder
from app.guardrails.trust_ladder import TrustResult
from app.llm import LLMTimeout, LLMUnavailable
from app.llm.providers import ProviderRequest, ProviderResult, set_provider
from app.services import portfolio as portfolio_service
from app.services import shock as service
from app.shock import rethink, steps
from app.shock.models import STEPS
from app.shock.steps import ShockContext
from app.store import ledger, research_repo
from app.store.db import session
from tests.fixtures import readapi
from tests.fixtures.runs.desk import STOCK, DeskFake, section
from tests.fixtures.shock import ShockEnv, count, done_result, isolate, run
from tests.fixtures.shock import steps as step_states

ShockInput = service.ShockInput
PICKS = ("HDFCBANK", "ICICIBANK", "BAJFINANCE", "MARUTI")


@dataclass
class ShockDesk(DeskFake):
    """The fake desk plus the shock agents: extract, select, and a Judge update that gives `why`."""

    picks: tuple[str, ...] | None = PICKS  # None: pick every candidate
    direction: str = "down"
    judge_p: dict[str, int] = field(default_factory=dict)  # ticker -> p_raw (default: the old p_raw - 8)
    second_p: dict[str, int] = field(default_factory=dict)  # ticker -> p_raw on a second Judge call
    delay_s: float = 0.0
    judged: dict[str, int] = field(default_factory=dict)

    async def complete(self, request: ProviderRequest) -> ProviderResult:
        if self.delay_s:
            await asyncio.sleep(self.delay_s)
        return await super().complete(request)

    def _shock_extract(self, _user: str, _: str) -> dict[str, Any]:
        return {"is_market_news": True, "summary": "The repo rate went up.", "claim_class": "policy"}

    def _shock_select(self, user: str, _: str) -> dict[str, Any]:
        cands = [c["ticker"] for c in section(user, "candidates")]
        chosen = [t for t in cands if self.picks is None or t in self.picks]
        picks = [{"ticker": t, "direction": self.direction, "size": "medium", "mechanism": "Rates."} for t in chosen]
        return {"picks": picks, "suspicious": []}

    def _judge(self, user: str, schema: str) -> dict[str, Any]:
        answer = super()._judge(user, schema)
        ticker = m.group(1) if (m := STOCK.search(user)) else ""
        previous = section(user, "previous") or {}
        n = self.judged.get(ticker, 0)
        self.judged[ticker] = n + 1
        default = self.judge_p.get(ticker, int(previous.get("p_raw", 50)) - 8)
        answer["p_raw"] = self.second_p.get(ticker, default) if n else default
        answer["why"] = "Higher funding costs hit before loans re-price."
        return answer


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ShockEnv:
    return isolate(monkeypatch, tmp_path)


@pytest.fixture
def desk() -> Iterator[ShockDesk]:
    readapi.seed()
    fake = ShockDesk()
    set_provider(fake)
    yield fake
    set_provider(None)


def _shock(env: ShockEnv, form: ShockInput | None = None) -> tuple[Any, list[Event]]:
    body, _ = run(form or ShockInput(preset="rate_hike"))
    events = env.bus.history(body.shock_id)
    return done_result(events), events


def _versions(ticker: str) -> list[dict[str, Any]]:
    with session() as conn:
        rows = conn.execute("SELECT * FROM forecast_versions WHERE ticker = ? ORDER BY version", (ticker,)).fetchall()
    return [dict(r) for r in rows]


def _current() -> dict[str, Any]:
    with session() as conn:
        return {f.ticker: f for f in ledger.current_forecasts(conn)}


def _calls(agent: str) -> int:
    return count("SELECT COUNT(*) FROM llm_calls WHERE agent = ?", agent)


# ---------- the real rate hike: changed ----------


def test_rate_hike_revises_the_affected_stocks(env: ShockEnv, desk: ShockDesk) -> None:
    before = _current()
    with session() as conn:
        old_doc = research_repo.get_research(conn, "HDFCBANK")
    assert old_doc is not None
    result, events = _shock(env)

    assert result.status == "done"
    assert result.outcome == "changed"
    assert result.stopped_at is None
    assert {d.ticker for d in result.diffs} == set(PICKS)
    assert result.ledger_rows_written == len(result.diffs) == 4
    for diff in result.diffs:
        rows = _versions(diff.ticker)
        v1, v2 = rows[0], rows[-1]
        assert diff.version == v2["version"] == 2
        assert diff.before == before[diff.ticker].p_yes == v1["p_yes"]
        assert diff.after == v2["p_yes"] < diff.before
        assert v2["reason"].startswith("RBI shock ")
        for key in ("base_date", "base_close", "nifty_base_close", "resolves_on", "question"):
            assert v2[key] == v1[key]
        assert diff.why == "Higher funding costs hit before loans re-price."

    # research v2 rows in the same commit; old labels unchanged, the new one appended and marked
    with session() as conn:
        doc = research_repo.get_research(conn, "HDFCBANK")
    assert doc is not None
    assert doc.forecast is not None
    assert doc.forecast.version == 2
    old_labels = {r.passage.id: r.label for r in old_doc.receipts}
    assert {r.passage.id: r.label for r in doc.receipts if r.passage.id in old_labels} == old_labels
    [new] = [r for r in doc.receipts if r.is_new]
    assert new.label == result.new_receipts[0].label
    assert new.label in next(d for d in result.diffs if d.ticker == "HDFCBANK").receipts
    assert len(doc.turns) == len(old_doc.turns) + 2
    assert len({c.id for c in [*doc.findings, *doc.claims]}) == len(doc.findings) + len(doc.claims)

    # the full 7-step order, a receipt, typing then full turns, diffs, portfolio, cost, done
    states = step_states(events)
    assert [s for s, st in states if st != "active"] == list(STEPS)
    assert all(st == "done" for s, st in states if s in ("research", "debate", "judge", "risk") and st != "active")
    names = [e.event for e in events]
    assert names.index("receipt") < names.index("turn") < names.index("diff") < names.index("portfolio")
    turns = [e.data for e in events if e.event == "turn"]
    assert sum(1 for t in turns if t.get("state") == "typing") == 8
    first: dict[str, str | None] = {}
    for t in turns:
        first.setdefault(t["turn"]["id"], t.get("state"))
    assert set(first.values()) == {"typing"}
    research_end = next(e.data for e in events if e.event == "step" and e.data["step"] == "research" and e.data["ms"])
    assert sorted(research_end["tickers"]) == sorted(PICKS)

    # cost and calls come from llm_calls: extract + select + 4 per stock (bull, bear, verifier, judge)
    assert _calls("shock_select") == 1
    assert _calls("bull") == _calls("bear") == _calls("judge") == _calls("verifier") == 4
    assert result.cost.llm_calls == count("SELECT COUNT(*) FROM llm_calls")
    assert result.cost.llm_calls == 2 + 4 * 4


def test_a_shock_only_trims_and_rechecks_the_sectors(env: ShockEnv, desk: ShockDesk) -> None:
    portfolio_service.get_portfolio()  # open the book from the seeded run
    result, _events = _shock(env)
    assert result.portfolio is not None
    assert result.portfolio.stress_rerun is True
    assert result.portfolio.changes
    for change in result.portfolio.changes:
        assert change.to_pct < change.from_pct
    assert all(s.limit_pct == 30.0 for s in result.portfolio.sector)
    banking = next(s for s in result.portfolio.sector if s.name == "Banking")
    assert banking.to_pct < banking.from_pct
    queued = count("SELECT COUNT(*) FROM trades WHERE status = 'queued' AND reason LIKE 'RBI shock%'")
    assert queued == len(result.portfolio.changes)
    assert count("SELECT COUNT(*) FROM trades WHERE reason LIKE 'RBI shock%' AND side = 'add'") == 0


def test_good_news_raises_chances_but_never_adds_to_the_book(env: ShockEnv, desk: ShockDesk) -> None:
    portfolio_service.get_portfolio()
    desk.direction = "up"
    desk.judge_p = {t: f.p_raw + 6 for t, f in _current().items()}
    result, _events = _shock(env)
    assert result.outcome == "changed"
    assert all(d.after > d.before for d in result.diffs)
    assert result.portfolio is not None
    assert result.portfolio.changes == []
    assert count("SELECT COUNT(*) FROM trades WHERE reason LIKE 'RBI shock%'") == 0


# ---------- held: verified, but nothing changes ----------


def _keeping_p_raw(ticker: str, p_bull: int, p_bear: int) -> int:
    """A raw chance that calibrates back to the stock's current number with one more source."""
    forecast = _current()[ticker]
    k = load_shrink()
    return next(
        p for p in range(15, 86) if calibrated(p, p_bull, p_bear, forecast.source_count + 1, k).p_yes == forecast.p_yes
    )


def test_every_judge_keeping_its_number_is_held_with_no_rows(env: ShockEnv, desk: ShockDesk) -> None:
    desk.judge_p = {t: _keeping_p_raw(t, desk.p_bull, desk.p_bear) for t in PICKS}
    versions = count("SELECT COUNT(*) FROM forecast_versions")
    result, events = _shock(env)
    assert result.status == "done"
    assert result.outcome == "held"
    assert result.diffs == []
    assert result.ledger_rows_written == 0
    assert result.judge_text == rethink.NO_CHANGE
    assert count("SELECT COUNT(*) FROM forecast_versions") == versions
    assert ("judge", "done") in step_states(events)
    assert step_states(events)[-1] == ("risk", "skip")


def test_a_fact_that_touches_none_of_our_stocks_is_held(env: ShockEnv, desk: ShockDesk) -> None:
    desk.picks = ()
    result, events = _shock(env)
    assert result.outcome == "held"
    assert result.judge_text == rethink.NOT_TOUCHED
    assert ("research", "warn") in step_states(events)
    assert step_states(events)[-3:] == [(s, "skip") for s in ("debate", "judge", "risk")]
    assert _calls("bull") == 0


def test_claims_the_verifier_cuts_leave_the_stock_unchanged(env: ShockEnv, desk: ShockDesk) -> None:
    desk.verdicts = {"bull": "cut", "bear": "cut"}
    result, _events = _shock(env)
    assert result.outcome == "held"
    assert _calls("judge") == 0


# ---------- failures ----------


def test_a_provider_error_mid_run_ends_failed_and_changes_nothing(env: ShockEnv, desk: ShockDesk) -> None:
    desk.fail = {"ICICIBANK": LLMUnavailable()}
    versions = count("SELECT COUNT(*) FROM forecast_versions")
    result, events = _shock(env)
    assert result.status == "failed"
    assert result.outcome == "held"
    assert result.ledger_rows_written == 0
    [error] = [e.data for e in events if e.event == "error"]
    assert error["code"] == "llm_unavailable"
    assert count("SELECT COUNT(*) FROM forecast_versions") == versions
    assert count("SELECT COUNT(*) FROM research WHERE forecast_version > 1") == 0
    ends = [(s, st) for s, st in step_states(events) if st != "active"]
    assert [s for s, _ in ends] == list(STEPS)
    assert ("debate", "fail") in ends


def test_the_ledger_write_is_all_or_nothing(env: ShockEnv, desk: ShockDesk, monkeypatch: pytest.MonkeyPatch) -> None:
    real = research_repo.put_research
    written: list[str] = []

    def put_then_break(conn: Any, doc: Any) -> None:
        if written:
            raise RuntimeError("disk full")
        real(conn, doc)
        written.append(doc.ticker)

    monkeypatch.setattr(research_repo, "put_research", put_then_break)
    versions = count("SELECT COUNT(*) FROM forecast_versions")
    result, _events = _shock(env)
    assert written  # the first stock's rows were written, then rolled back with the rest
    assert result.status == "failed"
    assert result.diffs == []
    assert count("SELECT COUNT(*) FROM forecast_versions") == versions
    assert count("SELECT COUNT(*) FROM research WHERE forecast_version > 1") == 0


def test_a_stock_whose_debate_times_out_is_left_as_it_was(env: ShockEnv, desk: ShockDesk) -> None:
    desk.fail = {"MARUTI": LLMTimeout()}
    result, _events = _shock(env)
    assert result.outcome == "changed"
    assert "MARUTI" not in {d.ticker for d in result.diffs}
    assert len(result.diffs) == 3


def test_a_side_that_fails_twice_is_left_out(env: ShockEnv, desk: ShockDesk) -> None:
    desk.picks = ("HDFCBANK",)
    desk.script("bear", "not json", "still not json")
    result, events = _shock(env)
    assert result.outcome == "changed"
    full = [e.data["turn"]["agent"] for e in events if e.event == "turn" and "state" not in e.data]
    assert full == ["bull"]


def test_both_sides_failing_leaves_the_stock_unchanged(env: ShockEnv, desk: ShockDesk) -> None:
    desk.picks = ("HDFCBANK",)
    desk.script("bull", "x", "x")
    desk.script("bear", "x", "x")
    result, _events = _shock(env)
    assert result.outcome == "held"
    assert _calls("judge") == 0


def test_a_select_failure_falls_back_to_the_code_candidates(env: ShockEnv, desk: ShockDesk) -> None:
    desk.script("shock_select", "x", "x")
    result, events = _shock(env)
    research_end = next(e.data for e in events if e.event == "step" and e.data["step"] == "research" and e.data["ms"])
    assert len(research_end["tickers"]) == rethink.MAX_STOCKS
    assert result.outcome == "changed"


def test_a_book_that_cannot_be_read_still_lets_the_forecasts_change(
    env: ShockEnv, desk: ShockDesk, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken() -> None:
        raise RuntimeError("no prices")

    monkeypatch.setattr(portfolio_service, "get_portfolio", broken)
    result, events = _shock(env)
    assert result.outcome == "changed"
    assert result.portfolio is not None
    assert result.portfolio.stress_rerun is False
    assert ("risk", "warn") in step_states(events)


def test_a_big_jump_asks_the_judge_twice_and_keeps_the_closer_answer(env: ShockEnv, desk: ShockDesk) -> None:
    desk.picks = ("HDFCBANK",)
    old = _current()["HDFCBANK"]
    desk.judge_p = {"HDFCBANK": 15}
    desk.second_p = {"HDFCBANK": old.p_raw - 6}
    result, _events = _shock(env)
    assert desk.judged["HDFCBANK"] == 2
    [diff] = result.diffs
    k = load_shrink()
    assert diff.after == calibrated(old.p_raw - 6, desk.p_bull, desk.p_bear, old.source_count + 1, k).p_yes
    assert count("SELECT COUNT(*) FROM guardrail_events WHERE kind = 'shock_jump'") == 1


def test_a_second_contradicting_item_writes_version_3(
    env: ShockEnv, desk: ShockDesk, monkeypatch: pytest.MonkeyPatch
) -> None:
    verdicts: list[TrustResult] = []
    real = trust_ladder.assess

    def remember(*args: Any, **kwargs: Any) -> TrustResult:
        verdicts.append(real(*args, **kwargs))
        return verdicts[-1]

    monkeypatch.setattr(steps, "assess", remember)
    desk.picks = ("HDFCBANK", "ICICIBANK")
    first, _ = _shock(env)
    assert first.outcome == "changed"
    with session() as conn:
        v2 = research_repo.get_research(conn, "HDFCBANK")
    assert v2 is not None

    monkeypatch.setattr(steps, "assess", lambda *a, **k: replace(verdicts[0], saved=False))
    desk.direction = "up"
    desk.judge_p = {t: f.p_raw + 10 for t, f in _current().items()}
    second, _ = _shock(env, ShockInput(text="RBI reverses course and cuts the repo rate by 50 bps to 5.50%."))
    assert second.outcome == "changed"
    hdfc = next(d for d in second.diffs if d.ticker == "HDFCBANK")
    assert hdfc.version == 3
    rows = _versions("HDFCBANK")
    assert [r["version"] for r in rows] == [1, 2, 3]
    assert rows[2]["reason"].startswith("RBI shock ")
    with session() as conn:
        v3 = research_repo.get_research(conn, "HDFCBANK")
    assert v3 is not None
    kept = {r.passage.id: r.label for r in v2.receipts}
    assert {r.passage.id: r.label for r in v3.receipts if r.passage.id in kept} == kept
    assert max(int(r.label[1:]) for r in v3.receipts) > max(int(r.label[1:]) for r in v2.receipts)
    assert len({t.id for t in v3.turns}) == len(v3.turns)


def test_four_stocks_finish_well_under_a_minute_with_model_latency(
    env: ShockEnv, desk: ShockDesk, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk.delay_s = 0.25
    monkeypatch.setattr(rethink, "COST_TICK_S", 0.05)
    started = time.monotonic()
    result, events = _shock(env)
    elapsed = time.monotonic() - started
    calls = result.cost.llm_calls
    assert result.outcome == "changed"
    assert len(result.diffs) == 4
    assert result.cost.seconds < 60
    assert elapsed < 0.6 * calls * desk.delay_s  # stocks run in parallel, not one after another
    assert sum(1 for e in events if e.event == "cost") >= 2  # live cost ticks, then the final one


def test_only_a_verified_item_is_rethought() -> None:
    ctx = cast(ShockContext, SimpleNamespace(verdict=None))
    with pytest.raises(RuntimeError, match="verified"):
        asyncio.run(rethink.rethink(ctx))


# ---------- pure helpers ----------


def test_candidates_come_from_code_and_only_known_stocks() -> None:
    known = {"TCS", "INFY", "HCLTECH", "WIPRO", "HDFCBANK", "SBIN", "ITC", "LT"}
    out = rethink.candidates(["TCS"], "TCS wins a deal", [("ITC", 6.0), ("LT", 2.0)], known)
    assert out[:4] == ["TCS", "INFY", "HCLTECH", "WIPRO"]
    assert out[-2:] == ["ITC", "LT"]
    rate = rethink.candidates([], "RBI raises the repo rate", [], set(known) | {"ICICIBANK", "MARUTI"})
    assert "HDFCBANK" in rate
    assert "MARUTI" in rate
    assert "TCS" not in rate
    assert rethink.candidates([], "crude oil jumps", [], {"RELIANCE", "TITAN"}) == ["RELIANCE", "TITAN"]
    many = {"HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK", "BAJFINANCE",
                        "BAJAJFINSV", "MARUTI", "M&M", "EICHERMOT", "HEROMOTOCO", "LT", "ADANIPORTS"}  # fmt: skip
    assert len(rethink.candidates([], "repo rate", [], many)) == rethink.MAX_CANDIDATES


def _pick(ticker: str, direction: str = "down", size: str = "medium") -> Pick:
    return Pick.model_validate({"ticker": ticker, "direction": direction, "size": size, "mechanism": "Rates."})


def test_choose_orders_named_then_holdings_then_size_and_drops_flat_unless_held() -> None:
    cands = ["TCS", "HDFCBANK", "ICICIBANK", "SBIN", "RELIANCE", "LT"]
    picks = [_pick("SBIN", size="large"), _pick("ICICIBANK"), _pick("HDFCBANK"), _pick("TCS", size="small"),
             _pick("RELIANCE", "flat"), _pick("LT", "flat"), _pick("ITC")]  # fmt: skip
    held = {"ICICIBANK": 7.5, "RELIANCE": 4.0}
    assert rethink.choose(picks, cands, ["TCS"], held) == ["TCS", "ICICIBANK", "RELIANCE", "SBIN"]
    assert rethink.choose(None, cands, [], {}) == cands[: rethink.MAX_STOCKS]
    assert rethink.choose([], cands, [], {}) == []


def test_shock_label() -> None:
    assert rethink.shock_label("policy", None, ["TCS"]) == "RBI"
    assert rethink.shock_label("macro", "https://www.rbi.org.in/x", []) == "RBI"
    assert rethink.shock_label("corporate", "https://example.com", ["TCS"]) == "TCS"
    assert rethink.shock_label(None, None, []) == "News"


def test_renumber_continues_after_the_old_claim_ids() -> None:
    claims = [
        Claim(id="c_01", agent="bull", text="a", support="opinion"),
        Claim(id="x", agent="bear", text="b", support="opinion"),
    ]
    turns = [Turn(id="t", agent="bull", round=2, text="a", claim_ids=["c_01", "x"])]
    new_claims, new_turns = rethink.renumber(claims, turns, 6)
    assert [c.id for c in new_claims] == ["c_07", "x"]
    assert new_turns[0].claim_ids == ["c_07", "x"]


def _receipt(pid: str, label: str, used: int = 1) -> Receipt:
    source = Source(
        id="src", kind="news", title="t", publisher="p", domain="d", published_at="2026-12-10",
        fetched_at="2026-12-10", trust="verified", trust_reason="r", sha256="0",
    )  # fmt: skip
    passage = Passage(id=pid, source_id="src", text="text", quote="text", quote_start=0, quote_end=4)
    return Receipt(label=label, chip="c", passage=passage, source=source, plain={"en": "e", "hi": "h"}, used_in=used)


def test_merge_receipts_keeps_old_labels_and_appends_the_new_one() -> None:
    old = [_receipt("p1", "S1", 2), _receipt("p2", "S2")]
    new = [_receipt("p2", "S2", 1), _receipt("p9", "S7", 1)]
    merged = rethink.merge_receipts(old, new, {"p9"})
    assert [(r.label, r.used_in, r.is_new) for r in merged] == [("S1", 2, None), ("S2", 2, None), ("S7", 1, True)]


def test_plural() -> None:
    assert rethink.plural(1, "stock", "stocks") == "1 stock"
    assert rethink.plural(3, "stock", "stocks") == "3 stocks"


def test_gather_all_raises_the_first_failure_itself() -> None:
    async def work(n: int) -> None:
        if n == 2:
            raise LLMUnavailable()
        await asyncio.sleep(0)

    with pytest.raises(LLMUnavailable):
        asyncio.run(rethink.gather_all([1, 2, 3], work))


def test_typing_events_have_the_contract_shape() -> None:
    event = rethink.TypingEvent(ticker="TCS", turn=rethink.TypingTurn(id="tcs_bull_2", agent="bull", round=2))
    assert json.loads(event.model_dump_json()) == {
        "ticker": "TCS",
        "state": "typing",
        "turn": {"id": "tcs_bull_2", "agent": "bull", "round": 2},
    }
