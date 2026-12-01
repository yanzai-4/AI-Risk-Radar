"""Shared fixtures for ingestion unit tests: the aiid_mini CSVs and a built snapshot."""

from __future__ import annotations

from pathlib import Path

import pytest

from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.schema import CleanSnapshot
from risk_radar.ingestion.snapshot import REQUIRED_CSVS

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "aiid_mini"


@pytest.fixture(scope="session")
def mini_paths() -> dict[str, Path]:
    """Return the aiid_mini CSV paths keyed by file name."""
    return {name: FIXTURE_DIR / name for name in REQUIRED_CSVS}


@pytest.fixture
def builder() -> CleanSnapshotBuilder:
    """Return a builder wired with the packaged alias file and a small reports chunk size."""
    return CleanSnapshotBuilder(AiidCsvReader(), AliasResolver.from_yaml(), reports_chunksize=50)


@pytest.fixture(scope="session")
def mini_snapshot(mini_paths: dict[str, Path]) -> CleanSnapshot:
    """Build the aiid_mini snapshot once per session."""
    builder = CleanSnapshotBuilder(AiidCsvReader(), AliasResolver.from_yaml())
    return builder.build("20261123100712", mini_paths)
