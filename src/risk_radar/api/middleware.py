"""Request-id, logging-context and access-log middleware (also the last-resort 500 handler)."""

from __future__ import annotations

import logging
import re
import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from risk_radar.api.errors import internal_error_response
from risk_radar.core.context import bind_context, new_id
from risk_radar.core.logging import get_logger, kv

_logger = get_logger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def resolve_request_id(raw: str | None) -> str:
    """Return the caller's request id when valid, otherwise a newly generated one."""
    if raw is not None and _REQUEST_ID_RE.fullmatch(raw):
        return raw
    return new_id()


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Binds request id and actor, logs every request and converts unexpected errors to 500."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Run the request inside its logging context and echo the request id."""
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        start = time.perf_counter()
        with bind_context(request_id=request_id, actor="api"):
            try:
                response = await call_next(request)
            except Exception:
                _logger.error(
                    "unhandled error",
                    exc_info=True,
                    extra=kv(method=request.method, path=request.url.path),
                )
                response = internal_error_response()
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            level = logging.WARNING if response.status_code >= 400 else logging.INFO
            _logger.log(
                level,
                "%s %s -> %d",
                request.method,
                request.url.path,
                response.status_code,
                extra=kv(
                    method=request.method,
                    path=request.url.path,
                    status=response.status_code,
                    duration_ms=duration_ms,
                ),
            )
        response.headers[REQUEST_ID_HEADER] = request_id
        return response


__all__ = ["REQUEST_ID_HEADER", "RequestContextMiddleware", "resolve_request_id"]
