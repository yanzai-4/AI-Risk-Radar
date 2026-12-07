"""Generic stages for M8 external sources: load tables (ExternalTableStage) and index vectors."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from risk_radar.core.errors import InputValidationError
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.base import ExternalTableSource, VectorRowSource
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.pipeline.base import PipelineContext
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH, Embedder, VectorPoint, VectorStore

_logger = get_logger(__name__)


class ExternalTableStage:
    """Synchronises the tables of one external source (fingerprint = inputs + cleaning version)."""

    always_run = False

    def __init__(
        self,
        name: str,
        source: ExternalTableSource,
        synchronizer: BulkSynchronizer,
        *,
        on_data_changed: Callable[[], None],
    ) -> None:
        """Wire the stage name, the source, the bulk synchroniser and the change notification."""
        self.name = name
        self._source = source
        self._sync = synchronizer
        self._on_data_changed = on_data_changed

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of the input file hashes and the cleaning version."""
        return fingerprint(
            {
                "inputs": dict(self._source.inputs()),
                "cleaning_version": self._source.cleaning_version,
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Validate every frame first, then sync each table; notify when anything was written."""
        load = self._source.load()
        repairs = {
            f"{i.table}.{i.rule}": f"{i.action} {i.count}"
            for i in load.quality.issues
            if i.action != "kept"
        }
        if repairs:
            _logger.warning(
                "external data repaired or dropped", extra=kv(stage=self.name, issues=repairs)
            )
        for table in load.tables:
            table.spec.validate(table.frame)
        tables: dict[str, Any] = {}
        writes = 0
        for table in load.tables:
            records = frame_to_records(table.frame, table.spec)
            stats = self._sync.sync(table.model, records, snapshot_id=load.snapshot_id)
            writes += stats.writes
            tables[table.spec.name] = {"rows": len(records), **stats.to_dict()}
        if writes:
            ctx.defer(self._on_data_changed)
        _logger.info("external tables synced", extra=kv(stage=self.name, writes=writes))
        return {
            "inputs": dict(load.inputs),
            "tables": tables,
            "writes": writes,
            "quality": load.quality.to_dict(),
        }


class IndexCollectionStage:
    """Embeds changed active rows of one table into its collection and hides inactive ones."""

    always_run = False

    def __init__(
        self,
        name: str,
        db: Database,
        rows: VectorRowSource,
        embedder: Embedder,
        store: VectorStore,
        *,
        embed_batch_size: int = 64,
    ) -> None:
        """Wire the stage name, database, row source, embedder and vector store."""
        if embed_batch_size < 1:
            raise InputValidationError(
                "embed_batch_size must be >= 1", details={"embed_batch_size": embed_batch_size}
            )
        self.name = name
        self._db = db
        self._rows = rows
        self._embedder = embedder
        self._store = store
        self._batch = embed_batch_size

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of the latest load run, collection, embedding model and dimension."""
        with UnitOfWork(self._db) as uow:
            run = uow.runs.latest_success(self._rows.load_stage)
            load_run = None if run is None else run.run_id
        return fingerprint(
            {
                "load_run": load_run,
                "collection": self._store.collection_name,
                "model": self._embedder.model_name,
                "dimension": self._embedder.dimension,
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Embed rows whose stored hash differs, upsert them and hide inactive points."""
        self._store.ensure_collection()
        rows = self._rows.vector_rows()
        inactive = self._rows.inactive_point_ids()
        stored = self._store.content_hashes([r.point_id for r in rows])
        todo = [r for r in rows if stored.get(r.point_id) != r.content_hash]
        upserted = 0
        for start in range(0, len(todo), self._batch):
            batch = todo[start : start + self._batch]
            vectors = self._embedder.embed_documents([r.text for r in batch])
            upserted += self._store.upsert(
                [
                    VectorPoint(
                        point_id=r.point_id,
                        vector=vector,
                        payload={**r.payload, PAYLOAD_CONTENT_HASH: r.content_hash},
                    )
                    for r, vector in zip(batch, vectors, strict=True)
                ]
            )
            _logger.debug("vector batch indexed", extra=kv(stage=self.name, size=len(batch)))
        present = self._store.content_hashes(inactive)
        deleted = self._store.mark_deleted([i for i in inactive if i in present])
        return {
            "active": len(rows),
            "unchanged": len(rows) - len(todo),
            "embedded": len(todo),
            "upserted": upserted,
            "soft_deleted": deleted,
        }
