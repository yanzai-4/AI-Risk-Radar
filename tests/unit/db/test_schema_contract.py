"""Tests for the shared schema contract: create_all, audit defaults, optimistic locking."""

from __future__ import annotations

from datetime import UTC

import pytest
from sqlalchemy import inspect, select, update

from risk_radar.core.context import bind_context
from risk_radar.core.errors import ConflictError
from risk_radar.db.base import Base
from risk_radar.db.models import Incident
from risk_radar.db.session import Database


def _incident(**overrides: object) -> Incident:
    """Build a minimal valid Incident row."""
    values = {
        "incident_id": 1,
        "title": "Test incident",
        "description": "Something happened.",
        "report_count": 0,
        "content_hash": "0" * 64,
    }
    values.update(overrides)
    return Incident(**values)


def test_create_schema_is_idempotent(sqlite_db: Database) -> None:
    """Creating the schema twice is a no-op and creates every table."""
    sqlite_db.create_schema()
    tables = set(inspect(sqlite_db.engine).get_table_names())
    assert set(Base.metadata.tables) <= tables


def test_audit_columns_filled_from_context(sqlite_db: Database) -> None:
    """Insert fills timestamps (aware UTC), actor, run id and version=1."""
    with bind_context(actor="tester", run_id="run-1"), sqlite_db.session() as session:
        session.add(_incident())
    with sqlite_db.session() as session:
        row = session.scalars(select(Incident)).one()
    assert row.created_by == "tester"
    assert row.last_ingest_run_id == "run-1"
    assert row.version == 1
    assert row.created_at.tzinfo is UTC
    assert row.is_deleted is False


def test_orm_update_increments_version(sqlite_db: Database) -> None:
    """Each ORM update bumps the version counter."""
    with sqlite_db.session() as session:
        session.add(_incident())
    with sqlite_db.session() as session:
        row = session.scalars(select(Incident)).one()
        row.title = "Renamed"
    with sqlite_db.session() as session:
        assert session.scalars(select(Incident)).one().version == 2


def _lose_update(db: Database) -> None:
    """Modify a loaded row after another writer bumped its version."""
    with db.session() as session:
        row = session.scalars(select(Incident)).one()
        with db.engine.begin() as conn:
            conn.execute(
                update(Incident.__table__).values(version=Incident.__table__.c.version + 1)
            )
        row.title = "Lost update"


def test_concurrent_modification_raises_conflict(sqlite_db: Database) -> None:
    """A stale version detected at flush is surfaced as ConflictError."""
    with sqlite_db.session() as session:
        session.add(_incident())
    with pytest.raises(ConflictError):
        _lose_update(sqlite_db)
