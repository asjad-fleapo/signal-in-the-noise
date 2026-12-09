"""app/api/__init__.py: routers are found by module, so a new area needs no registration."""

from __future__ import annotations

import pkgutil
import sys
import types

import pytest
from fastapi import APIRouter

from app.api import discover_routers, health, market, prices


def test_discovers_every_router_in_module_order() -> None:
    assert discover_routers() == [health.router, market.router, prices.router]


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

    monkeypatch.setattr(pkgutil, "iter_modules", with_helper)
    assert discover_routers() == [health.router, market.router, prices.router]
