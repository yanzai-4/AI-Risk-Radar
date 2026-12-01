"""Mitigation stages: load_mitigations (workbook -> MySQL) and index_mitigations (-> vectors)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from risk_radar.core.errors import InputValidationError
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import Mitigation
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.mitigations.reader import MitigationFrame
from risk_radar.mitigations.schema import MITIGATIONS
from risk_radar.mitigations.source import AcquiredWorkbook
from risk_radar.pipeline.base import PipelineContext
from risk_radar.vector.base import (
    PAYLOAD_CONTENT_HASH,
    PAYLOAD_RISK_DOMAIN,
    Embedder,
    VectorPoint,
    VectorStore,
)

_logger = get_logger(__name__)

LOAD_MITIGATIONS_STAGE = "load_mitigations"
INDEX_MITIGATIONS_STAGE = "index_mitigations"

#: Bump when mitigation cleaning rules change so that an unchanged workbook is reloaded.
MITIGATION_CLEANING_VERSION = "1"

#: `ctx.state` key caching the acquired workbook between fingerprint and run.
_WORKBOOK_KEY = "load_mitigations.workbook"


class WorkbookAcquirer(Protocol):
    """Returns the verified workbook (implemented by `MitigationWorkbookSource`)."""

    @property
    def data_version(self) -> str:
        """Return the pinned repository data version (e.g. '2026-10-08')."""
        ...

    def acquire(self) -> AcquiredWorkbook:
        """Return a local, hash-verified copy of the workbook."""
        ...


class WorkbookReader(Protocol):
    """Reads and cleans the workbook (implemented by `MitigationReader`)."""

    def read(self, path: Path) -> MitigationFrame:
        """Return the clean frame and its quality report."""
        ...


class LoadMitigationsStage:
    """Synchronises the cleaned mitigation workbook into the `mitigations` table."""

    name = LOAD_MITIGATIONS_STAGE
    always_run = False

    def __init__(
        self,
        source: WorkbookAcquirer,
        reader: WorkbookReader,
        synchronizer: BulkSynchronizer,
        *,
        on_data_changed: Callable[[], None],
    ) -> None:
        """Wire the workbook source, reader, bulk synchroniser and change notification."""
        self._source = source
        self._reader = reader
        self._sync = synchronizer
        self._on_data_changed = on_data_changed

    def _workbook(self, ctx: PipelineContext) -> AcquiredWorkbook:
        """Return the workbook, acquired once per pipeline run."""
        workbook = ctx.state.get(_WORKBOOK_KEY)
        if workbook is None:
            workbook = ctx.state[_WORKBOOK_KEY] = self._source.acquire()
        return workbook

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of workbook sha256 and cleaning version."""
        return fingerprint(
            {
                "workbook_sha256": self._workbook(ctx).sha256,
                "cleaning_version": MITIGATION_CLEANING_VERSION,
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Read, clean and sync the workbook; notify consumers when any row changed."""
        workbook = self._workbook(ctx)
        ctx.state.pop(_WORKBOOK_KEY, None)
        clean = self._reader.read(workbook.path)
        records = frame_to_records(clean.frame, MITIGATIONS)
        stats = self._sync.sync(Mitigation, records, snapshot_id=f"mit-{self._source.data_version}")
        if stats.writes:
            ctx.defer(self._on_data_changed)
        return {
            "workbook_sha256": workbook.sha256,
            "workbook_reused": workbook.reused,
            "rows": len(records),
            "writes": stats.writes,
            **stats.to_dict(),
            "quality": clean.quality.to_dict(),
        }


class IndexMitigationsStage:
    """Embeds changed active mitigations into the vector store and hides deleted ones."""

    name = INDEX_MITIGATIONS_STAGE
    always_run = False

    def __init__(
        self,
        db: Database,
        embedder: Embedder,
        store: VectorStore,
        *,
        embed_batch_size: int = 64,
    ) -> None:
        """Wire the database, the embedder and the mitigation vector store."""
        if embed_batch_size < 1:
            raise InputValidationError(
                "embed_batch_size must be >= 1", details={"embed_batch_size": embed_batch_size}
            )
        self._db = db
        self._embedder = embedder
        self._store = store
        self._batch = embed_batch_size

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of the latest load run, collection, embedding model and dimension."""
        with UnitOfWork(self._db) as uow:
            run = uow.runs.latest_success(LOAD_MITIGATIONS_STAGE)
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
        """Embed rows whose stored hash differs, upsert them and hide inactive mitigations."""
        self._store.ensure_collection()
        with UnitOfWork(self._db) as uow:
            rows = uow.mitigations.vector_rows()
            inactive = uow.mitigations.inactive_point_ids()
        stored = self._store.content_hashes([r["point_id"] for r in rows])
        todo = [row for row in rows if stored.get(row["point_id"]) != row["content_hash"]]
        upserted = 0
        for start in range(0, len(todo), self._batch):
            batch = todo[start : start + self._batch]
            vectors = self._embedder.embed_documents(
                [f"{row['name']}. {row['definition']}" for row in batch]
            )
            upserted += self._store.upsert(
                [
                    VectorPoint(point_id=int(row["point_id"]), vector=vector, payload=_payload(row))
                    for row, vector in zip(batch, vectors, strict=True)
                ]
            )
            _logger.debug("mitigation vector batch indexed", extra=kv(size=len(batch)))
        present = self._store.content_hashes(inactive)
        deleted = self._store.mark_deleted([i for i in inactive if i in present])
        return {
            "active": len(rows),
            "unchanged": len(rows) - len(todo),
            "embedded": len(todo),
            "upserted": upserted,
            "soft_deleted": deleted,
        }


def _payload(row: Mapping[str, Any]) -> dict[str, Any]:
    """Build the point payload of one mitigation (domain key omitted when uncoded)."""
    payload: dict[str, Any] = {
        "mitigation_id": row["mitigation_id"],
        "name": row["name"],
        "actor": row["actor"],
        PAYLOAD_CONTENT_HASH: row["content_hash"],
    }
    if row["risk_domain"]:
        payload[PAYLOAD_RISK_DOMAIN] = row["risk_domain"]
    return payload
