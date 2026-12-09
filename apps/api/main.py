"""FastAPI entrypoint for the research desk API."""

import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from data.prices import recent_closes  # noqa: E402
from errors import ApiError, api_error_handler  # noqa: E402
from llm import get_llm_config  # noqa: E402
from routers import market  # noqa: E402
from store.db import init_db  # noqa: E402


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Signal in the Noise API", lifespan=lifespan)
app.add_exception_handler(ApiError, api_error_handler)


@app.middleware("http")
async def disclaimer_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Disclaimer"] = "education-not-advice; paper-trades-only"
    return response


origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Disclaimer"],
)

app.include_router(market.router)


@app.get("/health")
def health() -> dict:
    llm = get_llm_config()
    return {
        "status": "ok",
        "paper_only": True,
        "llm": {"provider": llm.provider, "model": llm.model, "api_key_set": llm.api_key_set},
    }


@app.get("/prices/{ticker}")
def prices(ticker: str, period: str = "1mo") -> dict:
    try:
        closes = recent_closes(ticker, period)
    except Exception as exc:  # yfinance raises a variety of network/parse errors
        raise HTTPException(status_code=502, detail=f"Price fetch failed: {exc}") from exc
    if not closes:
        raise HTTPException(status_code=404, detail=f"No price data for {ticker}")
    return {"ticker": ticker, "period": period, "closes": closes}
