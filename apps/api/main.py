"""FastAPI entrypoint for the research desk API.

Wires the routers, the contract error handler, CORS and the disclaimer header.
Settings come from the environment (see .env.example); a local .env is loaded first.
"""

import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from data.prices import Close, recent_closes
from errors import ApiError, api_error_handler
from llm import get_llm_config
from routers import market
from store.db import init_db

load_dotenv()

DEFAULT_CORS_ORIGINS = "http://localhost:5173"
DISCLAIMER = "education-not-advice; paper-trades-only"


def parse_cors_origins(raw: str | None) -> list[str]:
    """Split a comma-separated CORS_ORIGINS value, dropping blanks. Unset means the Vite dev origin."""
    value = DEFAULT_CORS_ORIGINS if raw is None else raw
    return [o.strip() for o in value.split(",") if o.strip()]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="Signal in the Noise API", lifespan=lifespan)
app.add_exception_handler(ApiError, api_error_handler)


@app.middleware("http")
async def disclaimer_header(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Every response says it is education, not advice."""
    response = await call_next(request)
    response.headers["X-Disclaimer"] = DISCLAIMER
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(os.getenv("CORS_ORIGINS")),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Disclaimer"],
)

app.include_router(market.router)


@app.get("/health")
def health() -> dict[str, object]:
    """Liveness plus which LLM is configured (never the key itself)."""
    llm = get_llm_config()
    return {
        "status": "ok",
        "paper_only": True,
        "llm": {"provider": llm.provider, "model": llm.model, "api_key_set": llm.api_key_set},
    }


@app.get("/prices/{ticker}")
def prices(ticker: str, period: str = "1mo") -> dict[str, object]:
    """Daily closes for one ticker (scaffold route, kept as-is by the API contract)."""
    try:
        closes: list[Close] = recent_closes(ticker, period)
    except Exception as exc:  # yfinance raises a variety of network/parse errors
        raise ApiError(502, "price_fetch_failed", f"Price fetch failed: {exc}") from exc
    if not closes:
        raise ApiError(404, "no_price_data", f"No price data for {ticker}")
    return {"ticker": ticker, "period": period, "closes": closes}
