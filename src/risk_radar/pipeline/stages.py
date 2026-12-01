"""The six ingestion stages: acquire, load_relational, index_vectors, sync_graph, train, predict."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.core.errors import DataQualityError, InputValidationError
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.bulk import SnapshotLoader
from risk_radar.db.models import Incident, IncidentEntity, IncidentReport, Organization, Report
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import EntityRole
from risk_radar.graph.base import (
    GraphEntity,
    GraphEntityLink,
    GraphIncident,
    GraphReportLink,
    GraphRiskLink,
    GraphSnapshot,
    GraphStore,
)
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.snapshot import AcquiredSnapshot, SnapshotRef
from risk_radar.ml.registry import ActiveModelHolder, ModelRegistry
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.pipeline.base import PipelineContext
from risk_radar.vector.base import (
    PAYLOAD_CONTENT_HASH,
    PAYLOAD_DEPLOYERS,
    PAYLOAD_INCIDENT_DATE,
    PAYLOAD_INCIDENT_ID,
    PAYLOAD_RISK_DOMAIN,
    PAYLOAD_SNAPSHOT_ID,
    PAYLOAD_TITLE,
    PAYLOAD_YEAR,
    Embedder,
    VectorPoint,
    VectorStore,
)

_logger = get_logger(__name__)

#: Bump when cleaning rules change so that unchanged CSVs are reloaded.
CLEANING_VERSION = "1"

#: `ctx.state` key holding the acquired CSV paths (`{file name: Path}`).
CSV_PATHS_KEY = "csv_paths"

_HASH_CHUNK = 1 << 20

OnDataChanged = Callable[[], None]


class SnapshotAcquirer(Protocol):
    """Downloads/reuses and extracts a snapshot (implemented by `SnapshotSource`)."""

    def acquire(self, snapshot_id: str) -> AcquiredSnapshot:
        """Return the archive and extracted CSV paths of a snapshot."""
        ...


class SnapshotRefResolver(Protocol):
    """Builds the archive reference of a snapshot id (implemented by `SnapshotCatalog`)."""

    def ref(self, snapshot_id: str) -> SnapshotRef:
        """Return the archive URL of a snapshot id without network access."""
        ...


def _file_sha256(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _data_version(db: Database) -> str:
    """Return the relational data version (latest successful load_relational run)."""
    with UnitOfWork(db) as uow:
        return uow.runs.data_version()


def _csv_paths(ctx: PipelineContext) -> dict[str, Path]:
    """Return the CSV paths put into the context by the acquire stage."""
    paths = ctx.state.get(CSV_PATHS_KEY)
    if not paths:
        raise DataQualityError(
            "CSV paths are missing: the acquire stage must run first",
            details={"snapshot_id": ctx.snapshot_id},
        )
    return paths


class AcquireStage:
    """Acquires the snapshot CSVs (idempotent download/extract) and records the snapshot row."""

    name = "acquire"
    always_run = True

    def __init__(
        self, source: SnapshotAcquirer, catalog: SnapshotRefResolver, db: Database
    ) -> None:
        """Wire the snapshot source, the URL resolver and the database."""
        self._source = source
        self._catalog = catalog
        self._db = db

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the snapshot id (the stage always runs; acquisition itself is idempotent)."""
        return fingerprint({"snapshot_id": ctx.snapshot_id})

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Acquire the CSVs, record the snapshot and publish the paths in `ctx.state`."""
        acquired = self._source.acquire(ctx.snapshot_id)
        with UnitOfWork(self._db) as uow:
            uow.snapshots.record(
                snapshot_id=ctx.snapshot_id,
                archive_url=self._catalog.ref(ctx.snapshot_id).archive_url,
                sha256=acquired.sha256,
                size_bytes=acquired.size_bytes,
                status="extracted",
                extracted_files=sorted(acquired.csv_paths),
            )
        ctx.state[CSV_PATHS_KEY] = dict(acquired.csv_paths)
        return {
            "archive_sha256": acquired.sha256,
            "size_bytes": acquired.size_bytes,
            "files": sorted(acquired.csv_paths),
        }


class LoadRelationalStage:
    """Cleans the CSVs and synchronises every snapshot table into MySQL."""

    name = "load_relational"
    always_run = False

    def __init__(
        self,
        builder: CleanSnapshotBuilder,
        loader: SnapshotLoader,
        on_data_changed: OnDataChanged,
        *,
        aliases: AliasResolver,
    ) -> None:
        """Wire the builder, loader, change notification and the builder's alias resolver."""
        self._builder = builder
        self._loader = loader
        self._on_data_changed = on_data_changed
        self._aliases = aliases

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return sha256 over the CSV file hashes, the alias mapping and the cleaning version."""
        files = {name: _file_sha256(path) for name, path in sorted(_csv_paths(ctx).items())}
        return fingerprint(
            {
                "cleaning_version": CLEANING_VERSION,
                "aliases": dict(sorted(self._aliases.aliases.items())),
                "files": files,
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Build and load the snapshot; notify data consumers when any table changed."""
        clean = self._builder.build(ctx.snapshot_id, _csv_paths(ctx))
        stats = self._loader.load(clean, snapshot_id=ctx.snapshot_id)
        writes = sum(s.writes for s in stats.values())
        if writes:
            ctx.defer(self._on_data_changed)
        return {
            "writes": writes,
            "tables": {table: s.to_dict() for table, s in stats.items()},
            "quality": clean.quality.to_dict(),
        }


def _vector_hash(row: Mapping[str, Any]) -> str:
    """Return the hash of everything a point stores (incident content plus deployers)."""
    return fingerprint({"content_hash": row["content_hash"], "deployers": row["deployers"]})


class IndexVectorsStage:
    """Embeds changed active incidents into the vector store and soft-deletes inactive ones."""

    name = "index_vectors"
    always_run = False

    def __init__(
        self,
        db: Database,
        embedder: Embedder,
        store: VectorStore,
        *,
        embed_batch_size: int = 64,
    ) -> None:
        """Wire the database, the embedder and the vector store."""
        if embed_batch_size < 1:
            raise InputValidationError(
                "embed_batch_size must be >= 1", details={"embed_batch_size": embed_batch_size}
            )
        self._db = db
        self._embedder = embedder
        self._store = store
        self._batch = embed_batch_size

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of data version, collection, embedding model and dimension."""
        return fingerprint(
            {
                "data_version": _data_version(self._db),
                "collection": self._store.collection_name,
                "model": self._embedder.model_name,
                "dimension": self._embedder.dimension,
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Embed rows whose stored hash differs, upsert them and hide inactive incidents."""
        self._store.ensure_collection()
        with UnitOfWork(self._db) as uow:
            rows = uow.incidents.vector_rows()
            inactive = uow.incidents.inactive_ids()
        stored = self._store.content_hashes([r["incident_id"] for r in rows])
        todo = [
            (row, digest)
            for row in rows
            if stored.get(row["incident_id"]) != (digest := _vector_hash(row))
        ]
        upserted = 0
        for start in range(0, len(todo), self._batch):
            batch = todo[start : start + self._batch]
            vectors = self._embedder.embed_documents(
                [f"{row['title']}. {row['description']}" for row, _ in batch]
            )
            upserted += self._store.upsert(
                [
                    VectorPoint(
                        point_id=int(row["incident_id"]),
                        vector=vector,
                        payload=self._payload(row, digest, ctx.snapshot_id),
                    )
                    for (row, digest), vector in zip(batch, vectors, strict=True)
                ]
            )
            _logger.debug("vector batch indexed", extra=kv(size=len(batch)))
        present = self._store.content_hashes(inactive)
        deleted = self._store.mark_deleted([i for i in inactive if i in present])
        return {
            "active": len(rows),
            "unchanged": len(rows) - len(todo),
            "embedded": len(todo),
            "upserted": upserted,
            "soft_deleted": deleted,
        }

    @staticmethod
    def _payload(row: Mapping[str, Any], digest: str, snapshot_id: str) -> dict[str, Any]:
        """Build the point payload of one incident row."""
        return {
            PAYLOAD_INCIDENT_ID: int(row["incident_id"]),
            PAYLOAD_TITLE: row["title"],
            PAYLOAD_YEAR: row["year"],
            PAYLOAD_INCIDENT_DATE: row["incident_date"],
            PAYLOAD_RISK_DOMAIN: row["mit_risk_domain"],
            PAYLOAD_DEPLOYERS: list(row["deployers"]),
            PAYLOAD_CONTENT_HASH: digest,
            PAYLOAD_SNAPSHOT_ID: snapshot_id,
        }


class GraphSnapshotReader:
    """Reads the desired knowledge-graph state from the relational store."""

    def __init__(self, db: Database) -> None:
        """Bind to the database."""
        self._db = db

    def read(self) -> GraphSnapshot:
        """Return incidents, canonical entities, links, MIT risk links and report links."""
        with self._db.session() as s:
            return GraphSnapshot(
                incidents=self._incidents(s),
                entities=self._entities(s),
                entity_links=self._entity_links(s),
                risk_links=self._risk_links(s),
                report_links=self._report_links(s),
            )

    @staticmethod
    def _incidents(s: Session) -> list[GraphIncident]:
        """Return every non-deleted incident (duplicates carry their canonical id)."""
        stmt = (
            select(
                Incident.incident_id,
                Incident.title,
                Incident.incident_date,
                Incident.year,
                Incident.canonical_incident_id,
            )
            .where(Incident.is_deleted.is_(False))
            .order_by(Incident.incident_id)
        )
        return [
            GraphIncident(
                incident_id=i,
                title=title,
                incident_date=d.isoformat() if d else None,
                year=year,
                canonical_incident_id=canonical,
            )
            for i, title, d, year, canonical in s.execute(stmt)
        ]

    @staticmethod
    def _entities(s: Session) -> list[GraphEntity]:
        """Return canonical organizations (aliases are folded into their target)."""
        stmt = (
            select(Organization.slug, Organization.display_name)
            .where(
                Organization.is_deleted.is_(False),
                Organization.slug == Organization.canonical_slug,
            )
            .order_by(Organization.slug)
        )
        return [GraphEntity(slug=slug, display_name=name) for slug, name in s.execute(stmt)]

    @staticmethod
    def _entity_links(s: Session) -> list[GraphEntityLink]:
        """Return de-duplicated (incident, canonical slug, role) links of live rows."""
        stmt = (
            select(IncidentEntity.incident_id, Organization.canonical_slug, IncidentEntity.role)
            .join(Organization, Organization.slug == IncidentEntity.organization_slug)
            .join(Incident, Incident.incident_id == IncidentEntity.incident_id)
            .where(
                IncidentEntity.is_deleted.is_(False),
                Organization.is_deleted.is_(False),
                Incident.is_deleted.is_(False),
            )
            .order_by(IncidentEntity.incident_id, Organization.canonical_slug, IncidentEntity.role)
        )
        seen = dict.fromkeys((i, slug, role) for i, slug, role in s.execute(stmt))
        return [
            GraphEntityLink(incident_id=i, slug=slug, role=EntityRole(role))
            for i, slug, role in seen
        ]

    @staticmethod
    def _risk_links(s: Session) -> list[GraphRiskLink]:
        """Return the human MIT risk classification of every live incident that has one."""
        stmt = (
            select(Incident.incident_id, Incident.mit_risk_domain, Incident.mit_risk_subdomain)
            .where(Incident.is_deleted.is_(False), Incident.mit_risk_domain.is_not(None))
            .order_by(Incident.incident_id)
        )
        return [
            GraphRiskLink(incident_id=i, risk_domain=domain, risk_subdomain=sub)
            for i, domain, sub in s.execute(stmt)
        ]

    @staticmethod
    def _report_links(s: Session) -> list[GraphReportLink]:
        """Return live reports with their ABOUT incident."""
        stmt = (
            select(
                Report.report_number,
                IncidentReport.incident_id,
                Report.title,
                Report.source_domain,
            )
            .join(IncidentReport, IncidentReport.report_number == Report.report_number)
            .join(Incident, Incident.incident_id == IncidentReport.incident_id)
            .where(
                Report.is_deleted.is_(False),
                IncidentReport.is_deleted.is_(False),
                Incident.is_deleted.is_(False),
            )
            .order_by(Report.report_number, IncidentReport.incident_id)
        )
        return [
            GraphReportLink(report_number=n, incident_id=i, title=title, source_domain=domain)
            for n, i, title, domain in s.execute(stmt)
        ]


class SyncGraphStage:
    """Makes the knowledge graph match the relational store (mark and sweep)."""

    name = "sync_graph"
    always_run = False

    def __init__(self, db: Database, graph: GraphStore) -> None:
        """Wire the database and the graph store."""
        self._db = db
        self._reader = GraphSnapshotReader(db)
        self._graph = graph

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of the data version."""
        return fingerprint({"data_version": _data_version(self._db)})

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Read the graph snapshot from MySQL and sync it under the stage run id."""
        snapshot = self._reader.read()
        self._graph.ensure_schema()
        stats = self._graph.sync(snapshot, run_id=ctx.require_run_id())
        return {
            "incidents": len(snapshot.incidents),
            "entities": len(snapshot.entities),
            "entity_links": len(snapshot.entity_links),
            "risk_links": len(snapshot.risk_links),
            "report_links": len(snapshot.report_links),
            "nodes_written": stats.nodes_written,
            "relationships_written": stats.relationships_written,
            "nodes_soft_deleted": stats.nodes_soft_deleted,
            "relationships_soft_deleted": stats.relationships_soft_deleted,
        }


_TRAINING_FRAME_KEY = "train_model.frame"


class TrainModelStage:
    """Trains (or reuses) the risk classifier for the current labels and activates it."""

    name = "train_model"
    always_run = False

    def __init__(
        self,
        db: Database,
        trainer: ModelTrainer,
        registry: ModelRegistry,
        holder: ActiveModelHolder,
        on_data_changed: OnDataChanged,
    ) -> None:
        """Wire the database, trainer, registry, active-model holder and change notification."""
        self._db = db
        self._trainer = trainer
        self._registry = registry
        self._holder = holder
        self._on_data_changed = on_data_changed

    def _frame(self, ctx: PipelineContext) -> pd.DataFrame:
        """Return the training frame, read once per pipeline run."""
        frame = ctx.state.get(_TRAINING_FRAME_KEY)
        if frame is None:
            with UnitOfWork(self._db) as uow:
                frame = ctx.state[_TRAINING_FRAME_KEY] = uow.incidents.training_frame()
        return frame

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the trainer's fingerprint of the labelled rows."""
        return self._trainer.training_fingerprint(self._frame(ctx))

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Reuse a model trained on identical data or train a new one; activate and swap it."""
        frame = self._frame(ctx)
        ctx.state.pop(_TRAINING_FRAME_KEY, None)
        training_fp = self._trainer.training_fingerprint(frame)
        version = self._registry.find_by_fingerprint(training_fp)
        stats: dict[str, Any] = {"training_rows": len(frame), "trained": version is None}
        if version is None:
            report, model = self._trainer.train(frame)
            version = self._registry.register(report, model)
            stats["best_candidate"] = report.best_candidate
        else:
            model = self._registry.load(version)
            _logger.info("reusing model trained on identical data", extra=kv(version=version))
        previous = self._registry.active_version()
        self._registry.activate(version)
        current = self._holder.current()
        if current is None or current.version != version:
            self._holder.swap(model)
        if previous != version:
            ctx.defer(self._on_data_changed)
        stats.update(model_version=version, previous_version=previous)
        return stats


class PredictRisksStage:
    """Predicts risk domains of unlabelled active incidents with the active model."""

    name = "predict_risks"
    always_run = False

    def __init__(
        self,
        db: Database,
        registry: ModelRegistry,
        holder: ActiveModelHolder,
        on_data_changed: OnDataChanged,
        *,
        batch_size: int = 1000,
    ) -> None:
        """Wire the database, registry, active-model holder and change notification."""
        if batch_size < 1:
            raise InputValidationError(
                "batch_size must be >= 1", details={"batch_size": batch_size}
            )
        self._db = db
        self._registry = registry
        self._holder = holder
        self._on_data_changed = on_data_changed
        self._batch = batch_size

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the hash of data version and active model version."""
        return fingerprint(
            {
                "data_version": _data_version(self._db),
                "model_version": self._registry.active_version(),
            }
        )

    def run(self, ctx: PipelineContext) -> dict[str, Any]:
        """Predict in batches and upsert the predictions of the active model."""
        model = self._holder.refresh(self._registry)
        if model is None:
            _logger.warning("no active model: predictions skipped")
            return {"model_version": None, "predicted": 0, "written": 0}
        with UnitOfWork(self._db) as uow:
            frame = uow.incidents.prediction_input_frame()
        ids = frame["incident_id"].tolist()
        texts = frame["text"].tolist()
        written = 0
        for start in range(0, len(ids), self._batch):
            batch_ids = ids[start : start + self._batch]
            probabilities = model.predict_proba(texts[start : start + self._batch])
            rows = [
                self._row(incident_id, model.version, probs)
                for incident_id, probs in zip(batch_ids, probabilities, strict=True)
            ]
            with UnitOfWork(self._db) as uow:
                written += uow.predictions.upsert_many(rows)
        if written:
            ctx.defer(self._on_data_changed)
        return {"model_version": model.version, "predicted": len(ids), "written": written}

    @staticmethod
    def _row(incident_id: int, version: str, probs: Mapping[str, float]) -> dict[str, Any]:
        """Build one prediction row from a probability map (argmax = predicted domain)."""
        domain = max(probs, key=lambda label: probs[label])
        return {
            "incident_id": int(incident_id),
            "model_version": version,
            "predicted_domain": domain,
            "confidence": float(probs[domain]),
            "probabilities": dict(probs),
        }
