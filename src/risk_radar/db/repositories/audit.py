"""Read access to the append-only audit log."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.db.models import AuditLog
from risk_radar.db.repositories._common import check_limit
from risk_radar.domain.enums import AuditAction
from risk_radar.domain.models import AuditEntry


def _entry(row: AuditLog) -> AuditEntry:
    """Convert an audit row to its DTO."""
    return AuditEntry(
        entity_table=row.entity_table,
        entity_key=row.entity_key,
        action=AuditAction(row.action),
        changes=dict(row.changes or {}),
        actor=row.actor,
        request_id=row.request_id,
        run_id=row.run_id,
        created_at=row.created_at,
    )


class AuditRepository:
    """Change history queries (newest first)."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def history(self, entity_table: str, entity_key: str, *, limit: int = 5) -> list[AuditEntry]:
        """Return the latest changes of one row, newest first."""
        check_limit(limit)
        stmt = (
            select(AuditLog)
            .where(AuditLog.entity_table == entity_table, AuditLog.entity_key == entity_key)
            .order_by(AuditLog.id.desc())
            .limit(limit)
        )
        return [_entry(r) for r in self._s.execute(stmt).scalars()]

    def for_run(self, run_id: str, *, limit: int = 100) -> list[AuditEntry]:
        """Return changes written by one ingestion run, newest first."""
        check_limit(limit, maximum=10_000)
        stmt = (
            select(AuditLog)
            .where(AuditLog.run_id == run_id)
            .order_by(AuditLog.id.desc())
            .limit(limit)
        )
        return [_entry(r) for r in self._s.execute(stmt).scalars()]
