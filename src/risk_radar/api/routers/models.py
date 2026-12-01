"""Active risk-model report."""

from __future__ import annotations

from fastapi import APIRouter

from risk_radar.api.deps import ContainerDep
from risk_radar.api.schemas import ModelReportOut
from risk_radar.core.config import ApiSettings


def build_router(api: ApiSettings) -> APIRouter:
    """Return the models router."""
    router = APIRouter(prefix="/models", tags=["models"])

    @router.get("/active", response_model=ModelReportOut)
    def active_model(container: ContainerDep) -> ModelReportOut:
        """Return the training report of the active model (404 when none is active)."""
        return ModelReportOut.of(container.analytics.model_report())

    return router
