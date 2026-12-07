"""OecdLinksSource: real-format cleaning, quality counts, invalid files and stage idempotency."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select

from risk_radar.core.errors import DataQualityError
from risk_radar.core.hashing import fingerprint
from risk_radar.db.models import IncidentLinkRow
from risk_radar.db.session import Database
from risk_radar.domain.enums import RunStatus
from risk_radar.external.base import PinnedDownloader, PinnedFile, file_sha256
from risk_radar.external.incident_extras.oecd import (
    LINK_SOURCE,
    OecdLinksSource,
    clean_links,
    oecd_incident_id,
    read_records,
)
from risk_radar.external.schema import INCIDENT_LINKS
from risk_radar.ingestion.schema import DataQualityReport

FIXTURE = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "external"
    / "aiid_oecd"
    / "oecd_relationships_mini.json"
)
FILENAME = "oecd_relationships_2026_07_30.json"
KNOWN = {1, 4, 95, 112, 209, 90001}
TABLE = INCIDENT_LINKS.name


@pytest.fixture
def pinned(stage_file: Callable[..., PinnedFile]) -> PinnedFile:
    """Copy the fixture into raw_dir and pin its hash."""
    return stage_file(FIXTURE, FILENAME, "aiid_oecd", "2026-07-30", pinned=True)


def test_load_keeps_known_oecd_links(downloader: PinnedDownloader, pinned: PinnedFile) -> None:
    """Real rows for known incidents are kept, sorted, with the OECD id as external_id."""
    load = OecdLinksSource(downloader, pinned, lambda: set(KNOWN)).load()
    assert load.snapshot_id == "aiid-oecd-2026-07-30"
    assert load.inputs == {
        "aiid_oecd": pinned.sha256,
        "aiid_active_incidents": fingerprint(sorted(KNOWN)),
    }
    (table,) = load.tables
    assert table.model is IncidentLinkRow
    assert table.spec is INCIDENT_LINKS
    INCIDENT_LINKS.validate(table.frame)
    rows = (
        table.frame[["incident_id", "source", "url", "external_id"]].astype(object).values.tolist()
    )
    assert rows == [
        [112, LINK_SOURCE, "https://oecd.ai/en/incidents/2023-01-20-52f2", "2023-01-20-52f2"],
        [209, LINK_SOURCE, "https://oecd.ai/en/incidents/2022-01-10-5735", "2022-01-10-5735"],
        [209, LINK_SOURCE, "https://oecd.ai/en/incidents/2022-01-30-0121", "2022-01-30-0121"],
        [209, LINK_SOURCE, "https://oecd.ai/en/incidents/2022-02-01-1c74", "2022-02-01-1c74"],
    ]
    assert table.frame["content_hash"].str.len().eq(64).all()


def test_quality_report_counts_every_dropped_row(
    downloader: PinnedDownloader, pinned: PinnedFile
) -> None:
    """Unknown incidents and each kind of bad row are counted, never silently lost."""
    quality = OecdLinksSource(downloader, pinned, lambda: set(KNOWN)).load().quality
    assert quality.raw_rows[TABLE] == 11
    assert quality.clean_rows[TABLE] == 4
    assert quality.count(TABLE, "unknown_incident") == 2
    assert quality.count(TABLE, "duplicate_key") == 1
    assert quality.count(TABLE, "invalid_row") == 2
    assert quality.count(TABLE, "invalid_url") == 1
    assert quality.count(TABLE, "other_namespace") == 1


def test_inputs_reports_the_pinned_hash(downloader: PinnedDownloader, pinned: PinnedFile) -> None:
    """inputs() acquires the file and returns file_id -> sha256."""
    assert OecdLinksSource(downloader, pinned, lambda: set()).inputs() == {
        "aiid_oecd": pinned.sha256,
        "aiid_active_incidents": fingerprint([]),
    }


def test_no_known_incidents_yields_empty_valid_frame() -> None:
    """With no active incidents every row is dropped and the frame is still valid."""
    quality = DataQualityReport()
    frame = clean_links(read_records(FIXTURE), set(), quality)
    assert frame.empty
    assert list(frame.columns) == list(INCIDENT_LINKS.column_names)
    INCIDENT_LINKS.validate(frame)
    # 6 real rows + the exact duplicate of row 1 (unknown is checked before duplicates).
    assert quality.count(TABLE, "unknown_incident") == 7


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://oecd.ai/en/incidents/2022-01-10-5735", "2022-01-10-5735"),
        ("https://oecd.ai/en/incidents/2022-01-10-5735/", "2022-01-10-5735"),
        ("http://oecd.ai/en/incidents/2022-01-10-5735", None),
        ("https://oecd.ai/en/incidents/", None),
        ("https://oecd.ai/en/policy/2022-01-10-5735", None),
        ("https://example.com/en/incidents/2022-01-10-5735", None),
        ("https://oecd.ai/en/incidents/" + "x" * 129, None),
    ],
)
def test_oecd_incident_id(url: str, expected: str | None) -> None:
    """Only https oecd.ai incident URLs yield an id (the last path segment)."""
    assert oecd_incident_id(url) == expected


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{not json", "not readable JSON"),
        ('{"incident_id": 1}', "non-empty JSON list"),
        ("[]", "non-empty JSON list"),
        ("[1, 2]", "non-empty JSON list"),
        ('[{"incident_id": 1, "source_namespace": "OECD"}]', "missing fields"),
    ],
)
def test_invalid_files_raise(tmp_path: Path, content: str, message: str) -> None:
    """Unreadable files, wrong shapes and missing columns raise DataQualityError."""
    path = tmp_path / "bad.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(DataQualityError, match=message):
        read_records(path)


def _active_links(db: Database) -> list[tuple[int, str]]:
    """Return (incident_id, external_id) of active link rows."""
    with db.session() as s:
        stmt = select(IncidentLinkRow.incident_id, IncidentLinkRow.external_id).where(
            IncidentLinkRow.is_deleted.is_(False)
        )
        return sorted(tuple(r) for r in s.execute(stmt))


def test_stage_is_idempotent_and_soft_deletes(
    downloader: PinnedDownloader,
    pinned: PinnedFile,
    raw_dir: Path,
    extras_db: Database,
    run_stage: Callable[..., Any],
) -> None:
    """Same input twice skips; re-encoded same rows write 0; removed rows are soft-deleted."""
    active = {1, 4, 95, 112, 209, 90001}
    name = "load_incident_links"
    changes: list[int] = []
    first = run_stage(name, OecdLinksSource(downloader, pinned, lambda: active), changes)
    stats = first.outcome(name).stats
    assert stats["writes"] == 4
    assert stats["tables"][TABLE]["inserted"] == 4
    assert {i["rule"] for i in stats["quality"]["issues"]} >= {"unknown_incident", "invalid_url"}
    second = run_stage(name, OecdLinksSource(downloader, pinned, lambda: active), changes)
    assert second.outcome(name).status == RunStatus.SKIPPED
    assert changes == [1]

    path = raw_dir / FILENAME
    records = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    reencoded = replace(pinned, sha256=file_sha256(path))
    third = run_stage(name, OecdLinksSource(downloader, reencoded, lambda: active), changes)
    assert third.outcome(name).status == RunStatus.SUCCEEDED
    assert third.outcome(name).stats["writes"] == 0
    assert changes == [1]

    path.write_text(
        json.dumps([r for r in records if r.get("incident_id") != 209]), encoding="utf-8"
    )
    shrunk = replace(pinned, sha256=file_sha256(path))
    fourth = run_stage(name, OecdLinksSource(downloader, shrunk, lambda: active), changes)
    assert fourth.outcome(name).stats["tables"][TABLE]["soft_deleted"] == 3
    assert _active_links(extras_db) == [(112, "2023-01-20-52f2")]
    assert changes == [1, 1]


def test_stage_reruns_when_active_incidents_change(
    downloader: PinnedDownloader,
    pinned: PinnedFile,
    extras_db: Database,
    run_stage: Callable[..., Any],
) -> None:
    """A changed active-incident set re-runs the stage and loads the newly known links."""
    name = "load_incident_links"
    changes: list[int] = []
    first = run_stage(name, OecdLinksSource(downloader, pinned, lambda: {112}), changes)
    assert first.outcome(name).stats["tables"][TABLE]["inserted"] == 1
    second = run_stage(name, OecdLinksSource(downloader, pinned, lambda: {112, 209}), changes)
    assert second.outcome(name).status == RunStatus.SUCCEEDED
    assert second.outcome(name).stats["tables"][TABLE]["inserted"] == 3
    assert [i for i, _ in _active_links(extras_db)] == [112, 209, 209, 209]
    third = run_stage(name, OecdLinksSource(downloader, pinned, lambda: {112, 209}), changes)
    assert third.outcome(name).status == RunStatus.SKIPPED
