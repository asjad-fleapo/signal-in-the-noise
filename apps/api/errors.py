"""API errors in the contract shape: {"detail": "plain sentence", "code": "..."}.

Routes raise `ApiError`; the handler registered in main.py turns it into JSON.
"""

from fastapi import Request
from fastapi.responses import JSONResponse, Response


class ApiError(Exception):
    """An error the client can act on: HTTP status, a stable machine `code`, a plain-language `detail`."""

    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail


async def api_error_handler(_: Request, exc: Exception) -> Response:
    """Render an `ApiError` as `{"detail", "code"}` with its status."""
    assert isinstance(exc, ApiError)  # registered for ApiError only
    return JSONResponse(status_code=exc.status, content={"detail": exc.detail, "code": exc.code})
