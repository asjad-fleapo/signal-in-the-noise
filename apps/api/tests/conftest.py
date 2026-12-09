"""Shared fixtures: a throwaway SQLite file per test, fresh settings, no network, a fresh market cache.

Add fixtures here as later phases add routers (runs, feed, shock, portfolio).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import yfinance
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app
from app.services import market as market_service
from app.store.db import init_db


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
    """Fail loudly if any test reaches yfinance without mocking it."""

    def blocked(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network call to yfinance in a test: mock it")

    monkeypatch.setattr(yfinance, "Ticker", blocked)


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
