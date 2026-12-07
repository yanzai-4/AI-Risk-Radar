"""AtlasVectorRows: the VectorRowSource over the atlas tables."""

from __future__ import annotations

from pathlib import Path

from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import AtlasObject
from risk_radar.db.session import Database
from risk_radar.external.atlas.reader import VECTOR_TEXT_MAX, read_atlas
from risk_radar.external.atlas.vectors import LOAD_ATLAS_STAGE, AtlasVectorRows
from risk_radar.external.base import VectorRowSource
from risk_radar.external.schema import ATLAS_OBJECTS, atlas_point_id
from risk_radar.ingestion.schema import DataQualityReport, frame_to_records, with_content_hash

MINI = Path(__file__).resolve().parents[3] / "fixtures" / "external" / "atlas" / "atlas_mini.yaml"


def _sync(db: Database, *, without: str | None = None) -> None:
    """Sync the mini objects, optionally without one of them."""
    objects = with_content_hash(read_atlas(MINI, DataQualityReport()).objects, ATLAS_OBJECTS)
    if without is not None:
        objects = objects.loc[objects["atlas_id"] != without]
    BulkSynchronizer(db).sync(
        AtlasObject, frame_to_records(objects, ATLAS_OBJECTS), snapshot_id="a"
    )


def test_rows_follow_the_table(sqlite_db: Database) -> None:
    """Active techniques and mitigations become rows; removed ones become inactive ids."""
    rows_source: VectorRowSource = AtlasVectorRows(sqlite_db)
    assert rows_source.load_stage == LOAD_ATLAS_STAGE == "load_atlas"
    _sync(sqlite_db)
    rows = rows_source.vector_rows()
    assert {r.payload["kind"] for r in rows} == {"technique", "mitigation"}
    assert len(rows) == 6
    assert all(len(r.text) <= VECTOR_TEXT_MAX for r in rows)
    assert rows_source.inactive_point_ids() == []
    _sync(sqlite_db, without="AML.T0052")
    assert rows_source.inactive_point_ids() == [atlas_point_id("AML.T0052")]
    assert len(rows_source.vector_rows()) == 5


def test_empty_tables_give_no_rows(sqlite_db: Database) -> None:
    """Before the first load there is nothing to index."""
    source = AtlasVectorRows(sqlite_db)
    assert source.vector_rows() == []
    assert source.inactive_point_ids() == []
