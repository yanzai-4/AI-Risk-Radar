"""External ratings (FMTI, FLI AI Safety Index) and Epoch AI model statistics per organization."""

from __future__ import annotations

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.repositories.benchmarks import BenchmarkRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import OrgBenchmarks
from risk_radar.knowledge.curated import OrgMap
from risk_radar.services.versions import DataVersionProvider

_logger = get_logger(__name__)

BENCHMARK_NAMESPACE = "benchmarks"
#: Rating sources in display order; each value is also its registry id.
RATING_SOURCES: tuple[str, ...] = ("fmti", "fli_index")
EPOCH_SOURCE_ID = "epoch"


class BenchmarkService:
    """Returns the external ratings and model statistics of one organization and its family."""

    def __init__(
        self, db: Database, cache: CacheService, versions: DataVersionProvider, org_map: OrgMap
    ) -> None:
        """Wire the database, cache and the organization families."""
        self._db = db
        self._cache = cache
        self._versions = versions
        self._org_map = org_map

    def for_organization(self, slug: str) -> OrgBenchmarks:
        """Return ratings and model stats (alias slugs resolve); NotFoundError when unknown."""
        wanted = (slug or "").strip().lower()
        if not wanted:
            raise InputValidationError("slug must not be blank")
        return self._cache.get_or_compute(
            BENCHMARK_NAMESPACE,
            {"slug": wanted},
            lambda: self._load(wanted),
            version=self._versions.current(),
        )

    def _load(self, slug: str) -> OrgBenchmarks:
        """Resolve the organization and read the ratings and model statistics of its family."""
        with UnitOfWork(self._db) as uow:
            ref = uow.organizations.get(slug)
            family = self._org_map.family(ref.slug)
            repo = uow.repo(BenchmarkRepository)
            ratings = repo.ratings_for(family)
            models = repo.model_stats(family)
        present = {r.source for r in ratings}
        sources = [s for s in RATING_SOURCES if s in present]
        if models is not None:
            sources.append(EPOCH_SOURCE_ID)
        _logger.debug(
            "organization benchmarks loaded",
            extra=kv(slug=ref.slug, ratings=len(ratings), models=models is not None),
        )
        return OrgBenchmarks(
            slug=ref.slug, ratings=ratings, models=models, source_ids=tuple(sources)
        )


__all__ = ["BENCHMARK_NAMESPACE", "BenchmarkService"]
