"""BenchmarkSource: inputs, both tables, snapshot id and idempotent synchronisation."""

from __future__ import annotations

import logging

import pytest

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.logging import FIELDS_ATTR
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.session import Database
from risk_radar.external.benchmarks.source import BenchmarkSource
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.knowledge.curated import CuratedData

INPUT_KEYS = {
    "fmti_2023_10",
    "fmti_2024_05",
    "fmti_2025_12",
    "fmti_2025_12_indicators",
    "epoch_notable",
    "curated/fli_index.yaml",
    "curated/org_map.yaml",
}


def _source(downloader: object, curated: CuratedData) -> BenchmarkSource:
    """Build the source over the fixture downloader and curated data."""
    return BenchmarkSource(downloader, ExternalSourcesSettings(_env_file=None), curated)  # type: ignore[arg-type]


def test_load_returns_both_valid_tables(downloader: object, curated: CuratedData) -> None:
    """FMTI + FLI ratings and Epoch models come back as valid frames with their inputs."""
    source = _source(downloader, curated)
    load = source.load()
    assert [t.spec.name for t in load.tables] == ["org_ratings", "ai_models"]
    for table in load.tables:
        table.spec.validate(table.frame)
    ratings, models = (t.frame for t in load.tables)
    assert len(ratings) == 32
    assert len(models) == 6
    assert set(ratings["source"]) == {"fmti", "fli_index"}
    assert set(load.inputs) == INPUT_KEYS
    assert dict(load.inputs) == dict(source.inputs())
    assert load.inputs["curated/fli_index.yaml"] == curated.hashes["fli_index.yaml"]
    assert load.snapshot_id.startswith("benchmarks-")
    assert len(load.snapshot_id) <= 32
    assert source.cleaning_version == "1"
    assert load.quality.clean_rows == {"org_ratings": 32, "ai_models": 6}


def test_second_sync_writes_nothing(
    downloader: object, curated: CuratedData, sqlite_db: Database
) -> None:
    """Loading the same inputs twice writes rows once and nothing the second time."""
    source = _source(downloader, curated)
    sync = BulkSynchronizer(sqlite_db)
    writes = []
    for _ in range(2):
        load = source.load()
        writes.append(
            sum(
                sync.sync(
                    t.model, frame_to_records(t.frame, t.spec), snapshot_id=load.snapshot_id
                ).writes
                for t in load.tables
            )
        )
    assert writes[0] == 38
    assert writes[1] == 0


def test_quality_issues_are_logged_at_warning(
    downloader: object, curated: CuratedData, caplog: pytest.LogCaptureFixture
) -> None:
    """Repairs and drops of a load produce one WARNING listing every rule."""
    with caplog.at_level(logging.WARNING, logger="risk_radar.external.benchmarks.source"):
        _source(downloader, curated).load()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert ("ai_models", "multi_organization", 2, "kept") in getattr(warnings[0], FIELDS_ATTR)[
        "issues"
    ]
