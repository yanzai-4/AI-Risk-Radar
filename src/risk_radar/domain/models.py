"""Immutable data-transfer objects passed between repositories, services and the API."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Generic, TypeVar

from risk_radar.core.errors import InputValidationError
from risk_radar.domain.enums import AuditAction, RiskLabelSource
from risk_radar.domain.external import (
    CausalLabels,
    CsetLabels,
    GmfLabels,
    IncidentLink,
    IncidentRating,
)
from risk_radar.domain.risk import MIT_RISK_DOMAINS

T = TypeVar("T")

MIN_YEAR = 1900
MAX_YEAR = 2100


@dataclass(frozen=True, slots=True)
class SearchFilters:
    """Optional filters for incident search (vector or relational)."""

    year_from: int | None = None
    year_to: int | None = None
    risk_domains: tuple[str, ...] = ()
    exclude_incident_ids: tuple[int, ...] = ()

    def validate(self) -> SearchFilters:
        """Raise InputValidationError for reversed/out-of-range years or unknown domains."""
        for name in ("year_from", "year_to"):
            year = getattr(self, name)
            if year is not None and not MIN_YEAR <= year <= MAX_YEAR:
                raise InputValidationError(f"{name} out of range", details={name: year})
        if (
            self.year_from is not None
            and self.year_to is not None
            and self.year_from > self.year_to
        ):
            raise InputValidationError(
                "year_from must be <= year_to",
                details={"year_from": self.year_from, "year_to": self.year_to},
            )
        unknown = [d for d in self.risk_domains if d not in MIT_RISK_DOMAINS]
        if unknown:
            raise InputValidationError("unknown risk domain", details={"risk_domains": unknown})
        return self


@dataclass(frozen=True, slots=True)
class OrganizationRef:
    """An organization or affected group referenced by slug."""

    slug: str
    display_name: str


@dataclass(frozen=True, slots=True)
class ReportRef:
    """Metadata and link of one news report (no article text is stored)."""

    report_number: int
    title: str
    url: str
    source_domain: str | None
    date_published: date | None
    language: str | None


@dataclass(frozen=True, slots=True)
class RiskLabel:
    """A risk-domain label with its origin (human annotation or model prediction)."""

    domain: str
    subdomain: str | None
    source: RiskLabelSource
    model_version: str | None = None
    confidence: float | None = None


@dataclass(frozen=True, slots=True)
class IncidentSummary:
    """Compact incident view used in lists and search results."""

    incident_id: int
    title: str
    incident_date: date | None
    year: int | None
    risk: RiskLabel | None
    deployers: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IncidentDetail:
    """Full incident view with entities, reports and taxonomy attributes."""

    summary: IncidentSummary
    description: str
    developers: tuple[str, ...]
    harmed_parties: tuple[str, ...]
    reports: tuple[ReportRef, ...]
    classifications: Mapping[str, Mapping[str, Any]]
    canonical_incident_id: int | None = None
    links: tuple[IncidentLink, ...] = ()
    ratings: tuple[IncidentRating, ...] = ()
    causal: CausalLabels | None = None
    gmf: GmfLabels | None = None
    cset: CsetLabels | None = None


@dataclass(frozen=True, slots=True)
class SimilarIncident:
    """An incident returned by semantic search with its similarity score."""

    incident: IncidentSummary
    score: float
    severity: int | None = None


@dataclass(frozen=True, slots=True)
class RiskPrediction:
    """Classifier output for one text: best label plus the full probability map."""

    label: str
    probabilities: Mapping[str, float]
    model_version: str


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One recorded change of a row, read back from the audit log."""

    entity_table: str
    entity_key: str
    action: AuditAction
    changes: Mapping[str, Any]
    actor: str
    request_id: str | None
    run_id: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class MitigationRef:
    """A recommended mitigation from the MIT AI Risk Mitigation Repository, with its source."""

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


@dataclass(frozen=True, slots=True)
class Page(Generic[T]):
    """A keyset-paginated slice of results."""

    items: Sequence[T]
    next_cursor: int | str | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)
