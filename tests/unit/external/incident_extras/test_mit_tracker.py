"""MitTrackerSource: real-format cleaning, repairs, snapshot date, invalid files and idempotency."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.core.hashing import fingerprint
from risk_radar.db.models import IncidentRatingRow
from risk_radar.db.session import Database
from risk_radar.domain.enums import RunStatus
from risk_radar.external.base import PROVENANCE_SUFFIX, PinnedDownloader, PinnedFile, file_sha256
from risk_radar.external.incident_extras.mit_tracker import (
    RATING_SOURCE,
    MitTrackerSource,
    clean_ratings,
    read_items,
    snapshot_date_of,
)
from risk_radar.external.schema import INCIDENT_RATINGS
from risk_radar.ingestion.schema import DataQualityReport

FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "external"
    / "mit_tracker"
    / "mit_tracker_incident_list_mini.json"
)
FILENAME = "mit_tracker_incident_list.json"
KNOWN = {1, 4, 95, 112, 209, 90001}
TABLE = INCIDENT_RATINGS.name


@pytest.fixture
def pinned(stage_file: Callable[..., PinnedFile]) -> PinnedFile:
    """Copy the fixture into raw_dir in snapshot mode (no pinned hash)."""
    return stage_file(FIXTURE, FILENAME, "mit_tracker", "snapshot", pinned=False)


def test_load_cleans_and_normalises(downloader: PinnedDownloader, pinned: PinnedFile) -> None:
    """Known incidents are kept with canonical subdomains; the snapshot date is the fetch date."""
    load = MitTrackerSource(downloader, pinned, lambda: set(KNOWN)).load()
    assert load.snapshot_id == "mit-tracker-20261207"
    (table,) = load.tables
    assert table.model is IncidentRatingRow
    assert table.spec is INCIDENT_RATINGS
    INCIDENT_RATINGS.validate(table.frame)
    cols = ["incident_id", "source", "highest_severity", "llm_subdomain", "ai_system"]
    rows = table.frame[cols].astype(object).where(table.frame[cols].notna(), None).values.tolist()
    assert rows == [
        [
            1,
            RATING_SOURCE,
            2,
            "1.2. Exposure to toxic content",
            "YouTube content filtering and recommendation algorithms (Google)",
        ],
        [4, RATING_SOURCE, 3, "7.3. Lack of capability or robustness", "Uber autonomous vehicle"],
        [
            95,
            RATING_SOURCE,
            3,
            "1.1. Unfair discrimination and misrepresentation",
            "HireVue AI hiring system (HireVue)",
        ],
        [112, RATING_SOURCE, 1, "7.3. Lack of capability or robustness", None],
        [209, RATING_SOURCE, 2, "3.1. False or misleading information", "New"],
        [90001, RATING_SOURCE, None, None, None],
    ]
    assert set(table.frame["snapshot_date"].dt.date) == {date(2026, 12, 7)}


def test_quality_report_counts_drops_and_repairs(
    downloader: PinnedDownloader, pinned: PinnedFile
) -> None:
    """Invalid ids, unknown or inactive incidents, duplicates and repairs are all counted."""
    quality = MitTrackerSource(downloader, pinned, lambda: set(KNOWN)).load().quality
    assert quality.raw_rows[TABLE] == 10
    assert quality.clean_rows[TABLE] == 6
    assert quality.count(TABLE, "invalid_id") == 1
    assert quality.count(TABLE, "unknown_incident") == 2
    assert quality.count(TABLE, "duplicate_incident") == 1
    assert quality.count(TABLE, "invalid_severity") == 1
    assert quality.count(TABLE, "unknown_subdomain") == 1


def test_snapshot_date_comes_from_existing_provenance(
    downloader: PinnedDownloader, pinned: PinnedFile, raw_dir: Path
) -> None:
    """A snapshot recorded earlier keeps its original fetch date."""
    path = raw_dir / FILENAME
    record = {
        "file_id": "mit_tracker",
        "source_id": "mit_tracker",
        "url": pinned.url,
        "version": "snapshot",
        "sha256": file_sha256(path),
        "size_bytes": path.stat().st_size,
        "fetched_at": "2026-12-01T08:30:00+00:00",
    }
    (raw_dir / (FILENAME + PROVENANCE_SUFFIX)).write_text(json.dumps(record), encoding="utf-8")
    load = MitTrackerSource(downloader, pinned, lambda: set(KNOWN)).load()
    assert load.snapshot_id == "mit-tracker-20261201"
    assert load.inputs == {
        "mit_tracker": record["sha256"],
        "aiid_active_incidents": fingerprint(sorted(KNOWN)),
    }


def test_long_ai_system_is_truncated() -> None:
    """An over-long AI system name is cut to the column width and counted."""
    quality = DataQualityReport()
    items = [
        {"incidentId": "4", "subdomain": "7.3", "highestSeverityScore": "5", "aiSystem": "A" * 300}
    ]
    frame = clean_ratings(items, {4}, date(2026, 12, 7), quality)
    assert frame["ai_system"].iloc[0] == "A" * 255
    assert int(frame["highest_severity"].iloc[0]) == 5
    assert quality.count(TABLE, "ai_system_truncated") == 1


def test_no_known_incidents_yields_empty_valid_frame() -> None:
    """With no active incidents the frame is empty but valid."""
    quality = DataQualityReport()
    frame = clean_ratings(read_items(FIXTURE), set(), date(2026, 12, 7), quality)
    assert frame.empty
    assert list(frame.columns) == list(INCIDENT_RATINGS.column_names)
    INCIDENT_RATINGS.validate(frame)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("not json", "not readable JSON"),
        ('[{"incidentId": "1"}]', "object with 'items'"),
        ('{"items": []}', "non-empty JSON list"),
        ('{"items": [{"incidentId": "1", "subdomain": "7.3"}]}', "missing fields"),
    ],
)
def test_invalid_files_raise(tmp_path: Path, content: str, message: str) -> None:
    """Wrong shapes and missing columns raise DataQualityError."""
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(DataQualityError, match=message):
        read_items(path)


def test_bad_fetch_timestamp_raises() -> None:
    """A provenance timestamp that is not ISO 8601 is a data-quality error."""
    with pytest.raises(DataQualityError):
        snapshot_date_of("yesterday")


def test_stage_second_run_writes_nothing(
    downloader: PinnedDownloader,
    pinned: PinnedFile,
    extras_db: Database,
    run_stage: Callable[..., Any],
) -> None:
    """The first run inserts the ratings; the same snapshot again is skipped without writes."""
    name = "load_incident_ratings"
    changes: list[int] = []
    active = {1, 4, 95, 112, 209, 90001}
    first = run_stage(name, MitTrackerSource(downloader, pinned, lambda: active), changes)
    assert first.outcome(name).stats["tables"][TABLE]["inserted"] == 6
    second = run_stage(name, MitTrackerSource(downloader, pinned, lambda: active), changes)
    assert second.outcome(name).status == RunStatus.SKIPPED
    assert changes == [1]


def test_stage_reruns_when_active_incidents_change(
    downloader: PinnedDownloader,
    pinned: PinnedFile,
    extras_db: Database,
    run_stage: Callable[..., Any],
) -> None:
    """A changed active-incident set re-runs the stage and loads the newly known ratings."""
    name = "load_incident_ratings"
    changes: list[int] = []
    first = run_stage(name, MitTrackerSource(downloader, pinned, lambda: {4}), changes)
    assert first.outcome(name).stats["tables"][TABLE]["inserted"] == 1
    second = run_stage(name, MitTrackerSource(downloader, pinned, lambda: {4, 95}), changes)
    assert second.outcome(name).status == RunStatus.SUCCEEDED
    assert second.outcome(name).stats["tables"][TABLE]["inserted"] == 1
    third = run_stage(name, MitTrackerSource(downloader, pinned, lambda: {4, 95}), changes)
    assert third.outcome(name).status == RunStatus.SKIPPED
