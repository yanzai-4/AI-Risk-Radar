"""Declarative base and the audit / soft-delete / ingestion-lineage mixins."""

from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import Boolean, Integer, MetaData, String
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

from risk_radar.core.clock import utc_now
from risk_radar.core.context import current_actor, current_run_id
from risk_radar.db.types import UTCDateTime

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base with deterministic constraint names."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)

    #: Natural-key column names used in audit rows and bulk sync (override per model).
    __natural_key__: ClassVar[tuple[str, ...]] = ()

    def natural_key_string(self) -> str:
        """Return the natural key rendered as 'col=value,...' for audit rows."""
        return ",".join(f"{col}={getattr(self, col)}" for col in self.__natural_key__)


class AuditMixin:
    """Creation/modification timestamps and actors plus an optimistic-lock version counter.

    `version` starts at 1 and increments on every UPDATE, so it doubles as a change count.
    """

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utc_now, onupdate=utc_now, nullable=False
    )
    created_by: Mapped[str] = mapped_column(String(64), default=current_actor, nullable=False)
    updated_by: Mapped[str] = mapped_column(
        String(64), default=current_actor, onupdate=current_actor, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    @declared_attr.directive
    def __mapper_args__(cls) -> dict[str, Any]:  # noqa: N805 - declared_attr receives the class
        """Enable SQLAlchemy optimistic locking on the `version` column."""
        return {"version_id_col": cls.version}


class SoftDeleteMixin:
    """Soft-delete flag and metadata; physical deletes are forbidden by the audit listener."""

    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    deleted_by: Mapped[str | None] = mapped_column(String(64), nullable=True)

    def soft_delete(self) -> None:
        """Mark the row deleted by the current actor (idempotent)."""
        if not self.is_deleted:
            self.is_deleted = True
            self.deleted_at = utc_now()
            self.deleted_by = current_actor()

    def restore(self) -> None:
        """Undo a soft delete (idempotent)."""
        if self.is_deleted:
            self.is_deleted = False
            self.deleted_at = None
            self.deleted_by = None


class IngestedMixin:
    """Lineage of rows that come from an AIID snapshot: content hash, snapshot and run ids."""

    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_snapshot_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_ingest_run_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, default=current_run_id
    )
