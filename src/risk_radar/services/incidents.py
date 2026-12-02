"""Incident read service: details, keyword search and change history."""

from __future__ import annotations

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import (
    AuditEntry,
    IncidentDetail,
    IncidentSummary,
    Page,
    SearchFilters,
)
from risk_radar.services.versions import DataVersionProvider

_logger = get_logger(__name__)

MAX_QUERY_CHARS = 200
INCIDENT_TABLE = "incidents"
DETAIL_NAMESPACE = "incident_detail"
COUNT_NAMESPACE = "incident_count"


class IncidentService:
    """Validates input and delegates to the incident and audit repositories."""

    def __init__(
        self,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        max_page_size: int = 100,
    ) -> None:
        """Wire the database, cache and data-version provider."""
        self._db = db
        self._cache = cache
        self._versions = versions
        self._max_page_size = max_page_size

    def get_detail(self, incident_id: int) -> IncidentDetail:
        """Return the full incident view (cached per data version) or raise NotFoundError."""

        def load() -> IncidentDetail:
            """Read the detail from MySQL."""
            with UnitOfWork(self._db) as uow:
                return uow.incidents.detail(incident_id)

        return self._cache.get_or_compute(
            DETAIL_NAMESPACE,
            {"incident_id": incident_id},
            load,
            version=self._versions.current(),
        )

    def search(
        self,
        *,
        query: str | None = None,
        filters: SearchFilters | None = None,
        organization_slug: str | None = None,
        cursor: int | None = None,
        limit: int = 20,
    ) -> Page[IncidentSummary]:
        """Return one keyset page of active incidents, newest first."""
        if not 1 <= limit <= self._max_page_size:
            raise InputValidationError(
                "limit out of range", details={"limit": limit, "maximum": self._max_page_size}
            )
        if query is not None:
            query = query.strip()
            if not query:
                raise InputValidationError("search query must not be blank")
            if len(query) > MAX_QUERY_CHARS:
                raise InputValidationError(
                    "search query too long",
                    details={"length": len(query), "maximum": MAX_QUERY_CHARS},
                )
        if cursor is not None and cursor < 1:
            raise InputValidationError("cursor must be positive", details={"cursor": cursor})
        with UnitOfWork(self._db) as uow:
            page = uow.incidents.search(
                query=query,
                filters=filters,
                organization_slug=organization_slug,
                cursor=cursor,
                limit=limit,
            )
        total = self.count(query=query, filters=filters, organization_slug=organization_slug)
        _logger.debug("incident search", extra=kv(items=len(page.items), total=total))
        return Page(items=page.items, next_cursor=page.next_cursor, extra={"total": total})

    def count(
        self,
        *,
        query: str | None = None,
        filters: SearchFilters | None = None,
        organization_slug: str | None = None,
    ) -> int:
        """Return the number of active incidents matching the filters (cached per data version)."""

        def load() -> int:
            """Count the matching incidents in MySQL."""
            with UnitOfWork(self._db) as uow:
                return uow.incidents.count(
                    query=query, filters=filters, organization_slug=organization_slug
                )

        params = {
            "query": query,
            "filters": filters,
            "organization": organization_slug,
        }
        return self._cache.get_or_compute(
            COUNT_NAMESPACE, params, load, version=self._versions.current()
        )

    def history(self, incident_id: int, *, limit: int = 5) -> list[AuditEntry]:
        """Return the latest audit entries of an incident, newest first."""
        with UnitOfWork(self._db) as uow:
            return uow.audit.history(INCIDENT_TABLE, f"incident_id={incident_id}", limit=limit)
