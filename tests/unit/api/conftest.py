"""API test fixtures: a container seeded from aiid_mini, a fake graph and a fake chat service."""

from __future__ import annotations

import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.core.config import Settings
from risk_radar.core.errors import GraphStoreError, NotFoundError
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.models import Mitigation
from risk_radar.graph.base import (
    GraphSnapshot,
    GraphSyncStats,
    OrganizationGraphProfile,
    RelatedIncident,
)
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.snapshot import REQUIRED_CSVS, AcquiredSnapshot, SnapshotRef
from risk_radar.mitigations.schema import mitigation_point_id
from risk_radar.ml.candidates import DEFAULT_CANDIDATES
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.pipeline import (
    AcquireStage,
    IndexVectorsStage,
    IngestionPipeline,
    LoadRelationalStage,
    PredictRisksStage,
    TrainModelStage,
)
from risk_radar.pipeline.mitigation_stages import IndexMitigationsStage

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "aiid_mini"
SNAPSHOT_ID = "20261123100712"
LOGREG_ONLY = tuple(c for c in DEFAULT_CANDIDATES if c.name == "tfidf_logreg")
API = "/api/v1"
SAFETY = "7. AI system safety, failures, and limitations"
DISCRIMINATION = "1. Discrimination and Toxicity"

#: (mitigation_id, name, domain, actor) seeded into the API container.
MITIGATIONS = (
    ("M1", "Pedestrian detection testing", SAFETY, "Developer"),
    ("M2", "Operational design domain limits", SAFETY, "Deployer"),
    ("M3", "Bias audits of image labels", DISCRIMINATION, "Deployer"),
    ("M4", "Safety regulation", SAFETY, "Governance Actor"),
)


def seed_mitigations(container: Container) -> None:
    """Bulk-sync a few mitigations; the pipeline's index stage embeds them."""
    records = [
        {
            "mitigation_id": mid,
            "point_id": mitigation_point_id(mid),
            "name": name,
            "definition": f"{name} for autonomous vehicles and image systems.",
            "additional_information": None,
            "risk_domain": domain,
            "risk_subdomain": None,
            "mitigation_domain": None,
            "mitigation_function": None,
            "actor": actor,
            "lifecycle_stage": "Deploy",
            "nist_function": None,
            "risk_classified_by": None,
            "source_id": f"S{mid}",
            "source_reference": f"Ref {mid}",
            "source_url": f"https://example.org/{mid}",
            "content_hash": f"h-{mid}",
        }
        for mid, name, domain, actor in MITIGATIONS
    ]
    BulkSynchronizer(container.db).sync(Mitigation, records, snapshot_id="mit-test")


class FakeSource:
    """Snapshot source returning the copied fixture CSVs."""

    def __init__(self, raw_dir: Path) -> None:
        """Remember the directory holding the CSVs."""
        self.raw_dir = raw_dir

    def acquire(self, snapshot_id: str) -> AcquiredSnapshot:
        """Return the fixture CSV paths."""
        paths = {name: self.raw_dir / name for name in REQUIRED_CSVS}
        return AcquiredSnapshot(snapshot_id, self.raw_dir / "archive", "a" * 64, 123, paths)


class FakeCatalog:
    """Offline snapshot catalog."""

    def ref(self, snapshot_id: str) -> SnapshotRef:
        """Return a fake archive URL."""
        return SnapshotRef(snapshot_id, f"https://example.test/backup-{snapshot_id}.tar.bz2")


class FakeGraph:
    """GraphStore returning canned answers, or failing when `fail` is set."""

    def __init__(self) -> None:
        """Start healthy."""
        self.fail = False

    def _check(self) -> None:
        """Raise the outage error when failing."""
        if self.fail:
            raise GraphStoreError("graph down", details={"error": "secret-bolt-detail"})

    def ensure_schema(self) -> None:
        """Do nothing."""

    def sync(self, snapshot: GraphSnapshot, *, run_id: str) -> GraphSyncStats:
        """Pretend to sync."""
        self._check()
        return GraphSyncStats(0, 0, 0, 0)

    def related_incidents(self, incident_id: int, *, limit: int = 10) -> list[RelatedIncident]:
        """Return canned related incidents, including one unknown to MySQL (stale graph)."""
        self._check()
        items = [
            RelatedIncident(18, "Google image bias", 3.0, ("deployer:google",)),
            RelatedIncident(424242, "Ghost incident", 2.0, ("deployer:ghost",)),
            RelatedIncident(4, "Uber AV fatality", 1.0, ("subdomain:x",)),
        ]
        return items[:limit]

    def organization_profile(self, slug: str, *, limit: int = 10) -> OrganizationGraphProfile:
        """Return a small profile."""
        self._check()
        return OrganizationGraphProfile(
            slug=slug, display_name=slug.title(), incidents_by_role={"deployer": 1}
        )

    def counts(self) -> dict[str, int]:
        """Return no counts."""
        self._check()
        return {}

    def health(self) -> None:
        """Raise when failing."""
        self._check()

    def close(self) -> None:
        """Nothing to release."""


@dataclass(frozen=True)
class FakeEvidence:
    """Evidence item of a fake chat turn."""

    incident_id: int
    title: str
    snippet: str
    score: float
    source: str


@dataclass(frozen=True)
class FakeTurn:
    """Chat turn with the agreed fields."""

    session_id: str
    message_id: int
    answer: str
    citations: tuple[int, ...]
    evidence: tuple[FakeEvidence, ...]
    mode: str
    follow_ups: tuple[str, ...]
    warnings: tuple[str, ...]
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-compatible representation."""
        return {
            "session_id": self.session_id,
            "message_id": self.message_id,
            "answer": self.answer,
            "citations": list(self.citations),
            "evidence": [e.__dict__ for e in self.evidence],
            "mode": self.mode,
            "follow_ups": list(self.follow_ups),
            "warnings": list(self.warnings),
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True)
class FakeMessage:
    """Stored chat message view."""

    message_id: int
    role: str
    content: str
    citations: tuple[int, ...]
    mode: str | None
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-compatible representation."""
        return {**self.__dict__, "citations": list(self.citations)}


@dataclass
class FakeChat:
    """In-memory ChatService with soft delete."""

    sessions: dict[str, list[FakeMessage]] = field(default_factory=dict)
    deleted: set[str] = field(default_factory=set)
    linked: dict[str, str | None] = field(default_factory=dict)

    def _require(self, session_id: str) -> list[FakeMessage]:
        """Return the messages of a live session or raise NotFoundError."""
        if session_id not in self.sessions or session_id in self.deleted:
            raise NotFoundError("chat session not found", details={"session_id": session_id})
        return self.sessions[session_id]

    def create_session(self, title: str | None = None, assessment_id: str | None = None) -> str:
        """Open a session, remembering the linked assessment."""
        session_id = uuid.uuid4().hex
        self.linked[session_id] = assessment_id
        self.sessions[session_id] = []
        return session_id

    def send(self, session_id: str, message: str) -> FakeTurn:
        """Store the user message and a canned answer citing incident 1."""
        messages = self._require(session_id)
        now = datetime(2026, 12, 1, tzinfo=UTC)
        messages.append(FakeMessage(len(messages) + 1, "user", message, (), None, now))
        messages.append(
            FakeMessage(len(messages) + 1, "assistant", "See [1].", (1,), "offline", now)
        )
        evidence = FakeEvidence(1, "YouTube kids", "content filtering", 0.9, "search")
        return FakeTurn(
            session_id, len(messages), "See [1].", (1,), (evidence,), "offline", ("More?",), (), now
        )

    def messages(self, session_id: str, *, limit: int = 50) -> list[FakeMessage]:
        """Return the latest messages, oldest first."""
        return self._require(session_id)[-limit:]

    def delete_session(self, session_id: str) -> None:
        """Soft-delete a session."""
        self._require(session_id)
        self.deleted.add(session_id)


def seed(container: Container, raw_dir: Path) -> None:
    """Run the pipeline stages that do not need Neo4j over the aiid_mini fixture."""
    for name in REQUIRED_CSVS:
        shutil.copy(FIXTURES / name, raw_dir / name)
    db = container.db
    changed = container.notify_data_changed
    aliases = AliasResolver.from_yaml()
    builder = CleanSnapshotBuilder(AiidCsvReader(), aliases)
    stages = [
        AcquireStage(FakeSource(raw_dir), FakeCatalog(), db),
        LoadRelationalStage(
            builder, SnapshotLoader(BulkSynchronizer(db)), changed, aliases=aliases
        ),
        IndexVectorsStage(db, container.embedder, container.vector_store),
        TrainModelStage(
            db,
            ModelTrainer(LOGREG_ONLY, cv_folds=2),
            container.model_registry,
            container.model_holder,
            changed,
        ),
        PredictRisksStage(db, container.model_registry, container.model_holder, changed),
        IndexMitigationsStage(db, container.embedder, container.mitigation_vector_store),
    ]
    seed_mitigations(container)
    IngestionPipeline(stages, db, AdvisoryLocks(db), lock_timeout_seconds=0).run(SNAPSHOT_ID)


@pytest.fixture
def fake_graph() -> FakeGraph:
    """Return a healthy fake graph."""
    return FakeGraph()


@pytest.fixture
def fake_chat() -> FakeChat:
    """Return an empty fake chat service."""
    return FakeChat()


@pytest.fixture
def empty_container(
    settings: Settings, fake_graph: FakeGraph, fake_chat: FakeChat
) -> Iterator[Container]:
    """Return a container with the schema created but no data."""
    container = Container(settings)
    container.override(graph_store=fake_graph, chat_service=fake_chat)
    container.db.create_schema()
    yield container
    container.close()


@pytest.fixture
def container(empty_container: Container, tmp_path: Path) -> Container:
    """Return the container seeded from aiid_mini."""
    raw_dir = tmp_path / "raw" / SNAPSHOT_ID
    raw_dir.mkdir(parents=True)
    seed(empty_container, raw_dir)
    return empty_container


@pytest.fixture
def client(container: Container) -> Iterator[TestClient]:
    """Return a test client over the seeded container."""
    with TestClient(create_app(container), raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def empty_client(empty_container: Container) -> Iterator[TestClient]:
    """Return a test client over the empty container."""
    with TestClient(create_app(empty_container), raise_server_exceptions=False) as test_client:
        yield test_client


def assert_error(response: Any, status: int, code: str) -> dict[str, Any]:
    """Assert the error envelope shape, status and code; return the error object."""
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details", "request_id"}
    assert error["code"] == code
    assert error["request_id"] == response.headers["X-Request-ID"]
    return error


@pytest.fixture
def check_error() -> Any:
    """Return the error-envelope assertion helper."""
    return assert_error
