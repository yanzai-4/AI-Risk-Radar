"""Immutable DTOs for external sources and AI-vendor data (shared contract; no infrastructure)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

#: The five AI vendors whose public data M8 ingests (lower-case keys used everywhere).
VENDORS: tuple[str, ...] = ("openai", "anthropic", "google", "microsoft", "meta")
#: Kinds of vendor disclosures.
DISCLOSURE_KINDS: tuple[str, ...] = ("threat_case", "self_incident", "notice")
#: How AI was involved in a disclosed case ('agent': the vendor's own model took the action itself).
AI_ROLES: tuple[str, ...] = ("misused", "target", "both", "agent")
#: Where a self-disclosed model incident happened (simulations are never curated).
DISCLOSURE_SETTINGS: tuple[str, ...] = (
    "training",
    "evaluation",
    "internal_deployment",
    "external_deployment",
)
#: MIT causal dimensions stored on incidents.
CAUSAL_DIMENSIONS: tuple[str, ...] = ("entity", "intent", "timing")


@dataclass(frozen=True, slots=True)
class IncidentLink:
    """An external page that records the same incident (e.g. the OECD AI Incidents Monitor)."""

    source: str
    url: str
    external_id: str | None = None


@dataclass(frozen=True, slots=True)
class IncidentRating:
    """A third-party rating of one incident (e.g. MIT AI Incident Tracker harm severity 1-5)."""

    source: str
    highest_severity: int | None
    llm_subdomain: str | None = None
    ai_system: str | None = None
    snapshot_date: date | None = None


@dataclass(frozen=True, slots=True)
class CausalLabels:
    """Human MIT causal taxonomy labels of one incident."""

    entity: str | None
    intent: str | None
    timing: str | None


@dataclass(frozen=True, slots=True)
class GmfLabels:
    """Published GMF (goals, methods, failures) labels of one incident."""

    known_goals: tuple[str, ...] = ()
    potential_goals: tuple[str, ...] = ()
    known_technologies: tuple[str, ...] = ()
    potential_technologies: tuple[str, ...] = ()
    known_failures: tuple[str, ...] = ()
    potential_failures: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CsetLabels:
    """Published CSETv1 harm labels of one incident (raw CSET values such as 'yes')."""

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
    harm_distribution_basis: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CausalMix:
    """Similarity-weighted causal label shares among similar incidents (each mapping sums to 1)."""

    entity: Mapping[str, float]
    intent: Mapping[str, float]
    timing: Mapping[str, float]
    labelled: int


@dataclass(frozen=True, slots=True)
class DisclosureRef:
    """One vendor-disclosed case: a threat case, a self-reported model incident or a notice."""

    disclosure_id: str
    vendor: str
    kind: str
    title: str
    summary: str
    mit_subdomain: str
    mit_risk_domain: str
    ai_role: str
    published_date: date
    report_title: str
    report_url: str
    page_ref: str
    category_vendor: str | None = None
    setting: str | None = None
    actor_origin: str | None = None
    incident_date: date | None = None
    discovered_date: date | None = None
    case_url: str | None = None
    models: tuple[str, ...] = ()
    organization_slug: str | None = None


@dataclass(frozen=True, slots=True)
class DisclosureHit:
    """A disclosure returned by semantic search with its similarity score."""

    disclosure: DisclosureRef
    score: float


@dataclass(frozen=True, slots=True)
class DisclosureCount:
    """Number of disclosures of one vendor for one key (vendor category or MIT domain)."""

    vendor: str
    key: str
    count: int


@dataclass(frozen=True, slots=True)
class DisclosureLag:
    """Days between a self-disclosed incident and its first publication."""

    disclosure_id: str
    vendor: str
    title: str
    incident_date: date
    published_date: date
    lag_days: int


@dataclass(frozen=True, slots=True)
class DisclosureStats:
    """Counts by vendor category and MIT domain, disclosure lags and per-vendor totals."""

    by_category: tuple[DisclosureCount, ...]
    by_domain: tuple[DisclosureCount, ...]
    lags: tuple[DisclosureLag, ...]
    totals: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class AtlasMitigationRef:
    """A MITRE ATLAS mitigation linked to a technique."""

    atlas_id: str
    name: str
    categories: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AtlasTechniqueRef:
    """A MITRE ATLAS technique with its tactics, mitigations and match score."""

    atlas_id: str
    name: str
    description: str
    score: float
    tactics: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ()
    maturity: str | None = None
    mitigations: tuple[AtlasMitigationRef, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkActivityMatch:
    """An O*NET intermediate work activity (IWA) matched to a text, with its general activity."""

    iwa_code: str
    title: str
    gwa_code: str
    gwa_title: str
    score: float


@dataclass(frozen=True, slots=True)
class VendorMetric:
    """One published vendor usage metric; `unit` is 'share', 'pct', 'score' or 'index'."""

    vendor: str
    dataset: str
    release: str
    period_start: date
    period_end: date
    metric: str
    value: float
    unit: str


@dataclass(frozen=True, slots=True)
class ActivityUsage:
    """Vendor metrics of one matched work activity."""

    match: WorkActivityMatch
    metrics: tuple[VendorMetric, ...] = ()


@dataclass(frozen=True, slots=True)
class OccupationUsage:
    """Vendor metrics of one SOC occupation group linked to the matched activities."""

    soc_code: str
    title: str | None
    metrics: tuple[VendorMetric, ...] = ()


@dataclass(frozen=True, slots=True)
class UsageContext:
    """How AI is used for the kind of work a text describes, per vendor (descriptive only)."""

    activities: tuple[ActivityUsage, ...]
    occupations: tuple[OccupationUsage, ...] = ()
    source_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OrgRating:
    """One external rating of an organization (e.g. FMTI total score, FLI grade)."""

    source: str
    edition: str
    metric: str
    value_num: float | None = None
    value_text: str | None = None
    url: str | None = None
    #: The rated entity as the source names it (e.g. 'Google DeepMind' shown on the Google page).
    organization_key: str | None = None


@dataclass(frozen=True, slots=True)
class OrgModelStats:
    """Epoch AI model statistics of one organization."""

    notable_models: int
    frontier_models: int
    latest_model: str | None = None
    latest_model_date: date | None = None
    max_training_compute_flop: float | None = None


@dataclass(frozen=True, slots=True)
class OrgBenchmarks:
    """External ratings and model statistics of one organization."""

    slug: str
    ratings: tuple[OrgRating, ...] = ()
    models: OrgModelStats | None = None
    source_ids: tuple[str, ...] = ()
