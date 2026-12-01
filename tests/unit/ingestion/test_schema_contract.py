"""Tests for the CleanSnapshot frame contract: validation, record conversion, content hashes."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.ingestion.schema import (
    DUPLICATES,
    REPORTS,
    DataQualityReport,
    frame_to_records,
    with_content_hash,
)


def _reports(**overrides: list) -> pd.DataFrame:
    """Build a two-row reports frame without content hashes."""
    data = {
        "report_number": pd.array([1, 2], dtype="Int64"),
        "title": pd.array(["A", "B"], dtype="string"),
        "url": pd.array(["https://a.test/1", "https://b.test/2"], dtype="string"),
        "source_domain": pd.array(["a.test", None], dtype="string"),
        "date_published": pd.to_datetime(["2024-01-02", None]).astype("datetime64[s]"),
        "language": pd.array(["en", "en"], dtype="string"),
        "authors": [["x"], None],
    }
    data.update(overrides)
    return pd.DataFrame(data)


def test_records_convert_pandas_missing_values_to_none() -> None:
    """NA/NaT become None; timestamps become dates; Int64 becomes int."""
    frame = with_content_hash(_reports(), REPORTS)
    first, second = frame_to_records(frame, REPORTS)
    assert first["report_number"] == 1
    assert isinstance(first["report_number"], int)
    assert first["date_published"] == date(2024, 1, 2)
    assert second["source_domain"] is None
    assert second["date_published"] is None
    assert second["authors"] is None


def test_content_hash_is_deterministic_and_payload_sensitive() -> None:
    """Same payload -> same hash; any payload change -> different hash."""
    a = with_content_hash(_reports(), REPORTS)
    b = with_content_hash(_reports(), REPORTS)
    c = with_content_hash(_reports(title=pd.array(["A", "changed"], dtype="string")), REPORTS)
    assert list(a["content_hash"]) == list(b["content_hash"])
    assert a["content_hash"][0] == c["content_hash"][0]
    assert a["content_hash"][1] != c["content_hash"][1]


def test_validate_rejects_missing_columns() -> None:
    """A frame without a required column is a hard data-quality error."""
    frame = with_content_hash(_reports(), REPORTS).drop(columns=["url"])
    with pytest.raises(DataQualityError, match="wrong columns"):
        REPORTS.validate(frame)


def test_validate_rejects_duplicate_natural_keys() -> None:
    """Duplicate natural keys are rejected."""
    frame = pd.DataFrame(
        {
            "duplicate_incident_id": pd.array([5, 5], dtype="Int64"),
            "canonical_incident_id": pd.array([1, 2], dtype="Int64"),
        }
    )
    with pytest.raises(DataQualityError, match="duplicate natural keys"):
        DUPLICATES.validate(with_content_hash(frame, DUPLICATES))


def test_validate_rejects_nulls_in_required_columns() -> None:
    """Non-nullable columns must not contain NA."""
    frame = with_content_hash(_reports(title=pd.array(["A", None], dtype="string")), REPORTS)
    with pytest.raises(DataQualityError, match="contains nulls"):
        REPORTS.validate(frame)


def test_quality_report_ignores_zero_counts() -> None:
    """Only non-zero issues are recorded and examples are capped at five."""
    report = DataQualityReport()
    report.add("reports", "missing_domain", 0, "repaired")
    report.add("reports", "bad_date", 7, "kept", examples=range(10))
    assert report.count("reports", "bad_date") == 7
    assert len(report.issues) == 1
    assert len(report.issues[0].examples) == 5
