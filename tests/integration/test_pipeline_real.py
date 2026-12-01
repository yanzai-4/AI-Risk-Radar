"""Integration test: full pipeline on the real snapshot (MySQL test db, Qdrant, neo4j-test)."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from risk_radar.core.config import Neo4jSettings, QdrantSettings, Settings
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.models import Incident, RiskPredictionRow
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.graph.neo4j_store import Neo4jGraphStore, build_neo4j_driver
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.snapshot import AcquiredSnapshot, SnapshotCatalog, SnapshotExtractor
from risk_radar.ml.registry import ActiveModelHolder, ModelRegistry
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.pipeline import (
    AcquireStage,
    IndexVectorsStage,
    IngestionPipeline,
    LoadRelationalStage,
    PipelineReport,
    PredictRisksStage,
    SyncGraphStage,
    TrainModelStage,
)
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore, build_qdrant_client

pytestmark = pytest.mark.integration

SNAPSHOT_ID = "20261123100712"
ARCHIVE = Path(__file__).resolve().parents[2] / "data" / "raw" / f"backup-{SNAPSHOT_ID}.tar.bz2"
DIM = 128


class LocalArchiveSource:
    """Acquires the snapshot from the local archive (no network) into a temp raw dir."""

    def __init__(self, archive: Path, raw_dir: Path) -> None:
        """Remember the archive and the extraction root."""
        self._archive = archive
        self._raw_dir = raw_dir

    def acquire(self, snapshot_id: str) -> AcquiredSnapshot:
        """Hash the archive and extract the required CSVs (idempotent)."""
        digest = hashlib.sha256()
        with self._archive.open("rb") as fh:
            while chunk := fh.read(1 << 20):
                digest.update(chunk)
        paths = SnapshotExtractor().extract(self._archive, self._raw_dir / snapshot_id)
        return AcquiredSnapshot(
            snapshot_id, self._archive, digest.hexdigest(), self._archive.stat().st_size, paths
        )


@pytest.fixture
def graph(neo4j_test_settings: Neo4jSettings) -> Iterator[Neo4jGraphStore]:
    """Yield a graph store on the wiped neo4j-test database."""
    assert neo4j_test_settings.uri.endswith(":7688"), "tests must never use the app graph"
    driver = build_neo4j_driver(neo4j_test_settings)
    driver.execute_query("MATCH (n) DETACH DELETE n", database_=neo4j_test_settings.database)
    store = Neo4jGraphStore(
        driver,
        database=neo4j_test_settings.database,
        batch_size=neo4j_test_settings.batch_size,
        query_timeout_seconds=120,
    )
    yield store
    store.close()


@pytest.fixture
def vectors(qdrant_test_settings: QdrantSettings) -> Iterator[QdrantVectorStore]:
    """Yield a store on a throw-away collection and drop it afterwards."""
    client = build_qdrant_client(qdrant_test_settings)
    name = f"test__pipeline__{uuid.uuid4().hex}"
    yield QdrantVectorStore(
        client, collection_name=name, dimension=DIM, retry=RetryPolicy(max_attempts=2)
    )
    client.delete_collection(name)
    client.close()


def _durations(report: PipelineReport) -> dict[str, float]:
    """Return `{stage: duration_ms}` of a report."""
    return {o.stage: o.duration_ms for o in report.outcomes}


def test_full_pipeline_real_snapshot(
    tmp_path: Path,
    real_settings: Settings,
    mysql_db: Database,
    graph: Neo4jGraphStore,
    vectors: QdrantVectorStore,
) -> None:
    """Run every stage on the real snapshot, check row counts, then verify a no-op re-run."""
    if not ARCHIVE.exists():
        pytest.skip(f"real snapshot archive not present: {ARCHIVE}")
    registry = ModelRegistry(mysql_db, tmp_path / "models")
    holder = ActiveModelHolder()
    changes: list[str] = []
    aliases = AliasResolver.from_yaml()
    with httpx.Client(timeout=5) as http:
        catalog = SnapshotCatalog(real_settings.snapshot, http, RetryPolicy())
        stages = [
            AcquireStage(LocalArchiveSource(ARCHIVE, tmp_path / "raw"), catalog, mysql_db),
            LoadRelationalStage(
                CleanSnapshotBuilder(AiidCsvReader(), aliases),
                SnapshotLoader(BulkSynchronizer(mysql_db)),
                lambda: changes.append("load"),
                aliases=aliases,
            ),
            IndexVectorsStage(mysql_db, HashingEmbedder(DIM), vectors, embed_batch_size=256),
            SyncGraphStage(mysql_db, graph),
            TrainModelStage(
                mysql_db, ModelTrainer(), registry, holder, lambda: changes.append("model")
            ),
            PredictRisksStage(mysql_db, registry, holder, lambda: changes.append("predict")),
        ]
        pipeline = IngestionPipeline(stages, mysql_db, AdvisoryLocks(mysql_db))
        first = pipeline.run(SNAPSHOT_ID)
        second = pipeline.run(SNAPSHOT_ID)
    print("first run (ms):", json.dumps(_durations(first)))
    print("second run (ms):", json.dumps(_durations(second)))
    print("first run stats:", json.dumps({o.stage: o.stats for o in first.outcomes}, default=str))

    assert set(first.statuses().values()) == {"succeeded"}
    assert second.statuses() == {
        "acquire": "succeeded",
        **dict.fromkeys(list(first.statuses())[1:], "skipped"),
    }
    assert changes == ["load", "model", "predict"]

    tables = first.outcome("load_relational").stats["tables"]
    assert tables["incidents"]["inserted"] == 1834
    assert tables["reports"]["inserted"] == 7379
    assert tables["incident_entities"]["inserted"] == 15514
    with UnitOfWork(mysql_db) as uow:
        active = uow.incidents.count_active()
        unlabeled = len(uow.incidents.prediction_input_frame())
    with mysql_db.session() as s:
        assert s.scalar(select(func.count()).select_from(Incident)) == 1834
        predictions = s.scalar(select(func.count()).select_from(RiskPredictionRow))
    assert vectors.count() == active == first.outcome("index_vectors").stats["embedded"]
    assert graph.counts()["Incident"] == 1834
    assert first.outcome("sync_graph").stats["report_links"] > 0
    assert (
        first.outcome("train_model").stats["training_rows"] == 1496
    )  # 1498 labelled - 2 duplicates
    assert predictions == unlabeled == first.outcome("predict_risks").stats["written"]
    assert holder.current() is not None
