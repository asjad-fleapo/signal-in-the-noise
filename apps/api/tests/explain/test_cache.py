"""Explain-card storage keys and the background job registry."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest

from app.core.errors import ApiError
from app.domain.models import Explain
from app.explain import cache
from app.llm import StageFailed
from app.store.db import session


@pytest.fixture(autouse=True)
def fresh_jobs() -> Iterator[None]:
    cache.jobs.reset()
    yield
    cache.jobs.reset()


def card(version: int = 1) -> Explain:
    return Explain(
        ticker="HDFCBANK",
        lang="en",
        p_yes=56,
        forecast_id="F-0041",
        version=version,
        paragraphs=["One.", "Two."],
        opposite_line="Opposite.",
        glossary=[],
        speech_text="One. Two.",
        speech_lang="en-IN",
        reviewed=True,
    )


def test_keys_are_hashed_and_differ_by_version_and_language() -> None:
    k1 = cache.key_for("F-0041", 1, "en")
    assert k1.startswith(cache.KEY_PREFIX)
    assert len(k1) == len(cache.KEY_PREFIX) + 64
    assert "F-0041" not in k1
    assert k1 == cache.key_for("F-0041", 1, "en")
    assert len({k1, cache.key_for("F-0041", 2, "en"), cache.key_for("F-0041", 1, "hi")}) == 3


def test_put_then_get_round_trips_and_replaces() -> None:
    key = cache.key_for("F-0041", 1, "en")
    with session() as conn:
        assert cache.get(conn, key) is None
        cache.put(conn, key, card())
        cache.put(conn, key, card().model_copy(update={"p_yes": 57}))
    with session() as conn:
        stored = cache.get(conn, key)
    assert stored is not None
    assert stored.p_yes == 57


def test_a_value_that_no_longer_fits_the_model_reads_as_missing() -> None:
    with session() as conn:
        conn.execute("INSERT INTO kv (key, value) VALUES ('explain:x', '{\"ticker\": 1}')")
        assert cache.get(conn, "explain:x") is None


def test_start_runs_once_per_key_and_drains() -> None:
    calls: list[str] = []

    async def flow() -> None:
        gate = asyncio.Event()

        async def work() -> None:
            calls.append("run")
            await gate.wait()

        first = cache.jobs.start("k", work)
        assert cache.jobs.start("k", work) is first
        assert cache.jobs.running("k")
        await asyncio.sleep(0)
        gate.set()
        await cache.jobs.drain()
        assert not cache.jobs.running("k")

    asyncio.run(flow())
    assert calls == ["run"]
    assert cache.jobs.take_error("k") is None


@pytest.mark.parametrize(
    ("exc", "status", "code"),
    [
        (ApiError(504, "llm_timeout", "slow"), 504, "llm_timeout"),
        (StageFailed("explainer_hi", "bad"), 503, "llm_unavailable"),
    ],
)
def test_a_failed_job_leaves_its_error_once(exc: Exception, status: int, code: str) -> None:
    async def work() -> None:
        raise exc

    async def flow() -> None:
        cache.jobs.start("k", work)
        await cache.jobs.drain()

    asyncio.run(flow())
    error = cache.jobs.take_error("k")
    assert error is not None
    assert (error.status, error.code) == (status, code)
    assert cache.jobs.take_error("k") is None


def test_reset_cancels_running_jobs() -> None:
    async def flow() -> None:
        async def work() -> None:
            await asyncio.sleep(10)

        task = cache.jobs.start("k", work)
        await asyncio.sleep(0)
        cache.jobs.reset()
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled() or task.done()
        assert not cache.jobs.running("k")

    asyncio.run(flow())
