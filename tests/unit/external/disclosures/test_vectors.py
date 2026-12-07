"""DisclosureVectorRows: the VectorRowSource over vendor_disclosures."""

from __future__ import annotations

from pathlib import Path

from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import VendorDisclosure
from risk_radar.db.session import Database
from risk_radar.external.base import VectorRowSource
from risk_radar.external.disclosures.source import DisclosureSource
from risk_radar.external.disclosures.vectors import LOAD_DISCLOSURES_STAGE, DisclosureVectorRows
from risk_radar.external.schema import VENDOR_DISCLOSURES, disclosure_point_id
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.knowledge.curated import CuratedLoader

CURATED = Path(__file__).resolve().parents[3] / "fixtures" / "external" / "disclosures" / "curated"


def _sync(db: Database, *, without: str | None = None) -> None:
    """Sync the fixture disclosures, optionally without one of them."""
    curated = CuratedLoader(CURATED).load()
    load = DisclosureSource(curated, curated.org_map).load()
    records = [
        r
        for r in frame_to_records(load.tables[0].frame, VENDOR_DISCLOSURES)
        if r["disclosure_id"] != without
    ]
    BulkSynchronizer(db).sync(VendorDisclosure, records, snapshot_id="v")


def test_rows_follow_the_table(sqlite_db: Database) -> None:
    """Active disclosures become rows; a removed one becomes an inactive point id."""
    source: VectorRowSource = DisclosureVectorRows(sqlite_db)
    assert source.load_stage == LOAD_DISCLOSURES_STAGE == "load_disclosures"
    _sync(sqlite_db)
    rows = source.vector_rows()
    assert len(rows) == 9
    assert source.inactive_point_ids() == []
    promptflux = next(r for r in rows if r.payload["disclosure_id"] == "google-2025-promptflux")
    assert promptflux.text.startswith("PROMPTFLUX. A VBScript dropper")
    assert promptflux.payload["vendor"] == "google"
    assert promptflux.payload["kind"] == "threat_case"
    _sync(sqlite_db, without="google-2025-promptflux")
    assert source.inactive_point_ids() == [disclosure_point_id("google-2025-promptflux")]
    assert len(source.vector_rows()) == 8


def test_empty_table_gives_no_rows(sqlite_db: Database) -> None:
    """Before the first load there is nothing to index."""
    source = DisclosureVectorRows(sqlite_db)
    assert source.vector_rows() == []
    assert source.inactive_point_ids() == []
