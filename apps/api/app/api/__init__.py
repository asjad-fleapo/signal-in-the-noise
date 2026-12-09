"""HTTP routers. Each module owns one slice of the contract (design/dost/api-contract.md).

Routers stay thin: validate input, call a service, return a model from `app.domain.models`.
To add an area, create `app/api/<area>.py` with a `router` and list it in `ROUTERS`.
"""

from fastapi import APIRouter

from app.api import health, market, prices

ROUTERS: tuple[APIRouter, ...] = (health.router, prices.router, market.router)
