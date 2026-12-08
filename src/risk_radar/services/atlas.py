"""MITRE ATLAS techniques semantically matched to a text, with tactics and mitigations."""

from __future__ import annotations

from dataclasses import replace

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.repositories.atlas import AtlasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import AtlasTechniqueRef
from risk_radar.services.search import normalize_text
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import Embedder, VectorStore

_logger = get_logger(__name__)

ATLAS_NAMESPACE = "atlas"
ATLAS_SOURCE_ID = "mitre_atlas"
MAX_TECHNIQUES = 20
#: The collection also holds mitigations, so more hits are fetched than returned.
OVERFETCH_FACTOR = 3
TECHNIQUE_KIND = "technique"


class AtlasService:
    """Finds the MITRE ATLAS techniques closest to a free-text description."""

    def __init__(
        self,
        db: Database,
        embedder: Embedder,
        store: VectorStore,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        top_k: int,
        min_score: float,
    ) -> None:
        """Wire the database, embedder, ATLAS collection and cache with search limits."""
        if not 1 <= top_k <= MAX_TECHNIQUES:
            raise InputValidationError(
                "top_k out of range", details={"top_k": top_k, "maximum": MAX_TECHNIQUES}
            )
        if not 0.0 <= min_score <= 1.0:
            raise InputValidationError("min_score out of range", details={"min_score": min_score})
        self._db = db
        self._embedder = embedder
        self._store = store
        self._cache = cache
        self._versions = versions
        self._top_k = top_k
        self._min_score = min_score

    @property
    def top_k(self) -> int:
        """Return the default number of techniques."""
        return self._top_k

    def techniques_for(self, text: str, k: int | None = None) -> tuple[AtlasTechniqueRef, ...]:
        """Return up to `k` techniques above the threshold, best first."""
        normalized = normalize_text(text or "")
        if not normalized:
            raise InputValidationError("text must not be blank")
        size = self._top_k if k is None else k
        if not 1 <= size <= MAX_TECHNIQUES:
            raise InputValidationError(
                "k out of range", details={"k": size, "maximum": MAX_TECHNIQUES}
            )
        return self._cache.get_or_compute(
            ATLAS_NAMESPACE,
            {"text": normalized, "k": size, "min_score": self._min_score},
            lambda: self._techniques(normalized, size),
            version=self._versions.current(),
        )

    def _techniques(self, text: str, size: int) -> tuple[AtlasTechniqueRef, ...]:
        """Run the uncached search, keep technique hits and hydrate them in one query."""
        with log_duration(_logger, "atlas technique match", k=size) as out:
            hits = self._store.search(
                self._embedder.embed_query(text), limit=size * OVERFETCH_FACTOR
            )
            technique_hits = [h for h in hits if h.payload.get("kind") == TECHNIQUE_KIND]
            ids = [h.point_id for h in technique_hits]
            with UnitOfWork(self._db) as uow:
                refs = uow.repo(AtlasRepository).techniques_by_point_ids(ids) if ids else {}
            stale = [p for p in ids if p not in refs]
            if stale:
                _logger.warning(
                    "atlas index is stale: hits missing in MySQL dropped",
                    extra=kv(point_ids=stale),
                )
            picked: list[AtlasTechniqueRef] = []
            for hit in technique_hits:
                ref = refs.get(hit.point_id)
                if ref is None or hit.score < self._min_score:
                    continue
                picked.append(replace(ref, score=round(float(hit.score), 6)))
                if len(picked) == size:
                    break
            out["hits"] = len(picked)
        return tuple(picked)


__all__ = ["ATLAS_NAMESPACE", "ATLAS_SOURCE_ID", "MAX_TECHNIQUES", "AtlasService"]
