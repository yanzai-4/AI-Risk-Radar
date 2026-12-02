"""Agent tools: each wraps one business service and turns its output into cited evidence."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from risk_radar.agent.schemas import PlannedAction
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import IncidentSummary, SearchFilters
from risk_radar.graph.base import GraphStore
from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION
from risk_radar.services.analytics import AnalyticsService
from risk_radar.services.incidents import IncidentService
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.organizations import OrganizationService
from risk_radar.services.search import SimilarIncidentSearch

_logger = get_logger(__name__)

DEFAULT_LIMIT = 5
MAX_LIMIT = 20
SNIPPET_CHARS = 400
LOOKUP_SCORE = 1.0
ORGANIZATION_SCORE = 0.5
MAX_MITIGATIONS = 10


@dataclass(frozen=True, slots=True)
class Evidence:
    """One incident supporting an answer, with where it came from."""

    incident_id: int
    title: str
    snippet: str
    score: float
    source: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Request-level information available to every tool."""

    question: str


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Output of one tool run: evidence, extra JSON data and an optional soft error."""

    tool: str
    evidence: tuple[Evidence, ...] = ()
    data: Mapping[str, Any] = field(default_factory=dict)
    error: str | None = None


def summary_snippet(summary: IncidentSummary) -> str:
    """Describe an incident summary in one short line (date, risk label, deployers)."""
    parts: list[str] = []
    if summary.incident_date is not None:
        parts.append(summary.incident_date.isoformat())
    elif summary.year is not None:
        parts.append(str(summary.year))
    if summary.risk is not None:
        parts.append(f"risk: {summary.risk.domain}")
    if summary.deployers:
        parts.append(f"deployers: {', '.join(summary.deployers)}")
    return "; ".join(parts)


class Tool(ABC):
    """A named capability the planner can choose; validates its own arguments."""

    name: str
    description: str
    required_args: tuple[str, ...] = ()

    def validate(self, action: PlannedAction) -> None:
        """Raise InputValidationError when required arguments are missing or out of range."""
        missing = [
            arg
            for arg in self.required_args
            if getattr(action, arg) is None or getattr(action, arg) == ""
        ]
        if missing:
            raise InputValidationError(
                f"tool {self.name} requires {missing}",
                details={"tool": self.name, "missing": missing},
            )
        if action.limit is not None and not 1 <= action.limit <= MAX_LIMIT:
            raise InputValidationError(
                "limit out of range", details={"limit": action.limit, "maximum": MAX_LIMIT}
            )
        if action.year_from is not None or action.year_to is not None:
            SearchFilters(year_from=action.year_from, year_to=action.year_to).validate()

    def run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Validate the arguments, then execute the tool."""
        self.validate(action)
        return self._run(action, ctx)

    @abstractmethod
    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Execute the tool with validated arguments."""

    @staticmethod
    def _limit(action: PlannedAction) -> int:
        """Return the requested limit or the default."""
        return action.limit if action.limit is not None else DEFAULT_LIMIT


class SemanticSearchTool(Tool):
    """Finds incidents whose text is semantically similar to a query."""

    name = "semantic_search"
    description = (
        "Find real incidents similar to a free-text query. Args: query (required), "
        "year_from, year_to, risk_domain, limit."
    )
    required_args = ("query",)

    def __init__(self, search: SimilarIncidentSearch) -> None:
        """Wrap the similar-incident search service."""
        self._search = search

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Search and convert each hit into evidence."""
        filters = SearchFilters(
            year_from=action.year_from,
            year_to=action.year_to,
            risk_domains=(action.risk_domain,) if action.risk_domain else (),
        )
        k = min(self._limit(action), self._search.max_k)
        hits = self._search.search(action.query or "", k=k, filters=filters)
        evidence = tuple(
            Evidence(
                incident_id=h.incident.incident_id,
                title=h.incident.title,
                snippet=summary_snippet(h.incident),
                score=float(h.score),
                source=self.name,
            )
            for h in hits
        )
        return ToolResult(tool=self.name, evidence=evidence, data={"hits": len(evidence)})


class IncidentLookupTool(Tool):
    """Returns the details of one incident by id."""

    name = "incident_lookup"
    description = "Get the description, parties and reports of one incident. Args: incident_id."
    required_args = ("incident_id",)

    def __init__(self, incidents: IncidentService) -> None:
        """Wrap the incident service."""
        self._incidents = incidents

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Load the incident; an unknown id is an empty result, not an error."""
        incident_id = int(action.incident_id or 0)
        try:
            detail = self._incidents.get_detail(incident_id)
        except NotFoundError:
            return ToolResult(tool=self.name, data={"incident_id": incident_id, "found": False})
        summary = detail.summary
        evidence = Evidence(
            incident_id=summary.incident_id,
            title=summary.title,
            snippet=detail.description[:SNIPPET_CHARS],
            score=LOOKUP_SCORE,
            source=self.name,
        )
        data = {
            "incident_id": summary.incident_id,
            "found": True,
            "deployers": list(summary.deployers),
            "developers": list(detail.developers),
            "harmed_parties": list(detail.harmed_parties),
            "risk_domain": summary.risk.domain if summary.risk else None,
            "reports": [r.url for r in detail.reports[:3]],
        }
        return ToolResult(tool=self.name, evidence=(evidence,), data=data)


class RelatedIncidentsTool(Tool):
    """Returns incidents linked in the knowledge graph to a given incident."""

    name = "related_incidents"
    description = (
        "Find incidents sharing deployers, developers or risk subdomains with one incident. "
        "Args: incident_id, limit."
    )
    required_args = ("incident_id",)

    def __init__(self, graph: GraphStore, db: Database) -> None:
        """Wrap the graph store and the database used to hydrate summaries."""
        self._graph = graph
        self._db = db

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Traverse the graph and keep only incidents that are still active."""
        incident_id = int(action.incident_id or 0)
        try:
            related = self._graph.related_incidents(incident_id, limit=self._limit(action))
        except NotFoundError:
            related = []
        if not related:
            return ToolResult(tool=self.name, data={"incident_id": incident_id, "related": 0})
        with UnitOfWork(self._db) as uow:
            summaries = uow.incidents.summaries(r.incident_id for r in related)
        evidence: list[Evidence] = []
        for r in related:
            summary = summaries.get(r.incident_id)
            if summary is None:
                continue
            reasons = "; ".join(r.reasons)
            snippet = "; ".join(p for p in (reasons, summary_snippet(summary)) if p)
            evidence.append(
                Evidence(
                    incident_id=r.incident_id,
                    title=summary.title,
                    snippet=snippet,
                    score=float(r.score),
                    source=self.name,
                )
            )
        if len(evidence) < len(related):
            _logger.debug(
                "related incidents missing in MySQL dropped",
                extra=kv(incident_id=incident_id, dropped=len(related) - len(evidence)),
            )
        return ToolResult(
            tool=self.name,
            evidence=tuple(evidence),
            data={"incident_id": incident_id, "related": len(evidence)},
        )


def _slugify(name: str) -> str:
    """Return the AIID-style slug of a display name."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


class OrganizationProfileTool(Tool):
    """Summarises the incident record of one organization."""

    name = "organization_profile"
    description = (
        "Profile an organization (deployer/developer): incidents by role, recent incidents, "
        "risk mix. Args: organization (name or slug)."
    )
    required_args = ("organization",)

    def __init__(self, organizations: OrganizationService) -> None:
        """Wrap the organization service."""
        self._organizations = organizations

    def _resolve(self, name: str) -> str | None:
        """Return the canonical slug for a name via prefix search, or None."""
        for term in dict.fromkeys((name.strip(), _slugify(name))):
            if not term:
                continue
            refs = self._organizations.search(term, limit=5)
            if refs:
                exact = [r for r in refs if term.lower() in (r.slug, r.display_name.lower())]
                return (exact or refs)[0].slug
        return None

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Resolve the name and return the profile; unknown names are an empty result."""
        name = action.organization or ""
        slug = self._resolve(name)
        if slug is None:
            return ToolResult(tool=self.name, data={"organization": name, "found": False})
        try:
            profile = self._organizations.profile(slug)
        except NotFoundError:
            return ToolResult(tool=self.name, data={"organization": name, "found": False})
        evidence = tuple(
            Evidence(
                incident_id=s.incident_id,
                title=s.title,
                snippet=f"{profile.organization.display_name}: {summary_snippet(s)}",
                score=ORGANIZATION_SCORE,
                source=self.name,
            )
            for s in profile.recent_incidents[: self._limit(action)]
        )
        data: dict[str, Any] = {
            "organization": profile.organization.slug,
            "display_name": profile.organization.display_name,
            "found": True,
            "incident_count": profile.incident_count,
            "incidents_by_role": dict(profile.incidents_by_role),
        }
        if profile.graph is not None:
            data["top_risk_domains"] = [list(t) for t in profile.graph.top_risk_domains]
            data["co_involved"] = [list(t) for t in profile.graph.co_involved]
        return ToolResult(tool=self.name, evidence=evidence, data=data)


class RiskStatisticsTool(Tool):
    """Returns incident counts per year and the risk-domain distribution."""

    name = "risk_statistics"
    description = (
        "Aggregate statistics: incidents per year and share per MIT risk domain. "
        "Args: year_from, year_to, risk_domain (all optional)."
    )

    def __init__(self, analytics: AnalyticsService) -> None:
        """Wrap the analytics service."""
        self._analytics = analytics

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Compute the trend and distribution tables (no incident evidence)."""
        domains = (action.risk_domain,) if action.risk_domain else ()
        trend = self._analytics.trend(
            year_from=action.year_from, year_to=action.year_to, risk_domains=domains
        )
        distribution = self._analytics.risk_distribution(
            year_from=action.year_from, year_to=action.year_to
        )
        return ToolResult(
            tool=self.name,
            data={"trend": trend.to_dict(), "distribution": distribution.to_dict()},
        )


class MitigationSearchTool(Tool):
    """Finds cited mitigations from the MIT AI Risk Mitigation Repository for a risk."""

    name = "mitigation_search"
    description = (
        "Find recommended, source-cited mitigations (MIT AI Risk Mitigation Repository) for a "
        "risk or system described in free text. Args: query (required), risk_domain, "
        f"limit (<= {MAX_MITIGATIONS})."
    )
    required_args = ("query",)

    def __init__(self, mitigations: MitigationService) -> None:
        """Wrap the mitigation service."""
        self._mitigations = mitigations

    def validate(self, action: PlannedAction) -> None:
        """Apply the common checks plus the tighter mitigation limit."""
        super().validate(action)
        if action.limit is not None and action.limit > MAX_MITIGATIONS:
            raise InputValidationError(
                "limit out of range", details={"limit": action.limit, "maximum": MAX_MITIGATIONS}
            )

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Search mitigations; they are not incidents, so they go to `data`, not evidence."""
        refs = self._mitigations.similar(
            action.query or "", risk_domain=action.risk_domain, limit=self._limit(action)
        )
        items = [
            {
                "mitigation_id": m.mitigation_id,
                "name": m.name,
                "risk_domain": m.risk_domain,
                "actor": m.actor,
                "lifecycle_stage": m.lifecycle_stage,
                "source_reference": m.source_reference,
                "source_url": m.source_url,
                "score": m.score,
            }
            for m in refs
        ]
        data: dict[str, Any] = {"mitigations": items}
        if items:
            data["attribution"] = MITIGATION_ATTRIBUTION
        return ToolResult(tool=self.name, data=data)


def default_tools(
    *,
    db: Database,
    incidents: IncidentService,
    search: SimilarIncidentSearch,
    organizations: OrganizationService,
    analytics: AnalyticsService,
    graph: GraphStore,
    mitigations: MitigationService | None = None,
) -> Sequence[Tool]:
    """Return the built-in tools in prompt order (mitigation search only when wired)."""
    tools: list[Tool] = [
        SemanticSearchTool(search),
        IncidentLookupTool(incidents),
        RelatedIncidentsTool(graph, db),
        OrganizationProfileTool(organizations),
        RiskStatisticsTool(analytics),
    ]
    if mitigations is not None:
        tools.append(MitigationSearchTool(mitigations))
    return tuple(tools)
