"""MySQL integration tests for db helpers: upsert, GET_LOCK, FULLTEXT, bulk sync, DATETIME(6)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import func, select, text

from risk_radar.core.errors import IngestionLockedError
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer, SyncStats
from risk_radar.db.dialect import AdvisoryLocks, upsert_statement
from risk_radar.db.models import AuditLog, Incident, IngestionRun, Snapshot
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.ingestion.schema import INCIDENTS, content_hash_of

pytestmark = pytest.mark.integration

_CLEANED = ("audit_log", "incidents", "snapshots", "ingestion_runs")


@pytest.fixture
def db(mysql_db: Database) -> Database:
    """Return an audited Database on the test schema with the used tables emptied."""
    with mysql_db.engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in _CLEANED:
            conn.execute(text(f"DELETE FROM {table}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    return Database(mysql_db.engine, session_hooks=(install_audit_hooks,))


def _incident(incident_id: int, **values: Any) -> dict[str, Any]:
    """Build a hashed incident record."""
    record: dict[str, Any] = dict.fromkeys(INCIDENTS.payload_columns)
    record.update(
        incident_id=incident_id,
        title=f"Incident {incident_id}",
        description="Generic description.",
        report_count=0,
    )
    record.update(values)
    record["content_hash"] = content_hash_of(record, INCIDENTS)
    return record


def test_mysql_upsert(db: Database) -> None:
    """ON DUPLICATE KEY UPDATE inserts then updates the listed columns."""
    table = Snapshot.__table__
    base = {"archive_url": "u", "created_by": "t", "updated_by": "t"}
    kw = {"key_columns": ["snapshot_id"], "update_columns": ["status"], "dialect": "mysql"}
    with db.engine.begin() as conn:
        conn.execute(upsert_statement(table, [{**base, "snapshot_id": "a", "status": "x"}], **kw))
        conn.execute(upsert_statement(table, [{**base, "snapshot_id": "a", "status": "y"}], **kw))
        rows = conn.execute(select(table.c.snapshot_id, table.c.status)).all()
    assert [tuple(r) for r in rows] == [("a", "y")]


def test_get_lock_contention(db: Database) -> None:
    """A second holder of the same GET_LOCK name fails with IngestionLockedError."""
    locks = AdvisoryLocks(db)
    held, release = threading.Event(), threading.Event()
    errors: list[BaseException] = []

    def holder() -> None:
        """Hold the lock until released."""
        with locks.hold("rr-test-lock", timeout_seconds=1):
            held.set()
            release.wait(10)

    thread = threading.Thread(target=holder)
    thread.start()
    assert held.wait(10)
    try:
        with AdvisoryLocks(db).hold("rr-test-lock", timeout_seconds=0):
            pass
    except IngestionLockedError as exc:
        errors.append(exc)
    finally:
        release.set()
        thread.join(10)
    assert len(errors) == 1
    with locks.hold("rr-test-lock", timeout_seconds=1):
        pass


def test_fulltext_search(db: Database) -> None:
    """Search with a query uses MATCH ... AGAINST and finds the matching incident."""
    records = [
        _incident(1, title="Facial recognition misidentified shoppers"),
        _incident(2, title="Autonomous vehicle crash"),
        _incident(3, title="Chatbot gave harmful advice"),
    ]
    BulkSynchronizer(db).sync(Incident, records, snapshot_id="s1")
    with UnitOfWork(db) as uow:
        page = uow.incidents.search(query="vehicle crash", limit=10)
    assert [s.incident_id for s in page.items] == [2]


def test_bulk_sync_idempotent_on_mysql(db: Database) -> None:
    """Second identical sync writes nothing; a change writes one update + audit row."""
    sync = BulkSynchronizer(db, batch_size=2)
    records = [_incident(i) for i in range(1, 6)]
    assert sync.sync(Incident, records, snapshot_id="s1") == SyncStats(inserted=5)
    assert sync.sync(Incident, records, snapshot_id="s1") == SyncStats(unchanged=5)
    records[0] = _incident(1, title="Changed")
    assert sync.sync(Incident, records[:4], snapshot_id="s2") == SyncStats(
        updated=1, unchanged=3, soft_deleted=1
    )
    with db.session() as s:
        actions = list(s.execute(select(AuditLog.action).order_by(AuditLog.id)).scalars())
        version = s.execute(select(Incident.version).where(Incident.incident_id == 1)).scalar()
        deleted = s.execute(
            select(func.count()).select_from(Incident).where(Incident.is_deleted.is_(True))
        ).scalar_one()
    assert actions == ["INSERT"] * 5 + ["UPDATE", "SOFT_DELETE"]
    assert version == 2
    assert deleted == 1


def test_utc_datetime6_round_trip(db: Database) -> None:
    """Aware datetimes keep microseconds and come back as aware UTC."""
    moment = datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=UTC)
    with db.session() as s:
        s.add(
            IngestionRun(
                run_id="r1",
                pipeline_run_id="p",
                stage="s",
                snapshot_id="x",
                input_fingerprint="f",
                status="running",
                started_at=moment,
            )
        )
    with db.session() as s:
        loaded = s.execute(select(IngestionRun.started_at)).scalar_one()
    assert loaded == moment
    assert loaded.tzinfo is UTC
