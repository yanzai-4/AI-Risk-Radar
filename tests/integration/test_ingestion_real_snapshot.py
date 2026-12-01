"""Integration test: build the CleanSnapshot from the real AIID snapshot 20261123100712."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.snapshot import SnapshotExtractor

pytestmark = pytest.mark.integration

SNAPSHOT_ID = "20261123100712"
ARCHIVE = Path(__file__).resolve().parents[2] / "data" / "raw" / f"backup-{SNAPSHOT_ID}.tar.bz2"

EXPECTED_CLEAN_ROWS = {
    "incidents": 1834,
    "organizations": 6035,
    "incident_entities": 15514,
    "reports": 7379,
    "incident_reports": 7057,
    "classifications": 2038,
    "incident_duplicates": 13,
}
EXPECTED_ISSUES = {
    ("incident_duplicates", "duplicate_chain"): 1,
    ("incidents", "duplicate_still_listed"): 2,
    ("organizations", "alias_applied"): 3,
    ("incident_entities", "duplicate_key"): 23,
    ("reports", "missing_url"): 812,
    ("incident_reports", "orphan_link"): 5,
}


def test_build_real_snapshot(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Extract the real archive and build: exact row counts, issues and validation."""
    if not ARCHIVE.exists():
        pytest.skip(f"real snapshot archive not present: {ARCHIVE}")
    out = tmp_path_factory.mktemp("aiid_real")
    paths = SnapshotExtractor().extract(ARCHIVE, out)
    builder = CleanSnapshotBuilder(AiidCsvReader(), AliasResolver.from_yaml())
    snapshot = builder.build(SNAPSHOT_ID, paths).validate()
    print(json.dumps(snapshot.quality.to_dict(), indent=2))
    assert snapshot.quality.raw_rows == {
        "incidents": 1834,
        "reports": 8191,
        "classifications": 1498 + 326 + 214,
        "incident_duplicates": 13,
    }
    assert snapshot.quality.clean_rows == EXPECTED_CLEAN_ROWS
    issues = {(i.table, i.rule): i.count for i in snapshot.quality.issues}
    assert issues == EXPECTED_ISSUES
    canon = snapshot.duplicates.set_index("duplicate_incident_id")["canonical_incident_id"]
    assert canon[342] == 1057
    assert canon[88] == 1057
    assert int(snapshot.incidents["mit_risk_domain"].notna().sum()) == 1498
