"""Headline statistics of the loaded data."""

from __future__ import annotations

from fastapi import APIRouter

from risk_radar.api.deps import ContainerDep
from risk_radar.api.schemas import StatsOverviewOut
from risk_radar.core.config import ApiSettings


def build_router(api: ApiSettings) -> APIRouter:
    """Return the stats router."""
    router = APIRouter(prefix="/stats", tags=["stats"])

    @router.get("/overview", response_model=StatsOverviewOut)
    def overview(container: ContainerDep) -> StatsOverviewOut:
        """Return incident, report, label and mitigation counts plus data versions."""
        return StatsOverviewOut.of(container.stats.overview())

    return router
