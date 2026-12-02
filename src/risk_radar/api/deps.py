"""FastAPI dependencies, shared parameter types and the settings-bound annotation helper."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, TypeVar

from fastapi import Depends, Path, Query, Request

from risk_radar.container import Container
from risk_radar.domain.models import MAX_YEAR, MIN_YEAR

F = TypeVar("F", bound=Callable[..., Any])


def get_container(request: Request) -> Container:
    """Return the container attached to the running app."""
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]
YearQuery = Annotated[int | None, Query(ge=MIN_YEAR, le=MAX_YEAR)]
RiskDomainsQuery = Annotated[list[str] | None, Query()]
IncidentIdPath = Annotated[int, Path(ge=1)]
SlugPath = Annotated[str, Path(min_length=1, max_length=200)]
IdPath = Annotated[str, Path(min_length=1, max_length=64)]


def client_ip(request: Request) -> str:
    """Return the client address (uvicorn resolves X-Forwarded-For from trusted proxies only)."""
    return request.client.host if request.client is not None else "unknown"


ClientIpDep = Annotated[str, Depends(client_ip)]


def annotate(**annotations: Any) -> Callable[[F], F]:
    """Bind parameter types built at runtime (settings-dependent limits) to an endpoint.

    Endpoints are closures, so their string annotations cannot refer to per-app limits or
    model classes; the real types are written into `__annotations__` before registration.
    """

    def decorate(endpoint: F) -> F:
        """Update the endpoint's annotations in place."""
        endpoint.__annotations__.update(annotations)
        return endpoint

    return decorate


def limit_query(maximum: int) -> Any:
    """Return the annotation of a `limit` query parameter bounded by `maximum`."""
    return Annotated[int, Query(ge=1, le=maximum)]


__all__ = [
    "ClientIpDep",
    "ContainerDep",
    "IdPath",
    "IncidentIdPath",
    "RiskDomainsQuery",
    "SlugPath",
    "YearQuery",
    "annotate",
    "client_ip",
    "get_container",
    "limit_query",
]
