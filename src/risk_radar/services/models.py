"""Value types of the risk assessment (request, ranked risks, subdomain shares)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict

from risk_radar.domain.models import SearchFilters
from risk_radar.services._json import to_jsonable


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


class SubdomainShare(BaseModel):
    """Score-weighted share of one MIT subdomain among the similar incidents."""

    model_config = ConfigDict(frozen=True)

    subdomain: str
    share: float
