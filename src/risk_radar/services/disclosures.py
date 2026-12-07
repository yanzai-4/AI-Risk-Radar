"""Vendor disclosures: filtered keyset listing, totals, semantic search and statistics."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.repositories.disclosures import DisclosureRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import (
    DISCLOSURE_KINDS,
    VENDORS,
    DisclosureHit,
    DisclosureRef,
    DisclosureStats,
)
from risk_radar.domain.models import Page
from risk_radar.services.mitigations import validate_domains
from risk_radar.services.search import normalize_text
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import Embedder, VectorStore

_logger = get_logger(__name__)

DISCLOSURE_NAMESPACE = "disclosures"
#: Largest number of similar disclosures one call may return (same bound as the settings).
MAX_SIMILAR = 20
_CURSOR = re.compile(r"^(\d{4}-\d{2}-\d{2}):(\d+)$")


def disclosure_source_ids(vendors: Iterable[str]) -> tuple[str, ...]:
    """Return the registry ids of the given vendors' disclosures in canonical vendor order."""
    present = set(vendors)
    return tuple(f"disclosures_{v}" for v in VENDORS if v in present)


def _known(name: str, values: Sequence[str], allowed: tuple[str, ...]) -> tuple[str, ...]:
    """Return the values without repeats (order kept); raise on values outside `allowed`."""
    unknown = [v for v in values if v not in allowed]
    if unknown:
        raise InputValidationError(
            f"unknown {name}", details={name: unknown, "allowed": list(allowed)}
        )
    return tuple(dict.fromkeys(values))


def _check_cursor(cursor: str) -> None:
    """Raise InputValidationError unless the cursor is '<YYYY-MM-DD>:<id>'."""
    match = _CURSOR.match(cursor)
    if match is None:
        raise InputValidationError("invalid cursor", details={"cursor": cursor})
    try:
        date.fromisoformat(match.group(1))
    except ValueError as exc:
        raise InputValidationError("invalid cursor", details={"cursor": cursor}) from exc


@dataclass(frozen=True, slots=True)
class DisclosureFilters:
    """Validated filters of a disclosure listing (empty tuple = no filter)."""

    vendors: tuple[str, ...] = ()
    kinds: tuple[str, ...] = ()
    risk_domains: tuple[str, ...] = ()
    query: str | None = None


class DisclosureService:
    """Lists, searches and summarises curated vendor disclosures (never used for scoring)."""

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
        """Wire the database, embedder, disclosure collection and cache with search limits."""
        if not 1 <= top_k <= MAX_SIMILAR:
            raise InputValidationError(
                "top_k out of range", details={"top_k": top_k, "maximum": MAX_SIMILAR}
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
        """Return the default number of similar disclosures."""
        return self._top_k

    def filters(
        self,
        *,
        vendors: Sequence[str] = (),
        kinds: Sequence[str] = (),
        risk_domains: Sequence[str] = (),
        query: str | None = None,
    ) -> DisclosureFilters:
        """Validate and normalise listing filters."""
        text = normalize_text(query) if query else ""
        return DisclosureFilters(
            vendors=_known("vendors", vendors, VENDORS),
            kinds=_known("kinds", kinds, DISCLOSURE_KINDS),
            risk_domains=validate_domains(risk_domains),
            query=text or None,
        )

    def search(
        self, filters: DisclosureFilters, *, cursor: str | None = None, limit: int = 20
    ) -> Page[DisclosureRef]:
        """Return one keyset page, newest publication first."""
        if cursor is not None:
            _check_cursor(cursor)
        if limit < 1:
            raise InputValidationError("limit must be >= 1", details={"limit": limit})
        with UnitOfWork(self._db) as uow:
            return uow.repo(DisclosureRepository).search(
                vendors=filters.vendors,
                kinds=filters.kinds,
                risk_domains=filters.risk_domains,
                query=filters.query,
                cursor=cursor,
                limit=limit,
            )

    def count(self, filters: DisclosureFilters) -> int:
        """Return how many active disclosures match the filters (cached)."""

        def load() -> int:
            """Count in the database."""
            with UnitOfWork(self._db) as uow:
                return uow.repo(DisclosureRepository).count(
                    vendors=filters.vendors,
                    kinds=filters.kinds,
                    risk_domains=filters.risk_domains,
                    query=filters.query,
                )

        return self._cache.get_or_compute(
            DISCLOSURE_NAMESPACE,
            {"op": "count", "filters": filters},
            load,
            version=self._versions.current(),
        )

    def similar(self, text: str, k: int | None = None) -> tuple[DisclosureHit, ...]:
        """Return up to `k` disclosures most similar to `text` above the threshold, best first."""
        normalized = normalize_text(text or "")
        if not normalized:
            raise InputValidationError("text must not be blank")
        size = self._top_k if k is None else k
        if not 1 <= size <= MAX_SIMILAR:
            raise InputValidationError(
                "k out of range", details={"k": size, "maximum": MAX_SIMILAR}
            )
        return self._cache.get_or_compute(
            DISCLOSURE_NAMESPACE,
            {"op": "similar", "text": normalized, "k": size, "min_score": self._min_score},
            lambda: self._similar(normalized, size),
            version=self._versions.current(),
        )

    def stats(self) -> DisclosureStats:
        """Return counts by vendor category and MIT domain, disclosure lags and totals (cached)."""

        def load() -> DisclosureStats:
            """Aggregate in the database."""
            with UnitOfWork(self._db) as uow:
                return uow.repo(DisclosureRepository).stats()

        return self._cache.get_or_compute(
            DISCLOSURE_NAMESPACE, {"op": "stats"}, load, version=self._versions.current()
        )

    def _similar(self, text: str, size: int) -> tuple[DisclosureHit, ...]:
        """Run the uncached vector search and hydrate the hits in one query."""
        with log_duration(_logger, "disclosure similarity", k=size) as out:
            hits = self._store.search(self._embedder.embed_query(text), limit=size)
            ids = [h.point_id for h in hits]
            with UnitOfWork(self._db) as uow:
                refs = uow.repo(DisclosureRepository).by_point_ids(ids) if ids else {}
            stale = [p for p in ids if p not in refs]
            if stale:
                _logger.warning(
                    "disclosure index is stale: hits missing in MySQL dropped",
                    extra=kv(point_ids=stale),
                )
            result = tuple(
                DisclosureHit(disclosure=refs[h.point_id], score=round(float(h.score), 6))
                for h in hits
                if h.point_id in refs and h.score >= self._min_score
            )
            out["hits"] = len(result)
        return result


__all__ = [
    "DISCLOSURE_NAMESPACE",
    "MAX_SIMILAR",
    "DisclosureFilters",
    "DisclosureService",
    "disclosure_source_ids",
]
