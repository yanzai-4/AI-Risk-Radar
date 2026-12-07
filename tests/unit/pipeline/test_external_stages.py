"""Generic external stages: idempotent table loads, soft delete, incremental vector indexing."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pandas as pd
import pytest
from qdrant_client import QdrantClient
from sqlalchemy import select

from risk_radar.core.errors import DataQualityError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.models import AiModel
from risk_radar.db.session import Database
from risk_radar.domain.enums import RunStatus
from risk_radar.external.base import ExternalLoad, TableFrame, VectorRow
from risk_radar.external.schema import AI_MODELS
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash
from risk_radar.pipeline import ExternalTableStage, IndexCollectionStage, IngestionPipeline
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore

DIM = 32


def _models(names: list[str]) -> pd.DataFrame:
    """Build an AI_MODELS frame for the given model names."""
    n = len(names)
    frame = pd.DataFrame(
        {
            "model_key": pd.array([x.lower() for x in names], dtype="string"),
            "name": pd.array(names, dtype="string"),
            "organization_raw": pd.array(["Org"] * n, dtype="string"),
            "organization_slug": pd.array([None] * n, dtype="string"),
            "publication_date": pd.to_datetime([date(2026, 1, 1)] * n).astype("datetime64[s]"),
            "domain": pd.array(["Language"] * n, dtype="string"),
            "training_compute_flop": pd.array([1e24] * n, dtype="Float64"),
            "parameters": pd.array([None] * n, dtype="Float64"),
            "frontier": pd.array([False] * n, dtype="boolean"),
            "notability": pd.array([None] * n, dtype="string"),
        }
    )
    return with_content_hash(frame, AI_MODELS)


@dataclass
class FakeTableSource:
    """Table source whose model names and input hash a test can change."""

    names: list[str] = field(default_factory=lambda: ["Alpha", "Beta"])
    sha: str = "a" * 64
    cleaning_version: str = "1"
    dropped: int = 0

    def inputs(self) -> Mapping[str, str]:
        """Return the single input hash."""
        return {"demo": self.sha}

    def load(self) -> ExternalLoad:
        """Return one table frame (plus a dropped-rows issue when `dropped` > 0)."""
        quality = DataQualityReport()
        quality.add("ai_models", "demo_drop", self.dropped, "dropped")
        quality.add("ai_models", "demo_keep", 3, "kept")
        return ExternalLoad(
            snapshot_id="demo-1",
            tables=(TableFrame(AiModel, AI_MODELS, _models(self.names)),),
            quality=quality,
            inputs=self.inputs(),
        )


@dataclass
class ModelRows:
    """Vector rows read from the ai_models table."""

    db: Database
    load_stage: str = "load_demo"

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active model."""
        with self.db.session() as s:
            rows = s.execute(select(AiModel).where(AiModel.is_deleted.is_(False))).scalars().all()
            return [
                VectorRow(
                    len(r.model_key) * 1000 + ord(r.model_key[0]),
                    r.content_hash,
                    r.name,
                    {"name": r.name},
                )
                for r in rows
            ]

    def inactive_point_ids(self) -> list[int]:
        """Return ids of soft-deleted models."""
        with self.db.session() as s:
            rows = s.execute(select(AiModel).where(AiModel.is_deleted.is_(True))).scalars().all()
            return [len(r.model_key) * 1000 + ord(r.model_key[0]) for r in rows]


@dataclass
class Harness:
    """Pipeline with one generic load stage and one generic index stage."""

    db: Database
    source: FakeTableSource
    store: QdrantVectorStore
    pipeline: IngestionPipeline
    changes: list[int]

    def run(self) -> Any:
        """Run both stages."""
        return self.pipeline.run("demo")


@pytest.fixture
def harness() -> Iterator[Harness]:
    """Wire the generic stages on SQLite and Qdrant :memory:."""
    db = Database.sqlite(session_hooks=(install_audit_hooks,))
    db.create_schema()
    store = QdrantVectorStore(
        QdrantClient(location=":memory:"),
        collection_name="demo_test",
        dimension=DIM,
        retry=RetryPolicy(max_attempts=1),
    )
    source, changes = FakeTableSource(), []
    stages = [
        ExternalTableStage(
            "load_demo", source, BulkSynchronizer(db), on_data_changed=lambda: changes.append(1)
        ),
        IndexCollectionStage(
            "index_demo", db, ModelRows(db), HashingEmbedder(DIM), store, embed_batch_size=1
        ),
    ]
    yield Harness(db, source, store, IngestionPipeline(stages, db, AdvisoryLocks(db)), changes)
    db.dispose()


def test_first_run_loads_and_indexes(harness: Harness) -> None:
    """The first run inserts every row, embeds every point and notifies once."""
    report = harness.run()
    load, index = report.outcome("load_demo"), report.outcome("index_demo")
    assert load.status == index.status == RunStatus.SUCCEEDED
    assert load.stats["writes"] == 2
    assert load.stats["tables"]["ai_models"]["inserted"] == 2
    assert index.stats["embedded"] == index.stats["upserted"] == 2
    assert harness.changes == [1]
    point = harness.store.active_points()[0]
    assert len(point.payload[PAYLOAD_CONTENT_HASH]) == 64
    assert "name" in point.payload


def test_unchanged_input_skips_both_stages(harness: Harness) -> None:
    """A second run with the same input hash skips without writes."""
    harness.run()
    report = harness.run()
    assert report.statuses() == {
        "load_demo": RunStatus.SKIPPED.value,
        "index_demo": RunStatus.SKIPPED.value,
    }
    assert harness.changes == [1]


def test_new_hash_same_rows_writes_nothing(harness: Harness) -> None:
    """A new input hash with identical rows reloads with zero writes and no re-embedding."""
    harness.run()
    harness.source.sha = "b" * 64
    report = harness.run()
    assert report.outcome("load_demo").stats["writes"] == 0
    assert report.outcome("index_demo").stats["embedded"] == 0
    assert harness.changes == [1]


def test_removed_row_is_soft_deleted_and_hidden(harness: Harness) -> None:
    """A row missing from the source is soft-deleted and its point hidden."""
    harness.run()
    harness.source.names, harness.source.sha = ["Alpha"], "c" * 64
    report = harness.run()
    assert report.outcome("load_demo").stats["tables"]["ai_models"]["soft_deleted"] == 1
    assert report.outcome("index_demo").stats["soft_deleted"] == 1
    assert harness.store.count() == 1


def test_invalid_frame_fails_the_stage(harness: Harness) -> None:
    """A frame with duplicate natural keys fails the stage before any write."""
    harness.source.names = ["Alpha", "alpha"]
    with pytest.raises(DataQualityError, match="duplicate natural keys"):
        harness.run()
    with harness.db.session() as s:
        assert s.execute(select(AiModel)).first() is None


def test_dropped_rows_are_logged_as_warning(
    harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    """Dropped or repaired rows give one WARNING; rows only flagged as kept do not."""
    with caplog.at_level("WARNING", logger="risk_radar.pipeline.external_stages"):
        harness.run()
    assert not [r for r in caplog.records if r.levelname == "WARNING"]
    harness.source.dropped, harness.source.sha = 2, "b" * 64
    with caplog.at_level("WARNING", logger="risk_radar.pipeline.external_stages"):
        harness.run()
    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert [r.getMessage() for r in warnings] == ["external data repaired or dropped"]
