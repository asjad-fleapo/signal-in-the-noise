"""Shared fixtures: a throwaway SQLite file per test, no network, a fresh market cache.

Add fixtures here as later phases add routers (runs, feed, shock, portfolio).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import yfinance
from fastapi.testclient import TestClient

from routers import market as market_router
from store.db import init_db


@pytest.fixture(autouse=True)
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point DB_PATH at a fresh file and create the schema."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    init_db()
    return path


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if any test reaches yfinance without mocking it."""

    def blocked(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network call to yfinance in a test: mock it")

    monkeypatch.setattr(yfinance, "Ticker", blocked)


@pytest.fixture(autouse=True)
def fresh_market_cache() -> Iterator[None]:
    market_router.reset_cache()
    yield
    market_router.reset_cache()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """App client with the lifespan run (init_db on the temp file)."""
    from main import app

    with TestClient(app) as c:
        yield c
