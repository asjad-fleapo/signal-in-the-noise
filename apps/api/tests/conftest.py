"""Shared fixtures: a throwaway SQLite file per test, fresh settings, no network, fresh in-memory state.

No test reaches the network or a real model: yfinance, httpx transports and both provider SDK clients
are blocked. Tests that need the model use `fake_llm` (see tests/fakes.py).
Area-specific fixtures belong in the area's own test module or tests/fixtures/<area>/, not here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import anthropic
import httpx
import httpx2
import openai
import pytest
import yfinance
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.data import source_status
from app.llm.providers import set_provider
from app.main import create_app
from app.services import market as market_service
from app.store.db import init_db
from tests.fakes import FakeProvider


@pytest.fixture(autouse=True)
def no_real_model_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    """Blank every model key, so a developer's real apps/api/.env (loaded by app.main) never reaches a test.

    Tests that need a key set their own with monkeypatch after this runs.
    """
    for key_env in ("MESH_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(key_env, "")


@pytest.fixture(autouse=True)
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Point DB_PATH at a fresh file, re-read settings, and create the schema."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    get_settings.cache_clear()
    init_db()
    yield path
    get_settings.cache_clear()


@pytest.fixture
def set_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., None]]:
    """Set (str) or unset (None) environment variables, then re-read settings."""

    def apply(**values: str | None) -> None:
        for name, value in values.items():
            if value is None:
                monkeypatch.delenv(name, raising=False)
            else:
                monkeypatch.setenv(name, value)
        get_settings.cache_clear()

    yield apply
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if a test reaches yfinance, a real HTTP transport or a real provider SDK client.

    Starlette's TestClient uses its own in-process transport, so it is unaffected.
    """

    def blocker(what: str) -> Callable[..., None]:
        def blocked(*_args: object, **_kwargs: object) -> None:
            raise AssertionError(f"{what} in a test: mock it (see tests/fakes.py for the LLM)")

        return blocked

    monkeypatch.setattr(yfinance, "Ticker", blocker("network call to yfinance"))
    for module in (httpx, httpx2):
        monkeypatch.setattr(module.HTTPTransport, "handle_request", blocker("real HTTP request"))
        monkeypatch.setattr(module.AsyncHTTPTransport, "handle_async_request", blocker("real HTTP request"))
    for sdk, client in (
        (anthropic, "Anthropic"),
        (anthropic, "AsyncAnthropic"),
        (openai, "OpenAI"),
        (openai, "AsyncOpenAI"),
    ):
        monkeypatch.setattr(sdk, client, blocker(f"real {sdk.__name__}.{client} client"))


@pytest.fixture(autouse=True)
def fresh_llm_and_sources() -> Iterator[None]:
    """No provider override or data-source status leaks between tests."""
    set_provider(None)
    source_status.reset()
    yield
    set_provider(None)
    source_status.reset()


@pytest.fixture
def fake_llm() -> Iterator[FakeProvider]:
    """Route every `app.llm.call` to a scripted FakeProvider for this test."""
    fake = FakeProvider()
    set_provider(fake)
    yield fake
    set_provider(None)


@pytest.fixture(autouse=True)
def fresh_market_cache() -> Iterator[None]:
    market_service.reset_cache()
    yield
    market_service.reset_cache()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A freshly built app with its lifespan run (init_db on the temp file)."""
    with TestClient(create_app()) as c:
        yield c
