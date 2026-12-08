"""Matches a free-text description to O*NET intermediate work activities (IWA) by embedding."""

from __future__ import annotations

from dataclasses import replace

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.repositories.usage import UsageRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import WorkActivityMatch
from risk_radar.services.search import normalize_text
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import Embedder, VectorStore

_logger = get_logger(__name__)

#: Cache namespace of work-activity matches (add to container.DATA_NAMESPACES).
WORK_ACTIVITY_NAMESPACE = "work_activities"


class WorkActivityMatcher:
    """Returns the IWAs closest to a text, best first, dropping matches below `min_score`."""

    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        top_k: int,
        min_score: float,
    ) -> None:
        """Wire the embedder, the O*NET vector store, the database and the cache with limits."""
        if top_k < 1:
            raise InputValidationError("top_k must be >= 1", details={"top_k": top_k})
        if not 0.0 <= min_score <= 1.0:
            raise InputValidationError(
                "min_score must be in [0, 1]", details={"min_score": min_score}
            )
        self._embedder = embedder
        self._store = store
        self._db = db
        self._cache = cache
        self._versions = versions
        self._top_k = top_k
        self._min_score = min_score

    def match(self, text: str) -> tuple[WorkActivityMatch, ...]:
        """Return up to `top_k` IWAs scoring >= `min_score` (blank text -> InputValidationError)."""
        normalized = normalize_text(text or "")
        if not normalized:
            raise InputValidationError("text must not be blank")
        params = {"text": normalized, "top_k": self._top_k, "min_score": self._min_score}
        return self._cache.get_or_compute(
            WORK_ACTIVITY_NAMESPACE,
            params,
            lambda: self._match(normalized),
            version=self._versions.current(),
        )

    def _match(self, text: str) -> tuple[WorkActivityMatch, ...]:
        """Run the uncached search and hydrate the hits from MySQL."""
        with log_duration(_logger, "work activity match", top_k=self._top_k) as out:
            hits = self._store.search(self._embedder.embed_query(text), limit=self._top_k)
            kept = [h for h in hits if h.score >= self._min_score]
            with UnitOfWork(self._db) as uow:
                found = uow.repo(UsageRepository).activities_by_point_ids(
                    [h.point_id for h in kept]
                )
            stale = [h.point_id for h in kept if h.point_id not in found]
            if stale:
                _logger.warning(
                    "onet index is stale: hits missing in MySQL dropped", extra=kv(point_ids=stale)
                )
            result = tuple(
                replace(found[h.point_id], score=round(float(h.score), 6))
                for h in kept
                if h.point_id in found
            )
            out.update(hits=len(hits), kept=len(result))
        return result


__all__ = ["WORK_ACTIVITY_NAMESPACE", "WorkActivityMatcher"]
