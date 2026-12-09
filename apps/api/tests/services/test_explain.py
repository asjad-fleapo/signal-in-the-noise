"""The explain service on the seeded demo DB: caching by version, the Hindi 202 flow, errors and fallbacks."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest

from app.agents.explainer import Draft
from app.core.errors import ApiError
from app.domain.models import Explain, ForecastPrev, Lang
from app.explain import cache, glossary, speech
from app.llm import LLMUnavailable
from app.services import explain as service
from app.store.db import session
from tests.fakes import FakeProvider, Raise
from tests.fixtures.explain import EN_PARAGRAPHS, HI_PARAGRAPHS, en_out, script_hindi
from tests.fixtures.readapi import current_forecast, doc, revise, seed, store


@pytest.fixture(autouse=True)
def seeded() -> Iterator[None]:
    cache.jobs.reset()
    seed()
    yield
    cache.jobs.reset()


def get(lang: Lang = "en", ticker: str = "HDFCBANK") -> Explain:
    return asyncio.run(service.get_explain(ticker, lang))


def hindi_after_job(ticker: str = "HDFCBANK") -> tuple[ApiError, Explain]:
    """The first Hindi request (202), then the card once the background job has stored it."""

    async def flow() -> tuple[ApiError, Explain]:
        with pytest.raises(ApiError) as pending:
            await service.get_explain(ticker, "hi")
        await cache.jobs.drain()
        return pending.value, await service.get_explain(ticker, "hi")

    return asyncio.run(flow())


def test_english_card_is_written_once_then_served_from_the_store(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    card = get()
    p = current_forecast("HDFCBANK").p_yes
    assert (card.ticker, card.lang, card.forecast_id, card.version, card.p_yes) == ("HDFCBANK", "en", "F-0041", 1, p)
    assert card.paragraphs == EN_PARAGRAPHS
    assert f"a {100 - p} in 100 chance it doesn't" in card.opposite_line
    assert card.paragraph_receipts == [["S1", "S2"], ["S6"]]
    assert card.speech_lang == "en-IN"
    assert card.reviewed
    assert card.speech_text.endswith(speech.SPOKEN_GUARDRAIL["en"])
    assert card.glossary == glossary.entries(glossary.keys_for(card.glossary, "en"), "en")
    assert card.glossary[0].term == "NPA"
    calls = len(fake_llm.requests)
    assert get() == card
    assert len(fake_llm.requests) == calls  # served from the store, no model call


def test_unknown_ticker_and_unfinished_stocks(fake_llm: FakeProvider) -> None:
    with pytest.raises(ApiError) as unknown:
        get(ticker="NOPE")
    assert (unknown.value.status, unknown.value.code) == (404, "unknown_ticker")
    with pytest.raises(ApiError) as missing:
        get(ticker="TCS")  # in the universe, but the seed wrote no research for it
    assert (missing.value.status, missing.value.code) == (404, "no_run_yet")
    store(doc("TCS", forecast=current_forecast("TCS")))  # a document without a verdict yet
    with pytest.raises(ApiError) as no_verdict:
        get(ticker="TCS")
    assert no_verdict.value.code == "no_run_yet"
    assert fake_llm.requests == []


def test_hindi_is_pending_then_reviewed(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    script_hindi(fake_llm)
    pending, card = hindi_after_job()
    assert (pending.status, pending.code) == (202, "explain_pending")
    assert card.lang == "hi"
    assert card.speech_lang == "hi-IN"
    assert card.reviewed
    assert card.paragraphs == HI_PARAGRAPHS
    assert "यानी 100 में" in card.opposite_line
    assert card.glossary[0].meaning == glossary.BY_KEY["npa"].meaning["hi"]
    assert card.paragraph_receipts == [["S1", "S2"], ["S6"]]
    assert card.speech_text.endswith(speech.SPOKEN_GUARDRAIL["hi"])


def test_hindi_is_translated_from_the_stored_english_card(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    english = get()
    script_hindi(fake_llm)
    hindi_after_job()
    assert len(fake_llm.calls_for("explainer")) == 1
    assert english.paragraphs[0] in fake_llm.calls_for("explainer_hi")[0].messages[0].content


def test_a_failed_hindi_job_reports_once_then_retries(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    fake_llm.script("explainer_hi", Raise(LLMUnavailable()))
    hindi_after_job_error = asyncio.run(_two_hindi_requests())
    assert (hindi_after_job_error.status, hindi_after_job_error.code) == (503, "llm_unavailable")
    script_hindi(fake_llm)
    pending, card = hindi_after_job()
    assert pending.code == "explain_pending"
    assert card.reviewed


async def _two_hindi_requests() -> ApiError:
    with pytest.raises(ApiError):
        await service.get_explain("HDFCBANK", "hi")
    await cache.jobs.drain()
    with pytest.raises(ApiError) as failed:
        await service.get_explain("HDFCBANK", "hi")
    return failed.value


def test_a_new_version_never_gets_the_old_card(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    old = get()
    revise("HDFCBANK", p_raw=80)
    new_p = current_forecast("HDFCBANK").p_yes
    assert new_p != old.p_yes
    card = get()  # the model reply comes from llm_cache: the prompt holds no chance
    assert (card.version, card.p_yes) == (2, new_p)
    assert card.paragraphs[0].startswith(f"Update: the chance moved from {old.p_yes} to {new_p} in 100. ")
    assert f"a {100 - new_p} in 100 chance it doesn't" in card.opposite_line
    script_hindi(fake_llm)
    _, hindi = hindi_after_job()
    assert hindi.version == 2
    assert hindi.paragraphs[0].startswith(f"अपडेट: संभावना 100 में {old.p_yes} से बदलकर {new_p}")
    assert hindi.reviewed  # the update sentence is not part of the translated text
    with session() as conn:
        assert cache.get(conn, cache.key_for("F-0041", 1, "en")) == old


def test_unreachable_model_serves_a_template_that_is_not_stored(fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", Raise(LLMUnavailable()), en_out())
    fallback = get()
    assert fallback.paragraphs[0].startswith("HDFC Bank: our AI team sees this:")
    assert get().paragraphs == EN_PARAGRAPHS


def test_draft_of_takes_the_update_sentence_off() -> None:
    forecast = current_forecast("HDFCBANK").model_copy(
        update={"p_yes": 60, "prev": ForecastPrev(p_yes=50, band=(40, 60), version=1, committed_at="x")}
    )
    draft = service.draft_of(
        service.build_card(forecast, Draft(["First.", "Second."], [["S1"], []], ["npa"]), "en"), forecast
    )
    assert draft.paragraphs == ["First.", "Second."]
    assert draft.receipts == [["S1"], []]
    assert draft.glossary_keys == ["npa"]


def test_build_card_runs_the_copy_filter(fake_llm: FakeProvider) -> None:
    forecast = current_forecast("HDFCBANK")
    draft = Draft(["Profit rose. This is a sure-shot winner.", "A risk."], [[], []], [])
    card = service.build_card(forecast, draft, "en")
    assert "sure-shot" not in card.paragraphs[0]
    assert card.paragraphs[0] == "Profit rose."


def test_a_document_for_another_forecast_keeps_its_own_numbers() -> None:
    other = current_forecast("HDFCBANK").model_copy(update={"id": "F-9999", "p_yes": 40})
    with session() as conn:
        assert service._current_forecast(conn, "HDFCBANK", other) is other
        assert service._current_forecast(conn, "HDFCBANK", None) is None
