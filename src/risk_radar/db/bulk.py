"""Content-hash based bulk synchronisation of snapshot tables."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import Connection, Table, bindparam, insert, select, update
from sqlalchemy.exc import SQLAlchemyError

from risk_radar.core.clock import utc_now
from risk_radar.core.context import current_actor, current_run_id
from risk_radar.core.errors import (
    ConfigurationError,
    DatabaseError,
    DataQualityError,
    RiskRadarError,
)
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.audit import AuditRecord, build_audit_rows, insert_audit_rows, natural_key_of
from risk_radar.db.base import Base, IngestedMixin, SoftDeleteMixin
from risk_radar.db.models import SNAPSHOT_TABLES
from risk_radar.db.session import Database, db_error_details
from risk_radar.domain.enums import AuditAction
from risk_radar.ingestion.schema import CONTENT_HASH, FRAME_SPECS, CleanSnapshot, frame_to_records

_logger = get_logger(__name__)

#: Upper bound for the number of ids in one SQL `IN (...)` list.
IN_CHUNK = 1000

#: Columns maintained by the synchroniser itself; records must not carry them.
_MANAGED = frozenset(
    {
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
)

_B = "b_"  # prefix for bind parameter names (must not collide with column names)


@dataclass(frozen=True, slots=True)
class SyncStats:
    """Row counts of one table synchronisation."""

    inserted: int = 0
    updated: int = 0
    restored: int = 0
    unchanged: int = 0
    soft_deleted: int = 0

    @property
    def writes(self) -> int:
        """Return the number of rows written (everything except unchanged)."""
        return self.inserted + self.updated + self.restored + self.soft_deleted

    def to_dict(self) -> dict[str, int]:
        """Serialise for logs and ingestion-run statistics."""
        return asdict(self)


@dataclass(slots=True)
class _Plan:
    """Partition of incoming records against the existing table rows."""

    new: list[Mapping[str, Any]]
    changed: list[tuple[int, Mapping[str, Any]]]
    restored: list[tuple[int, Mapping[str, Any]]]
    unchanged: int
    missing: list[tuple[int, tuple[Any, ...]]]


def _chunks(items: Sequence[Any], size: int) -> list[Sequence[Any]]:
    """Split a sequence into consecutive slices of at most `size` items."""
    return [items[i : i + size] for i in range(0, len(items), size)]


class BulkSynchronizer:
    """Synchronises one snapshot table with incoming records in a single transaction."""

    def __init__(self, db: Database, *, batch_size: int = 1000) -> None:
        """Bind to a database; `batch_size` bounds every executemany/IN batch."""
        if batch_size < 1:
            raise ConfigurationError("batch_size must be >= 1", details={"batch_size": batch_size})
        self._db = db
        self._batch = min(batch_size, IN_CHUNK)

    def sync(
        self,
        model: type[Base],
        records: Sequence[Mapping[str, Any]],
        *,
        snapshot_id: str,
        soft_delete_missing: bool = True,
    ) -> SyncStats:
        """Insert new, update changed, restore reappearing and soft-delete missing rows."""
        table = self._table_of(model)
        natural_key = model.__natural_key__
        columns = self._payload_columns(table, natural_key, records)
        with log_duration(_logger, "bulk sync", table=table.name, records=len(records)) as result:
            try:
                with self._db.engine.begin() as conn:
                    stats = self._sync(
                        conn, table, natural_key, columns, records, snapshot_id, soft_delete_missing
                    )
            except RiskRadarError:
                raise
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    "bulk sync failed",
                    details={"table": table.name, **db_error_details(exc)},
                ) from exc
            result.update(stats.to_dict())
        return stats

    @staticmethod
    def _table_of(model: type[Base]) -> Table:
        """Return the table of a syncable model (ingested and soft-deletable)."""
        if not (issubclass(model, IngestedMixin) and issubclass(model, SoftDeleteMixin)):
            raise ConfigurationError(
                "model is not a snapshot table", details={"model": model.__name__}
            )
        return model.__table__  # type: ignore[return-value]

    @staticmethod
    def _payload_columns(
        table: Table, natural_key: Sequence[str], records: Sequence[Mapping[str, Any]]
    ) -> tuple[str, ...]:
        """Validate that all records share one column set that fits the table."""
        if not records:
            return (*natural_key, CONTENT_HASH)
        columns = tuple(records[0].keys())
        expected = set(columns)
        missing = [c for c in (*natural_key, CONTENT_HASH) if c not in expected]
        unknown = [c for c in columns if c not in table.c or c in _MANAGED]
        if missing or unknown:
            raise DataQualityError(
                f"records do not match table '{table.name}'",
                details={"missing": missing, "unknown": unknown},
            )
        for rec in records:
            if set(rec.keys()) != expected:
                raise DataQualityError(
                    f"records for '{table.name}' have inconsistent columns",
                    details={"expected": sorted(expected), "got": sorted(rec.keys())},
                )
        return columns

    def _plan(
        self,
        conn: Connection,
        table: Table,
        natural_key: Sequence[str],
        records: Sequence[Mapping[str, Any]],
    ) -> _Plan:
        """Load (key, pk, hash, is_deleted) once and partition the incoming records."""
        key_cols = [table.c[c] for c in natural_key]
        stmt = select(*key_cols, table.c.id, table.c.content_hash, table.c.is_deleted)
        existing: dict[tuple[Any, ...], tuple[int, str, bool]] = {
            tuple(row[: len(key_cols)]): (row[-3], row[-2], bool(row[-1]))
            for row in conn.execute(stmt)
        }
        plan = _Plan(new=[], changed=[], restored=[], unchanged=0, missing=[])
        seen: set[tuple[Any, ...]] = set()
        for rec in records:
            key = tuple(rec[c] for c in natural_key)
            if key in seen:
                raise DataQualityError(
                    f"duplicate natural key in records for '{table.name}'",
                    details={"key": list(key)},
                )
            seen.add(key)
            current = existing.get(key)
            if current is None:
                plan.new.append(rec)
            elif current[2]:
                plan.restored.append((current[0], rec))
            elif current[1] != rec[CONTENT_HASH]:
                plan.changed.append((current[0], rec))
            else:
                plan.unchanged += 1
        plan.missing = [
            (pk, key)
            for key, (pk, _h, deleted) in existing.items()
            if not deleted and key not in seen
        ]
        return plan

    def _sync(
        self,
        conn: Connection,
        table: Table,
        natural_key: Sequence[str],
        columns: Sequence[str],
        records: Sequence[Mapping[str, Any]],
        snapshot_id: str,
        soft_delete_missing: bool,
    ) -> SyncStats:
        """Run the partition and every write for one table on an open transaction."""
        plan = self._plan(conn, table, natural_key, records)
        missing = plan.missing if soft_delete_missing else []
        audits: list[AuditRecord] = []
        audits += self._insert(conn, table, natural_key, plan.new, snapshot_id)
        audits += self._update(conn, table, natural_key, columns, plan, snapshot_id)
        audits += self._soft_delete(conn, table, natural_key, missing)
        insert_audit_rows(conn, build_audit_rows(table.name, audits), batch_size=self._batch)
        return SyncStats(
            inserted=len(plan.new),
            updated=len(plan.changed),
            restored=len(plan.restored),
            unchanged=plan.unchanged,
            soft_deleted=len(missing),
        )

    def _insert(
        self,
        conn: Connection,
        table: Table,
        natural_key: Sequence[str],
        rows: Sequence[Mapping[str, Any]],
        snapshot_id: str,
    ) -> list[AuditRecord]:
        """Insert new rows in batches; Python column defaults fill the audit columns."""
        if not rows:
            return []
        run_id = current_run_id()
        params = [
            {**rec, "source_snapshot_id": snapshot_id, "last_ingest_run_id": run_id} for rec in rows
        ]
        for batch in _chunks(params, self._batch):
            conn.execute(insert(table), list(batch))
        _logger.debug("rows inserted", extra=kv(table=table.name, rows=len(rows)))
        return [
            AuditRecord(
                natural_key_of(natural_key, rec),
                AuditAction.INSERT,
                {**{c: rec[c] for c in natural_key}, CONTENT_HASH: rec[CONTENT_HASH]},
            )
            for rec in rows
        ]

    def _old_values(
        self, conn: Connection, table: Table, columns: Sequence[str], pks: Sequence[int]
    ) -> dict[int, Mapping[str, Any]]:
        """Fetch current payload values of the given primary keys in IN-chunks."""
        old: dict[int, Mapping[str, Any]] = {}
        cols = [table.c[c] for c in columns]
        for chunk in _chunks(pks, self._batch):
            stmt = select(table.c.id, *cols).where(table.c.id.in_(list(chunk)))
            for row in conn.execute(stmt).mappings():
                old[row["id"]] = row
        return old

    def _update(
        self,
        conn: Connection,
        table: Table,
        natural_key: Sequence[str],
        columns: Sequence[str],
        plan: _Plan,
        snapshot_id: str,
    ) -> list[AuditRecord]:
        """Executemany UPDATE by pk for changed and restored rows; return their audit records."""
        targets = [*plan.changed, *plan.restored]
        if not targets:
            return []
        restored = {pk for pk, _rec in plan.restored}
        old = self._old_values(conn, table, columns, [pk for pk, _rec in targets])
        now, actor, run_id = utc_now(), current_actor(), current_run_id()
        stmt = (
            update(table)
            .where(table.c.id == bindparam(f"{_B}id"))
            .values(
                {
                    **{c: bindparam(f"{_B}{c}", type_=table.c[c].type) for c in columns},
                    "version": table.c.version + 1,
                    "updated_at": now,
                    "updated_by": actor,
                    "is_deleted": False,
                    "deleted_at": None,
                    "deleted_by": None,
                    "source_snapshot_id": snapshot_id,
                    "last_ingest_run_id": run_id,
                }
            )
        )
        params = [{f"{_B}id": pk, **{f"{_B}{c}": rec[c] for c in columns}} for pk, rec in targets]
        for batch in _chunks(params, self._batch):
            conn.execute(stmt, list(batch))
        audits: list[AuditRecord] = []
        for pk, rec in targets:
            before = old[pk]
            changes: dict[str, Any] = {
                c: [before[c], rec[c]] for c in columns if before[c] != rec[c]
            }
            action = AuditAction.UPDATE
            if pk in restored:
                changes["is_deleted"] = [True, False]
                action = AuditAction.RESTORE
            audits.append(AuditRecord(natural_key_of(natural_key, rec), action, changes))
        _logger.debug(
            "rows updated",
            extra=kv(table=table.name, updated=len(plan.changed), restored=len(plan.restored)),
        )
        return audits

    def _soft_delete(
        self,
        conn: Connection,
        table: Table,
        natural_key: Sequence[str],
        missing: Sequence[tuple[int, tuple[Any, ...]]],
    ) -> list[AuditRecord]:
        """Soft-delete rows absent from the snapshot in IN-chunks."""
        if not missing:
            return []
        now, actor, run_id = utc_now(), current_actor(), current_run_id()
        for chunk in _chunks([pk for pk, _key in missing], self._batch):
            conn.execute(
                update(table)
                .where(table.c.id.in_(list(chunk)))
                .values(
                    is_deleted=True,
                    deleted_at=now,
                    deleted_by=actor,
                    version=table.c.version + 1,
                    updated_at=now,
                    updated_by=actor,
                    last_ingest_run_id=run_id,
                )
            )
        _logger.debug("rows soft-deleted", extra=kv(table=table.name, rows=len(missing)))
        return [
            AuditRecord(
                natural_key_of(natural_key, dict(zip(natural_key, key, strict=True))),
                AuditAction.SOFT_DELETE,
                {"is_deleted": [False, True]},
            )
            for _pk, key in missing
        ]


class SnapshotLoader:
    """Loads every frame of a CleanSnapshot into its table in foreign-key-safe order."""

    def __init__(self, synchronizer: BulkSynchronizer) -> None:
        """Wrap a synchroniser."""
        self._sync = synchronizer

    def load(self, clean: CleanSnapshot, *, snapshot_id: str) -> dict[str, SyncStats]:
        """Synchronise all snapshot tables; return per-table statistics keyed by table name."""
        stats: dict[str, SyncStats] = {}
        with log_duration(_logger, "snapshot load", snapshot_id=snapshot_id) as result:
            for spec, model in zip(FRAME_SPECS, SNAPSHOT_TABLES, strict=True):
                if spec.name != model.__tablename__:
                    raise ConfigurationError(
                        "frame spec and table order differ",
                        details={"spec": spec.name, "table": model.__tablename__},
                    )
                records = frame_to_records(clean.frame(spec), spec)
                stats[spec.name] = self._sync.sync(model, records, snapshot_id=snapshot_id)
            result["tables"] = {name: s.to_dict() for name, s in stats.items()}
        return stats
