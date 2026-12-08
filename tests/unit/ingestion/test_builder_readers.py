"""Tests for the CSV reader, alias resolver and the end-to-end builder."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from risk_radar.core.errors import ConfigurationError, DataQualityError
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import REPORT_COLUMNS, AiidCsvReader
from risk_radar.ingestion.schema import FRAME_SPECS, PANDAS_DTYPES, CleanSnapshot


def test_reader_missing_columns(tmp_path: Path) -> None:
    """A file lacking required columns raises DataQualityError naming them."""
    path = tmp_path / "incidents.csv"
    path.write_text("incident_id,title\n1,x\n", encoding="utf-8")
    with pytest.raises(DataQualityError) as info:
        AiidCsvReader().incidents(path)
    assert "date" in info.value.details["missing"]
    assert "title" not in info.value.details["missing"]


def test_reader_reports_skips_text_and_chunks(mini_paths: dict[str, Path]) -> None:
    """reports() returns exactly the used columns and the same rows for any chunk size."""
    reader = AiidCsvReader()
    small = reader.reports(mini_paths["reports.csv"], chunksize=7)
    large = reader.reports(mini_paths["reports.csv"], chunksize=10_000)
    assert tuple(small.columns) == REPORT_COLUMNS
    assert "text" not in small.columns
    pd.testing.assert_frame_equal(small, large)
    assert len(small) == 149


def test_reader_rejects_bad_chunksize(mini_paths: dict[str, Path]) -> None:
    """A non-positive chunk size is rejected."""
    with pytest.raises(ValueError, match="chunksize"):
        AiidCsvReader().reports(mini_paths["reports.csv"], chunksize=0)


def test_alias_resolver_validation(tmp_path: Path) -> None:
    """Chained or self aliases and unreadable files raise ConfigurationError."""
    with pytest.raises(ConfigurationError):
        AliasResolver({"a": "b", "b": "c"})
    with pytest.raises(ConfigurationError):
        AliasResolver({"a": " A "})
    bad = tmp_path / "aliases.yaml"
    bad.write_text("aliases: [1, 2]\n", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        AliasResolver.from_yaml(bad)
    assert AliasResolver({" Facebook ": "META"}).resolve("facebook") == "meta"


def test_packaged_aliases_load() -> None:
    """The packaged alias file maps facebook to meta and deepseek-ai to deepseek."""
    assert AliasResolver.from_yaml().resolve("facebook") == "meta"
    assert AliasResolver.from_yaml().resolve("deepseek-ai") == "deepseek"


def test_builder_validates_and_types(mini_snapshot: CleanSnapshot) -> None:
    """Every frame matches its spec columns, order and pandas dtypes."""
    mini_snapshot.validate()
    for spec in FRAME_SPECS:
        frame = mini_snapshot.frame(spec)
        assert tuple(frame.columns) == spec.column_names
        for column in spec.columns:
            assert str(frame[column.name].dtype) == PANDAS_DTYPES[column.kind], column.name
        assert frame[["content_hash"]].notna().all().all()


def test_builder_is_idempotent(
    builder: CleanSnapshotBuilder, mini_paths: dict[str, Path], mini_snapshot: CleanSnapshot
) -> None:
    """Building twice (even with another chunk size) gives identical content hashes."""
    again = builder.build("20261123100712", mini_paths)
    for spec in FRAME_SPECS:
        assert list(again.frame(spec)["content_hash"]) == list(
            mini_snapshot.frame(spec)["content_hash"]
        )


def test_builder_requires_all_paths(
    builder: CleanSnapshotBuilder, mini_paths: dict[str, Path]
) -> None:
    """A missing CSV path raises DataQualityError listing it."""
    paths = dict(mini_paths)
    del paths["duplicates.csv"]
    with pytest.raises(DataQualityError) as info:
        builder.build("20261123100712", paths)
    assert info.value.details["missing"] == ["duplicates.csv"]
