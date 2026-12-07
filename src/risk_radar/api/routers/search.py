"""Semantic similar-incident search."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from risk_radar.api.deps import ContainerDep, annotate
from risk_radar.api.schemas import RequestModels, SimilarIncidentOut, SimilarSearchOut
from risk_radar.core.config import ApiSettings
from risk_radar.domain.models import SearchFilters
from risk_radar.external.incident_extras.mit_tracker import RATING_SOURCE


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
        rated = any(h.severity is not None for h in hits)
        return SimilarSearchOut(
            items=[SimilarIncidentOut.of(h) for h in hits],
            source_ids=[RATING_SOURCE] if rated else [],
        )

    return router
