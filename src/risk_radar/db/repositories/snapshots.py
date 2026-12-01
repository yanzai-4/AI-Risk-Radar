"""Snapshot download records."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.db.models import Snapshot


class SnapshotRepository:
    """Idempotent upsert of snapshot archive metadata."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def record(
        self,
        *,
        snapshot_id: str,
        archive_url: str,
        sha256: str | None,
        size_bytes: int | None,
        status: str,
        extracted_files: Sequence[str] | None,
    ) -> Snapshot:
        """Insert or update a snapshot row; unchanged values produce no write."""
        values = {
            "archive_url": archive_url,
            "sha256": sha256,
            "size_bytes": size_bytes,
            "status": status,
            "extracted_files": list(extracted_files) if extracted_files is not None else None,
        }
        row = self._s.execute(
            select(Snapshot).where(Snapshot.snapshot_id == snapshot_id)
        ).scalar_one_or_none()
        if row is None:
            row = Snapshot(snapshot_id=snapshot_id, **values)
            self._s.add(row)
        else:
            for key, value in values.items():
                if getattr(row, key) != value:
                    setattr(row, key, value)
        self._s.flush()
        return row
