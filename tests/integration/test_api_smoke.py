"""API smoke test against the real services (MySQL test db, Qdrant, neo4j-test)."""

from __future__ import annotations

import importlib.util
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.core.config import (
    EmbeddingSettings,
    LogSettings,
    MySQLSettings,
    Neo4jSettings,
    OpenAISettings,
    PathSettings,
    QdrantSettings,
    Settings,
)
from risk_radar.db.base import Base
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.snapshot import REQUIRED_CSVS, AcquiredSnapshot, SnapshotRef
from risk_radar.ml.candidates import DEFAULT_CANDIDATES
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.pipeline import (
    AcquireStage,
    IndexVectorsStage,
    IngestionPipeline,
    LoadRelationalStage,
    PredictRisksStage,
    SyncGraphStage,
    TrainModelStage,
)

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "aiid_mini"
SNAPSHOT_ID = "20261123100712"
LOGREG_ONLY = tuple(c for c in DEFAULT_CANDIDATES if c.name == "tfidf_logreg")
API = "/api/v1"
AGENT_AVAILABLE = importlib.util.find_spec("risk_radar.agent") is not None


class FixtureSource:
    """Snapshot source serving the aiid_mini CSVs (no network)."""

    def __init__(self, raw_dir: Path) -> None:
        """Remember the directory holding the copied CSVs."""
        self.raw_dir = raw_dir

    def acquire(self, snapshot_id: str) -> AcquiredSnapshot:
        """Return the fixture CSV paths."""
        paths = {name: self.raw_dir / name for name in REQUIRED_CSVS}
        return AcquiredSnapshot(snapshot_id, self.raw_dir / "archive", "b" * 64, 1, paths)


class FixtureCatalog:
    """Offline catalog."""

    def ref(self, snapshot_id: str) -> SnapshotRef:
        """Return a fake archive URL."""
        return SnapshotRef(snapshot_id, f"https://example.test/backup-{snapshot_id}.tar.bz2")


def _settings(
    tmp: Path,
    mysql: MySQLSettings,
    neo4j: Neo4jSettings,
    qdrant: QdrantSettings,
) -> Settings:
    """Build settings for the test resources (offline LLM, hashing embedder)."""
    no_env = {"_env_file": None}
    return Settings(
        _env_file=None,
        env="test",
        mysql=mysql,
        neo4j=neo4j,
        qdrant=qdrant.model_copy(update={"collection_prefix": f"apismoke_{uuid.uuid4().hex[:8]}"}),
        openai=OpenAISettings(**no_env, api_key=None),
        embedding=EmbeddingSettings(**no_env, backend="hashing", dimension=64),
        paths=PathSettings(
            **no_env, data_dir=tmp / "data", artifacts_dir=tmp / "artifacts", logs_dir=tmp / "logs"
        ),
        log=LogSettings(**no_env, to_files=False),
    )


@pytest.fixture(scope="module")
def container(
    tmp_path_factory: pytest.TempPathFactory,
    mysql_test_settings: MySQLSettings,
    neo4j_test_settings: Neo4jSettings,
    qdrant_test_settings: QdrantSettings,
) -> Iterator[Container]:
    """Return a container over the real services, seeded from aiid_mini by the pipeline."""
    assert neo4j_test_settings.uri.endswith(":7688"), "tests must never use the app graph"
    assert isinstance(neo4j_test_settings.password, SecretStr)
    tmp = tmp_path_factory.mktemp("api_smoke")
    settings = _settings(tmp, mysql_test_settings, neo4j_test_settings, qdrant_test_settings)
    container = Container(settings)
    db = container.db
    try:
        db.ping()
    except Exception as exc:
        container.close()
        pytest.skip(f"MySQL unreachable: {exc}")
    Base.metadata.drop_all(db.engine)
    db.create_schema()
    container.neo4j_driver.execute_query(
        "MATCH (n) DETACH DELETE n", database_=neo4j_test_settings.database
    )
    container.graph_store.ensure_schema()
    raw_dir = tmp / "raw"
    raw_dir.mkdir()
    for name in REQUIRED_CSVS:
        shutil.copy(FIXTURES / name, raw_dir / name)
    changed = container.notify_data_changed
    aliases = AliasResolver.from_yaml()
    builder = CleanSnapshotBuilder(AiidCsvReader(), aliases)
    stages = [
        AcquireStage(FixtureSource(raw_dir), FixtureCatalog(), db),
        LoadRelationalStage(
            builder, SnapshotLoader(BulkSynchronizer(db)), changed, aliases=aliases
        ),
        IndexVectorsStage(db, container.embedder, container.vector_store),
        SyncGraphStage(db, container.graph_store),
        TrainModelStage(
            db,
            ModelTrainer(LOGREG_ONLY, cv_folds=2),
            container.model_registry,
            container.model_holder,
            changed,
        ),
        PredictRisksStage(db, container.model_registry, container.model_holder, changed),
    ]
    IngestionPipeline(stages, db, AdvisoryLocks(db)).run(SNAPSHOT_ID)
    yield container
    collection = container.vector_store.collection_name
    container.qdrant_client.delete_collection(collection)
    container.close()


@pytest.fixture(scope="module")
def client(container: Container) -> Iterator[TestClient]:
    """Return a test client over the seeded container."""
    with TestClient(create_app(container)) as test_client:
        yield test_client


def test_ready_all_ok(client: TestClient) -> None:
    """Every dependency is reachable; the LLM is disabled in this offline run."""
    response = client.get(f"{API}/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["checks"]["mysql"] == "ok"
    assert body["checks"]["qdrant"] == "ok"
    assert body["checks"]["neo4j"] == "ok"
    assert body["checks"]["llm"] in {"ok", "disabled"}
    assert body["active_model_version"]
    assert body["data_version"].startswith(f"{SNAPSHOT_ID}:")


def test_assessment_and_report(client: TestClient) -> None:
    """An assessment is stored in MySQL and exported as Markdown."""
    created = client.post(
        f"{API}/assessments",
        json={"description": "Autonomous shuttle bus driving in city traffic", "k": 5},
    )
    assert created.status_code == 201, created.text
    assessment_id = created.json()["assessment_id"]
    assert created.json()["similar_incidents"]
    assert client.get(f"{API}/assessments/{assessment_id}").json() == created.json()
    report = client.get(f"{API}/assessments/{assessment_id}/report")
    assert report.headers["content-type"].startswith("text/markdown")
    assert report.text.startswith("# AI Risk Radar assessment")


def test_related_incidents_from_graph(client: TestClient) -> None:
    """Incident 23 (navya) has graph neighbours and no degradation warning."""
    body = client.get(f"{API}/incidents/23/related").json()
    assert body["warnings"] == []
    assert body["items"]
    assert all(item["incident_id"] != 23 for item in body["items"])


def test_organization_profile_has_graph(client: TestClient) -> None:
    """Organization profiles include the graph part from neo4j-test."""
    body = client.get(f"{API}/organizations/uber").json()
    assert body["graph"] is not None
    assert body["warnings"] == []


@pytest.mark.skipif(not AGENT_AVAILABLE, reason="risk_radar.agent is not importable yet")
def test_chat_offline_round_trip(client: TestClient) -> None:
    """Chat works offline: session, answer with citations, history, soft delete."""
    session_id = client.post(f"{API}/chat/sessions", json={"title": "smoke"}).json()["session_id"]
    turn = client.post(
        f"{API}/chat/sessions/{session_id}/messages",
        json={"message": "What incidents involve self-driving cars?"},
    )
    assert turn.status_code == 200, turn.text
    assert turn.json()["mode"] == "offline"
    assert turn.json()["answer"]
    messages = client.get(f"{API}/chat/sessions/{session_id}/messages").json()["items"]
    assert len(messages) >= 2
    assert client.delete(f"{API}/chat/sessions/{session_id}").status_code == 204
    assert client.get(f"{API}/chat/sessions/{session_id}/messages").status_code == 404
