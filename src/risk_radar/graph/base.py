"""Knowledge-graph abstraction used by the sync stage and the chat agent (shared contract)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from risk_radar.domain.enums import EntityRole


@dataclass(frozen=True, slots=True)
class GraphIncident:
    """Incident node data; `canonical_incident_id` creates a DUPLICATE_OF edge."""

    incident_id: int
    title: str
    incident_date: str | None
    year: int | None
    canonical_incident_id: int | None = None


@dataclass(frozen=True, slots=True)
class GraphEntity:
    """Organization / affected-group node data."""

    slug: str
    display_name: str


@dataclass(frozen=True, slots=True)
class GraphEntityLink:
    """Edge between an entity and an incident (DEPLOYED / DEVELOPED / HARMED)."""

    incident_id: int
    slug: str
    role: EntityRole


@dataclass(frozen=True, slots=True)
class GraphRiskLink:
    """Edge from an incident to its MIT subdomain (which is PART_OF its domain)."""

    incident_id: int
    risk_domain: str
    risk_subdomain: str | None


@dataclass(frozen=True, slots=True)
class GraphReportLink:
    """Report node data plus its ABOUT edge to an incident."""

    report_number: int
    incident_id: int
    title: str
    source_domain: str | None


@dataclass(frozen=True)
class GraphSnapshot:
    """Complete desired graph state; `sync` makes the graph match it (mark-and-sweep)."""

    incidents: Sequence[GraphIncident]
    entities: Sequence[GraphEntity]
    entity_links: Sequence[GraphEntityLink]
    risk_links: Sequence[GraphRiskLink]
    report_links: Sequence[GraphReportLink]


@dataclass(frozen=True, slots=True)
class GraphSyncStats:
    """Counts written and soft-deleted by one sync."""

    nodes_written: int
    relationships_written: int
    nodes_soft_deleted: int
    relationships_soft_deleted: int


@dataclass(frozen=True, slots=True)
class RelatedIncident:
    """An incident connected to the query incident, ranked by weighted shared neighbours."""

    incident_id: int
    title: str
    score: float
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class OrganizationGraphProfile:
    """Graph view of one organization: involvement by role, risk mix and co-involved orgs."""

    slug: str
    display_name: str
    incidents_by_role: dict[str, int] = field(default_factory=dict)
    top_risk_domains: list[tuple[str, int]] = field(default_factory=list)
    co_involved: list[tuple[str, int]] = field(default_factory=list)


class GraphStore(Protocol):
    """Idempotent knowledge-graph persistence and traversal queries."""

    def ensure_schema(self) -> None:
        """Create uniqueness constraints and indexes if missing (idempotent)."""
        ...

    def sync(self, snapshot: GraphSnapshot, *, run_id: str) -> GraphSyncStats:
        """MERGE every node/edge tagged with `run_id`, then soft-delete untouched ones."""
        ...

    def related_incidents(self, incident_id: int, *, limit: int = 10) -> list[RelatedIncident]:
        """Return incidents sharing deployers, developers or risk subdomains."""
        ...

    def organization_profile(self, slug: str, *, limit: int = 10) -> OrganizationGraphProfile:
        """Return the graph profile of an organization; raise NotFoundError if unknown."""
        ...

    def counts(self) -> dict[str, int]:
        """Return non-deleted node counts per label."""
        ...

    def health(self) -> None:
        """Raise GraphStoreError if the graph is unreachable."""
        ...

    def close(self) -> None:
        """Release the driver."""
        ...
