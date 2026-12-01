"""Tests for load_mitigations and index_mitigations on SQLite, Qdrant :memory: and hashing."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pytest
from qdrant_client import QdrantClient

from risk_radar.core.errors import InputValidationError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import RunStatus
from risk_radar.ingestion.schema import with_content_hash
from risk_radar.mitigations.reader import MitigationFrame, MitigationReader
from risk_radar.mitigations.schema import MITIGATIONS, mitigation_point_id
from risk_radar.mitigations.source import AcquiredWorkbook
from risk_radar.pipeline import (
    IndexMitigationsStage,
    IngestionPipeline,
    LoadMitigationsStage,
    PipelineReport,
)
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH, PAYLOAD_RISK_DOMAIN
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore

MINI = Path(__file__).resolve().parents[2] / "fixtures" / "mit_mini" / "mitigations_mini.xlsx"
DIM = 64


class FakeSource:
    """Workbook source returning the mini workbook under a configurable sha256."""

    data_version = "2026-10-08"

    def __init__(self) -> None:
        """Start with a fixed hash."""
        self.sha256 = "a" * 64
        self.calls = 0

    def acquire(self) -> AcquiredWorkbook:
        """Return the mini workbook."""
        self.calls += 1
        return AcquiredWorkbook(MINI, self.sha256, reused=True)


class EditableReader:
    """Real reader whose clean frame can be edited by a test before it is returned."""

    def __init__(self) -> None:
        """Start without edits."""
        self.edit: Callable[[pd.DataFrame], pd.DataFrame] | None = None

    def read(self, path: Path) -> MitigationFrame:
        """Read the workbook and apply the pending edit (hashes recomputed)."""
        result = MitigationReader().read(path)
        if self.edit is None:
            return result
        frame = with_content_hash(self.edit(result.frame.copy()), MITIGATIONS)
        return MitigationFrame(frame, result.quality)


class CountingEmbedder(HashingEmbedder):
    """Hashing embedder recording the texts it embedded."""

    def __init__(self, dimension: int) -> None:
        """Create the embedder with an empty log."""
        super().__init__(dimension)
        self.texts: list[str] = []

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Record and embed."""
        self.texts.extend(texts)
        return super().embed_documents(texts)


@dataclass
class Harness:
    """Wired mitigation pipeline and its collaborators."""

    db: Database
    pipeline: IngestionPipeline
    source: FakeSource
    reader: EditableReader
    embedder: CountingEmbedder
    store: QdrantVectorStore
    changes: list[int] = field(default_factory=list)

    def run(self) -> PipelineReport:
        """Run both stages."""
        return self.pipeline.run("mit")


@pytest.fixture
def harness() -> Iterator[Harness]:
    """Return a pipeline with load_mitigations and index_mitigations."""
    db = Database.sqlite(session_hooks=(install_audit_hooks,))
    db.create_schema()
    store = QdrantVectorStore(
        QdrantClient(location=":memory:"),
        collection_name="mitigations_test",
        dimension=DIM,
        retry=RetryPolicy(max_attempts=1),
    )
    source, reader, embedder = FakeSource(), EditableReader(), CountingEmbedder(DIM)
    changes: list[int] = []
    stages = [
        LoadMitigationsStage(
            source, reader, BulkSynchronizer(db), on_data_changed=lambda: changes.append(1)
        ),
        IndexMitigationsStage(db, embedder, store, embed_batch_size=5),
    ]
    pipeline = IngestionPipeline(stages, db, AdvisoryLocks(db))
    yield Harness(db, pipeline, source, reader, embedder, store, changes)
    db.dispose()


def test_first_run_writes_everything(harness: Harness) -> None:
    """The first run inserts all clean rows and embeds every point with its payload."""
    report = harness.run()
    load, index = report.outcome("load_mitigations"), report.outcome("index_mitigations")
    assert load.status == index.status == RunStatus.SUCCEEDED
    assert load.stats["inserted"] == load.stats["writes"] == 24
    assert load.stats["quality"]["clean_rows"] == {"mitigations": 24}
    assert index.stats["embedded"] == index.stats["upserted"] == 24
    assert harness.changes == [1]
    assert harness.store.count() == 24
    pid = mitigation_point_id("A0001_Eisenberg2025")
    hit = harness.store._client.retrieve(harness.store.collection_name, ids=[pid])[0]
    assert hit.payload["mitigation_id"] == "A0001_Eisenberg2025"
    assert hit.payload[PAYLOAD_RISK_DOMAIN] == "2. Privacy & Security"
    assert hit.payload["actor"] == "Developer"
    assert hit.payload["name"] == "Establish AI system access controls"
    assert len(hit.payload[PAYLOAD_CONTENT_HASH]) == 64
    uncoded = mitigation_point_id("Z0004_Synthetic")
    payload = harness.store._client.retrieve(harness.store.collection_name, ids=[uncoded])[0]
    assert PAYLOAD_RISK_DOMAIN not in payload.payload
    assert any(
        t.startswith("Establish AI system access controls. ") for t in harness.embedder.texts
    )


def test_second_run_skips(harness: Harness) -> None:
    """An unchanged workbook skips both stages with zero writes and embeddings."""
    harness.run()
    embedded = len(harness.embedder.texts)
    report = harness.run()
    assert report.statuses() == {
        "load_mitigations": RunStatus.SKIPPED.value,
        "index_mitigations": RunStatus.SKIPPED.value,
    }
    assert len(harness.embedder.texts) == embedded
    assert harness.changes == [1]
    assert harness.source.calls == 2


def test_new_cleaning_input_without_changes_writes_nothing(harness: Harness) -> None:
    """A new workbook hash with identical rows reloads with zero writes and re-embeds nothing."""
    harness.run()
    harness.source.sha256 = "b" * 64
    report = harness.run()
    assert report.outcome("load_mitigations").stats["writes"] == 0
    assert report.outcome("load_mitigations").stats["unchanged"] == 24
    assert report.outcome("index_mitigations").stats["embedded"] == 0
    assert harness.changes == [1]


def test_changed_row_reembeds_only_it(harness: Harness) -> None:
    """Changing one definition updates and re-embeds exactly that row."""
    harness.run()
    harness.embedder.texts.clear()

    def edit(frame: pd.DataFrame) -> pd.DataFrame:
        """Change one definition."""
        frame.loc[frame["mitigation_id"] == "A0124_Pathan2025", "definition"] = "New text."
        return frame

    harness.reader.edit = edit
    harness.source.sha256 = "c" * 64
    report = harness.run()
    assert report.outcome("load_mitigations").stats["updated"] == 1
    assert report.outcome("index_mitigations").stats["embedded"] == 1
    assert len(harness.embedder.texts) == 1
    assert harness.embedder.texts[0].endswith(". New text.")
    assert harness.changes == [1, 1]


def test_removed_row_soft_deleted_and_hidden(harness: Harness) -> None:
    """A row missing from the workbook is soft-deleted in SQL and hidden from vector search."""
    harness.run()
    gone = "A0124_Pathan2025"
    harness.reader.edit = lambda f: f[f["mitigation_id"] != gone]
    harness.source.sha256 = "d" * 64
    report = harness.run()
    assert report.outcome("load_mitigations").stats["soft_deleted"] == 1
    assert report.outcome("index_mitigations").stats["soft_deleted"] == 1
    pid = mitigation_point_id(gone)
    with UnitOfWork(harness.db) as uow:
        assert uow.mitigations.count_active() == 23
        assert uow.mitigations.inactive_point_ids() == [pid]
    vector = harness.embedder.embed_query("Establish AI system access controls")
    hits = harness.store.search(vector, limit=100)
    assert len(hits) == 23
    assert pid not in {h.point_id for h in hits}


def test_index_rejects_bad_batch_size(harness: Harness) -> None:
    """A non-positive embed batch size raises InputValidationError."""
    with pytest.raises(InputValidationError):
        IndexMitigationsStage(harness.db, harness.embedder, harness.store, embed_batch_size=0)
