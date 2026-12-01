"""Error envelope `{"error": {code, message, details, request_id}}` and exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from risk_radar.core.context import current_request_id
from risk_radar.core.errors import ErrorCode, RiskRadarError
from risk_radar.core.logging import get_logger, kv

_logger = get_logger(__name__)

INTERNAL_MESSAGE = "internal server error"


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return the error envelope for the current request."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": current_request_id(),
        }
    }


def error_response(
    status: int, code: str, message: str, details: dict[str, Any] | None = None
) -> JSONResponse:
    """Return a JSON error response with the standard envelope."""
    return JSONResponse(status_code=status, content=error_body(code, message, details))


def internal_error_response() -> JSONResponse:
    """Return the generic 500 response that never leaks internals."""
    return error_response(500, ErrorCode.INTERNAL.value, INTERNAL_MESSAGE)


def _validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    """Reduce pydantic errors to JSON-safe `{loc, msg, type}` entries."""
    return [
        {
            "loc": [str(part) for part in err.get("loc", ())],
            "msg": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        for err in exc.errors()
    ]


async def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    """Map a RiskRadarError to its HTTP status and envelope."""
    assert isinstance(exc, RiskRadarError)
    if exc.http_status >= 500:
        _logger.error(
            "request failed: %s",
            exc.message,
            exc_info=exc,
            extra=kv(code=exc.code.value, path=request.url.path),
        )
        if exc.code in (ErrorCode.INTERNAL, ErrorCode.SOFT_DELETE_VIOLATION):
            return internal_error_response()
        # Infrastructure details (driver messages, statements) stay in the logs.
        return error_response(exc.http_status, exc.code.value, exc.message)
    return error_response(exc.http_status, exc.code.value, exc.message, exc.details)


async def _request_validation_error(request: Request, exc: Exception) -> JSONResponse:
    """Map FastAPI request validation failures to 400 `validation_error`."""
    assert isinstance(exc, RequestValidationError)
    return error_response(
        400,
        ErrorCode.VALIDATION.value,
        "request validation failed",
        {"errors": _validation_errors(exc)},
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    """Wrap Starlette HTTP errors (unknown route, wrong method) in the envelope."""
    assert isinstance(exc, StarletteHTTPException)
    code = ErrorCode.NOT_FOUND.value if exc.status_code == 404 else "http_error"
    return error_response(exc.status_code, code, str(exc.detail))


def install_error_handlers(app: FastAPI) -> None:
    """Register every exception handler on the app."""
    app.add_exception_handler(RiskRadarError, _domain_error)
    app.add_exception_handler(RequestValidationError, _request_validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)


__all__ = ["error_body", "error_response", "install_error_handlers", "internal_error_response"]
