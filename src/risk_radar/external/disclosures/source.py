"""Turns the curated vendor disclosure files into the vendor_disclosures frame."""

from __future__ import annotations

from typing import Any

import pandas as pd

from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import VendorDisclosure
from risk_radar.domain.external import VENDORS
from risk_radar.domain.risk import risk_domain_of_subdomain
from risk_radar.external.base import ExternalLoad, TableFrame
from risk_radar.external.schema import VENDOR_DISCLOSURES, disclosure_point_id
from risk_radar.ingestion.schema import (
    CONTENT_HASH,
    PANDAS_DTYPES,
    DataQualityReport,
    with_content_hash,
)
from risk_radar.knowledge.curated import CuratedData, DisclosureEntry, OrgMap

_logger = get_logger(__name__)

CLEANING_VERSION = "1"
SNAPSHOT_PREFIX = "disclosures-"
#: Curated files (relative to the knowledge directory) whose content drives the stage fingerprint.
CURATED_FILES: tuple[str, ...] = (
    *(f"disclosures/{vendor}.yaml" for vendor in VENDORS),
    "org_map.yaml",
)
_TABLE = VENDOR_DISCLOSURES.name


def _record(vendor: str, entry: DisclosureEntry, slug: str | None) -> dict[str, Any]:
    """Return the payload columns of one disclosure row."""
    return {
        "disclosure_id": entry.disclosure_id,
        "point_id": disclosure_point_id(entry.disclosure_id),
        "vendor": vendor,
        "kind": entry.kind,
        "title": entry.title,
        "summary": entry.summary,
        "category_vendor": entry.category_vendor,
        "mit_subdomain": entry.mit_subdomain,
        "mit_risk_domain": risk_domain_of_subdomain(entry.mit_subdomain),
        "ai_role": entry.ai_role,
        "setting": entry.setting,
        "actor_origin": entry.actor_origin,
        "incident_date": entry.incident_date,
        "discovered_date": entry.discovered_date,
        "published_date": entry.published_date,
        "report_title": entry.report_title,
        "report_url": entry.report_url,
        "case_url": entry.case_url,
        "page_ref": entry.page_ref,
        "models": list(entry.models),
        "organization_slug": slug,
    }


def _frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Return a typed VENDOR_DISCLOSURES frame (content_hash included) from plain records."""
    columns: dict[str, Any] = {}
    for column in VENDOR_DISCLOSURES.columns:
        if column.name == CONTENT_HASH:
            continue
        values = [record[column.name] for record in records]
        if column.kind == "date":
            columns[column.name] = pd.to_datetime(pd.Series(values, dtype="object")).astype(
                "datetime64[s]"
            )
        elif column.kind == "json":
            columns[column.name] = pd.Series(values, dtype="object")
        else:
            columns[column.name] = pd.Series(values, dtype=PANDAS_DTYPES[column.kind])
    return with_content_hash(pd.DataFrame(columns), VENDOR_DISCLOSURES)


class DisclosureSource:
    """ExternalTableSource for vendor_disclosures, fed by the curated YAML files."""

    def __init__(self, curated: CuratedData, org_map: OrgMap) -> None:
        """Bind the validated curated data and the organization map used for slugs."""
        self._curated = curated
        self._org_map = org_map

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        return CLEANING_VERSION

    def inputs(self) -> dict[str, str]:
        """Return the hashes of the five vendor files and the org map."""
        return {f"curated/{name}": self._curated.hashes[name] for name in CURATED_FILES}

    def load(self) -> ExternalLoad:
        """Build one row per curated disclosure, in vendor order then file order."""
        inputs = self.inputs()
        quality = DataQualityReport()
        records: list[dict[str, Any]] = []
        unmapped: list[str] = []
        for vendor in VENDORS:
            slug = self._org_map.resolve(vendor)
            entries = self._curated.disclosures[vendor].entries
            if slug is None and entries:
                unmapped.extend(e.disclosure_id for e in entries)
            records.extend(_record(vendor, entry, slug) for entry in entries)
        quality.add(_TABLE, "vendor_unmapped", len(unmapped), "kept", unmapped)
        quality.raw_rows[_TABLE] = len(records)
        quality.clean_rows[_TABLE] = len(records)
        snapshot_id = SNAPSHOT_PREFIX + fingerprint(inputs)[:16]
        _logger.info("disclosures loaded", extra=kv(snapshot=snapshot_id, rows=len(records)))
        return ExternalLoad(
            snapshot_id=snapshot_id,
            tables=(TableFrame(VendorDisclosure, VENDOR_DISCLOSURES, _frame(records)),),
            quality=quality,
            inputs=inputs,
        )
