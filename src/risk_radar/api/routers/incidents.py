"""Incident list, detail, audit history and graph-related incidents."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from risk_radar.api.deps import (
    ContainerDep,
    IncidentIdPath,
    RiskDomainsQuery,
    YearQuery,
    annotate,
    limit_query,
)
from risk_radar.api.schemas import (
    AuditEntryOut,
    AuditHistoryOut,
    IncidentDetailOut,
    IncidentPageOut,
    IncidentSummaryOut,
    RelatedIncidentOut,
    RelatedIncidentsOut,
)
from risk_radar.container import Container
from risk_radar.core.config import ApiSettings
from risk_radar.core.errors import GraphStoreError, NotFoundError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import SearchFilters
from risk_radar.graph.base import RelatedIncident
from risk_radar.services.incidents import MAX_QUERY_CHARS, incident_source_ids

_logger = get_logger(__name__)

WARN_GRAPH_UNAVAILABLE = "knowledge graph unavailable; related incidents omitted"
WARN_NOT_IN_GRAPH = "incident not found in the knowledge graph"


def build_router(api: ApiSettings) -> APIRouter:
    """Return the incidents router with limits from `api`."""
    router = APIRouter(prefix="/incidents", tags=["incidents"])
    page_limit = limit_query(api.max_page_size)

    @router.get("", response_model=IncidentPageOut)
    @annotate(limit=page_limit)
    def list_incidents(
        container: ContainerDep,
        query: Annotated[str | None, Query(min_length=1, max_length=MAX_QUERY_CHARS)] = None,
        year_from: YearQuery = None,
        year_to: YearQuery = None,
        risk_domain: RiskDomainsQuery = None,
        organization: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
        cursor: Annotated[int | None, Query(ge=1)] = None,
        limit: int = min(20, api.max_page_size),
    ) -> IncidentPageOut:
        """Search active incidents, newest first, one keyset page at a time."""
        filters = SearchFilters(
            year_from=year_from, year_to=year_to, risk_domains=tuple(risk_domain or ())
        ).validate()
        page = container.incidents.search(
            query=query,
            filters=filters,
            organization_slug=organization,
            cursor=cursor,
            limit=limit,
        )
        return IncidentPageOut(
            items=[IncidentSummaryOut.of(item) for item in page.items],
            next_cursor=page.next_cursor,
            total=page.extra["total"],
        )

    @router.get("/{incident_id}", response_model=IncidentDetailOut)
    def get_incident(incident_id: IncidentIdPath, container: ContainerDep) -> IncidentDetailOut:
        """Return the full view of one incident with external extras and their source ids."""
        detail = container.incidents.get_detail(incident_id)
        out = IncidentDetailOut.of(detail)
        ids = list(incident_source_ids(detail))
        attribution = list(container.source_catalog.attribution(ids))
        return out.model_copy(update={"source_ids": ids, "attribution": attribution})

    @router.get("/{incident_id}/history", response_model=AuditHistoryOut)
    @annotate(limit=page_limit)
    def incident_history(
        incident_id: IncidentIdPath, container: ContainerDep, limit: int = 5
    ) -> AuditHistoryOut:
        """Return the latest audit entries of an incident (404 when unknown)."""
        container.incidents.get_detail(incident_id)
        entries = container.incidents.history(incident_id, limit=limit)
        return AuditHistoryOut(items=[AuditEntryOut.of(e) for e in entries])

    @router.get("/{incident_id}/related", response_model=RelatedIncidentsOut)
    @annotate(limit=limit_query(api.max_k))
    def related_incidents(
        incident_id: IncidentIdPath, container: ContainerDep, limit: int = 10
    ) -> RelatedIncidentsOut:
        """Return graph-related incidents; degrades to an empty list when the graph is down."""
        container.incidents.get_detail(incident_id)
        warnings: list[str] = []
        items: list[RelatedIncidentOut] = []
        try:
            related = container.graph_store.related_incidents(incident_id, limit=limit)
            items = _hydrate(container, related)
        except NotFoundError:
            warnings.append(WARN_NOT_IN_GRAPH)
        except GraphStoreError as exc:
            _logger.warning(
                "related incidents degraded: graph unavailable",
                extra=kv(incident_id=incident_id, code=exc.code.value),
            )
            warnings.append(WARN_GRAPH_UNAVAILABLE)
        return RelatedIncidentsOut(incident_id=incident_id, items=items, warnings=warnings)

    return router


def _hydrate(container: Container, related: list[RelatedIncident]) -> list[RelatedIncidentOut]:
    """Keep graph hits that are still active in MySQL, titled from MySQL, in graph order."""
    if not related:
        return []
    with UnitOfWork(container.db) as uow:
        summaries = uow.incidents.summaries(r.incident_id for r in related)
    dropped = [r.incident_id for r in related if r.incident_id not in summaries]
    if dropped:
        _logger.warning("graph returned inactive incidents", extra=kv(incident_ids=dropped))
    return [
        RelatedIncidentOut(
            incident_id=r.incident_id,
            title=summaries[r.incident_id].title,
            score=r.score,
            reasons=list(r.reasons),
        )
        for r in related
        if r.incident_id in summaries
    ]
