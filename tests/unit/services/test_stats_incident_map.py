"""StatsService, IncidentMapService, risk levels and incident totals."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import OperationTimeoutError, VectorStoreError
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.models import SearchFilters
from risk_radar.services.incident_map import (
    MAP_COLUMNS,
    IncidentMapService,
    domain_number,
    normalize,
)
from risk_radar.services.incidents import IncidentService
from risk_radar.services.models import RankedRisk, risk_level
from risk_radar.services.stats import StatsService
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import VectorPoint
from risk_radar.vector.qdrant_store import QdrantVectorStore


class _Registry:
    """Model-registry fake returning a fixed active version."""

    def active_version(self) -> str | None:
        """Return the fixed version."""
        return "m1"


class _CountingStore:
    """Vector-store wrapper that counts scrolls and can delay or fail them."""

    def __init__(self, inner: QdrantVectorStore, *, delay: float = 0.0, fail: bool = False):
        """Wrap a real store."""
        self.inner = inner
        self.delay = delay
        self.fail = fail
        self.calls = 0
        self._lock = threading.Lock()

    def active_points(self, *, batch_size: int = 512) -> list[VectorPoint]:
        """Count, optionally wait or fail, then delegate."""
        with self._lock:
            self.calls += 1
        if self.fail:
            raise VectorStoreError("qdrant down")
        time.sleep(self.delay)
        return self.inner.active_points(batch_size=batch_size)


@pytest.fixture
def pool() -> Iterator[ThreadPoolExecutor]:
    """Return a one-thread executor shut down after the test."""
    executor = ThreadPoolExecutor(max_workers=1)
    yield executor
    executor.shutdown(wait=True)


def test_risk_level_thresholds() -> None:
    """Scores map to high >= 0.25, elevated >= 0.12, otherwise low (boundaries inclusive)."""
    assert [risk_level(s) for s in (0.25, 0.2499, 0.12, 0.1199, 0.0, 1.0)] == [
        "high",
        "elevated",
        "elevated",
        "low",
        "low",
        "high",
    ]


def test_ranked_risk_serializes_level() -> None:
    """The level is part of the JSON dump and survives a round trip of stored results."""
    risk = RankedRisk(domain="d", score=0.3, classifier_probability=None, neighbour_share=0.3)
    dumped = risk.model_dump(mode="json")
    assert dumped["level"] == "high"
    assert RankedRisk.model_validate(dumped).level == "high"


def test_stats_overview_counts_and_cache(
    db: Database, cache: CacheService, versions: DataVersionProvider
) -> None:
    """The overview reports active counts and versions and is computed once per version."""
    service = StatsService(
        db,
        cache,
        versions,
        _Registry(),
        snapshot_id="20261123100712",
        snapshot_date=date(2026, 11, 23),
    )
    first = service.overview()
    with UnitOfWork(db) as uow:
        expected = uow.incidents.count_active()
    assert first.incidents == expected > 0
    assert 0 < first.labeled_incidents <= first.incidents
    assert first.reports > 0
    assert first.model_version == "m1"
    assert first.data_version == versions.current()
    assert service.overview() is first


def test_incident_total_matches_filters(
    db: Database, cache: CacheService, versions: DataVersionProvider
) -> None:
    """`total` counts every page of the same filters, not just the returned page."""
    service = IncidentService(db, cache, versions)
    everything = service.search(limit=1)
    assert everything.extra["total"] > 1
    assert len(everything.items) == 1
    filters = SearchFilters(year_from=2018, year_to=2018)
    page = service.search(filters=filters, limit=100)
    assert page.extra["total"] == len(page.items)
    assert all(item.year == 2018 for item in page.items)
    empty = service.search(filters=SearchFilters(year_from=1950, year_to=1951), limit=5)
    assert empty.extra["total"] == 0


def test_domain_number_and_normalize() -> None:
    """Labels map to their leading digit (0 if none); coordinates scale to 0..1."""
    assert domain_number("7. AI system safety") == 7
    assert domain_number(None) == 0
    assert domain_number("unlabeled") == 0
    out = normalize(np.array([[0.0, 5.0], [10.0, 5.0], [5.0, 5.0]]))
    assert out[:, 0].tolist() == [0.0, 1.0, 0.5]
    assert out[:, 1].tolist() == [0.5, 0.5, 0.5]


def test_incident_map_shape_and_cache(
    store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
    pool: ThreadPoolExecutor,
) -> None:
    """Rows cover every active point with x/y in 0..1; the second call is a cache hit."""
    counting = _CountingStore(store)
    service = IncidentMapService(counting, cache, versions, pool, wait_seconds=30)
    result = service.get()
    assert result.columns == MAP_COLUMNS
    assert [r[0] for r in result.rows] == sorted(p.point_id for p in store.active_points())
    for _id, x, y, domain, _year, title in result.rows:
        assert 0.0 <= x <= 1.0
        assert 0.0 <= y <= 1.0
        assert 0 <= domain <= 7
        assert isinstance(title, str)
    assert result.data_version == versions.current()
    assert service.get() is result
    assert counting.calls == 1


def test_incident_map_single_flight(
    store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """Concurrent first calls compute the map exactly once."""
    counting = _CountingStore(store, delay=0.3)
    with ThreadPoolExecutor(max_workers=4) as workers:
        service = IncidentMapService(counting, cache, versions, workers, wait_seconds=30)
        with ThreadPoolExecutor(max_workers=4) as callers:
            results = list(callers.map(lambda _: service.get(), range(4)))
    assert counting.calls == 1
    assert all(r is results[0] for r in results)


def test_incident_map_timeout_keeps_building(
    store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
    pool: ThreadPoolExecutor,
) -> None:
    """A caller that stops waiting gets OperationTimeoutError; the build finishes for later."""
    counting = _CountingStore(store, delay=0.5)
    service = IncidentMapService(counting, cache, versions, pool, wait_seconds=0.05)
    with pytest.raises(OperationTimeoutError):
        service.get()
    time.sleep(1.5)
    assert service.get().rows
    assert counting.calls == 1


def test_incident_map_store_down(
    store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
    pool: ThreadPoolExecutor,
) -> None:
    """A vector-store failure propagates and nothing is cached."""
    counting = _CountingStore(store, fail=True)
    service = IncidentMapService(counting, cache, versions, pool, wait_seconds=5)
    with pytest.raises(VectorStoreError):
        service.get()
    counting.fail = False
    assert service.get().rows


def test_active_points_hide_soft_deleted(store: QdrantVectorStore) -> None:
    """Soft-deleted points are not returned; vectors and payloads are, ordered by id."""
    before = store.active_points(batch_size=2)
    victim = before[0].point_id
    store.mark_deleted([victim])
    after = store.active_points(batch_size=2)
    assert [p.point_id for p in after] == [p.point_id for p in before[1:]]
    assert len(after[0].vector) == len(before[1].vector) > 0
    assert after[0].payload["title"]
