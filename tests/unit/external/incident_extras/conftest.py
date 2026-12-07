"""Fixtures for incident-extras readers: offline downloader, fixture copies, SQLite."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.models import Incident
from risk_radar.db.session import Database
from risk_radar.external.base import ExternalTableSource, PinnedDownloader, PinnedFile, file_sha256
from risk_radar.ingestion.schema import INCIDENTS, content_hash_of
from risk_radar.pipeline import ExternalTableStage, IngestionPipeline
from risk_radar.pipeline.base import PipelineReport

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "external"
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
#: Incidents seeded into `extras_db`: (incident_id, canonical_incident_id).
SEEDED_INCIDENTS: tuple[tuple[int, int | None], ...] = (
    (1, None),
    (4, None),
    (95, None),
    (112, None),
    (209, None),
    (637, 112),
    (90001, None),
)
#: Active (non-duplicate) seeded incident ids.
ACTIVE_IDS: frozenset[int] = frozenset(i for i, canonical in SEEDED_INCIDENTS if canonical is None)


def _no_network(request: httpx.Request) -> httpx.Response:
    """Fail the test if the network is used."""
    raise AssertionError(f"unexpected request {request.url}")


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    """Return the downloader's raw directory."""
    path = tmp_path / "raw"
    path.mkdir()
    return path


@pytest.fixture
def downloader(raw_dir: Path) -> Iterator[PinnedDownloader]:
    """Return a downloader that never touches the network and records NOW as fetch time."""
    client = httpx.Client(transport=httpx.MockTransport(_no_network))
    retry = RetryPolicy(max_attempts=1, sleep=lambda _s: None)
    yield PinnedDownloader(client, retry, raw_dir, timeout_seconds=5.0, now=lambda: NOW)
    client.close()


@pytest.fixture
def stage_file(raw_dir: Path) -> Callable[..., PinnedFile]:
    """Return `stage(fixture, filename, file_id, version, *, pinned)` copying a fixture."""

    def stage(
        fixture: Path, filename: str, file_id: str, version: str, *, pinned: bool
    ) -> PinnedFile:
        """Copy the fixture and return its PinnedFile (pinned mode = sha of the copy)."""
        target = raw_dir / filename
        shutil.copyfile(fixture, target)
        return PinnedFile(
            file_id=file_id,
            source_id=file_id,
            url=f"https://example.test/{filename}",
            filename=filename,
            version=version,
            sha256=file_sha256(target) if pinned else None,
        )

    return stage


def _incident(incident_id: int, canonical: int | None) -> dict[str, Any]:
    """Build a minimal incidents record with its content hash."""
    record: dict[str, Any] = dict.fromkeys(INCIDENTS.payload_columns)
    record.update(
        incident_id=incident_id,
        title=f"Incident {incident_id}",
        description=f"Description of incident {incident_id}.",
        report_count=0,
        canonical_incident_id=canonical,
    )
    record["content_hash"] = content_hash_of(record, INCIDENTS)
    return record


@pytest.fixture
def extras_db() -> Iterator[Database]:
    """Return an audited SQLite database holding SEEDED_INCIDENTS."""
    db = Database.sqlite(session_hooks=(install_audit_hooks,))
    db.create_schema()
    BulkSynchronizer(db).sync(
        Incident, [_incident(i, c) for i, c in SEEDED_INCIDENTS], snapshot_id="aiid-test"
    )
    yield db
    db.dispose()


@pytest.fixture
def run_stage(
    extras_db: Database,
) -> Callable[[str, ExternalTableSource, list[int]], PipelineReport]:
    """Return `run(name, source, changes)` running one ExternalTableStage over extras_db."""

    def run(name: str, source: ExternalTableSource, changes: list[int]) -> PipelineReport:
        """Run the single-stage pipeline once."""
        stage = ExternalTableStage(
            name, source, BulkSynchronizer(extras_db), on_data_changed=lambda: changes.append(1)
        )
        pipeline = IngestionPipeline(
            [stage], extras_db, AdvisoryLocks(extras_db), lock_timeout_seconds=0
        )
        return pipeline.run("test")

    return run
