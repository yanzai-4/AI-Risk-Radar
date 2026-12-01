"""Pipeline abstractions: the Stage protocol, the per-run context and stage outcomes."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from risk_radar.domain.enums import RunStatus


@dataclass
class PipelineContext:
    """Mutable state of one pipeline run shared by its stages (ids plus `state` scratch space)."""

    snapshot_id: str
    pipeline_run_id: str
    force: bool = False
    run_id: str | None = None
    state: dict[str, Any] = field(default_factory=dict)
    after_success: list[Callable[[], None]] = field(default_factory=list)

    def defer(self, callback: Callable[[], None]) -> None:
        """Queue a callback the pipeline runs after the current stage's success is committed."""
        self.after_success.append(callback)

    def require_run_id(self) -> str:
        """Return the run id of the executing stage (set by the pipeline before `run`)."""
        if self.run_id is None:
            raise RuntimeError("stage run id is not bound")
        return self.run_id


class Stage(Protocol):
    """One idempotent pipeline step; stages communicate only through the database."""

    @property
    def name(self) -> str:
        """Return the stable stage name used for run bookkeeping."""
        ...

    @property
    def always_run(self) -> bool:
        """Return True when the stage runs even if its fingerprint was already processed."""
        ...

    def fingerprint(self, ctx: PipelineContext) -> str:
        """Return the fingerprint of the stage input (equal input -> skip)."""
        ...

    def run(self, ctx: PipelineContext) -> Mapping[str, Any]:
        """Execute the stage and return JSON-serialisable statistics."""
        ...


@dataclass(frozen=True, slots=True)
class StageOutcome:
    """Result of one stage within a pipeline run."""

    stage: str
    status: RunStatus
    fingerprint: str
    duration_ms: float
    run_id: str | None = None
    stats: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PipelineReport:
    """Ordered stage outcomes of one pipeline run."""

    pipeline_run_id: str
    snapshot_id: str
    outcomes: tuple[StageOutcome, ...]

    def outcome(self, stage: str) -> StageOutcome:
        """Return the outcome of a stage by name (KeyError when it did not run)."""
        for item in self.outcomes:
            if item.stage == stage:
                return item
        raise KeyError(stage)

    def statuses(self) -> dict[str, str]:
        """Return `{stage: status}` in execution order."""
        return {o.stage: o.status.value for o in self.outcomes}

    def to_dict(self) -> dict[str, Any]:
        """Serialise for logs and API responses."""
        return {
            "pipeline_run_id": self.pipeline_run_id,
            "snapshot_id": self.snapshot_id,
            "stages": [
                {
                    "stage": o.stage,
                    "status": o.status.value,
                    "fingerprint": o.fingerprint,
                    "duration_ms": o.duration_ms,
                    "run_id": o.run_id,
                    "stats": dict(o.stats),
                }
                for o in self.outcomes
            ],
        }
