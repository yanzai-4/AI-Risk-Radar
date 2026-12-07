"""Reads the pinned AIID -> OECD AIM cross-reference map into an `INCIDENT_LINKS` frame."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import IncidentLinkRow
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
from risk_radar.external.schema import INCIDENT_LINKS
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash

_logger = get_logger(__name__)

TABLE = INCIDENT_LINKS.name
#: Value of `incident_links.source` for OECD AIM pages.
LINK_SOURCE = "oecd_aim"
#: `source_namespace` of OECD rows in the AIID map.
OECD_NAMESPACE = "OECD"
OECD_HOST = "oecd.ai"
OECD_PATH_MARKER = "/incidents/"
REQUIRED_FIELDS: tuple[str, ...] = ("incident_id", "sameAs", "source_namespace")
CLEANING_VERSION = "1"
SNAPSHOT_PREFIX = "aiid-oecd-"
URL_MAX_LENGTH = 512
EXTERNAL_ID_MAX_LENGTH = 128
SNAPSHOT_ID_MAX_LENGTH = 32
_WHAT = "AIID OECD relationship map"


def oecd_incident_id(url: str) -> str | None:
    """Return the OECD AIM incident id of an https oecd.ai incident URL, else None."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != OECD_HOST or OECD_PATH_MARKER not in parts.path:
        return None
    segment = parts.path.rstrip("/").rsplit("/", 1)[-1]
    if not segment or segment == "incidents" or len(segment) > EXTERNAL_ID_MAX_LENGTH:
        return None
    return segment


def read_records(path: Path) -> list[Mapping[str, Any]]:
    """Parse the map: a non-empty JSON list of objects carrying the required fields."""
    records = require_objects(load_json(path, _WHAT), _WHAT)
    require_fields(records, REQUIRED_FIELDS, _WHAT)
    return records


def clean_links(
    records: Sequence[Mapping[str, Any]], known: set[int], quality: DataQualityReport
) -> pd.DataFrame:
    """Return INCIDENT_LINKS rows for known incidents; every dropped row is counted."""
    quality.raw_rows[TABLE] = len(records)
    invalid: list[int] = []
    foreign: list[int] = []
    bad_url: list[str] = []
    unknown: list[int] = []
    duplicate: list[str] = []
    seen: set[tuple[int, str]] = set()
    rows: list[tuple[int, str, str]] = []
    for index, record in enumerate(records):
        incident_id = as_int(record.get("incident_id"))
        url = as_text(record.get("sameAs"))
        if incident_id is None or url is None:
            invalid.append(index)
            continue
        if as_text(record.get("source_namespace")) != OECD_NAMESPACE:
            foreign.append(index)
            continue
        external_id = oecd_incident_id(url)
        if external_id is None or len(url) > URL_MAX_LENGTH:
            bad_url.append(url)
            continue
        if incident_id not in known:
            unknown.append(incident_id)
            continue
        if (incident_id, url) in seen:
            duplicate.append(f"{incident_id}:{external_id}")
            continue
        seen.add((incident_id, url))
        rows.append((incident_id, url, external_id))
    quality.add(TABLE, "invalid_row", len(invalid), "dropped", invalid)
    quality.add(TABLE, "other_namespace", len(foreign), "dropped", foreign)
    quality.add(TABLE, "invalid_url", len(bad_url), "dropped", bad_url)
    quality.add(TABLE, "unknown_incident", len(unknown), "dropped", unknown)
    quality.add(TABLE, "duplicate_key", len(duplicate), "dropped", duplicate)
    rows.sort()
    frame = pd.DataFrame(
        {
            "incident_id": pd.array([r[0] for r in rows], dtype="Int64"),
            "source": pd.array([LINK_SOURCE] * len(rows), dtype="string"),
            "url": pd.array([r[1] for r in rows], dtype="string"),
            "external_id": pd.array([r[2] for r in rows], dtype="string"),
        }
    )
    out = with_content_hash(frame, INCIDENT_LINKS)
    quality.clean_rows[TABLE] = len(out)
    return out


class OecdLinksSource:
    """ExternalTableSource writing `incident_links` (source 'oecd_aim') from the pinned AIID map."""

    def __init__(
        self,
        downloader: PinnedDownloader,
        pinned: PinnedFile,
        known_incident_ids: Callable[[], set[int]],
    ) -> None:
        """Wire the downloader, the pinned map file and the active-incident-id provider."""
        self._downloader = downloader
        self._pinned = pinned
        self._known = known_incident_ids

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        return CLEANING_VERSION

    def inputs(self) -> Mapping[str, str]:
        """Acquire the map and return file_id -> sha256 plus the active-incident-set hash."""
        return {
            self._pinned.file_id: self._downloader.acquire(self._pinned).sha256,
            ACTIVE_INCIDENTS_INPUT: active_incidents_hash(self._known()),
        }

    def load(self) -> ExternalLoad:
        """Read and clean the map into one INCIDENT_LINKS frame."""
        got = self._downloader.acquire(self._pinned)
        known = self._known()
        quality = DataQualityReport()
        frame = clean_links(read_records(got.path), known, quality)
        _logger.info(
            "oecd links cleaned",
            extra=kv(rows=len(frame), raw=quality.raw_rows[TABLE], file=self._pinned.file_id),
        )
        return ExternalLoad(
            snapshot_id=f"{SNAPSHOT_PREFIX}{self._pinned.version}"[:SNAPSHOT_ID_MAX_LENGTH],
            tables=(TableFrame(IncidentLinkRow, INCIDENT_LINKS, frame),),
            quality=quality,
            inputs={
                self._pinned.file_id: got.sha256,
                ACTIVE_INCIDENTS_INPUT: active_incidents_hash(known),
            },
        )
