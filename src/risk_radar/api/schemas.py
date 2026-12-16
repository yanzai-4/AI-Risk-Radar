"""Pydantic request and response models of the HTTP API (never ORM objects)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, create_model

from risk_radar.agent.agent import MAX_QUESTION_CHARS
from risk_radar.core.config import ApiSettings
from risk_radar.domain.external import (
    ActivityUsage,
    AtlasTechniqueRef,
    DisclosureCount,
    DisclosureLag,
    DisclosureRef,
    OccupationUsage,
    OrgModelStats,
    OrgRating,
)
from risk_radar.domain.models import MAX_YEAR, MIN_YEAR
from risk_radar.knowledge.sources import SourceEntry


class OutModel(BaseModel):
    """Base for response models: built from service results via attributes."""

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def of(cls, value: Any) -> Any:
        """Convert a service result (dataclass, model or mapping) into this response model."""
        return cls.model_validate(value, from_attributes=True)


# ------------------------------------------------------------------- health


class HealthOut(OutModel):
    """Liveness response."""

    status: str
    version: str


class ReadyOut(OutModel):
    """Readiness response: one status per dependency plus versions."""

    status: str
    checks: dict[str, str]
    active_model_version: str | None
    data_version: str | None


# ---------------------------------------------------------------- incidents


class RiskLabelOut(OutModel):
    """Risk domain label and its origin."""

    domain: str
    subdomain: str | None
    source: str
    model_version: str | None = None
    confidence: float | None = None


class IncidentSummaryOut(OutModel):
    """Compact incident view."""

    incident_id: int
    title: str
    incident_date: date | None
    year: int | None
    risk: RiskLabelOut | None
    deployers: list[str] = []


class IncidentPageOut(OutModel):
    """One keyset page of incidents; `next_cursor` is None at the end, `total` counts all pages."""

    items: list[IncidentSummaryOut]
    next_cursor: int | None
    total: int


class ReportRefOut(OutModel):
    """News report metadata and link."""

    report_number: int
    title: str
    url: str
    source_domain: str | None
    date_published: date | None
    language: str | None


class IncidentLinkOut(OutModel):
    """An external page that records the same incident (e.g. OECD AIM)."""

    source: str
    url: str
    external_id: str | None = None


class IncidentRatingOut(OutModel):
    """A third-party rating of the incident (MIT AI Incident Tracker: LLM severity 1-5)."""

    source: str
    highest_severity: int | None
    llm_subdomain: str | None = None
    ai_system: str | None = None
    snapshot_date: date | None = None


class CausalLabelsOut(OutModel):
    """Human MIT causal taxonomy labels."""

    entity: str | None
    intent: str | None
    timing: str | None


class GmfLabelsOut(OutModel):
    """Published GMF goals, technologies and technical failures."""

    known_goals: list[str] = []
    potential_goals: list[str] = []
    known_technologies: list[str] = []
    potential_technologies: list[str] = []
    known_failures: list[str] = []
    potential_failures: list[str] = []


class CsetLabelsOut(OutModel):
    """Published CSETv1 harm labels (raw CSET values such as 'yes', 'maybe')."""

    harm_domain: str | None = None
    tangible_harm: str | None = None
    ai_harm_level: str | None = None
    ai_system: str | None = None
    clear_link_to_technology: str | None = None
    impact_on_critical_services: str | None = None
    rights_violation: str | None = None
    involving_minor: str | None = None
    detrimental_content: str | None = None
    protected_characteristic: str | None = None
    harm_distribution_basis: list[str] = []


class IncidentDetailOut(OutModel):
    """Full incident view."""

    summary: IncidentSummaryOut
    description: str
    developers: list[str]
    harmed_parties: list[str]
    reports: list[ReportRefOut]
    classifications: dict[str, dict[str, Any]]
    canonical_incident_id: int | None = None
    links: list[IncidentLinkOut] = []
    ratings: list[IncidentRatingOut] = []
    causal: CausalLabelsOut | None = None
    gmf: GmfLabelsOut | None = None
    cset: CsetLabelsOut | None = None
    source_ids: list[str] = []
    attribution: list[str] = []


class AuditEntryOut(OutModel):
    """One audit-log entry."""

    entity_table: str
    entity_key: str
    action: str
    changes: dict[str, Any]
    actor: str
    request_id: str | None
    run_id: str | None
    created_at: datetime


class AuditHistoryOut(OutModel):
    """Latest audit entries of an incident, newest first."""

    items: list[AuditEntryOut]


class RelatedIncidentOut(OutModel):
    """A graph-related incident with the reasons for the link."""

    incident_id: int
    title: str
    score: float
    reasons: list[str] = []


class RelatedIncidentsOut(OutModel):
    """Related incidents; `warnings` explains a degraded (graph unavailable) answer."""

    incident_id: int
    items: list[RelatedIncidentOut]
    warnings: list[str] = []


# ------------------------------------------------------------------- search


class SimilarIncidentOut(OutModel):
    """A similar incident, its similarity score and its MIT AI Incident Tracker severity."""

    incident: IncidentSummaryOut
    score: float
    severity: int | None = None


class SimilarSearchOut(OutModel):
    """Similar incidents, best first, with the registry ids of the external data shown."""

    items: list[SimilarIncidentOut]
    source_ids: list[str] = []
    attribution: list[str] = []


# -------------------------------------------------------------- mitigations


class MitigationOut(OutModel):
    """A cited mitigation from the MIT AI Risk Mitigation Repository."""

    mitigation_id: str
    name: str
    definition: str
    risk_domain: str | None
    risk_subdomain: str | None
    actor: str | None
    lifecycle_stage: str | None
    nist_function: str | None
    source_reference: str | None
    source_url: str | None
    score: float | None = None


class MitigationPageOut(OutModel):
    """One keyset page of mitigations plus the CC BY 4.0 attribution."""

    items: list[MitigationOut]
    next_cursor: int | None
    attribution: str


# ------------------------------------------------------------ organizations


class OrganizationOut(OutModel):
    """Canonical organization reference."""

    slug: str
    display_name: str


class OrganizationListOut(OutModel):
    """Organizations matching a prefix."""

    items: list[OrganizationOut]


class OrganizationNamesOut(OutModel):
    """Display names keyed by slug; unknown slugs are omitted."""

    names: dict[str, str]


class OrganizationGraphOut(OutModel):
    """Graph view of an organization."""

    slug: str
    display_name: str
    incidents_by_role: dict[str, int] = {}
    top_risk_domains: list[tuple[str, int]] = []
    co_involved: list[tuple[str, int]] = []


class OrganizationProfileOut(OutModel):
    """Organization profile (graph part omitted with a warning when the graph is down)."""

    organization: OrganizationOut
    incidents_by_role: dict[str, int]
    incident_count: int
    recent_incidents: list[IncidentSummaryOut]
    graph: OrganizationGraphOut | None
    warnings: list[str] = []


# ------------------------------------------------------- external data (M8)


class SourcesOut(OutModel):
    """The source registry and the hash of its file."""

    registry_sha256: str
    items: list[SourceEntry]


class UsageMatchOut(OutModel):
    """Matched work activities with vendor metrics (descriptive only) and attribution."""

    activities: list[ActivityUsage]
    occupations: list[OccupationUsage]
    source_ids: list[str]
    warnings: list[str]
    attribution: list[str]


class DisclosurePageOut(OutModel):
    """One keyset page of vendor disclosures, the filtered total and attribution."""

    items: list[DisclosureRef]
    next_cursor: str | None
    total: int
    attribution: list[str]


class DisclosureStatsOut(OutModel):
    """Disclosure counts by vendor category and MIT domain, lags, totals and attribution."""

    by_category: list[DisclosureCount]
    by_domain: list[DisclosureCount]
    lags: list[DisclosureLag]
    totals: dict[str, int]
    attribution: list[str]


class AtlasTechniquesOut(OutModel):
    """MITRE ATLAS techniques matched to a query, with attribution."""

    items: list[AtlasTechniqueRef]
    attribution: list[str]


class OrgBenchmarksOut(OutModel):
    """External ratings and Epoch model statistics of an organization, with attribution."""

    slug: str
    ratings: list[OrgRating]
    models: OrgModelStats | None
    source_ids: list[str]
    attribution: list[str]


# ---------------------------------------------------------------- analytics


class StatsOverviewOut(OutModel):
    """Headline counts and versions of the loaded data."""

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    incidents: int
    reports: int
    labeled_incidents: int
    mitigations: int
    snapshot_id: str
    snapshot_date: date
    model_version: str | None
    data_version: str


class IncidentMapOut(OutModel):
    """2D incident map: rows `[id, x, y, domain, year, title]`, x/y in 0..1, domain 0..7."""

    method: str
    columns: list[str]
    rows: list[tuple[int, float, float, int, int | None, str]]
    data_version: str


class AnalyticsOut(OutModel):
    """Analytics records plus metadata (and registry ids when a route reports them)."""

    columns: list[str]
    rows: list[dict[str, Any]]
    total: int
    partial_period_end: date | None = None
    source_ids: list[str] = []
    attribution: list[str] = []


class CandidateScoreOut(OutModel):
    """Cross-validation scores of one candidate: fold means plus the macro-F1 spread."""

    macro_f1_mean: float
    macro_f1_std: float
    accuracy_mean: float


class BaselineScoreOut(OutModel):
    """Expected macro-F1 and accuracy of a trivial guesser on the same class counts."""

    macro_f1: float
    accuracy: float


class ModelReportOut(OutModel):
    """Evaluation report of the active model."""

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    model_version: str
    best_candidate: str
    n_samples: int
    candidates: dict[str, CandidateScoreOut]
    baselines: dict[str, BaselineScoreOut]
    confusion_labels: list[str]
    confusion_matrix: list[list[int]]
    per_class: dict[str, dict[str, float]]
    dropped_labels: list[str]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def candidates_macro_f1(self) -> dict[str, float]:
        """Deprecated: mean macro-F1 per candidate, kept for web builds older than 1.7.1."""
        return {name: score.macro_f1_mean for name, score in self.candidates.items()}


# --------------------------------------------------------------------- chat


class ChatSessionCreate(BaseModel):
    """Request body of `POST /chat/sessions`."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=200)
    assessment_id: UUID | None = None


class ChatSessionOut(OutModel):
    """Identifier of a new chat session."""

    session_id: str


class EvidenceOut(OutModel):
    """A piece of evidence used by the assistant."""

    incident_id: int | None = None
    title: str | None = None
    snippet: str | None = None
    score: float | None = None
    source: str | None = None


class ChatTurnOut(OutModel):
    """Assistant answer for one user message."""

    session_id: str
    message_id: Any
    answer: str
    citations: list[Any]
    evidence: list[EvidenceOut]
    mode: str
    follow_ups: list[str]
    warnings: list[str]
    created_at: datetime
    #: `ai_limit` when a usage limit forced the offline answer; otherwise null.
    notice: str | None = None


class ChatMessageOut(OutModel):
    """One stored chat message."""

    message_id: Any
    role: str
    content: str
    citations: list[Any]
    mode: str | None
    created_at: datetime


class ChatMessagesOut(OutModel):
    """Messages of a chat session, oldest first."""

    items: list[ChatMessageOut]


# --------------------------------------------------- settings-bound request models


@dataclass(frozen=True, slots=True)
class RequestModels:
    """Request bodies whose limits come from `ApiSettings` (documented in OpenAPI)."""

    similar_search: type[BaseModel]
    assessment: type[BaseModel]
    chat_message: type[BaseModel]
    usage_match: type[BaseModel]


def build_request_models(api: ApiSettings) -> RequestModels:
    """Create the request body models with the configured limits."""
    config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    def text() -> Any:
        """Return a non-blank text field bounded by `max_text_chars`."""
        return Field(min_length=1, max_length=api.max_text_chars)

    def k() -> Any:
        """Return the `k` field bounded by `max_k`."""
        return Field(default=10, ge=1, le=api.max_k)

    def year() -> Any:
        """Return an optional year field."""
        return Field(default=None, ge=MIN_YEAR, le=MAX_YEAR)

    def domains() -> Any:
        """Return the optional list of MIT risk domains."""
        return Field(default_factory=list, max_length=7)

    similar = create_model(
        "SimilarSearchRequest",
        __config__=config,
        text=(str, text()),
        k=(int, k()),
        year_from=(int | None, year()),
        year_to=(int | None, year()),
        risk_domains=(list[str], domains()),
    )
    assessment = create_model(
        "AssessmentCreateRequest",
        __config__=config,
        description=(str, text()),
        k=(int, k()),
        year_from=(int | None, year()),
        year_to=(int | None, year()),
        risk_domains=(list[str], domains()),
        include_summary=(bool, True),
    )
    chat = create_model(
        "ChatMessageRequest",
        __config__=config,
        message=(str, Field(min_length=1, max_length=min(api.max_text_chars, MAX_QUESTION_CHARS))),
    )
    usage = create_model("UsageMatchRequest", __config__=config, text=(str, text()))
    return RequestModels(
        similar_search=similar, assessment=assessment, chat_message=chat, usage_match=usage
    )
