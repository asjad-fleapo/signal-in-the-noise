"""app/main.py: app wiring (lifespan, disclaimer header, CORS, contract error shape)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import DEFAULT_CORS_ORIGINS, Settings, get_settings
from app.core.errors import ApiError
from app.main import DISCLAIMER, app, create_app


def test_module_app_is_built_for_uvicorn() -> None:
    """render.yaml starts `uvicorn app.main:app`: the module must expose a ready app with every route."""
    assert {"/health", "/prices/{ticker}", "/api/market"} <= set(app.openapi()["paths"])


def test_lifespan_creates_the_database(tmp_path: Path, set_env: Callable[..., None]) -> None:
    db = tmp_path / "fresh" / "dost.db"
    set_env(DB_PATH=str(db))
    assert not db.exists()
    with TestClient(create_app()):
        pass
    with sqlite3.connect(db) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert "forecast_versions" in tables


def test_disclaimer_header_on_every_response(client: TestClient) -> None:
    assert client.get("/health").headers["X-Disclaimer"] == DISCLAIMER
    not_found = client.get("/nope")
    assert not_found.status_code == 404
    assert not_found.headers["X-Disclaimer"] == DISCLAIMER


def test_cors_allows_dev_origin(client: TestClient) -> None:
    res = client.get("/health", headers={"Origin": DEFAULT_CORS_ORIGINS})
    assert res.headers["access-control-allow-origin"] == DEFAULT_CORS_ORIGINS
    assert "X-Disclaimer" in res.headers["access-control-expose-headers"]


def test_cors_rejects_unknown_origin(client: TestClient) -> None:
    res = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in res.headers


def test_cors_uses_configured_origins() -> None:
    settings = Settings.from_env({"CORS_ORIGINS": "https://dost.example"})
    with TestClient(create_app(settings)) as c:
        allowed = c.get("/health", headers={"Origin": "https://dost.example"})
        dev = c.get("/health", headers={"Origin": DEFAULT_CORS_ORIGINS})
    assert allowed.headers["access-control-allow-origin"] == "https://dost.example"
    assert "access-control-allow-origin" not in dev.headers


def test_cors_preflight_is_answered(client: TestClient) -> None:
    res = client.options(
        "/api/market",
        headers={"Origin": DEFAULT_CORS_ORIGINS, "Access-Control-Request-Method": "GET"},
    )
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == DEFAULT_CORS_ORIGINS


def test_api_error_renders_in_contract_shape() -> None:
    test_app = create_app(get_settings())

    @test_app.get("/_test/error")
    def boom() -> None:
        raise ApiError(418, "teapot", "I am a teapot.")

    with TestClient(test_app) as c:
        res = c.get("/_test/error")
    assert res.status_code == 418
    assert res.json() == {"detail": "I am a teapot.", "code": "teapot"}
    assert res.headers["X-Disclaimer"] == DISCLAIMER


def test_unexpected_errors_are_not_reported_as_contract_errors() -> None:
    """Only ApiError gets the {detail, code} shape; a bug stays a plain 500 without internals."""
    test_app = create_app(get_settings())

    @test_app.get("/_test/bug")
    def bug() -> None:
        raise ValueError("secret internals")

    with TestClient(test_app, raise_server_exceptions=False) as c:
        res = c.get("/_test/bug")
    assert res.status_code == 500
    assert "secret internals" not in res.text


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_openapi_docs_are_served(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 200
