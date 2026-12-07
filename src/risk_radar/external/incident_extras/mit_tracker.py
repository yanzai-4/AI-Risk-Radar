"""Reads the pinned MIT AI Incident Tracker incident-list snapshot into an `INCIDENT_RATINGS` frame.

Only the locally stored list snapshot is read; the per-incident detail endpoint is never used.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import IncidentRatingRow
from risk_radar.domain.risk import normalize_risk_subdomain
from risk_radar.external.base import ExternalLoad, PinnedDownloader, PinnedFile, TableFrame
from risk_radar.external.incident_extras._records import (
    ACTIVE_INCIDENTS_INPUT,
    active_incidents_hash,
    as_int,
    as_text,
    load_json,
    require_fields,
    require_objects,
)
from risk_radar.external.schema import INCIDENT_RATINGS
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash

_logger = get_logger(__name__)

TABLE = INCIDENT_RATINGS.name
#: Value of `incident_ratings.source` for MIT AI Incident Tracker ratings.
RATING_SOURCE = "mit_tracker"
REQUIRED_FIELDS: tuple[str, ...] = ("incidentId", "subdomain", "highestSeverityScore")
MIN_SEVERITY = 1
MAX_SEVERITY = 5
AI_SYSTEM_MAX_LENGTH = 255
CLEANING_VERSION = "1"
SNAPSHOT_PREFIX = "mit-tracker-"
_WHAT = "MIT AI Incident Tracker list"


def read_items(path: Path) -> list[Mapping[str, Any]]:
    """Parse the list snapshot: an object whose `items` holds the required fields."""
    data = load_json(path, _WHAT)
    if not isinstance(data, dict) or "items" not in data:
        raise DataQualityError(
            f"{_WHAT} must be an object with 'items'", details={"type": type(data).__name__}
        )
    items = require_objects(data["items"], _WHAT)
    require_fields(items, REQUIRED_FIELDS, _WHAT)
    return items


def snapshot_date_of(fetched_at: str) -> date:
    """Return the (UTC) date of a provenance `fetched_at` ISO timestamp."""
    try:
        return datetime.fromisoformat(fetched_at).date()
    except (TypeError, ValueError) as exc:
        raise DataQualityError(
            "provenance fetched_at is not an ISO timestamp", details={"fetched_at": fetched_at}
        ) from exc


def clean_ratings(
    items: Sequence[Mapping[str, Any]],
    known: set[int],
    snapshot_date: date,
    quality: DataQualityReport,
) -> pd.DataFrame:
    """Return one INCIDENT_RATINGS row per known incident (last item wins); repairs are counted."""
    quality.raw_rows[TABLE] = len(items)
    invalid_id: list[str] = []
    unknown: list[int] = []
    duplicate: list[int] = []
    bad_severity: list[str] = []
    bad_subdomain: list[str] = []
    truncated: list[int] = []
    kept: dict[int, tuple[int | None, str | None, str | None]] = {}
    for item in items:
        raw_id = item.get("incidentId")
        incident_id = as_int(raw_id)
        if incident_id is None:
            invalid_id.append(str(raw_id))
            continue
        if incident_id not in known:
            unknown.append(incident_id)
            continue
        raw_severity = item.get("highestSeverityScore")
        severity = as_int(raw_severity)
        if severity is not None and not MIN_SEVERITY <= severity <= MAX_SEVERITY:
            severity = None
        if severity is None and raw_severity is not None:
            bad_severity.append(f"{incident_id}:{raw_severity}")
        raw_subdomain = as_text(item.get("subdomain"))
        subdomain = normalize_risk_subdomain(raw_subdomain)
        if raw_subdomain is not None and subdomain is None:
            bad_subdomain.append(f"{incident_id}:{raw_subdomain}")
        system = as_text(item.get("aiSystem"))
        if system is not None and len(system) > AI_SYSTEM_MAX_LENGTH:
            truncated.append(incident_id)
            system = system[:AI_SYSTEM_MAX_LENGTH].rstrip()
        if incident_id in kept:
            duplicate.append(incident_id)
        kept[incident_id] = (severity, subdomain, system)
    quality.add(TABLE, "invalid_id", len(invalid_id), "dropped", invalid_id)
    quality.add(TABLE, "unknown_incident", len(unknown), "dropped", unknown)
    quality.add(TABLE, "duplicate_incident", len(duplicate), "dropped", duplicate)
    quality.add(TABLE, "invalid_severity", len(bad_severity), "repaired", bad_severity)
    quality.add(TABLE, "unknown_subdomain", len(bad_subdomain), "repaired", bad_subdomain)
    quality.add(TABLE, "ai_system_truncated", len(truncated), "repaired", truncated)
    ids = sorted(kept)
    frame = pd.DataFrame(
        {
            "incident_id": pd.array(ids, dtype="Int64"),
            "source": pd.array([RATING_SOURCE] * len(ids), dtype="string"),
            "highest_severity": pd.array([kept[i][0] for i in ids], dtype="Int64"),
            "llm_subdomain": pd.array([kept[i][1] for i in ids], dtype="string"),
            "ai_system": pd.array([kept[i][2] for i in ids], dtype="string"),
            "snapshot_date": pd.Series(
                [pd.Timestamp(snapshot_date)] * len(ids), dtype="datetime64[s]"
            ),
        }
    )
    out = with_content_hash(frame, INCIDENT_RATINGS)
    quality.clean_rows[TABLE] = len(out)
    return out


class MitTrackerSource:
    """ExternalTableSource writing `incident_ratings` (source 'mit_tracker') from the list."""

    def __init__(
        self,
        downloader: PinnedDownloader,
        pinned: PinnedFile,
        known_incident_ids: Callable[[], set[int]],
    ) -> None:
        """Wire the downloader, the pinned snapshot file and the active-incident-id provider."""
        self._downloader = downloader
        self._pinned = pinned
        self._known = known_incident_ids

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        return CLEANING_VERSION

    def inputs(self) -> Mapping[str, str]:
        """Acquire the snapshot and return file_id -> sha256 plus the active-incident-set hash."""
        return {
            self._pinned.file_id: self._downloader.acquire(self._pinned).sha256,
            ACTIVE_INCIDENTS_INPUT: active_incidents_hash(self._known()),
        }

    def load(self) -> ExternalLoad:
        """Read and clean the snapshot into one INCIDENT_RATINGS frame dated by its provenance."""
        got = self._downloader.acquire(self._pinned)
        snapshot = snapshot_date_of(got.provenance.fetched_at)
        known = self._known()
        quality = DataQualityReport()
        frame = clean_ratings(read_items(got.path), known, snapshot, quality)
        _logger.info(
            "mit tracker ratings cleaned",
            extra=kv(
                rows=len(frame), raw=quality.raw_rows[TABLE], snapshot_date=snapshot.isoformat()
            ),
        )
        return ExternalLoad(
            snapshot_id=f"{SNAPSHOT_PREFIX}{snapshot:%Y%m%d}",
            tables=(TableFrame(IncidentRatingRow, INCIDENT_RATINGS, frame),),
            quality=quality,
            inputs={
                self._pinned.file_id: got.sha256,
                ACTIVE_INCIDENTS_INPUT: active_incidents_hash(known),
            },
        )
