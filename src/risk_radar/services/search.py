"""Semantic similar-incident search: embed, vector search, hydrate from MySQL, cache."""

from __future__ import annotations

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.repositories.incident_extras import IncidentExtrasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import SearchFilters, SimilarIncident
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import Embedder, VectorStore

_logger = get_logger(__name__)

SIMILAR_NAMESPACE = "similar"


def normalize_text(text: str) -> str:
    """Collapse whitespace runs and strip the ends."""
    return " ".join(text.split())


class SimilarIncidentSearch:
    """Finds the incidents most similar to a free-text description, ranked by vector score."""

    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        max_k: int,
        max_text_chars: int,
    ) -> None:
        """Wire the embedder, vector store, database and cache with input limits."""
        self._embedder = embedder
        self._store = store
        self._db = db
        self._cache = cache
        self._versions = versions
        self._max_k = max_k
        self._max_text_chars = max_text_chars

    @property
    def max_k(self) -> int:
        """Return the largest accepted `k`."""
        return self._max_k

    def validate(self, text: str, k: int, filters: SearchFilters | None) -> str:
        """Validate the inputs and return the normalised text."""
        normalized = normalize_text(text or "")
        if not normalized:
            raise InputValidationError("text must not be blank")
        if len(normalized) > self._max_text_chars:
            raise InputValidationError(
                "text too long",
                details={"length": len(normalized), "maximum": self._max_text_chars},
            )
        if not 1 <= k <= self._max_k:
            raise InputValidationError("k out of range", details={"k": k, "maximum": self._max_k})
        if filters is not None:
            filters.validate()
        return normalized

    def search(
        self, text: str, *, k: int = 10, filters: SearchFilters | None = None
    ) -> list[SimilarIncident]:
        """Return up to `k` similar active incidents, best first."""
        normalized = self.validate(text, k, filters)
        params = {"text": normalized, "k": k, "filters": filters or SearchFilters()}
        hits = self._cache.get_or_compute(
            SIMILAR_NAMESPACE,
            params,
            lambda: self._search(normalized, k, filters),
            version=self._versions.current(),
        )
        return list(hits)

    def _search(
        self, text: str, k: int, filters: SearchFilters | None
    ) -> tuple[SimilarIncident, ...]:
        """Run the uncached search."""
        with log_duration(_logger, "similar incident search", k=k) as out:
            vector = self._embedder.embed_query(text)
            hits = self._store.search(vector, limit=k, filters=filters)
            with UnitOfWork(self._db) as uow:
                summaries = uow.incidents.summaries(h.point_id for h in hits)
                severity = uow.repo(IncidentExtrasRepository).severity_for(list(summaries))
            results = tuple(
                SimilarIncident(
                    incident=summaries[h.point_id],
                    score=h.score,
                    severity=severity.get(h.point_id),
                )
                for h in hits
                if h.point_id in summaries
            )
            stale = [h.point_id for h in hits if h.point_id not in summaries]
            if stale:
                _logger.warning(
                    "vector index is stale: hits missing in MySQL dropped",
                    extra=kv(incident_ids=stale),
                )
            out["hits"] = len(results)
        return results
