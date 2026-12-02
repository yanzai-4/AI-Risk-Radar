"""Liveness and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Response

from risk_radar import __version__
from risk_radar.api.deps import ContainerDep
from risk_radar.api.schemas import HealthOut, ReadyOut
from risk_radar.core.config import ApiSettings


def build_router(api: ApiSettings) -> APIRouter:
    """Return the health router."""
    router = APIRouter(tags=["health"])

    @router.get("/health", response_model=HealthOut)
    async def health() -> HealthOut:
        """Return liveness and version on the event loop (never queued behind worker threads)."""
        return HealthOut(status="ok", version=__version__)

    @router.get("/ready", response_model=ReadyOut, responses={503: {"model": ReadyOut}})
    def ready(response: Response, container: ContainerDep) -> ReadyOut:
        """Report every dependency; 200 when MySQL is reachable, otherwise 503."""
        report = container.readiness()
        if not report.ready:
            response.status_code = 503
        return ReadyOut(
            status="ready" if report.ready else "not_ready",
            checks=report.checks,
            active_model_version=report.active_model_version,
            data_version=report.data_version,
        )

    return router
