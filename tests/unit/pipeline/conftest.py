"""Pipeline test fixtures: aiid_mini CSVs, acquisition and graph fakes, a wired pipeline."""

from __future__ import annotations

import shutil
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.session import Database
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
from risk_radar.ml.candidates import DEFAULT_CANDIDATES
from risk_radar.ml.registry import ActiveModelHolder, ModelRegistry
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
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "aiid_mini"
SNAPSHOT_ID = "20261123100712"
#: The calibrated SVC needs more rows per class than the mini fixture has.
LOGREG_ONLY = tuple(c for c in DEFAULT_CANDIDATES if c.name == "tfidf_logreg")


class FakeSource:
    """Snapshot source returning the copied fixture CSVs; counts calls."""

    def __init__(self, raw_dir: Path) -> None:
        """Remember the directory holding the CSVs."""
        self.raw_dir = raw_dir
        self.calls = 0

    def acquire(self, snapshot_id: str) -> AcquiredSnapshot:
        """Return the fixture CSV paths."""
        self.calls += 1
        paths = {name: self.raw_dir / name for name in REQUIRED_CSVS}
        return AcquiredSnapshot(snapshot_id, self.raw_dir / "archive", "a" * 64, 123, paths)


class FakeCatalog:
    """Offline snapshot catalog."""

    def ref(self, snapshot_id: str) -> SnapshotRef:
        """Return a fake archive URL."""
        return SnapshotRef(snapshot_id, f"https://example.test/backup-{snapshot_id}.tar.bz2")


class FakeGraph:
    """GraphStore recording syncs; can fail or block on demand."""

    def __init__(self) -> None:
        """Start with no recorded syncs."""
        self.syncs: list[tuple[GraphSnapshot, str]] = []
        self.fail = False
        self.entered = threading.Event()
        self.release: threading.Event | None = None

    def ensure_schema(self) -> None:
        """Do nothing (schema is implicit)."""

    def sync(self, snapshot: GraphSnapshot, *, run_id: str) -> GraphSyncStats:
        """Record the sync, optionally blocking or raising."""
        self.entered.set()
        if self.release is not None:
            self.release.wait(10)
        if self.fail:
            raise RuntimeError("graph down")
        self.syncs.append((snapshot, run_id))
        return GraphSyncStats(len(snapshot.incidents), len(snapshot.entity_links), 0, 0)

    def related_incidents(self, incident_id: int, *, limit: int = 10) -> list[RelatedIncident]:
        """Return nothing."""
        return []

    def organization_profile(self, slug: str, *, limit: int = 10) -> OrganizationGraphProfile:
        """Return an empty profile."""
        return OrganizationGraphProfile(slug=slug, display_name=slug)

    def counts(self) -> dict[str, int]:
        """Return no counts."""
        return {}

    def health(self) -> None:
        """Always healthy."""

    def close(self) -> None:
        """Nothing to release."""


class CountingEmbedder(HashingEmbedder):
    """Hashing embedder remembering every embedded document."""

    def __init__(self, dimension: int) -> None:
        """Create the embedder with an empty log."""
        super().__init__(dimension)
        self.embedded: list[str] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Log and embed documents."""
        self.embedded.extend(texts)
        return super().embed_documents(texts)


@dataclass
class Harness:
    """A pipeline wired to SQLite, in-memory Qdrant and fakes, plus its collaborators."""

    db: Database
    pipeline: IngestionPipeline
    raw_dir: Path
    source: FakeSource
    graph: FakeGraph
    embedder: CountingEmbedder
    store: QdrantVectorStore
    registry: ModelRegistry
    holder: ActiveModelHolder
    make_pipeline: Callable[[AliasResolver], IngestionPipeline]
    changes: list[int] = field(default_factory=list)


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    """Copy the aiid_mini CSVs into a temporary raw directory."""
    target = tmp_path / "raw" / SNAPSHOT_ID
    target.mkdir(parents=True)
    for name in REQUIRED_CSVS:
        shutil.copy(FIXTURES / name, target / name)
    return target


@pytest.fixture
def harness(tmp_path: Path, raw_dir: Path) -> Iterator[Harness]:
    """Return a fully wired pipeline over the fixture snapshot."""
    db = Database.sqlite(session_hooks=(install_audit_hooks,))
    db.create_schema()
    client = QdrantClient(location=":memory:")
    embedder = CountingEmbedder(64)
    store = QdrantVectorStore(
        client, collection_name="incidents_test", dimension=64, retry=RetryPolicy(max_attempts=1)
    )
    source, graph = FakeSource(raw_dir), FakeGraph()
    registry = ModelRegistry(db, tmp_path / "models")
    holder = ActiveModelHolder()
    changes: list[int] = []

    def changed() -> None:
        """Count data-change notifications."""
        changes.append(1)

    locks = AdvisoryLocks(db)

    def make_pipeline(aliases: AliasResolver) -> IngestionPipeline:
        """Wire all six stages over the shared stores with the given alias resolver."""
        builder = CleanSnapshotBuilder(AiidCsvReader(), aliases)
        loader = SnapshotLoader(BulkSynchronizer(db))
        stages = [
            AcquireStage(source, FakeCatalog(), db),
            LoadRelationalStage(builder, loader, changed, aliases=aliases),
            IndexVectorsStage(db, embedder, store, embed_batch_size=4),
            SyncGraphStage(db, graph),
            TrainModelStage(db, ModelTrainer(LOGREG_ONLY, cv_folds=2), registry, holder, changed),
            PredictRisksStage(db, registry, holder, changed, batch_size=1),
        ]
        return IngestionPipeline(stages, db, locks, lock_timeout_seconds=0)

    pipeline = make_pipeline(AliasResolver.from_yaml())
    yield Harness(
        db,
        pipeline,
        raw_dir,
        source,
        graph,
        embedder,
        store,
        registry,
        holder,
        make_pipeline,
        changes,
    )
    client.close()
    db.dispose()
