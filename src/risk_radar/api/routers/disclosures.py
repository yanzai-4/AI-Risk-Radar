"""Curated vendor disclosures: filtered listing and statistics."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from risk_radar.api.deps import ContainerDep, RiskDomainsQuery, annotate, limit_query
from risk_radar.api.schemas import DisclosurePageOut, DisclosureStatsOut
from risk_radar.core.config import ApiSettings
from risk_radar.services.disclosures import disclosure_source_ids
from risk_radar.services.incidents import MAX_QUERY_CHARS

MAX_CURSOR_CHARS = 40


def build_router(api: ApiSettings) -> APIRouter:
    """Return the disclosures router with limits from `api`."""
    router = APIRouter(prefix="/disclosures", tags=["disclosures"])

    @router.get("", response_model=DisclosurePageOut)
    @annotate(limit=limit_query(api.max_page_size))
    def list_disclosures(
        container: ContainerDep,
        vendor: Annotated[list[str] | None, Query()] = None,
        kind: Annotated[list[str] | None, Query()] = None,
        risk_domain: RiskDomainsQuery = None,
        query: Annotated[str | None, Query(min_length=1, max_length=MAX_QUERY_CHARS)] = None,
        cursor: Annotated[str | None, Query(min_length=1, max_length=MAX_CURSOR_CHARS)] = None,
        limit: int = min(20, api.max_page_size),
    ) -> DisclosurePageOut:
        """List disclosures newest first, filtered by vendor, kind, domain and text."""
        service = container.disclosure_service
        filters = service.filters(
            vendors=tuple(vendor or ()),
            kinds=tuple(kind or ()),
            risk_domains=tuple(risk_domain or ()),
            query=query,
        )
        page = service.search(filters, cursor=cursor, limit=limit)
        ids = disclosure_source_ids(d.vendor for d in page.items)
        return DisclosurePageOut(
            items=list(page.items),
            next_cursor=None if page.next_cursor is None else str(page.next_cursor),
            total=service.count(filters),
            attribution=list(container.source_catalog.attribution(ids)),
        )

    @router.get("/stats", response_model=DisclosureStatsOut)
    def disclosure_stats(container: ContainerDep) -> DisclosureStatsOut:
        """Return counts by vendor category and MIT domain, disclosure lags and totals."""
        stats = container.disclosure_service.stats()
        ids = disclosure_source_ids(v for v, n in stats.totals.items() if n > 0)
        return DisclosureStatsOut(
            by_category=list(stats.by_category),
            by_domain=list(stats.by_domain),
            lags=list(stats.lags),
            totals=dict(stats.totals),
            attribution=list(container.source_catalog.attribution(ids)),
        )

    return router
