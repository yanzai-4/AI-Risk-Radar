"""Value types of the risk assessment (request, ranked risks, subdomain shares)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, computed_field

from risk_radar.domain.models import SearchFilters
from risk_radar.services._json import to_jsonable

RiskLevel = Literal["high", "elevated", "low"]
HIGH_RISK_SCORE = 0.25
ELEVATED_RISK_SCORE = 0.12


def risk_level(score: float) -> RiskLevel:
    """Map a combined risk score to its level (>= 0.25 high, >= 0.12 elevated, else low)."""
    if score >= HIGH_RISK_SCORE:
        return "high"
    if score >= ELEVATED_RISK_SCORE:
        return "elevated"
    return "low"


@dataclass(frozen=True, slots=True)
class AssessmentRequest:
    """What the user wants assessed: a system description plus retrieval options."""

    description: str
    k: int = 10
    year_from: int | None = None
    year_to: int | None = None
    risk_domains: tuple[str, ...] = ()
    include_summary: bool = True

    @property
    def filters(self) -> SearchFilters:
        """Return the retrieval filters of this request."""
        return SearchFilters(
            year_from=self.year_from, year_to=self.year_to, risk_domains=self.risk_domains
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return to_jsonable(self)


class RankedRisk(BaseModel):
    """One MIT risk domain with its combined score and the evidence behind it."""

    model_config = ConfigDict(frozen=True)

    domain: str
    score: float
    classifier_probability: float | None
    neighbour_share: float
    supporting_incident_ids: tuple[int, ...] = ()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def level(self) -> RiskLevel:
        """Return the risk level derived from the score."""
        return risk_level(self.score)


class SubdomainShare(BaseModel):
    """Score-weighted share of one MIT subdomain among the similar incidents."""

    model_config = ConfigDict(frozen=True)

    subdomain: str
    share: float
