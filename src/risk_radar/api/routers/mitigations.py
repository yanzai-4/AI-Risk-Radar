"""Cited mitigations from the MIT AI Risk Mitigation Repository."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from risk_radar.api.deps import ContainerDep, RiskDomainsQuery, annotate, limit_query
from risk_radar.api.schemas import MitigationOut, MitigationPageOut
from risk_radar.core.config import ApiSettings
from risk_radar.mitigations.schema import ATTRIBUTION
from risk_radar.services.incidents import MAX_QUERY_CHARS


def build_router(api: ApiSettings) -> APIRouter:
    """Return the mitigations router with limits from `api`."""
    router = APIRouter(prefix="/mitigations", tags=["mitigations"])

    @router.get("", response_model=MitigationPageOut)
    @annotate(limit=limit_query(api.max_page_size))
    def list_mitigations(
        container: ContainerDep,
        risk_domain: RiskDomainsQuery = None,
        actor: Annotated[list[str] | None, Query()] = None,
        query: Annotated[str | None, Query(min_length=1, max_length=MAX_QUERY_CHARS)] = None,
        cursor: Annotated[int | None, Query(ge=1)] = None,
        limit: int = min(20, api.max_page_size),
    ) -> MitigationPageOut:
        """List active mitigations by domain/actor/text, one keyset page at a time."""
        page = container.mitigation_service.search(
            risk_domains=tuple(risk_domain or ()),
            actors=tuple(actor or ()),
            query=query,
            cursor=cursor,
            limit=limit,
        )
        return MitigationPageOut(
            items=[MitigationOut.of(m) for m in page.items],
            next_cursor=page.next_cursor,
            attribution=ATTRIBUTION,
        )

    return router
