"""Mitigation recommendations: per-domain vector search over the MIT mitigation collection."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import MitigationRef, Page, SearchFilters
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.mitigations.schema import DEPLOYER_ACTORS
from risk_radar.services.search import normalize_text
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import Embedder, VectorStore

_logger = get_logger(__name__)

MITIGATION_NAMESPACE = "mitigations"
OVERFETCH_FACTOR = 4


def validate_domains(risk_domains: Sequence[str]) -> tuple[str, ...]:
    """Return the domains without repeats (order kept); raise on unknown labels."""
    unknown = [d for d in risk_domains if d not in MIT_RISK_DOMAINS]
    if unknown:
        raise InputValidationError("unknown risk domain", details={"risk_domains": unknown})
    return tuple(dict.fromkeys(risk_domains))


class MitigationService:
    """Recommends and lists cited mitigations from the MIT AI Risk Mitigation Repository."""

    def __init__(
        self,
        db: Database,
        embedder: Embedder,
        store: VectorStore,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        per_domain: int,
        max_k: int,
    ) -> None:
        """Wire the database, embedder, mitigation vector store and cache with limits."""
        if not 1 <= per_domain <= max_k:
            raise InputValidationError(
                "per_domain out of range", details={"per_domain": per_domain, "maximum": max_k}
            )
        self._db = db
        self._embedder = embedder
        self._store = store
        self._cache = cache
        self._versions = versions
        self._per_domain = per_domain
        self._max_k = max_k

    @property
    def per_domain(self) -> int:
        """Return the default number of mitigations per domain."""
        return self._per_domain

    def recommend(
        self,
        text: str,
        risk_domains: Sequence[str],
        *,
        actors: Sequence[str] = DEPLOYER_ACTORS,
        per_domain: int | None = None,
    ) -> dict[str, list[MitigationRef]]:
        """Return the mitigations most similar to `text` for each domain (order preserved)."""
        domains = validate_domains(risk_domains)
        found = self._cached(text, domains, actors, per_domain)
        return {str(domain): list(refs) for domain, refs in found}

    def similar(
        self,
        text: str,
        *,
        risk_domain: str | None = None,
        actors: Sequence[str] = DEPLOYER_ACTORS,
        limit: int | None = None,
    ) -> list[MitigationRef]:
        """Return the mitigations most similar to `text`, optionally within one domain."""
        domain = validate_domains((risk_domain,))[0] if risk_domain is not None else None
        found = self._cached(text, (domain,), actors, limit)
        return list(found[0][1])

    def _cached(
        self,
        text: str,
        domains: tuple[str | None, ...],
        actors: Sequence[str],
        size: int | None,
    ) -> tuple[tuple[str | None, tuple[MitigationRef, ...]], ...]:
        """Validate text and size, then return the cached per-domain results (None = any)."""
        normalized = normalize_text(text or "")
        if not normalized:
            raise InputValidationError("text must not be blank")
        size = self._per_domain if size is None else size
        if not 1 <= size <= self._max_k:
            raise InputValidationError(
                "per_domain out of range", details={"per_domain": size, "maximum": self._max_k}
            )
        if not domains:
            return ()
        wanted = tuple(dict.fromkeys(actors))
        params = {"text": normalized, "domains": domains, "actors": wanted, "per_domain": size}
        return self._cache.get_or_compute(
            MITIGATION_NAMESPACE,
            params,
            lambda: self._recommend(normalized, domains, wanted, size),
            version=self._versions.current(),
        )

    def search(
        self,
        *,
        risk_domains: Sequence[str] = (),
        actors: Sequence[str] = (),
        query: str | None = None,
        cursor: int | None = None,
        limit: int = 20,
    ) -> Page[MitigationRef]:
        """Return one keyset page of active mitigations matching the filters."""
        domains = validate_domains(risk_domains)
        text = normalize_text(query) if query else None
        with UnitOfWork(self._db) as uow:
            return uow.mitigations.search(
                risk_domains=domains,
                actors=tuple(actors),
                query=text or None,
                cursor=cursor,
                limit=limit,
            )

    def _recommend(
        self, text: str, domains: tuple[str | None, ...], actors: tuple[str, ...], size: int
    ) -> tuple[tuple[str | None, tuple[MitigationRef, ...]], ...]:
        """Run the uncached per-domain searches and hydrate the hits in one query."""
        with log_duration(_logger, "mitigation recommendation", domains=len(domains)) as out:
            vector = self._embedder.embed_query(text)
            limit = size * OVERFETCH_FACTOR
            hits = {
                d: self._store.search(
                    vector,
                    limit=limit,
                    filters=SearchFilters(risk_domains=() if d is None else (d,)),
                )
                for d in domains
            }
            point_ids = list(dict.fromkeys(h.point_id for found in hits.values() for h in found))
            with UnitOfWork(self._db) as uow:
                refs = uow.mitigations.by_point_ids(point_ids) if point_ids else {}
            stale = [p for p in point_ids if p not in refs]
            if stale:
                _logger.warning(
                    "mitigation index is stale: hits missing in MySQL dropped",
                    extra=kv(point_ids=stale),
                )
            result: list[tuple[str | None, tuple[MitigationRef, ...]]] = []
            for domain in domains:
                picked: list[MitigationRef] = []
                for hit in hits[domain]:
                    ref = refs.get(hit.point_id)
                    if ref is None or (actors and ref.actor not in actors):
                        continue
                    picked.append(_with_score(ref, hit.score))
                    if len(picked) == size:
                        break
                result.append((domain, tuple(picked)))
            out["hits"] = sum(len(r) for _, r in result)
        return tuple(result)


def _with_score(ref: MitigationRef, score: float) -> MitigationRef:
    """Return a copy of `ref` carrying the vector similarity score."""
    return replace(ref, score=round(float(score), 6))


__all__ = ["MITIGATION_NAMESPACE", "MitigationService", "validate_domains"]
