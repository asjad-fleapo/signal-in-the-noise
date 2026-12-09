"""GET /api/explain/{ticker}?lang=en|hi through the app: contract shape, 202 explain_pending, errors."""

from __future__ import annotations

import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.explain import cache
from tests.fakes import FakeProvider
from tests.fixtures.explain import en_out, script_hindi
from tests.fixtures.readapi import seed

POLL_S = 0.02
POLL_LIMIT = 250  # 5 s at most


@pytest.fixture(autouse=True)
def seeded() -> Iterator[None]:
    cache.jobs.reset()
    seed()
    yield
    cache.jobs.reset()


def test_english_card_matches_the_contract(client: TestClient, fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    res = client.get("/api/explain/HDFCBANK")
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {
        "ticker", "lang", "p_yes", "forecast_id", "version", "paragraphs", "opposite_line",
        "glossary", "speech_text", "speech_lang", "reviewed", "paragraph_receipts",
    }  # fmt: skip
    assert body["lang"] == "en"
    assert body["speech_lang"] == "en-IN"
    assert f"{100 - body['p_yes']} in 100" in body["opposite_line"]


def test_hindi_answers_202_until_the_job_has_stored_it(client: TestClient, fake_llm: FakeProvider) -> None:
    fake_llm.script("explainer", en_out())
    script_hindi(fake_llm)
    first = client.get("/api/explain/HDFCBANK", params={"lang": "hi"})
    assert first.status_code == 202
    assert first.json()["code"] == "explain_pending"
    for _ in range(POLL_LIMIT):
        res = client.get("/api/explain/HDFCBANK", params={"lang": "hi"})
        if res.status_code != 202:
            break
        time.sleep(POLL_S)
    assert res.status_code == 200
    assert res.json()["lang"] == "hi"
    assert res.json()["speech_lang"] == "hi-IN"
    assert res.json()["reviewed"] is True


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/api/explain/NOPE", 404, "unknown_ticker"),
        ("/api/explain/hdfcbank", 404, "unknown_ticker"),
        ("/api/explain/TCS", 404, "no_run_yet"),
    ],
)
def test_errors_use_contract_codes(client: TestClient, path: str, status: int, code: str) -> None:
    res = client.get(path)
    assert res.status_code == status
    assert res.json()["code"] == code


@pytest.mark.parametrize("query", [{"lang": "fr"}, {"lang": ""}])
def test_bad_language_is_rejected(client: TestClient, query: dict[str, str]) -> None:
    assert client.get("/api/explain/HDFCBANK", params=query).status_code == 422


def test_overlong_ticker_is_rejected(client: TestClient) -> None:
    assert client.get("/api/explain/" + "A" * 21).status_code == 422
