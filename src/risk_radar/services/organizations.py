"""Organization search and profiles combining MySQL facts with the knowledge graph."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import GraphStoreError, InputValidationError, NotFoundError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import IncidentSummary, OrganizationRef
from risk_radar.graph.base import GraphStore, OrganizationGraphProfile
from risk_radar.services._json import to_jsonable
from risk_radar.services.versions import DataVersionProvider

_logger = get_logger(__name__)

SEARCH_NAMESPACE = "org_search"
PROFILE_NAMESPACE = "org_profile"
MAX_PREFIX_CHARS = 100
MAX_NAME_SLUGS = 100
NAMES_NAMESPACE = "org_names"
WARN_GRAPH_UNAVAILABLE = "knowledge graph unavailable; graph profile omitted"
WARN_GRAPH_MISSING = "organization not found in the knowledge graph; graph profile omitted"


@dataclass(frozen=True, slots=True)
class OrganizationProfile:
    """MySQL role counts and recent incidents plus the optional graph profile."""

    organization: OrganizationRef
    incidents_by_role: dict[str, int]
    incident_count: int
    recent_incidents: tuple[IncidentSummary, ...]
    graph: OrganizationGraphProfile | None
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return to_jsonable(self)


class OrganizationService:
    """Prefix search and profiles of canonical organizations."""

    def __init__(
        self,
        db: Database,
        graph: GraphStore,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        recent_limit: int = 10,
        graph_limit: int = 10,
    ) -> None:
        """Wire the database, graph store, cache and data-version provider."""
        self._db = db
        self._graph = graph
        self._cache = cache
        self._versions = versions
        self._recent_limit = recent_limit
        self._graph_limit = graph_limit

    def search(self, prefix: str, *, limit: int = 10) -> list[OrganizationRef]:
        """Return canonical organizations whose slug or name starts with `prefix`."""
        term = (prefix or "").strip()
        if not term:
            raise InputValidationError("prefix must not be blank")
        if len(term) > MAX_PREFIX_CHARS:
            raise InputValidationError(
                "prefix too long", details={"length": len(term), "maximum": MAX_PREFIX_CHARS}
            )

        def load() -> tuple[OrganizationRef, ...]:
            """Run the prefix query."""
            with UnitOfWork(self._db) as uow:
                return tuple(uow.organizations.search(term, limit=limit))

        return list(
            self._cache.get_or_compute(
                SEARCH_NAMESPACE,
                {"prefix": term.lower(), "limit": limit},
                load,
                version=self._versions.current(),
            )
        )

    def names(self, slugs: Sequence[str]) -> dict[str, str]:
        """Return display names of the known slugs (unknown omitted), cached per data version."""
        wanted = tuple(sorted({s.strip().lower() for s in slugs if s and s.strip()}))
        if len(wanted) > MAX_NAME_SLUGS:
            raise InputValidationError(
                "too many slugs", details={"count": len(wanted), "maximum": MAX_NAME_SLUGS}
            )

        def load() -> dict[str, str]:
            """Read the names in one query."""
            with UnitOfWork(self._db) as uow:
                return uow.organizations.names(wanted)

        return self._cache.get_or_compute(
            NAMES_NAMESPACE, {"slugs": list(wanted)}, load, version=self._versions.current()
        )

    def profile(self, slug: str) -> OrganizationProfile:
        """Return the profile of an organization (alias slugs resolve); NotFoundError if unknown."""
        if not slug or not slug.strip():
            raise InputValidationError("organization slug must not be blank")
        slug = slug.strip()
        version = self._versions.current()
        cached, found = self._cache.get(PROFILE_NAMESPACE, {"slug": slug}, version=version)
        if found:
            return cached
        with UnitOfWork(self._db) as uow:
            ref = uow.organizations.get(slug)
            roles = uow.organizations.role_counts(ref.slug)
            ids = uow.organizations.incident_ids(ref.slug)
            summaries = uow.incidents.summaries(ids[: self._recent_limit])
        recent = tuple(summaries[i] for i in ids[: self._recent_limit] if i in summaries)
        graph, warnings = self._graph_profile(ref.slug)
        profile = OrganizationProfile(
            organization=ref,
            incidents_by_role=roles,
            incident_count=len(ids),
            recent_incidents=recent,
            graph=graph,
            warnings=warnings,
        )
        if not warnings:
            self._cache.set(PROFILE_NAMESPACE, {"slug": slug}, profile, version=version)
        return profile

    def _graph_profile(self, slug: str) -> tuple[OrganizationGraphProfile | None, tuple[str, ...]]:
        """Return the graph profile, or None plus a warning when the graph cannot serve it."""
        try:
            return self._graph.organization_profile(slug, limit=self._graph_limit), ()
        except GraphStoreError as exc:
            _logger.warning(
                "graph profile unavailable, returning MySQL data only",
                extra=kv(slug=slug, error=exc.message),
            )
            return None, (WARN_GRAPH_UNAVAILABLE,)
        except NotFoundError:
            _logger.warning("organization missing in graph", extra=kv(slug=slug))
            return None, (WARN_GRAPH_MISSING,)
