"""Idempotent ingestion pipeline: snapshot -> MySQL -> Qdrant / Neo4j -> model -> predictions."""

from __future__ import annotations

from risk_radar.pipeline.base import PipelineContext, PipelineReport, Stage, StageOutcome
from risk_radar.pipeline.external_stages import ExternalTableStage, IndexCollectionStage
from risk_radar.pipeline.mitigation_stages import (
    MITIGATION_CLEANING_VERSION,
    IndexMitigationsStage,
    LoadMitigationsStage,
)
from risk_radar.pipeline.pipeline import INGEST_LOCK, IngestionPipeline
from risk_radar.pipeline.stages import (
    CLEANING_VERSION,
    AcquireStage,
    GraphSnapshotReader,
    IndexVectorsStage,
    LoadRelationalStage,
    PredictRisksStage,
    SyncGraphStage,
    TrainModelStage,
)

__all__ = [
    "CLEANING_VERSION",
    "INGEST_LOCK",
    "MITIGATION_CLEANING_VERSION",
    "AcquireStage",
    "ExternalTableStage",
    "GraphSnapshotReader",
    "IndexCollectionStage",
    "IndexMitigationsStage",
    "IndexVectorsStage",
    "IngestionPipeline",
    "LoadMitigationsStage",
    "LoadRelationalStage",
    "PipelineContext",
    "PipelineReport",
    "PredictRisksStage",
    "Stage",
    "StageOutcome",
    "SyncGraphStage",
    "TrainModelStage",
]
