"""app/core/errors.py: ApiError and its handler."""

from __future__ import annotations

import asyncio
import json

import pytest
from starlette.requests import Request

from app.core.errors import ApiError, api_error_handler

REQUEST = Request({"type": "http", "method": "GET", "path": "/", "headers": []})


def test_api_error_carries_status_code_and_detail() -> None:
    err = ApiError(404, "no_run_yet", "No run has finished yet.")
    assert (err.status, err.code, err.detail) == (404, "no_run_yet", "No run has finished yet.")
    assert str(err) == "No run has finished yet."


def test_handler_renders_contract_body() -> None:
    res = asyncio.run(api_error_handler(REQUEST, ApiError(502, "price_fetch_failed", "Prices are down.")))
    assert res.status_code == 502
    assert json.loads(bytes(res.body)) == {"detail": "Prices are down.", "code": "price_fetch_failed"}


def test_handler_reraises_other_exceptions() -> None:
    with pytest.raises(ValueError, match="not ours"):
        asyncio.run(api_error_handler(REQUEST, ValueError("not ours")))
