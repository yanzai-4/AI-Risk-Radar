"""Semantic similar-incident search."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from risk_radar.api.deps import ContainerDep, annotate
from risk_radar.api.schemas import RequestModels, SimilarIncidentOut, SimilarSearchOut
from risk_radar.core.config import ApiSettings
from risk_radar.domain.models import SearchFilters

#: Registry id (knowledge/sources.yaml) of the MIT AI Incident Tracker, not the DB `source` value.
MIT_TRACKER_SOURCE_ID = "mit_tracker"


def build_router(api: ApiSettings, models: RequestModels) -> APIRouter:
    """Return the search router."""
    router = APIRouter(prefix="/search", tags=["search"])

    @router.post("/similar", response_model=SimilarSearchOut)
    @annotate(body=models.similar_search)
    def similar(body: Any, container: ContainerDep) -> SimilarSearchOut:
        """Return similar incidents; `source_ids` names MIT Tracker when a severity is shown."""
        filters = SearchFilters(
            year_from=body.year_from, year_to=body.year_to, risk_domains=tuple(body.risk_domains)
        )
        hits = container.search.search(body.text, k=body.k, filters=filters)
        ids = [MIT_TRACKER_SOURCE_ID] if any(h.severity is not None for h in hits) else []
        return SimilarSearchOut(
            items=[SimilarIncidentOut.of(h) for h in hits],
            source_ids=ids,
            attribution=list(container.source_catalog.attribution(ids)),
        )

    return router
