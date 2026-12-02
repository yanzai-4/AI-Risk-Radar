"""Orchestrates reading and cleaning the AIID CSVs into a validated CleanSnapshot."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.domain.enums import TaxonomyNamespace
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.cleaning import (
    ClassificationCleaner,
    DuplicateResolver,
    EntityCleaner,
    IncidentCleaner,
    IncidentReportLinker,
    ReportCleaner,
)
from risk_radar.ingestion.entities import ENTITIES_MEMBER, read_entity_names
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.schema import (
    CLASSIFICATIONS,
    DUPLICATES,
    FRAME_SPECS,
    INCIDENT_ENTITIES,
    INCIDENT_REPORTS,
    INCIDENTS,
    ORGANIZATIONS,
    REPORTS,
    CleanSnapshot,
    DataQualityReport,
    with_content_hash,
)
from risk_radar.ingestion.snapshot import REQUIRED_CSVS

_logger = get_logger(__name__)


class CleanSnapshotBuilder:
    """Reads the six AIID CSVs and produces a validated CleanSnapshot with quality stats."""

    def __init__(
        self,
        reader: AiidCsvReader,
        alias_resolver: AliasResolver,
        *,
        reports_chunksize: int = 2000,
    ) -> None:
        """Create a builder from a reader and the organization alias resolver."""
        self._reader = reader
        self._reports_chunksize = reports_chunksize
        self._duplicates = DuplicateResolver()
        self._incidents = IncidentCleaner()
        self._entities = EntityCleaner(alias_resolver)
        self._reports = ReportCleaner()
        self._links = IncidentReportLinker()
        self._classifications = ClassificationCleaner()

    def build(self, snapshot_id: str, csv_paths: Mapping[str, Path]) -> CleanSnapshot:
        """Read, clean, hash and validate every frame of one snapshot."""
        missing = [name for name in REQUIRED_CSVS if name not in csv_paths]
        if missing:
            raise DataQualityError("required CSV paths missing", details={"missing": missing})
        with log_duration(_logger, "ingestion.build", snapshot_id=snapshot_id) as result:
            snapshot = self._build(snapshot_id, csv_paths)
            result.update(snapshot.quality.clean_rows)
        for issue in snapshot.quality.issues:
            _logger.warning(
                "data quality: %s.%s %s %d row(s)",
                issue.table,
                issue.rule,
                issue.action,
                issue.count,
                extra=kv(
                    table=issue.table,
                    rule=issue.rule,
                    action=issue.action,
                    count=issue.count,
                    examples=list(issue.examples),
                ),
            )
        return snapshot

    def _build(self, snapshot_id: str, paths: Mapping[str, Path]) -> CleanSnapshot:
        """Run the cleaners in dependency order and assemble the snapshot."""
        quality = DataQualityReport()
        raw_incidents = self._reader.incidents(paths["incidents.csv"])
        raw_reports = self._reader.reports(paths["reports.csv"], chunksize=self._reports_chunksize)
        raw_mit = self._reader.mit(paths["classifications_MIT.csv"])
        raw_gmf = self._reader.gmf(paths["classifications_GMF.csv"])
        raw_cset = self._reader.cset(paths["classifications_CSETv1.csv"])
        raw_dups = self._reader.duplicates(paths["duplicates.csv"])
        quality.raw_rows.update(
            {
                INCIDENTS.name: len(raw_incidents),
                REPORTS.name: len(raw_reports),
                CLASSIFICATIONS.name: len(raw_mit) + len(raw_gmf) + len(raw_cset),
                DUPLICATES.name: len(raw_dups),
            }
        )
        duplicates = self._duplicates.clean(raw_dups, quality)
        incidents = self._incidents.clean(raw_incidents, raw_mit, duplicates, quality)
        names = read_entity_names(paths[ENTITIES_MEMBER]) if ENTITIES_MEMBER in paths else None
        if names is None:
            _logger.warning("entities dump missing; organization names derived from slugs")
        organizations, entities = self._entities.clean(incidents, quality, names)
        reports = self._reports.clean(raw_reports, quality)
        links = self._links.clean(incidents, reports, quality)
        counts = links.groupby("incident_id").size()
        incidents["report_count"] = incidents["incident_id"].map(counts).fillna(0).astype("Int64")
        classifications = self._classifications.clean(
            {
                TaxonomyNamespace.MIT: raw_mit,
                TaxonomyNamespace.GMF: raw_gmf,
                TaxonomyNamespace.CSET_V1: raw_cset,
            },
            incidents["incident_id"],
            quality,
        )
        incidents = incidents.sort_values("incident_id", kind="mergesort").reset_index(drop=True)
        frames: dict[str, pd.DataFrame] = {
            INCIDENTS.name: incidents,
            ORGANIZATIONS.name: organizations,
            INCIDENT_ENTITIES.name: entities,
            REPORTS.name: reports,
            INCIDENT_REPORTS.name: links,
            CLASSIFICATIONS.name: classifications,
            DUPLICATES.name: duplicates,
        }
        hashed = {spec.name: with_content_hash(frames[spec.name], spec) for spec in FRAME_SPECS}
        quality.clean_rows.update({name: len(frame) for name, frame in hashed.items()})
        return CleanSnapshot(
            snapshot_id=snapshot_id,
            incidents=hashed[INCIDENTS.name],
            organizations=hashed[ORGANIZATIONS.name],
            incident_entities=hashed[INCIDENT_ENTITIES.name],
            reports=hashed[REPORTS.name],
            incident_reports=hashed[INCIDENT_REPORTS.name],
            classifications=hashed[CLASSIFICATIONS.name],
            duplicates=hashed[DUPLICATES.name],
            quality=quality,
        ).validate()
