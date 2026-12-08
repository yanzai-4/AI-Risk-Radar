"""The citation registry of every data source, taxonomy and method."""

from __future__ import annotations

from fastapi import APIRouter

from risk_radar.api.deps import ContainerDep
from risk_radar.api.schemas import SourcesOut
from risk_radar.core.config import ApiSettings


def build_router(api: ApiSettings) -> APIRouter:
    """Return the sources router."""
    router = APIRouter(prefix="/sources", tags=["sources"])

    @router.get("", response_model=SourcesOut)
    def list_sources(container: ContainerDep) -> SourcesOut:
        """Return every registered source with licence, citation and attribution."""
        catalog = container.source_catalog
        return SourcesOut(registry_sha256=catalog.registry_sha256, items=list(catalog.all()))

    return router
