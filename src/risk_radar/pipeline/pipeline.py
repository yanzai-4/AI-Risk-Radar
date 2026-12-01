"""IngestionPipeline: runs stages under an advisory lock, skipping already-processed inputs."""

from __future__ import annotations

import time
from collections.abc import Sequence

from risk_radar.core.context import bind_context, new_id
from risk_radar.core.errors import InputValidationError, RiskRadarError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import RunStatus
from risk_radar.pipeline.base import PipelineContext, PipelineReport, Stage, StageOutcome

_logger = get_logger(__name__)

#: Advisory lock serialising ingestion across processes.
INGEST_LOCK = "risk_radar_ingest"


def _elapsed_ms(start: float) -> float:
    """Return milliseconds since a `perf_counter` start value."""
    return round((time.perf_counter() - start) * 1000, 1)


def _error_details(exc: Exception) -> dict[str, object]:
    """Build the structured error stored on a failed run."""
    details: dict[str, object] = {"type": type(exc).__name__, "message": str(exc)}
    if isinstance(exc, RiskRadarError):
        details["code"] = exc.code.value
        details["details"] = dict(exc.details)
    return details


class IngestionPipeline:
    """Executes stages in order; finished stages with an unchanged fingerprint are skipped."""

    def __init__(
        self,
        stages: Sequence[Stage],
        db: Database,
        locks: AdvisoryLocks,
        *,
        lock_timeout_seconds: float = 5,
    ) -> None:
        """Wire the ordered stages, the bookkeeping database and the lock provider."""
        names = [s.name for s in stages]
        if len(set(names)) != len(names):
            raise InputValidationError("stage names must be unique", details={"names": names})
        self._stages = tuple(stages)
        self._db = db
        self._locks = locks
        self._lock_timeout = lock_timeout_seconds

    @property
    def stage_names(self) -> tuple[str, ...]:
        """Return the stage names in execution order."""
        return tuple(s.name for s in self._stages)

    def _selected(self, only: Sequence[str] | None) -> list[Stage]:
        """Return the stages to execute: `only` plus every always-run stage, in pipeline order."""
        if only is None:
            return list(self._stages)
        unknown = sorted(set(only) - set(self.stage_names))
        if unknown:
            raise InputValidationError(
                "unknown pipeline stage", details={"unknown": unknown, "known": self.stage_names}
            )
        wanted = set(only)
        return [s for s in self._stages if s.always_run or s.name in wanted]

    def run(
        self, snapshot_id: str, *, only: Sequence[str] | None = None, force: bool = False
    ) -> PipelineReport:
        """Run the pipeline for a snapshot; raise IngestionLockedError if the lock is held."""
        stages = self._selected(only)
        ctx = PipelineContext(snapshot_id=snapshot_id, pipeline_run_id=new_id(), force=force)
        outcomes: list[StageOutcome] = []
        with (
            self._locks.hold(INGEST_LOCK, timeout_seconds=self._lock_timeout),
            log_duration(
                _logger,
                "ingestion pipeline",
                snapshot_id=snapshot_id,
                pipeline_run_id=ctx.pipeline_run_id,
                force=force,
            ) as result,
        ):
            for stage in stages:
                outcomes.append(self._run_stage(stage, ctx))
            result["stages"] = {o.stage: o.status.value for o in outcomes}
        return PipelineReport(ctx.pipeline_run_id, snapshot_id, tuple(outcomes))

    def _run_stage(self, stage: Stage, ctx: PipelineContext) -> StageOutcome:
        """Skip, or start/run/finish one stage with its run id bound in the logging context."""
        start = time.perf_counter()
        ctx.run_id = None
        with bind_context(run_id=ctx.pipeline_run_id):
            fp = stage.fingerprint(ctx)
            if not ctx.force and not stage.always_run:
                with UnitOfWork(self._db) as uow:
                    previous = uow.runs.last_success(stage.name, fp)
                    previous_run_id = None if previous is None else previous.run_id
                if previous_run_id is not None:
                    _logger.info(
                        "stage %s skipped: input already processed",
                        stage.name,
                        extra=kv(stage=stage.name, fingerprint=fp, previous_run=previous_run_id),
                    )
                    return StageOutcome(
                        stage.name, RunStatus.SKIPPED, fp, _elapsed_ms(start), previous_run_id
                    )
            with UnitOfWork(self._db) as uow:
                run_id = uow.runs.start(
                    pipeline_run_id=ctx.pipeline_run_id,
                    stage=stage.name,
                    snapshot_id=ctx.snapshot_id,
                    input_fingerprint=fp,
                )
        ctx.run_id = run_id
        ctx.after_success.clear()
        with bind_context(run_id=run_id):
            try:
                with log_duration(_logger, f"stage {stage.name}", stage=stage.name) as result:
                    stats = dict(stage.run(ctx))
                    result.update({k: v for k, v in stats.items() if isinstance(v, int | float)})
            except Exception as exc:
                with UnitOfWork(self._db) as uow:
                    uow.runs.fail(run_id, _error_details(exc))
                raise
            with UnitOfWork(self._db) as uow:
                uow.runs.succeed(run_id, stats)
            for callback in ctx.after_success:
                callback()
            ctx.after_success.clear()
        return StageOutcome(stage.name, RunStatus.SUCCEEDED, fp, _elapsed_ms(start), run_id, stats)
