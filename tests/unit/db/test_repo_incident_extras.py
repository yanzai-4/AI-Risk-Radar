"""IncidentExtrasRepository: active rows only, batched IN queries, causal and taxonomy reads."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest

from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import Classification, Incident, IncidentLinkRow, IncidentRatingRow
from risk_radar.db.repositories.incident_extras import IncidentExtrasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import CausalLabels, IncidentLink, IncidentRating
from risk_radar.external.schema import INCIDENT_LINKS, INCIDENT_RATINGS
from risk_radar.ingestion.schema import CLASSIFICATIONS

URL_A = "https://oecd.ai/en/incidents/2022-01-10-5735"
URL_B = "https://oecd.ai/en/incidents/2022-01-30-0121"
URL_C = "https://oecd.ai/en/incidents/2023-01-20-52f2"


@pytest.fixture
def db(
    audited_db: Database,
    make_incident: Callable[..., dict[str, Any]],
    record_factory: Callable[..., dict[str, Any]],
) -> Database:
    """Seed incidents, links (one later soft-deleted), ratings and classifications."""
    sync = BulkSynchronizer(audited_db)
    incidents = [
        make_incident(
            1,
            year=2018,
            month=3,
            mit_entity="AI",
            mit_intent="Intentional",
            mit_timing="Post-deployment",
        ),
        make_incident(2, year=2020, mit_entity="human ", mit_timing="Robot"),
        make_incident(3, year=2021),
        make_incident(4, year=2018, canonical_incident_id=1, mit_entity="AI"),
        make_incident(5, mit_entity="Other", mit_intent="Other", mit_timing="Other"),
    ]
    sync.sync(Incident, incidents, snapshot_id="aiid-test")
    link = lambda iid, url, ext: record_factory(  # noqa: E731
        INCIDENT_LINKS, incident_id=iid, source="oecd_aim", url=url, external_id=ext
    )
    links = [
        link(1, URL_B, "2022-01-30-0121"),
        link(1, URL_A, "2022-01-10-5735"),
        link(2, URL_C, None),
    ]
    sync.sync(IncidentLinkRow, links, snapshot_id="oecd-a")
    sync.sync(IncidentLinkRow, [links[1], links[2]], snapshot_id="oecd-b")
    rating = lambda iid, source, sev: record_factory(  # noqa: E731
        INCIDENT_RATINGS,
        incident_id=iid,
        source=source,
        highest_severity=sev,
        llm_subdomain="7.3. Lack of capability or robustness",
        ai_system="X",
        snapshot_date=date(2026, 12, 7),
    )
    ratings = [rating(1, "mit_tracker", 4), rating(2, "mit_tracker", None), rating(3, "other", 5)]
    sync.sync(IncidentRatingRow, ratings, snapshot_id="mit-tracker-20261207")
    classification = lambda ns, iid, published, attrs: record_factory(  # noqa: E731
        CLASSIFICATIONS, namespace=ns, incident_id=iid, published=published, attributes=attrs
    )
    sync.sync(
        Classification,
        [
            classification("GMF", 1, True, {"Known AI Goal": "Translation"}),
            classification("CSETv1", 1, False, {"Harm Domain": "yes"}),
            classification("MIT", 1, True, {"Entity": "AI"}),
            classification("GMF", 2, None, {"Known AI Goal": "Chatbot"}),
        ],
        snapshot_id="aiid-test",
    )
    return audited_db


def test_active_incident_ids_exclude_duplicates(db: Database) -> None:
    """Duplicates (canonical id set) are not active."""
    with UnitOfWork(db) as uow:
        assert uow.repo(IncidentExtrasRepository).active_incident_ids() == {1, 2, 3, 5}


def test_links_are_active_sorted_and_grouped(db: Database) -> None:
    """Soft-deleted links are hidden; ids without links are absent; order is source, url."""
    with UnitOfWork(db) as uow:
        links = uow.repo(IncidentExtrasRepository).links_for([1, 2, 3, 1])
    assert links == {
        1: (IncidentLink("oecd_aim", URL_A, "2022-01-10-5735"),),
        2: (IncidentLink("oecd_aim", URL_C, None),),
    }


def test_lookups_batch_large_id_lists(db: Database) -> None:
    """More than 1000 ids are queried in batches and give the same answer."""
    ids = list(range(1, 2501))
    with UnitOfWork(db) as uow:
        repo = uow.repo(IncidentExtrasRepository)
        assert set(repo.links_for(ids)) == {1, 2}
        assert repo.severity_for(ids) == {1: 4}
    with UnitOfWork(db) as uow:
        assert uow.repo(IncidentExtrasRepository).links_for([]) == {}


def test_ratings_and_severity(db: Database) -> None:
    """Ratings map to DTOs; severity only uses non-null MIT Tracker values."""
    with UnitOfWork(db) as uow:
        repo = uow.repo(IncidentExtrasRepository)
        ratings = repo.ratings_for([1, 2, 3])
        severity = repo.severity_for([1, 2, 3])
    assert ratings[1] == (
        IncidentRating(
            "mit_tracker", 4, "7.3. Lack of capability or robustness", "X", date(2026, 12, 7)
        ),
    )
    assert ratings[2][0].highest_severity is None
    assert ratings[3][0].source == "other"
    assert severity == {1: 4}


def test_causal_for_canonicalises_and_skips_empty(db: Database) -> None:
    """Causal labels are canonical; incidents without any known label are absent."""
    with UnitOfWork(db) as uow:
        causal = uow.repo(IncidentExtrasRepository).causal_for([1, 2, 3])
    assert causal == {
        1: CausalLabels("AI", "Intentional", "Post-deployment"),
        2: CausalLabels("Human", None, None),
    }


def test_published_taxonomies_only(db: Database) -> None:
    """Unpublished (False or NULL) classifications are excluded."""
    with UnitOfWork(db) as uow:
        repo = uow.repo(IncidentExtrasRepository)
        assert repo.published_taxonomies(1) == {
            "GMF": {"Known AI Goal": "Translation"},
            "MIT": {"Entity": "AI"},
        }
        assert repo.published_taxonomies(2) == {}


def test_causal_frame_has_contract_columns(db: Database) -> None:
    """The causal frame lists active incidents with canonical labels and contract dtypes."""
    with UnitOfWork(db) as uow:
        frame = uow.repo(IncidentExtrasRepository).causal_frame()
    assert frame["incident_id"].tolist() == [1, 2, 3, 5]
    assert str(frame["year"].dtype) == "Int64"
    assert str(frame["entity"].dtype) == "string"
    assert frame.set_index("incident_id")["entity"].astype(object).where(
        frame.set_index("incident_id")["entity"].notna(), None
    ).to_dict() == {1: "AI", 2: "Human", 3: None, 5: "Other"}
