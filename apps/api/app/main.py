"""FastAPI entrypoint for the research desk API: `uvicorn app.main:app`.

`create_app()` wires the routers, the contract error handler, CORS and the disclaimer header.
Settings come from the environment (see .env.example); a local .env is loaded first.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api import discover_routers
from app.core.config import Settings, get_settings
from app.core.errors import ApiError, api_error_handler
from app.store.db import init_db

DISCLAIMER = "education-not-advice; paper-trades-only"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


async def disclaimer_header(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Every response says it is education, not advice."""
    response = await call_next(request)
    response.headers["X-Disclaimer"] = DISCLAIMER
    return response


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own settings; the server uses the environment."""
    settings = settings or get_settings()
    app = FastAPI(title="Signal in the Noise API", lifespan=lifespan)
    app.add_exception_handler(ApiError, api_error_handler)
    app.middleware("http")(disclaimer_header)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Disclaimer"],
    )
    for router in discover_routers():
        app.include_router(router)
    return app


load_dotenv()
app = create_app()
