"""Analytics service: cached analytics frames, JSON tables and the active model's report."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from types import MappingProxyType
from typing import Any, Literal

import pandas as pd

from risk_radar.analytics.causal import causal_trend, check_causal_dimension
from risk_radar.analytics.incident_analytics import IncidentAnalytics
from risk_radar.cache.service import CacheService
from risk_radar.core.errors import NotFoundError
from risk_radar.db.repositories.incident_extras import IncidentExtrasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import EntityRole, Granularity
from risk_radar.ml.baselines import chance_baselines
from risk_radar.ml.registry import ModelRegistry
from risk_radar.services._json import to_jsonable
from risk_radar.services.versions import DataVersionProvider

FRAMES_NAMESPACE = "analytics_frames"
#: Cache params of the causal frame inside FRAMES_NAMESPACE.
CAUSAL_FRAME_PARAMS: Mapping[str, str] = MappingProxyType({"frame": "causal"})
#: Cross-validation scores of each candidate that the model report exposes.
CANDIDATE_SCORE_KEYS = ("macro_f1_mean", "macro_f1_std", "accuracy_mean")


@dataclass(frozen=True, slots=True)
class AnalyticsTable:
    """A pandas result as columns plus JSON-compatible row records."""

    columns: tuple[str, ...]
    rows: tuple[Mapping[str, Any], ...]
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_frame(cls, frame: pd.DataFrame, **extra: Any) -> AnalyticsTable:
        """Convert a frame (NA -> None, timestamps -> ISO dates) into a table."""
        records = frame.astype(object).where(frame.notna(), None).to_dict(orient="records")
        rows = tuple({str(k): _scalar(v) for k, v in r.items()} for r in records)
        return cls(columns=tuple(str(c) for c in frame.columns), rows=rows, extra=extra)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "columns": list(self.columns),
            "rows": to_jsonable(list(self.rows)),
            "extra": to_jsonable(dict(self.extra)),
        }


def _scalar(value: Any) -> Any:
    """Convert numpy/pandas scalars into plain Python values."""
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


@dataclass(frozen=True, slots=True)
class ModelReport:
    """Evaluation metrics of the active model."""

    model_version: str
    best_candidate: str
    n_samples: int
    candidates: dict[str, dict[str, float]]
    baselines: dict[str, dict[str, float]]
    confusion_labels: tuple[str, ...]
    confusion_matrix: tuple[tuple[int, ...], ...]
    per_class: dict[str, dict[str, float]]
    dropped_labels: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return to_jsonable(self)


class AnalyticsService:
    """Builds IncidentAnalytics from cached frames and exposes JSON-ready results."""

    def __init__(
        self,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        registry: ModelRegistry,
        *,
        snapshot_date: date | None,
    ) -> None:
        """Wire the database, cache, versions and model registry."""
        self._db = db
        self._cache = cache
        self._versions = versions
        self._registry = registry
        self._snapshot_date = snapshot_date

    def _analytics(self) -> IncidentAnalytics:
        """Return analytics over the frames of the current data version (frames cached)."""

        def load() -> tuple[pd.DataFrame, pd.DataFrame]:
            """Read both analytics frames."""
            with UnitOfWork(self._db) as uow:
                return uow.incidents.analytics_frames()

        incidents, entities = self._cache.get_or_compute(
            FRAMES_NAMESPACE, {}, load, version=self._versions.current()
        )
        return IncidentAnalytics(incidents, entities, snapshot_date=self._snapshot_date)

    def trend(
        self,
        *,
        granularity: Granularity | str = Granularity.YEAR,
        year_from: int | None = None,
        year_to: int | None = None,
        risk_domains: tuple[str, ...] = (),
        include_predicted: bool = False,
    ) -> AnalyticsTable:
        """Return incident counts per period and domain plus partial-period information."""
        result = self._analytics().trend(
            granularity=granularity,
            year_from=year_from,
            year_to=year_to,
            risk_domains=tuple(risk_domains),
            include_predicted=include_predicted,
        )
        end = result.partial_period_end
        return AnalyticsTable.from_frame(
            result.frame,
            partial_period_end=None if end is None else end.isoformat(),
            total=result.total,
        )

    def top_organizations(
        self,
        *,
        role: EntityRole | str | None = None,
        n: int = 10,
        year_from: int | None = None,
        year_to: int | None = None,
        risk_domain: str | None = None,
    ) -> AnalyticsTable:
        """Return the organizations with the most distinct incidents."""
        return AnalyticsTable.from_frame(
            self._analytics().top_organizations(
                role=role, n=n, year_from=year_from, year_to=year_to, risk_domain=risk_domain
            )
        )

    def risk_distribution(
        self,
        *,
        level: Literal["domain", "subdomain"] = "domain",
        year_from: int | None = None,
        year_to: int | None = None,
        include_predicted: bool = False,
    ) -> AnalyticsTable:
        """Return label counts and shares."""
        return AnalyticsTable.from_frame(
            self._analytics().risk_distribution(
                level=level,
                year_from=year_from,
                year_to=year_to,
                include_predicted=include_predicted,
            )
        )

    def label_coverage(self) -> AnalyticsTable:
        """Return per-year label coverage."""
        return AnalyticsTable.from_frame(self._analytics().label_coverage())

    def organization_timeline(self, slug: str) -> AnalyticsTable:
        """Return the incidents of one organization by date."""
        return AnalyticsTable.from_frame(self._analytics().organization_timeline(slug))

    def _causal_frame(self) -> pd.DataFrame:
        """Return the causal frame of the current data version (cached)."""

        def load() -> pd.DataFrame:
            """Read the causal frame."""
            with UnitOfWork(self._db) as uow:
                return uow.repo(IncidentExtrasRepository).causal_frame()

        return self._cache.get_or_compute(
            FRAMES_NAMESPACE, dict(CAUSAL_FRAME_PARAMS), load, version=self._versions.current()
        )

    def causal(self, dimension: str, *, granularity: str = "year") -> AnalyticsTable:
        """Return human MIT causal label counts per period for one dimension."""
        check_causal_dimension(dimension)
        result = causal_trend(
            self._causal_frame(),
            dimension,
            granularity=granularity,
            snapshot_date=self._snapshot_date,
        )
        end = result.partial_period_end
        return AnalyticsTable.from_frame(
            result.frame,
            partial_period_end=None if end is None else end.isoformat(),
            total=result.total,
        )

    def model_report(self) -> ModelReport:
        """Return the active model's metrics or raise NotFoundError when none is active."""
        version = self._registry.active_version()
        if version is None:
            raise NotFoundError("no active model")
        metrics = self._registry.report(version)
        per_class = dict(metrics.get("per_class", {}))
        return ModelReport(
            model_version=version,
            best_candidate=str(metrics.get("best_candidate", "")),
            n_samples=int(metrics.get("n_samples", 0)),
            candidates={
                name: {key: float(values[key]) for key in CANDIDATE_SCORE_KEYS}
                for name, values in metrics.get("candidates", {}).items()
            },
            baselines=chance_baselines(
                {label: int(values["support"]) for label, values in per_class.items()}
            )
            if per_class
            else {},
            confusion_labels=tuple(metrics.get("confusion_labels", ())),
            confusion_matrix=tuple(
                tuple(int(v) for v in row) for row in metrics.get("confusion_matrix", ())
            ),
            per_class=per_class,
            dropped_labels=tuple(metrics.get("dropped_labels", ())),
        )
