"""Agent tools: each wraps one business service and turns its output into cited evidence."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from types import MappingProxyType
from typing import Any

from risk_radar.agent.schemas import PlannedAction
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import VENDORS, OrgRating, VendorMetric
from risk_radar.domain.models import IncidentSummary, SearchFilters
from risk_radar.graph.base import GraphStore
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION
from risk_radar.services.analytics import AnalyticsService
from risk_radar.services.atlas import ATLAS_SOURCE_ID, AtlasService
from risk_radar.services.benchmarks import BenchmarkService
from risk_radar.services.disclosures import DisclosureService, disclosure_source_ids
from risk_radar.services.incidents import IncidentService
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.organizations import OrganizationService
from risk_radar.services.search import SimilarIncidentSearch
from risk_radar.services.usage import VENDOR_USAGE_SOURCE_IDS, UsageService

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


def resolve_organization(organizations: OrganizationService, name: str) -> str | None:
    """Return the canonical slug for a name or slug via prefix search, or None."""
    for term in dict.fromkeys((name.strip(), _slugify(name))):
        if not term:
            continue
        refs = organizations.search(term, limit=5)
        if refs:
            exact = [r for r in refs if term.lower() in (r.slug, r.display_name.lower())]
            return (exact or refs)[0].slug
    return None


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

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Resolve the name and return the profile; unknown names are an empty result."""
        name = action.organization or ""
        slug = resolve_organization(self._organizations, name)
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
            data["attribution"] = [MITIGATION_ATTRIBUTION]
        return ToolResult(tool=self.name, data=data)


#: Vendor metrics kept per vendor and matched work activity in tool data (prompt budget).
METRICS_PER_VENDOR = 1
#: Best-matching work activities kept in tool data (prompt budget).
MAX_USAGE_ACTIVITIES = 4
#: Datasets shown first when a vendor publishes several (e.g. Claude.ai before the 1P API).
PREFERRED_USAGE_DATASETS = frozenset({"claude_ai"})
#: Characters of a disclosure summary kept in tool data.
DISCLOSURE_SUMMARY_CHARS = 200
#: Headline metric of each rating source shown in chat (other metrics stay on the API).
HEADLINE_RATING_METRICS = MappingProxyType({"fmti": "total", "fli_index": "overall_grade"})
#: Each vendor's usage-share metric, shown in chat in preference to scores and rates.
USAGE_SHARE_METRICS = MappingProxyType(
    {"openai": "share_of_work_messages", "anthropic": "pct", "microsoft": "share_user"}
)


def _latest_metrics(metrics: Sequence[VendorMetric]) -> list[dict[str, Any]]:
    """Return the newest release per vendor+dataset+metric, METRICS_PER_VENDOR per vendor.

    Vendors come in canonical order; within a vendor its usage-share metric comes first (then
    preferred datasets), else the first metric is kept. The unit stays with the value.
    """
    latest: dict[tuple[str, str, str], VendorMetric] = {}
    for m in metrics:
        key = (m.vendor, m.dataset, m.metric)
        seen = latest.get(key)
        if seen is None or (m.period_end, m.release) > (seen.period_end, seen.release):
            latest[key] = m
    picked: list[VendorMetric] = []
    for vendor in VENDORS:
        own = [m for m in latest.values() if m.vendor == vendor]
        own.sort(
            key=lambda m: (
                m.metric != USAGE_SHARE_METRICS.get(vendor),
                m.dataset not in PREFERRED_USAGE_DATASETS,
            )
        )
        picked += own[:METRICS_PER_VENDOR]
    return [
        {
            "vendor": m.vendor,
            "dataset": m.dataset,
            "metric": m.metric,
            "value": float(f"{m.value:.3g}"),
            "unit": m.unit,
        }
        for m in picked
    ]


class AiUsageTool(Tool):
    """Describes how AI is used for a kind of work (vendor usage data on O*NET activities)."""

    name = "ai_usage"
    description = (
        "How much AI (ChatGPT, Claude, Gemini, Copilot) is used for a kind of work, from the "
        "vendors' published usage data on O*NET work activities. Descriptive only. "
        "Args: query (required, the work or system described)."
    )
    required_args = ("query",)

    def __init__(self, usage: UsageService, sources: SourceCatalog) -> None:
        """Wrap the usage service and the source registry."""
        self._usage = usage
        self._sources = sources

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Return compact activities (latest metrics), occupation groups and attribution."""
        found = self._usage.context(action.query or "")
        activities = [
            {
                "title": a.match.title,
                "work_area": a.match.gwa_title,
                "score": a.match.score,
                "metrics": _latest_metrics(a.metrics),
            }
            for a in found.activities[:MAX_USAGE_ACTIVITIES]
        ]
        shown = {VENDOR_USAGE_SOURCE_IDS.get(m["vendor"]) for a in activities for m in a["metrics"]}
        vendor_ids = set(VENDOR_USAGE_SOURCE_IDS.values())
        source_ids = [s for s in found.source_ids if s not in vendor_ids or s in shown]
        data: dict[str, Any] = {
            "activities": activities,
            "occupations": [{"soc_code": o.soc_code, "title": o.title} for o in found.occupations],
            "warnings": list(found.warnings),
            "attribution": list(self._sources.attribution(source_ids)),
        }
        return ToolResult(tool=self.name, data=data)


class VendorDisclosuresTool(Tool):
    """Finds vendor-disclosed cases (threat reports, self-reported model incidents) like a query."""

    name = "vendor_disclosures"
    description = (
        "Find cases the AI vendors disclosed themselves (threat reports on misuse, "
        "self-reported model incidents) similar to a query. Self-reported, not AIID incidents. "
        "Args: query (required), risk_domain, limit."
    )
    required_args = ("query",)

    def __init__(self, disclosures: DisclosureService, sources: SourceCatalog) -> None:
        """Wrap the disclosure service and the source registry."""
        self._disclosures = disclosures
        self._sources = sources

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Search disclosures; cite by title and report, never by internal id."""
        hits = self._disclosures.similar(action.query or "", k=action.limit)
        if action.risk_domain:
            hits = tuple(h for h in hits if h.disclosure.mit_risk_domain == action.risk_domain)
        items = [
            {
                "title": h.disclosure.title,
                "vendor": h.disclosure.vendor,
                "kind": h.disclosure.kind,
                "summary": h.disclosure.summary[:DISCLOSURE_SUMMARY_CHARS],
                "published_date": h.disclosure.published_date.isoformat(),
                "report_title": h.disclosure.report_title,
                "report_url": h.disclosure.case_url or h.disclosure.report_url,
                "score": h.score,
            }
            for h in hits
        ]
        ids = disclosure_source_ids(h.disclosure.vendor for h in hits)
        data: dict[str, Any] = {"disclosures": items}
        if items:
            data["attribution"] = list(self._sources.attribution(ids))
        return ToolResult(tool=self.name, data=data)


class AtlasTechniquesTool(Tool):
    """Finds MITRE ATLAS attack techniques relevant to a system or threat."""

    name = "atlas_techniques"
    description = (
        "Find MITRE ATLAS adversarial attack techniques (with tactics and mitigations) relevant "
        "to a described AI system or threat. Args: query (required), limit."
    )
    required_args = ("query",)

    def __init__(self, atlas: AtlasService, sources: SourceCatalog) -> None:
        """Wrap the ATLAS service and the source registry."""
        self._atlas = atlas
        self._sources = sources

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Match techniques and return them as data with the MITRE attribution."""
        refs = self._atlas.techniques_for(action.query or "", action.limit)
        items = [
            {
                "atlas_id": t.atlas_id,
                "name": t.name,
                "tactics": list(t.tactics),
                "mitigations": [m.name for m in t.mitigations],
                "score": t.score,
            }
            for t in refs
        ]
        data: dict[str, Any] = {"techniques": items}
        if items:
            data["attribution"] = list(self._sources.attribution((ATLAS_SOURCE_ID,)))
        return ToolResult(tool=self.name, data=data)


def _headline_ratings(ratings: Sequence[OrgRating]) -> list[OrgRating]:
    """Return the headline metric of each rated entity from each source's latest edition."""
    latest: dict[str, str] = {}
    for r in ratings:
        if r.edition > latest.get(r.source, ""):
            latest[r.source] = r.edition
    return [
        r
        for r in ratings
        if r.edition == latest[r.source] and HEADLINE_RATING_METRICS.get(r.source) == r.metric
    ]


class CompanyBenchmarksTool(Tool):
    """Returns an organization's external ratings (FMTI, FLI) and Epoch model statistics."""

    name = "company_benchmarks"
    description = (
        "External ratings of an AI company: Stanford Foundation Model Transparency Index scores, "
        "FLI AI Safety Index grades and Epoch AI model counts. Args: organization (name or slug)."
    )
    required_args = ("organization",)

    def __init__(
        self,
        benchmarks: BenchmarkService,
        organizations: OrganizationService,
        sources: SourceCatalog,
    ) -> None:
        """Wrap the benchmark and organization services and the source registry."""
        self._benchmarks = benchmarks
        self._organizations = organizations
        self._sources = sources

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Resolve the name and return headline ratings; unknown names are an empty result."""
        name = action.organization or ""
        slug = resolve_organization(self._organizations, name)
        if slug is None:
            return ToolResult(tool=self.name, data={"organization": name, "found": False})
        try:
            found = self._benchmarks.for_organization(slug)
        except NotFoundError:
            return ToolResult(tool=self.name, data={"organization": name, "found": False})
        models = found.models
        data: dict[str, Any] = {
            "organization": found.slug,
            "found": True,
            "ratings": [
                {
                    "source": r.source,
                    "edition": r.edition,
                    "rated_entity": r.organization_key,
                    "metric": r.metric,
                    "value_num": r.value_num,
                    "value_text": r.value_text,
                }
                for r in _headline_ratings(found.ratings)
            ],
            "models": None
            if models is None
            else {
                "notable_models": models.notable_models,
                "frontier_models": models.frontier_models,
                "latest_model": models.latest_model,
                "latest_model_date": None
                if models.latest_model_date is None
                else models.latest_model_date.isoformat(),
            },
            "attribution": list(self._sources.attribution(found.source_ids)),
        }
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
    usage: UsageService | None = None,
    disclosures: DisclosureService | None = None,
    atlas: AtlasService | None = None,
    benchmarks: BenchmarkService | None = None,
    sources: SourceCatalog | None = None,
) -> Sequence[Tool]:
    """Return the built-in tools in prompt order (optional tools only when wired)."""
    tools: list[Tool] = [
        SemanticSearchTool(search),
        IncidentLookupTool(incidents),
        RelatedIncidentsTool(graph, db),
        OrganizationProfileTool(organizations),
        RiskStatisticsTool(analytics),
    ]
    if mitigations is not None:
        tools.append(MitigationSearchTool(mitigations))
    if sources is not None:
        if usage is not None:
            tools.append(AiUsageTool(usage, sources))
        if disclosures is not None:
            tools.append(VendorDisclosuresTool(disclosures, sources))
        if atlas is not None:
            tools.append(AtlasTechniquesTool(atlas, sources))
        if benchmarks is not None:
            tools.append(CompanyBenchmarksTool(benchmarks, organizations, sources))
    return tuple(tools)
