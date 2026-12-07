"""IncidentService detail extras, similar-incident severity and detail source ids."""

from __future__ import annotations

from datetime import date

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import IncidentLinkRow, IncidentRatingRow
from risk_radar.db.session import Database
from risk_radar.domain.external import (
    CausalLabels,
    CsetLabels,
    GmfLabels,
    IncidentLink,
    IncidentRating,
)
from risk_radar.external.schema import INCIDENT_LINKS, INCIDENT_RATINGS
from risk_radar.ingestion.schema import content_hash_of
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.services.incidents import IncidentService, incident_source_ids
from risk_radar.services.search import SimilarIncidentSearch
from risk_radar.services.versions import DataVersionProvider

OECD_112 = "https://oecd.ai/en/incidents/2023-01-20-52f2"
SNAPSHOT = date(2026, 12, 7)
SEVERITY = {4: 3, 95: 3, 112: 1}


def _hashed(spec: object, **values: object) -> dict[str, object]:
    """Return a record with its content hash for the given frame spec."""
    record = {name: values.get(name) for name in spec.payload_columns}  # type: ignore[attr-defined]
    record["content_hash"] = content_hash_of(record, spec)  # type: ignore[arg-type]
    return record


@pytest.fixture
def extras(db: Database) -> Database:
    """Add one OECD link and three MIT Tracker ratings to the mini database."""
    sync = BulkSynchronizer(db)
    sync.sync(
        IncidentLinkRow,
        [
            _hashed(
                INCIDENT_LINKS,
                incident_id=112,
                source="oecd_aim",
                url=OECD_112,
                external_id="2023-01-20-52f2",
            )
        ],
        snapshot_id="aiid-oecd-2026-07-30",
    )
    systems = {4: "Uber autonomous vehicle", 95: "HireVue AI hiring system (HireVue)", 112: None}
    sync.sync(
        IncidentRatingRow,
        [
            _hashed(
                INCIDENT_RATINGS,
                incident_id=i,
                source="mit_tracker",
                highest_severity=s,
                llm_subdomain="7.3. Lack of capability or robustness",
                ai_system=systems[i],
                snapshot_date=SNAPSHOT,
            )
            for i, s in SEVERITY.items()
        ],
        snapshot_id="mit-tracker-20261207",
    )
    return db


@pytest.fixture
def service(
    extras: Database, cache: CacheService, versions: DataVersionProvider
) -> IncidentService:
    """Return the incident service over the database with extras."""
    return IncidentService(extras, cache, versions, max_page_size=5)


def test_detail_has_rating_causal_and_cset(service: IncidentService) -> None:
    """Incident 4: MIT Tracker rating, human causal labels, published CSET, unpublished GMF."""
    detail = service.get_detail(4)
    assert detail.links == ()
    assert detail.ratings == (
        IncidentRating(
            "mit_tracker",
            3,
            "7.3. Lack of capability or robustness",
            "Uber autonomous vehicle",
            SNAPSHOT,
        ),
    )
    assert detail.causal == CausalLabels("AI", "Unintentional", "Post-deployment")
    assert detail.gmf is None
    assert detail.cset == CsetLabels(
        harm_domain="yes",
        tangible_harm="tangible harm definitively occurred",
        ai_harm_level="AI tangible harm event",
        ai_system="yes",
        clear_link_to_technology="yes",
        impact_on_critical_services="no",
        rights_violation="no",
        involving_minor="no",
        detrimental_content="no",
        protected_characteristic="no",
        harm_distribution_basis=("none",),
    )


def test_detail_has_oecd_link_and_published_gmf(service: IncidentService) -> None:
    """Incident 112 carries its OECD link; incident 72 its published GMF labels."""
    assert service.get_detail(112).links == (IncidentLink("oecd_aim", OECD_112, "2023-01-20-52f2"),)
    gmf = service.get_detail(72).gmf
    assert gmf == GmfLabels(
        known_goals=("Translation",),
        known_technologies=(
            "Convolutional Neural Network",
            "Recurrent Neural Network",
            "Distributional Learning",
        ),
        potential_technologies=(
            "Intermediate modeling",
            "Classification",
            "Multimodal Learning",
            "Image Classification",
        ),
        known_failures=("Dataset Imbalance", "Distributional Bias"),
        potential_failures=("Generalization Failure",),
    )


def test_detail_without_extras(service: IncidentService) -> None:
    """An incident without extras keeps the defaults."""
    detail = service.get_detail(90002)
    assert (detail.links, detail.ratings, detail.causal, detail.gmf, detail.cset) == (
        (),
        (),
        None,
        None,
        None,
    )


def test_detail_is_still_cached(service: IncidentService) -> None:
    """The extended detail is cached like before (same object on a hit)."""
    assert service.get_detail(112) is service.get_detail(112)


def test_source_ids_follow_content_and_are_registered(service: IncidentService) -> None:
    """Source ids list exactly what the detail shows, and each id is in the registry."""
    assert incident_source_ids(service.get_detail(112)) == (
        "aiid",
        "mit_risk_repository",
        "gmf",
        "cset_harm",
        "aiid_oecd",
        "oecd_aim",
        "mit_tracker",
    )
    assert incident_source_ids(service.get_detail(90002)) == ("aiid",)
    catalog = SourceCatalog()
    for incident_id in (4, 72, 112, 90002):
        for source_id in incident_source_ids(service.get_detail(incident_id)):
            catalog.get(source_id)


def test_similar_incidents_carry_severity(
    extras: Database, similar_search: SimilarIncidentSearch
) -> None:
    """Every hit has the MIT Tracker severity of its incident, or None."""
    hits = similar_search.search("autonomous vehicle hit a pedestrian", k=20)
    assert hits
    assert {h.incident.incident_id: h.severity for h in hits} == {
        h.incident.incident_id: SEVERITY.get(h.incident.incident_id) for h in hits
    }
    assert any(h.severity is not None for h in hits)
