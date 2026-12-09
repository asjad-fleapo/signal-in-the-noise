"""HTTP routers. Each module owns one slice of the contract (design/dost/api-contract.md).

Routers stay thin: validate input, call a service, return a model from `app.domain.models`.
To add an area, create `app/api/<area>.py` exposing `router = APIRouter(...)`: `discover_routers()`
picks it up, so no shared file needs editing and parallel work does not collide.
"""

import importlib
import pkgutil

from fastapi import APIRouter


def discover_routers() -> list[APIRouter]:
    """Every `router` defined by a module in this package, in module-name order (stable across runs)."""
    routers: list[APIRouter] = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        module = importlib.import_module(f"{__name__}.{info.name}")
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            routers.append(router)
    return routers
