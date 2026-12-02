"""Headline counts of the loaded data (incidents, reports, labels, mitigations, versions)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from risk_radar.cache.service import CacheService
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.ml.registry import ModelRegistry
from risk_radar.services._json import to_jsonable
from risk_radar.services.versions import DataVersionProvider

STATS_NAMESPACE = "stats_overview"


@dataclass(frozen=True, slots=True)
class StatsOverview:
    """Counts and versions shown on the landing page."""

    incidents: int
    reports: int
    labeled_incidents: int
    mitigations: int
    snapshot_id: str
    snapshot_date: date
    model_version: str | None
    data_version: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return to_jsonable(self)


class StatsService:
    """Computes the overview once per data version and serves it from the cache."""

    def __init__(
        self,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        models: ModelRegistry,
        *,
        snapshot_id: str,
        snapshot_date: date,
    ) -> None:
        """Wire the database, cache, data versions and the model registry."""
        self._db = db
        self._cache = cache
        self._versions = versions
        self._models = models
        self._snapshot_id = snapshot_id
        self._snapshot_date = snapshot_date

    def overview(self) -> StatsOverview:
        """Return the overview of the current data version (cached)."""
        version = self._versions.current()

        def load() -> StatsOverview:
            """Count incidents, reports, labels and mitigations in one unit of work."""
            with UnitOfWork(self._db) as uow:
                counts = uow.incidents.overview_counts()
                mitigations = uow.mitigations.count_active()
            return StatsOverview(
                incidents=counts["incidents"],
                reports=counts["reports"],
                labeled_incidents=counts["labeled_incidents"],
                mitigations=mitigations,
                snapshot_id=self._snapshot_id,
                snapshot_date=self._snapshot_date,
                model_version=self._models.active_version(),
                data_version=version,
            )

        return self._cache.get_or_compute(STATS_NAMESPACE, {}, load, version=version)


__all__ = ["STATS_NAMESPACE", "StatsOverview", "StatsService"]
