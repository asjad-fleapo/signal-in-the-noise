"""API errors in the contract shape: {"detail": "plain sentence", "code": "..."}.

Routes and services raise `ApiError`; `create_app()` registers the handler that turns it into JSON.
"""

from fastapi import Request
from fastapi.responses import JSONResponse, Response


class ApiError(Exception):
    """An error the client can act on: HTTP status, a stable machine `code`, a plain-language `detail`."""

    def __init__(self, status: int, code: str, detail: str, *, retry_after_s: int | None = None):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after_s = retry_after_s  # sent as `Retry-After` (seconds) on 429s


async def api_error_handler(_: Request, exc: Exception) -> Response:
    """Render an `ApiError` as `{"detail", "code"}` with its status.

    Starlette types handlers as taking any Exception; this one is registered for ApiError only,
    so anything else is re-raised untouched rather than masked.
    """
    if not isinstance(exc, ApiError):
        raise exc
    headers = {"Retry-After": str(max(exc.retry_after_s, 1))} if exc.retry_after_s is not None else None
    return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code}, headers=headers)
