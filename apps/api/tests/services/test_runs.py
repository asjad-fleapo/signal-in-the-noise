"""The runs service: start, one-transaction commit, re-runs, failures, reads, and SSE during a run."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Iterator, Sequence

import pytest

from app.agents import orchestrator as orch
from app.agents import pack as packs
from app.agents.orchestrator import Recorder, RunOutcome, StockResult
from app.api.sse import HEARTBEAT_FRAME, sse_frames
from app.core.errors import ApiError
from app.core.events import bus
from app.data import universe
from app.llm import LLMUnavailable
from app.llm.providers import set_provider
from app.services import portfolio as portfolio_service
from app.services import runs
from app.store import research_repo
from app.store.db import session
from tests.fixtures.runs.desk import DeskFake, go_offline


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    go_offline(monkeypatch)
    yield
    runs.reset()


@pytest.fixture
def desk() -> Iterator[DeskFake]:
    fake = DeskFake()
    set_provider(fake)
    yield fake
    set_provider(None)


def run(tickers: Sequence[str] | None) -> int:
    async def go() -> int:
        run_id = await runs.start_run(tickers)
        await runs.wait(run_id)
        return run_id

    return asyncio.run(go())


def rows(sql: str, *args: object) -> list[tuple[object, ...]]:
    with session() as conn:
        return [tuple(r) for r in conn.execute(sql, args).fetchall()]


def test_a_run_commits_rows_research_and_status_together(desk: DeskFake) -> None:
    run_id = run(["HDFCBANK", "TCS", "ITC"])
    ledger = rows("SELECT ticker, version, committed_at, run_id FROM forecast_versions ORDER BY ticker")
    assert [r[0] for r in ledger] == ["HDFCBANK", "ITC", "TCS"]
    assert {r[1] for r in ledger} == {1}
    assert len({r[2] for r in ledger}) == 1
    assert {r[3] for r in ledger} == {run_id}
    assert rows("SELECT COUNT(*) FROM research WHERE run_id = ?", run_id) == [(3,)]
    got = runs.get_run(run_id)
    assert (got.status, got.stocks_done, got.stocks_total) == ("done", 3, 3)
    assert got.committed_at is not None
    assert got.committed_at == ledger[0][2]
    assert got.cost.llm_calls > 0
    assert got.cost.llm_calls == sum(s.calls for s in got.stages or [])
    assert got.log
    assert got.log[-1].text.startswith("Saved 3 forecasts")
    assert got.model.model
    assert got.data_sources[0].startswith("NSE prices")
    with session() as conn:
        doc = research_repo.get_research(conn, "TCS")
    assert doc is not None
    assert doc.forecast is not None
    assert doc.verdict is not None
    assert doc.status == "ready"
    assert doc.claims
    assert doc.receipts
    assert doc.verdict.suggested_weight_reason
    assert rows("SELECT COUNT(*) FROM equity") != [(0,)]  # the paper book was opened from this run
    events = [e.event for e in bus.history(str(run_id))]
    assert events[-2:] == ["cost", "done"]
    assert bus.is_closed(str(run_id))
    assert runs.latest_run().id == run_id
    assert runs.active_run() is None


def test_a_failure_while_committing_writes_nothing(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_a: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(research_repo, "put_research", broken)
    run_id = run(["HDFCBANK", "TCS"])
    assert rows("SELECT COUNT(*) FROM forecast_versions") == [(0,)]
    assert rows("SELECT COUNT(*) FROM research") == [(0,)]
    got = runs.get_run(run_id)
    assert got.status == "failed"
    assert got.committed_at is None
    assert bus.history(str(run_id))[-1].data == {"run_id": run_id, "status": "failed"}
    with pytest.raises(ApiError) as caught:
        runs.latest_run()
    assert caught.value.code == "no_run_yet"


def test_provider_down_fails_with_no_rows(desk: DeskFake) -> None:
    tickers = ["HDFCBANK", "TCS", "ITC"]
    desk.fail = {t: LLMUnavailable() for t in tickers}
    run_id = run(tickers)
    assert runs.get_run(run_id).status == "failed"
    assert rows("SELECT COUNT(*) FROM forecast_versions") == [(0,)]


def test_retry_one_ticker_adds_a_version_to_its_forecast(desk: DeskFake) -> None:
    first = run(["HDFCBANK", "ITC"])
    desk.p_raw = 70
    again = run(["ITC"])
    versions = rows(
        "SELECT forecast_id, version, run_id, reason FROM forecast_versions WHERE ticker = 'ITC' ORDER BY version"
    )
    assert [(v[1], v[2]) for v in versions] == [(1, first), (2, again)]
    assert str(versions[1][3]).startswith("Re-run ")
    assert rows("SELECT COUNT(*) FROM forecast_versions WHERE ticker = 'HDFCBANK'") == [(1,)]
    with session() as conn:
        doc = research_repo.get_research(conn, "ITC")
    assert doc is not None
    assert doc.forecast is not None
    assert doc.forecast.version == 2
    assert doc.run_id == again
    assert runs.get_run(again).stocks_total == 1


def test_a_ticker_run_before_any_run_writes_version_one(desk: DeskFake) -> None:
    run_id = run(["ITC"])
    assert rows("SELECT ticker, version, run_id FROM forecast_versions") == [("ITC", 1, run_id)]


def test_a_second_start_while_running_is_refused() -> None:
    runs._state.active = 99
    with pytest.raises(runs.RunInProgressError) as caught:
        asyncio.run(runs.start_run(None))
    assert (caught.value.status, caught.value.code) == (409, "run_in_progress")


def test_book_rebuild_failure_is_not_fatal(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_run: int) -> list[object]:
        raise RuntimeError("no prices")

    monkeypatch.setattr(portfolio_service, "rebuild_after_run", broken)
    assert runs.get_run(run(["TCS"])).status == "done"


def test_forty_stocks_commit_forty_rows_with_one_timestamp(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    async def trivial(run_id: int, pack: packs.StockPack, rec: Recorder) -> StockResult:
        return StockResult(pack.ticker, "ok", p_raw=55 + universe.TICKERS.index(pack.ticker) % 10, p_bull=60, p_bear=50)

    def tiny_pack(ticker: str, _card: object, _fetchers: object) -> packs.StockPack:
        return packs.StockPack(ticker, (), ())

    monkeypatch.setattr(orch, "run_stock", trivial)
    monkeypatch.setattr(packs, "build_pack", tiny_pack)
    run_id = run(None)
    assert rows("SELECT COUNT(*), COUNT(DISTINCT committed_at) FROM forecast_versions WHERE run_id = ?", run_id) == [
        (40, 1)
    ]
    assert rows("SELECT COUNT(*) FROM research WHERE run_id = ?", run_id) == [(40,)]
    got = runs.get_run(run_id)
    assert (got.status, got.stocks_done, got.stocks_total) == ("done", 40, 40)
    assert rows("SELECT COUNT(*) FROM positions") != [(0,)]
    assert rows("SELECT forecast_id FROM forecast_versions WHERE ticker = 'HDFCBANK'") == [
        (f"F-{run_id * 40 + 1:04d}",)
    ]


def test_skipped_and_error_stocks_get_failed_research_with_a_fallback_verdict() -> None:
    outcome = RunOutcome(
        status="partial",
        results=[
            StockResult("TCS", "skipped", note=orch.SKIPPED_TEXT),
            StockResult("ITC", "error", note=orch.ERROR_TEXT),
        ],
        prices=packs.warm_prices(["TCS", "ITC"]),
        budget_stopped=True,
        data_sources=["x"],
    )
    with session() as conn:
        conn.execute("INSERT INTO runs (id, kind, status, started_at) VALUES (5, 'full', 'running', 'x')")
    runs.commit_run(5, outcome, Recorder(5, lambda *_: None), rerun=False)
    with session() as conn:
        doc = research_repo.get_research(conn, "TCS")
    assert doc is not None
    assert doc.status == "failed"
    assert doc.verdict is not None
    assert doc.verdict.text == orch.SKIPPED_TEXT
    assert doc.forecast is not None
    assert doc.forecast.p_yes == 50
    assert doc.forecast.band == (42, 57)
    got = runs.get_run(5)
    assert (got.status, got.stocks_done) == ("partial", 1)


def test_reads(desk: DeskFake) -> None:
    with pytest.raises(ApiError) as missing:
        runs.get_run(404)
    assert missing.value.code == "unknown_run"
    first, second = run(["TCS"]), run(["ITC"])
    assert [r.id for r in runs.list_runs(10)] == [second, first]
    assert [r.id for r in runs.list_runs(1)] == [second]
    assert runs.list_runs(1)[0].stages is None


def test_events_key_replays_done_for_a_run_this_process_never_saw(desk: DeskFake) -> None:
    with session() as conn:
        conn.execute("INSERT INTO runs (id, kind, status, started_at) VALUES (7, 'full', 'done', 'x')")
    key = runs.events_key(7)
    assert [e.event for e in bus.history(key)] == ["done"]
    assert bus.is_closed(key)
    bus.forget(key)


def test_a_live_run_reads_from_its_recorder(desk: DeskFake) -> None:
    async def go() -> tuple[int, int, int]:
        desk.hooks.append(lambda _r: time.sleep(0.01))
        run_id = await runs.start_run(["TCS"])
        await asyncio.sleep(0.05)
        live = await asyncio.to_thread(runs.get_run, run_id)
        await runs.wait(run_id)
        return run_id, len(live.log or []), live.stocks_total

    run_id, log_lines, total = asyncio.run(go())
    assert log_lines >= 1
    assert total == 1


def test_sse_heartbeat_keeps_flowing_while_blocking_work_runs(desk: DeskFake, monkeypatch: pytest.MonkeyPatch) -> None:
    window: dict[str, float] = {}
    real = packs.warm_prices

    def slow_prices(tickers: Sequence[str]) -> packs.PriceBook:
        window["start"] = time.monotonic()
        time.sleep(0.4)  # blocking, like yfinance: must run in a thread
        window["end"] = time.monotonic()
        return real(tickers)

    monkeypatch.setattr(packs, "warm_prices", slow_prices)

    async def go() -> list[tuple[float, str]]:
        run_id = await runs.start_run(["TCS"])
        frames: list[tuple[float, str]] = []
        async for frame in sse_frames(str(run_id), heartbeat_s=0.05):
            frames.append((time.monotonic(), frame))
        await runs.wait(run_id)
        return frames

    frames = asyncio.run(go())
    beats = [at for at, f in frames if f == HEARTBEAT_FRAME and window["start"] <= at <= window["end"]]
    assert len(beats) >= 3
    assert frames[-1][1].startswith("event: done")
    assert json.loads(frames[-1][1].split("data: ", 1)[1])["status"] == "done"
