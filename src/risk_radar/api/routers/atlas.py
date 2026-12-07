"""MITRE ATLAS techniques semantically matched to a query."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from risk_radar.api.deps import ContainerDep, annotate
from risk_radar.api.schemas import AtlasTechniquesOut
from risk_radar.core.config import ApiSettings
from risk_radar.services.atlas import ATLAS_SOURCE_ID, MAX_TECHNIQUES


def build_router(api: ApiSettings) -> APIRouter:
    """Return the ATLAS router with limits from `api`."""
    router = APIRouter(prefix="/atlas", tags=["atlas"])
    max_limit = min(api.max_k, MAX_TECHNIQUES)

    @router.get("/techniques", response_model=AtlasTechniquesOut)
    @annotate(
        query=Annotated[str, Query(min_length=1, max_length=api.max_text_chars)],
        limit=Annotated[int | None, Query(ge=1, le=max_limit)],
    )
    def techniques(
        container: ContainerDep, query: str, limit: int | None = None
    ) -> AtlasTechniquesOut:
        """Return the ATLAS techniques closest to the query, with tactics and mitigations."""
        items = container.atlas_service.techniques_for(query, limit)
        return AtlasTechniquesOut(
            items=list(items),
            attribution=list(container.source_catalog.attribution((ATLAS_SOURCE_ID,))),
        )

    return router
