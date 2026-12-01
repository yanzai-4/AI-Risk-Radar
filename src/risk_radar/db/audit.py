"""Audit trail: ORM hooks that write `audit_log` rows and forbid physical deletes."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import Connection, event, insert, inspect
from sqlalchemy.orm import ORMExecuteState, Session, UOWTransaction, sessionmaker

from risk_radar.core.clock import utc_now
from risk_radar.core.context import current_actor, current_request_id, current_run_id
from risk_radar.core.errors import SoftDeleteViolationError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.base import AuditMixin, Base, SoftDeleteMixin
from risk_radar.db.models import AuditLog, LLMCallLog
from risk_radar.domain.enums import AuditAction

_logger = get_logger(__name__)

#: Tables whose rows may never be deleted (soft-delete tables are checked by mixin).
APPEND_ONLY_MODELS: tuple[type[Base], ...] = (AuditLog, LLMCallLog)

#: Bookkeeping columns that are never reported as UPDATE changes.
UNAUDITED_COLUMNS = frozenset({"updated_at", "updated_by", "version", "created_at", "created_by"})

AUDIT_BATCH_SIZE = 1000


def json_safe(value: Any) -> Any:
    """Convert a value into a JSON-serialisable equivalent (dates as ISO strings)."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return json_safe(value.value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, Mapping):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [json_safe(v) for v in value]
    return str(value)


def natural_key_of(natural_key: Sequence[str], values: Mapping[str, Any]) -> str:
    """Render a natural key exactly like `Base.natural_key_string` from a value mapping."""
    return ",".join(f"{col}={values[col]}" for col in natural_key)


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """One audit row to write through the Core path (bulk synchronisation)."""

    entity_key: str
    action: AuditAction
    changes: Mapping[str, Any]


def build_audit_rows(entity_table: str, records: Iterable[AuditRecord]) -> list[dict[str, Any]]:
    """Build Core insert parameter dicts for `audit_log`, stamped with the current context."""
    actor, request_id, run_id = current_actor(), current_request_id(), current_run_id()
    now = utc_now()
    return [
        {
            "entity_table": entity_table,
            "entity_key": rec.entity_key[:255],
            "action": rec.action.value,
            "changes": json_safe(dict(rec.changes)),
            "actor": actor,
            "request_id": request_id,
            "run_id": run_id,
            "created_at": now,
        }
        for rec in records
    ]


def insert_audit_rows(
    connection: Connection, rows: Sequence[Mapping[str, Any]], *, batch_size: int = AUDIT_BATCH_SIZE
) -> int:
    """Insert prepared audit rows in batches on an open connection; return the row count."""
    table = AuditLog.__table__
    for start in range(0, len(rows), batch_size):
        connection.execute(insert(table), list(rows[start : start + batch_size]))
    if rows:
        _logger.debug("audit rows written", extra=kv(rows=len(rows), batch_size=batch_size))
    return len(rows)


def _insert_changes(obj: Base) -> dict[str, Any]:
    """Return the compact INSERT payload: natural-key columns plus content_hash if present."""
    changes = {col: json_safe(getattr(obj, col)) for col in obj.__natural_key__}
    if hasattr(obj, "content_hash"):
        changes["content_hash"] = obj.content_hash
    return changes


def _update_changes(obj: Base) -> dict[str, list[Any]]:
    """Return `{column: [old, new]}` for real column changes of a dirty instance."""
    state = inspect(obj)
    changes: dict[str, list[Any]] = {}
    for attr in state.mapper.column_attrs:
        key = attr.key
        if key in UNAUDITED_COLUMNS:
            continue
        history = state.attrs[key].history
        if not history.has_changes():
            continue
        old = history.deleted[0] if history.deleted else None
        new = history.added[0] if history.added else None
        if old != new:
            changes[key] = [json_safe(old), json_safe(new)]
    return changes


def _update_action(changes: Mapping[str, list[Any]]) -> AuditAction:
    """Classify an update as SOFT_DELETE, RESTORE or plain UPDATE from its is_deleted change."""
    flag = changes.get("is_deleted")
    if flag == [False, True]:
        return AuditAction.SOFT_DELETE
    if flag == [True, False]:
        return AuditAction.RESTORE
    return AuditAction.UPDATE


def _audit_row(obj: Base, action: AuditAction, changes: Mapping[str, Any]) -> AuditLog:
    """Build an AuditLog ORM row for one instance."""
    return AuditLog(
        entity_table=obj.__tablename__,
        entity_key=obj.natural_key_string()[:255],
        action=action.value,
        changes=json_safe(dict(changes)),
        actor=current_actor(),
        request_id=current_request_id(),
        run_id=current_run_id(),
        created_at=utc_now(),
    )


def _reject_deletes(session: Session) -> None:
    """Raise SoftDeleteViolationError if a soft-delete or append-only row is being deleted."""
    for obj in session.deleted:
        if isinstance(obj, (SoftDeleteMixin, *APPEND_ONLY_MODELS)):
            raise SoftDeleteViolationError(
                "physical delete is forbidden; use soft_delete()",
                details={"table": obj.__tablename__, "key": obj.natural_key_string()},
            )


def _before_flush(session: Session, _flush_context: UOWTransaction, _instances: Any) -> None:
    """Reject physical deletes and add audit rows for new and modified audited instances."""
    _reject_deletes(session)
    rows: list[AuditLog] = []
    for obj in session.new:
        if isinstance(obj, AuditMixin) and isinstance(obj, Base):
            rows.append(_audit_row(obj, AuditAction.INSERT, _insert_changes(obj)))
    for obj in session.dirty:
        if not (isinstance(obj, AuditMixin) and isinstance(obj, Base)):
            continue
        if not session.is_modified(obj, include_collections=False):
            continue
        changes = _update_changes(obj)
        if changes:
            rows.append(_audit_row(obj, _update_action(changes), changes))
    if rows:
        session.add_all(rows)


def _reject_bulk_delete(state: ORMExecuteState) -> None:
    """Reject ORM `delete()` statements that target soft-delete or append-only models."""
    if not state.is_delete:
        return
    mapper = state.bind_mapper
    cls = mapper.class_ if mapper is not None else None
    if cls is not None and (
        issubclass(cls, SoftDeleteMixin) or issubclass(cls, APPEND_ONLY_MODELS)
    ):
        raise SoftDeleteViolationError(
            "bulk delete is forbidden; use soft deletes",
            details={"table": cls.__tablename__},
        )


def install_audit_hooks(session_factory: sessionmaker[Session]) -> None:
    """Register the audit `before_flush` and bulk-delete guard on a session factory."""
    event.listen(session_factory, "before_flush", _before_flush)
    event.listen(session_factory, "do_orm_execute", _reject_bulk_delete)
