"""External tables: schema creation, spec/model agreement and stable point ids."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from risk_radar.db.session import Database
from risk_radar.external.schema import (
    EXTERNAL_TABLES,
    atlas_point_id,
    disclosure_point_id,
    onet_point_id,
    stable_point_id,
)

BOOKKEEPING = {
    "id",
    "created_at",
    "updated_at",
    "created_by",
    "updated_by",
    "version",
    "is_deleted",
    "deleted_at",
    "deleted_by",
    "source_snapshot_id",
    "last_ingest_run_id",
}


def test_schema_creates_on_sqlite() -> None:
    """All external tables are created on SQLite."""
    db = Database.sqlite()
    db.create_schema()
    names = {model.__tablename__ for model, _ in EXTERNAL_TABLES}
    assert names <= set(inspect(db.engine).get_table_names())
    assert len(names) == 11
    db.dispose()


@pytest.mark.parametrize(("model", "spec"), EXTERNAL_TABLES, ids=lambda x: getattr(x, "name", ""))
def test_spec_matches_model(model: type, spec: object) -> None:
    """Each frame spec lists exactly the model's payload columns and natural key."""
    columns = {c.name for c in model.__table__.columns} - BOOKKEEPING
    assert set(spec.column_names) == columns
    assert spec.natural_key == model.__natural_key__
    assert spec.name == model.__tablename__


def test_point_ids_are_stable_positive_and_namespaced() -> None:
    """Point ids are deterministic 60-bit integers that differ across namespaces."""
    assert disclosure_point_id("openai-2026-fish-food") == disclosure_point_id(
        " openai-2026-fish-food "
    )
    assert 0 < onet_point_id("4.A.1.a.1.I01") < 2**63
    assert onet_point_id("X") != atlas_point_id("X")
    assert stable_point_id("atlas", "AML.T0051") == atlas_point_id("AML.T0051")
    with pytest.raises(ValueError, match="non-empty"):
        stable_point_id("atlas", "  ")
