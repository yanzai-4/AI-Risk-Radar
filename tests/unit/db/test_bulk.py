"""Tests for BulkSynchronizer and SnapshotLoader."""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
import pytest
from sqlalchemy import event, func, select

from risk_radar.core.context import bind_context
from risk_radar.core.errors import ConfigurationError, DataQualityError
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader, SyncStats
from risk_radar.db.models import AuditLog, Incident, MLModel, Organization
from risk_radar.db.session import Database
from risk_radar.ingestion.schema import FRAME_SPECS, PANDAS_DTYPES, CleanSnapshot, DataQualityReport


def _audit_rows(db: Database) -> list[AuditLog]:
    """Return audit rows in id order."""
    with db.session() as s:
        return list(s.execute(select(AuditLog).order_by(AuditLog.id)).scalars())


def _incidents(db: Database) -> dict[int, Incident]:
    """Return every incident row keyed by incident id."""
    with db.session() as s:
        return {i.incident_id: i for i in s.execute(select(Incident)).scalars()}


def _count_writes(db: Database) -> list[str]:
    """Attach a listener that records INSERT/UPDATE/DELETE statements."""
    statements: list[str] = []

    @event.listens_for(db.engine, "before_cursor_execute")
    def _record(conn, cursor, statement, params, context, executemany) -> None:  # type: ignore[no-untyped-def]
        """Record write statements."""
        if statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")):
            statements.append(statement)

    return statements


def test_first_sync_inserts_with_lineage_and_audit(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """New rows are inserted with snapshot/run lineage and INSERT audit rows."""
    records = [make_incident(1), make_incident(2)]
    with bind_context(run_id="run-1", actor="loader"):
        stats = BulkSynchronizer(audited_db).sync(Incident, records, snapshot_id="s1")
    assert stats == SyncStats(inserted=2)
    rows = _incidents(audited_db)
    assert rows[1].source_snapshot_id == "s1"
    assert rows[1].last_ingest_run_id == "run-1"
    assert rows[1].version == 1
    assert rows[1].created_by == "loader"
    audit = _audit_rows(audited_db)
    assert [a.action for a in audit] == ["INSERT", "INSERT"]
    assert audit[0].changes == {"incident_id": 1, "content_hash": records[0]["content_hash"]}
    assert audit[0].run_id == "run-1"


def test_second_identical_sync_is_zero_writes(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """Re-syncing identical input writes nothing and adds no audit rows."""
    records = [make_incident(i) for i in range(1, 4)]
    sync = BulkSynchronizer(audited_db)
    sync.sync(Incident, records, snapshot_id="s1")
    writes = _count_writes(audited_db)
    stats = sync.sync(Incident, records, snapshot_id="s2")
    assert stats == SyncStats(unchanged=3)
    assert stats.writes == 0
    assert writes == []
    assert len(_audit_rows(audited_db)) == 3


def test_changed_row_updates_once_with_diff(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """One changed record yields 1 update, version 2 and an UPDATE diff audit row."""
    sync = BulkSynchronizer(audited_db)
    sync.sync(Incident, [make_incident(1), make_incident(2)], snapshot_id="s1")
    with bind_context(run_id="run-2"):
        stats = sync.sync(
            Incident, [make_incident(1, title="Changed"), make_incident(2)], snapshot_id="s2"
        )
    assert stats == SyncStats(updated=1, unchanged=1)
    row = _incidents(audited_db)[1]
    assert (row.title, row.version, row.source_snapshot_id) == ("Changed", 2, "s2")
    assert row.last_ingest_run_id == "run-2"
    audit = _audit_rows(audited_db)[-1]
    assert audit.action == "UPDATE"
    assert audit.entity_key == "incident_id=1"
    assert audit.changes["title"] == ["Incident 1", "Changed"]
    assert set(audit.changes) == {"title", "content_hash"}


def test_missing_row_soft_deleted_and_hidden(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """Rows absent from the input are soft-deleted and hidden from default queries."""
    from risk_radar.db.repositories import IncidentRepository

    sync = BulkSynchronizer(audited_db)
    sync.sync(Incident, [make_incident(1), make_incident(2)], snapshot_id="s1")
    stats = sync.sync(Incident, [make_incident(1)], snapshot_id="s2")
    assert stats == SyncStats(unchanged=1, soft_deleted=1)
    row = _incidents(audited_db)[2]
    assert row.is_deleted
    assert row.deleted_at is not None
    assert row.version == 2
    assert _audit_rows(audited_db)[-1].action == "SOFT_DELETE"
    with audited_db.session() as s:
        repo = IncidentRepository(s)
        assert repo.get(2) is None
        assert repo.get(2, include_deleted=True) is not None
    again = sync.sync(Incident, [make_incident(1)], snapshot_id="s3")
    assert again == SyncStats(unchanged=1)


def test_soft_delete_missing_disabled(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """soft_delete_missing=False leaves absent rows untouched."""
    sync = BulkSynchronizer(audited_db)
    sync.sync(Incident, [make_incident(1), make_incident(2)], snapshot_id="s1")
    stats = sync.sync(Incident, [make_incident(1)], snapshot_id="s2", soft_delete_missing=False)
    assert stats == SyncStats(unchanged=1)
    assert not _incidents(audited_db)[2].is_deleted


def test_reappearing_row_restored(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """A soft-deleted row present again is restored with a RESTORE audit row."""
    sync = BulkSynchronizer(audited_db)
    sync.sync(Incident, [make_incident(1), make_incident(2)], snapshot_id="s1")
    sync.sync(Incident, [make_incident(1)], snapshot_id="s2")
    stats = sync.sync(Incident, [make_incident(1), make_incident(2)], snapshot_id="s3")
    assert stats == SyncStats(restored=1, unchanged=1)
    row = _incidents(audited_db)[2]
    assert not row.is_deleted
    assert row.deleted_at is None
    assert row.deleted_by is None
    assert row.version == 3
    audit = _audit_rows(audited_db)[-1]
    assert audit.action == "RESTORE"
    assert audit.changes == {"is_deleted": [True, False]}


def test_batching_with_small_batch_size(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """batch_size=2 still syncs every row correctly in several statements."""
    sync = BulkSynchronizer(audited_db, batch_size=2)
    records = [make_incident(i) for i in range(1, 8)]
    writes = _count_writes(audited_db)
    assert sync.sync(Incident, records, snapshot_id="s1").inserted == 7
    inserts = [w for w in writes if "INTO incidents" in w]
    assert len(inserts) >= 4
    changed = [make_incident(i, title="x") if i <= 5 else make_incident(i) for i in range(1, 7)]
    stats = sync.sync(Incident, changed, snapshot_id="s2")
    assert stats == SyncStats(updated=5, unchanged=1, soft_deleted=1)
    assert len(_audit_rows(audited_db)) == 7 + 6


def test_large_sync_is_fast(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """10k rows insert and re-sync within a few seconds."""
    records = [make_incident(i) for i in range(1, 10_001)]
    sync = BulkSynchronizer(audited_db)
    start = time.perf_counter()
    assert sync.sync(Incident, records, snapshot_id="s1").inserted == 10_000
    assert sync.sync(Incident, records, snapshot_id="s1").unchanged == 10_000
    assert time.perf_counter() - start < 10


def test_empty_records_soft_delete_everything(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """An empty input soft-deletes all live rows."""
    sync = BulkSynchronizer(audited_db)
    sync.sync(Incident, [make_incident(1)], snapshot_id="s1")
    assert sync.sync(Incident, [], snapshot_id="s2") == SyncStats(soft_deleted=1)


def test_invalid_inputs(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """Bad models, columns, duplicates and batch sizes are rejected."""
    sync = BulkSynchronizer(audited_db)
    with pytest.raises(ConfigurationError):
        sync.sync(MLModel, [], snapshot_id="s")
    with pytest.raises(ConfigurationError):
        BulkSynchronizer(audited_db, batch_size=0)
    bad: dict[str, Any] = {**make_incident(1), "bogus": 1}
    with pytest.raises(DataQualityError):
        sync.sync(Incident, [bad], snapshot_id="s")
    no_hash = {k: v for k, v in make_incident(1).items() if k != "content_hash"}
    with pytest.raises(DataQualityError):
        sync.sync(Incident, [no_hash], snapshot_id="s")
    with pytest.raises(DataQualityError):
        sync.sync(Incident, [make_incident(1), make_incident(1)], snapshot_id="s")
    partial = {k: v for k, v in make_incident(2).items() if k != "year"}
    with pytest.raises(DataQualityError):
        sync.sync(Incident, [make_incident(1), partial], snapshot_id="s")
    with audited_db.session() as s:
        assert s.execute(select(func.count()).select_from(Incident)).scalar_one() == 0


def _frame(records: list[dict[str, Any]], spec) -> pd.DataFrame:  # type: ignore[no-untyped-def]
    """Build a spec-typed frame from records."""
    frame = pd.DataFrame(records, columns=list(spec.column_names))
    for col in spec.columns:
        if col.kind in ("date", "datetime"):
            frame[col.name] = pd.to_datetime(frame[col.name]).astype("datetime64[s]")
        else:
            frame[col.name] = frame[col.name].astype(PANDAS_DTYPES[col.kind])
    return frame


def test_snapshot_loader_loads_all_tables(audited_db: Database, snapshot_data) -> None:  # type: ignore[no-untyped-def]
    """The loader syncs every frame in order and a reload is all unchanged."""
    frames = {
        spec.name: _frame(records, spec)
        for spec, records in zip(FRAME_SPECS, snapshot_data.values(), strict=True)
    }
    clean = CleanSnapshot(
        snapshot_id="s1",
        incidents=frames["incidents"],
        organizations=frames["organizations"],
        incident_entities=frames["incident_entities"],
        reports=frames["reports"],
        incident_reports=frames["incident_reports"],
        classifications=frames["classifications"],
        duplicates=frames["incident_duplicates"],
        quality=DataQualityReport(),
    ).validate()
    loader = SnapshotLoader(BulkSynchronizer(audited_db))
    first = loader.load(clean, snapshot_id="s1")
    assert list(first) == [spec.name for spec in FRAME_SPECS]
    assert first["incidents"].inserted == 5
    assert first["organizations"].inserted == 5
    second = loader.load(clean, snapshot_id="s1")
    assert all(s.writes == 0 for s in second.values())
    with audited_db.session() as s:
        alias = s.execute(select(Organization).where(Organization.slug == "facebook")).scalar_one()
        assert alias.canonical_slug == "meta"
    assert SyncStats(inserted=1).to_dict() == {
        "inserted": 1,
        "updated": 0,
        "restored": 0,
        "unchanged": 0,
        "soft_deleted": 0,
    }
