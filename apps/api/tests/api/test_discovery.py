"""app/api/__init__.py: routers are found by module, so a new area needs no registration."""

from __future__ import annotations

import pkgutil
import sys
import types

import pytest
from fastapi import APIRouter

from app.api import discover_routers, feed, forecasts, health, market, portfolio, prices, research, sources, sse

# Not an exact list: parallel issues each add a router module, and none should have to edit this test.
KNOWN = (feed, forecasts, health, market, portfolio, prices, research, sources)  # in module-name order


def test_discovers_every_router_in_module_order() -> None:
    found = discover_routers()
    positions = [found.index(m.router) for m in KNOWN]
    assert positions == sorted(positions)


def test_discovery_is_stable() -> None:
    assert discover_routers() == discover_routers()


def test_only_api_routers_are_collected() -> None:
    assert all(isinstance(r, APIRouter) for r in discover_routers())


def test_modules_without_a_router_are_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    """A helper module in app/api/ (no `router`) must not break or pollute discovery."""
    helper = types.ModuleType("app.api._helpers")
    monkeypatch.setitem(sys.modules, "app.api._helpers", helper)
    real = pkgutil.iter_modules

    def with_helper(path: list[str]) -> list[pkgutil.ModuleInfo]:
        found = list(real(path))
        return [*found, pkgutil.ModuleInfo(found[0].module_finder, "_helpers", False)]

    expected = discover_routers()
    monkeypatch.setattr(pkgutil, "iter_modules", with_helper)
    assert discover_routers() == expected


def test_sse_helper_module_has_no_router() -> None:
    """app/api/sse.py is a helper: it must stay out of the router list."""
    assert not hasattr(sse, "router")
    assert all(r is not getattr(sse, "router", None) for r in discover_routers())


def test_new_router_module_is_live_without_editing_main(monkeypatch: pytest.MonkeyPatch) -> None:
    """Dropping `app/api/foo.py` with a `router` is enough: create_app() serves it with no other edit."""
    from fastapi.testclient import TestClient

    from app.main import create_app

    router = APIRouter()

    @router.get("/api/foo")
    def ping() -> dict[str, str]:
        return {"foo": "ok"}

    foo = types.ModuleType("app.api.foo")
    foo.__dict__["router"] = router
    monkeypatch.setitem(sys.modules, "app.api.foo", foo)
    real = pkgutil.iter_modules

    def with_foo(path: list[str]) -> list[pkgutil.ModuleInfo]:
        found = list(real(path))
        return [*found, pkgutil.ModuleInfo(found[0].module_finder, "foo", False)]

    monkeypatch.setattr(pkgutil, "iter_modules", with_foo)
    with TestClient(create_app()) as c:
        assert c.get("/api/foo").json() == {"foo": "ok"}
