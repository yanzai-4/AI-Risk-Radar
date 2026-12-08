"""Aggregated incident analytics."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query

from risk_radar.api.deps import ContainerDep, RiskDomainsQuery, SlugPath, YearQuery
from risk_radar.api.errors import error_response
from risk_radar.api.schemas import AnalyticsOut, IncidentMapOut
from risk_radar.core.config import ApiSettings
from risk_radar.core.errors import ExternalServiceError, OperationTimeoutError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.enums import EntityRole, Granularity
from risk_radar.services.analytics import AnalyticsTable

_logger = get_logger(__name__)

MAP_UNAVAILABLE = "map_unavailable"
MAP_RETRY_AFTER_SECONDS = 10
#: Registry ids (knowledge/sources.yaml) of the data behind /analytics/causal.
CAUSAL_SOURCE_IDS: tuple[str, ...] = ("aiid", "mit_risk_repository")


def to_out(table: AnalyticsTable) -> AnalyticsOut:
    """Convert an analytics table into the response (records plus metadata)."""
    extra = table.extra
    return AnalyticsOut(
        columns=list(table.columns),
        rows=[dict(row) for row in table.rows],
        total=int(extra.get("total", len(table.rows))),
        partial_period_end=extra.get("partial_period_end"),
    )


def build_router(api: ApiSettings) -> APIRouter:
    """Return the analytics router."""
    router = APIRouter(prefix="/analytics", tags=["analytics"])

    @router.get("/trend", response_model=AnalyticsOut)
    def trend(
        container: ContainerDep,
        granularity: Granularity = Granularity.YEAR,
        year_from: YearQuery = None,
        year_to: YearQuery = None,
        risk_domain: RiskDomainsQuery = None,
        include_predicted: bool = False,
    ) -> AnalyticsOut:
        """Return incident counts per period and risk domain."""
        return to_out(
            container.analytics.trend(
                granularity=granularity,
                year_from=year_from,
                year_to=year_to,
                risk_domains=tuple(risk_domain or ()),
                include_predicted=include_predicted,
            )
        )

    @router.get("/top-organizations", response_model=AnalyticsOut)
    def top_organizations(
        container: ContainerDep,
        role: EntityRole | None = None,
        n: Annotated[int, Query(ge=1, le=100)] = 10,
        year_from: YearQuery = None,
        year_to: YearQuery = None,
        risk_domain: Annotated[str | None, Query(min_length=1, max_length=200)] = None,
    ) -> AnalyticsOut:
        """Return the organizations involved in the most incidents."""
        return to_out(
            container.analytics.top_organizations(
                role=role, n=n, year_from=year_from, year_to=year_to, risk_domain=risk_domain
            )
        )

    @router.get("/risk-distribution", response_model=AnalyticsOut)
    def risk_distribution(
        container: ContainerDep,
        level: Literal["domain", "subdomain"] = "domain",
        year_from: YearQuery = None,
        year_to: YearQuery = None,
        include_predicted: bool = False,
    ) -> AnalyticsOut:
        """Return label counts and shares."""
        return to_out(
            container.analytics.risk_distribution(
                level=level,
                year_from=year_from,
                year_to=year_to,
                include_predicted=include_predicted,
            )
        )

    @router.get("/label-coverage", response_model=AnalyticsOut)
    def label_coverage(container: ContainerDep) -> AnalyticsOut:
        """Return per-year human/model label coverage."""
        return to_out(container.analytics.label_coverage())

    @router.get("/organizations/{slug}/timeline", response_model=AnalyticsOut)
    def organization_timeline(slug: SlugPath, container: ContainerDep) -> AnalyticsOut:
        """Return the incidents of one organization by date."""
        return to_out(container.analytics.organization_timeline(slug))

    @router.get("/causal", response_model=AnalyticsOut)
    def causal(
        container: ContainerDep,
        dimension: Annotated[str, Query(min_length=1, max_length=16)],
        granularity: Granularity = Granularity.YEAR,
    ) -> AnalyticsOut:
        """Return human MIT causal label counts per period for entity, intent or timing."""
        out = to_out(container.analytics.causal(dimension, granularity=granularity))
        ids = list(CAUSAL_SOURCE_IDS)
        attribution = list(container.source_catalog.attribution(ids))
        return out.model_copy(update={"source_ids": ids, "attribution": attribution})

    @router.get(
        "/incident-map",
        response_model=IncidentMapOut,
        responses={503: {"description": "map_unavailable: vector store down or map building"}},
    )
    def incident_map(container: ContainerDep) -> Any:
        """Return the 2D t-SNE map of every active incident (first build takes seconds)."""
        try:
            return IncidentMapOut.of(container.incident_map.get())
        except (ExternalServiceError, OperationTimeoutError) as exc:
            _logger.warning(
                "incident map unavailable", extra=kv(code=exc.code.value, reason=exc.message)
            )
            response = error_response(
                503,
                MAP_UNAVAILABLE,
                "incident map is unavailable right now; retry shortly",
                {"retry_after_seconds": MAP_RETRY_AFTER_SECONDS, "reason": exc.code.value},
            )
            response.headers["Retry-After"] = str(MAP_RETRY_AFTER_SECONDS)
            return response

    return router
