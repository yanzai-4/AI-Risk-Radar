"""Fixtures for db tests: audited SQLite database and a small snapshot-like data set."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date
from typing import Any

import pytest

from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import (
    Classification,
    Incident,
    IncidentDuplicate,
    IncidentEntity,
    IncidentReport,
    MLModel,
    Organization,
    Report,
    RiskPredictionRow,
)
from risk_radar.db.session import Database
from risk_radar.ingestion.schema import (
    CLASSIFICATIONS,
    DUPLICATES,
    INCIDENT_ENTITIES,
    INCIDENT_REPORTS,
    INCIDENTS,
    ORGANIZATIONS,
    REPORTS,
    FrameSpec,
    content_hash_of,
)

Record = dict[str, Any]
SNAPSHOT_ID = "2026-11-01"
MODEL_VERSION = "m-active"


def make_record(spec: FrameSpec, **values: Any) -> Record:
    """Build a full record for a frame spec (missing columns None) with its content hash."""
    record = {name: values.get(name) for name in spec.payload_columns}
    record["content_hash"] = content_hash_of(record, spec)
    return record


def incident_record(incident_id: int, **values: Any) -> Record:
    """Build an incident record with sensible defaults."""
    defaults: dict[str, Any] = {
        "incident_id": incident_id,
        "title": f"Incident {incident_id}",
        "description": f"Description of incident {incident_id}.",
        "report_count": 0,
    }
    defaults.update(values)
    return make_record(INCIDENTS, **defaults)


@pytest.fixture
def make_incident() -> Callable[..., Record]:
    """Return the incident record factory."""
    return incident_record


@pytest.fixture
def audited_db() -> Iterator[Database]:
    """Return an in-memory SQLite database with audit hooks and schema."""
    db = Database.sqlite(session_hooks=(install_audit_hooks,))
    db.create_schema()
    yield db
    db.dispose()


def dataset() -> dict[type, list[Record]]:
    """Return a small consistent snapshot: 5 incidents (one duplicate), aliases, reports."""
    incidents = [
        incident_record(
            1,
            title="Face recognition bias",
            description="Camera misidentified people.",
            incident_date=date(2018, 3, 1),
            year=2018,
            month=3,
            mit_risk_domain="1. Discrimination and Toxicity",
            mit_risk_subdomain="1.1. Unfair discrimination",
        ),
        incident_record(
            2,
            title="Chatbot misinformation",
            description="Bot invented facts.",
            incident_date=date(2020, 6, 2),
            year=2020,
            month=6,
        ),
        incident_record(
            3,
            title="Deepfake 100% fake_news",
            description="Synthetic video spread.",
            year=2021,
            mit_risk_domain="3. Misinformation",
        ),
        incident_record(4, title="Duplicate face bias", year=2018, canonical_incident_id=1),
        incident_record(5, title="Robot arm failure", year=2022),
    ]
    organizations = [
        make_record(ORGANIZATIONS, slug="meta", display_name="Meta", canonical_slug="meta"),
        make_record(ORGANIZATIONS, slug="facebook", display_name="Facebook", canonical_slug="meta"),
        make_record(ORGANIZATIONS, slug="openai", display_name="OpenAI", canonical_slug="openai"),
        make_record(ORGANIZATIONS, slug="google", display_name="Google", canonical_slug="google"),
        make_record(
            ORGANIZATIONS, slug="victims", display_name="Victims", canonical_slug="victims"
        ),
    ]
    links = [
        (1, "facebook", "deployer"),
        (1, "meta", "deployer"),
        (1, "openai", "developer"),
        (2, "openai", "deployer"),
        (2, "openai", "developer"),
        (3, "meta", "deployer"),
        (3, "victims", "harmed"),
        (4, "meta", "deployer"),
        (5, "google", "deployer"),
    ]
    entities = [
        make_record(INCIDENT_ENTITIES, incident_id=i, organization_slug=s, role=r)
        for i, s, r in links
    ]
    reports = [
        make_record(
            REPORTS,
            report_number=10,
            title="Old",
            url="https://a.example/10",
            date_published=date(2018, 5, 1),
        ),
        make_record(
            REPORTS,
            report_number=11,
            title="New",
            url="https://b.example/11",
            date_published=date(2019, 1, 1),
            authors=["x"],
        ),
        make_record(REPORTS, report_number=12, title="Undated", url="https://c.example/12"),
    ]
    incident_reports = [
        make_record(INCIDENT_REPORTS, incident_id=i, report_number=r)
        for i, r in [(1, 10), (1, 11), (1, 12), (2, 11)]
    ]
    classifications = [
        make_record(
            CLASSIFICATIONS, namespace="MIT", incident_id=1, published=True, attributes={"a": 1}
        ),
        make_record(
            CLASSIFICATIONS, namespace="GMF", incident_id=1, published=None, attributes={"g": "x"}
        ),
    ]
    duplicates = [make_record(DUPLICATES, duplicate_incident_id=4, canonical_incident_id=1)]
    return {
        Incident: incidents,
        Organization: organizations,
        IncidentEntity: entities,
        Report: reports,
        IncidentReport: incident_reports,
        Classification: classifications,
        IncidentDuplicate: duplicates,
    }


def add_models(db: Database) -> None:
    """Insert an active and an inactive model plus predictions for incidents 1, 2 and 5."""
    with db.session() as s:
        for version, active in ((MODEL_VERSION, True), ("m-old", False)):
            s.add(
                MLModel(
                    model_version=version,
                    algorithm="logreg",
                    labels=["a"],
                    metrics={},
                    training_fingerprint="f" * 64,
                    artifact_path="x",
                    library_versions={},
                    is_active=active,
                )
            )
        s.flush()
        for incident_id, domain, conf in (
            (1, "7. AI system safety, failures, and limitations", 0.6),
            (2, "3. Misinformation", 0.8),
        ):
            s.add(
                RiskPredictionRow(
                    incident_id=incident_id,
                    model_version=MODEL_VERSION,
                    predicted_domain=domain,
                    confidence=conf,
                    probabilities={domain: conf},
                )
            )
        s.add(
            RiskPredictionRow(
                incident_id=5,
                model_version="m-old",
                predicted_domain="2. Privacy & Security",
                confidence=0.9,
                probabilities={},
            )
        )


@pytest.fixture
def seeded_db(audited_db: Database) -> Database:
    """Return the audited database loaded with `dataset()` and ML predictions."""
    sync = BulkSynchronizer(audited_db)
    for model, records in dataset().items():
        sync.sync(model, records, snapshot_id=SNAPSHOT_ID)
    add_models(audited_db)
    return audited_db


@pytest.fixture
def snapshot_data() -> dict[type, list[Record]]:
    """Return a fresh copy of the small snapshot data set."""
    return dataset()


@pytest.fixture
def record_factory() -> Callable[..., Record]:
    """Return `make_record(spec, **values)` for building hashed records."""
    return make_record
