"""Ingestion run bookkeeping: start/succeed/fail and idempotent-skip lookups."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.core.clock import utc_now
from risk_radar.core.context import new_id
from risk_radar.core.errors import ConflictError, NotFoundError
from risk_radar.core.hashing import fingerprint
from risk_radar.db.audit import json_safe
from risk_radar.db.models import IngestionRun
from risk_radar.domain.enums import RunStatus

#: Stage whose latest success defines the relational data version.
LOAD_RELATIONAL_STAGE = "load_relational"

EMPTY_DATA_VERSION = "empty"

#: Stages besides load_relational whose successful runs change data served from MySQL.
#: They feed the cache version only; stage fingerprints keep using `data_version()`.
EXTRA_DATA_STAGES: tuple[str, ...] = (
    "load_mitigations",
    "load_incident_links",
    "load_incident_ratings",
    "load_onet",
    "load_usage",
    "load_benchmarks",
    "load_atlas",
    "load_disclosures",
)


class IngestionRunRepository:
    """Creates and finishes ingestion runs and finds previous successes."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def start(
        self, *, pipeline_run_id: str, stage: str, snapshot_id: str, input_fingerprint: str
    ) -> str:
        """Record a RUNNING stage run and return its new run id."""
        run_id = new_id()
        self._s.add(
            IngestionRun(
                run_id=run_id,
                pipeline_run_id=pipeline_run_id,
                stage=stage,
                snapshot_id=snapshot_id,
                input_fingerprint=input_fingerprint,
                status=RunStatus.RUNNING.value,
                started_at=utc_now(),
            )
        )
        self._s.flush()
        return run_id

    def _require(self, run_id: str) -> IngestionRun:
        """Return the run or raise NotFoundError."""
        run = self._s.execute(
            select(IngestionRun).where(IngestionRun.run_id == run_id)
        ).scalar_one_or_none()
        if run is None:
            raise NotFoundError("ingestion run not found", details={"run_id": run_id})
        return run

    def _finish(self, run_id: str, status: RunStatus) -> IngestionRun:
        """Move a RUNNING run to a final status."""
        run = self._require(run_id)
        if run.status != RunStatus.RUNNING.value:
            raise ConflictError(
                "ingestion run already finished",
                details={"run_id": run_id, "status": run.status},
            )
        run.status = status.value
        run.finished_at = utc_now()
        return run

    def succeed(self, run_id: str, stats: Mapping[str, Any]) -> None:
        """Mark a run succeeded with its statistics."""
        self._finish(run_id, RunStatus.SUCCEEDED).stats = json_safe(dict(stats))
        self._s.flush()

    def fail(self, run_id: str, error: Mapping[str, Any]) -> None:
        """Mark a run failed with a structured error."""
        self._finish(run_id, RunStatus.FAILED).error = json_safe(dict(error))
        self._s.flush()

    def last_success(self, stage: str, input_fingerprint: str) -> IngestionRun | None:
        """Return the stage's most recent run if it succeeded with this fingerprint, else None."""
        stmt = (
            select(IngestionRun)
            .where(IngestionRun.stage == stage)
            .order_by(IngestionRun.id.desc())
            .limit(1)
        )
        run = self._s.execute(stmt).scalar_one_or_none()
        if run is None or run.status != RunStatus.SUCCEEDED.value:
            return None
        return run if run.input_fingerprint == input_fingerprint else None

    def latest_success(self, stage: str) -> IngestionRun | None:
        """Return the latest successful run of a stage."""
        stmt = (
            select(IngestionRun)
            .where(IngestionRun.stage == stage, IngestionRun.status == RunStatus.SUCCEEDED.value)
            .order_by(IngestionRun.finished_at.desc(), IngestionRun.id.desc())
            .limit(1)
        )
        return self._s.execute(stmt).scalar_one_or_none()

    def data_version(self) -> str:
        """Return '<snapshot_id>:<run_id>' of the latest relational load, or 'empty'."""
        run = self.latest_success(LOAD_RELATIONAL_STAGE)
        return EMPTY_DATA_VERSION if run is None else f"{run.snapshot_id}:{run.run_id}"

    def cache_version(self) -> str:
        """Return the data version plus a short hash of the latest runs of the other data stages."""
        base = self.data_version()
        extra = [
            run.run_id for run in map(self.latest_success, EXTRA_DATA_STAGES) if run is not None
        ]
        # 8 hex chars keep '<14-digit snapshot>:<uuid>+<hash>' at 60 chars (columns are 64 wide).
        return base if not extra else f"{base}+{fingerprint(extra)[:8]}"
