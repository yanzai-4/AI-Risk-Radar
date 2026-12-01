"""Tests for CacheService on the theine backend: single-flight, invalidation, TTL, versions."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from datetime import timedelta

import pytest

from risk_radar.cache import CacheService, NullCacheBackend, TheineCacheBackend


@pytest.fixture
def cache() -> Iterator[CacheService]:
    """Return a small theine-backed cache service."""
    service = CacheService(TheineCacheBackend(1000), default_ttl=timedelta(minutes=5))
    yield service
    service.close()


def test_single_flight_runs_loader_once_under_contention(cache: CacheService) -> None:
    """Sixteen concurrent misses on one key execute the loader exactly once."""
    calls = {"n": 0}
    guard = threading.Lock()
    start = threading.Barrier(16)
    results: list[int] = []

    def loader() -> int:
        with guard:
            calls["n"] += 1
        time.sleep(0.05)
        return 7

    def worker() -> None:
        start.wait()
        results.append(cache.get_or_compute("ns", {"q": 1}, loader))

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls["n"] == 1
    assert results == [7] * 16


def test_invalidate_namespace_forces_reload(cache: CacheService) -> None:
    """Bumping a namespace generation makes old entries unreachable."""
    values = iter([1, 2])
    assert cache.get_or_compute("ns", "k", lambda: next(values)) == 1
    assert cache.get_or_compute("ns", "k", lambda: next(values)) == 1
    cache.invalidate_namespace("ns")
    assert cache.get_or_compute("ns", "k", lambda: next(values)) == 2


def test_version_separates_entries(cache: CacheService) -> None:
    """The same params under different data versions are different entries."""
    cache.set("ns", "k", "old", version="v1")
    assert cache.get("ns", "k", version="v1") == ("old", True)
    assert cache.get("ns", "k", version="v2") == (None, False)


def test_ttl_expiry(cache: CacheService) -> None:
    """Entries disappear after their time-to-live."""
    cache.set("ns", "k", "v", ttl=timedelta(milliseconds=200))
    time.sleep(1.5)
    assert cache.get("ns", "k")[1] is False


def test_none_is_not_cached_by_default(cache: CacheService) -> None:
    """A None result is recomputed next time unless cache_none=True."""
    calls = {"n": 0}

    def loader() -> None:
        calls["n"] += 1

    cache.get_or_compute("ns", "k", loader)
    cache.get_or_compute("ns", "k", loader)
    assert calls["n"] == 2
    cache.get_or_compute("ns", "k2", loader, cache_none=True)
    cache.get_or_compute("ns", "k2", loader, cache_none=True)
    assert calls["n"] == 3


def test_loader_errors_are_not_cached(cache: CacheService) -> None:
    """A failing loader propagates and the next call retries."""
    with pytest.raises(RuntimeError):
        cache.get_or_compute("ns", "k", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert cache.get_or_compute("ns", "k", lambda: 5) == 5


def test_namespace_must_not_contain_separator(cache: CacheService) -> None:
    """Namespaces are key prefixes and must not contain ':'."""
    with pytest.raises(ValueError, match="namespace"):
        cache.build_key("a:b", {})


def test_namespace_stats_count_hits_misses_loads(cache: CacheService) -> None:
    """Per-namespace counters reflect cache behaviour."""
    cache.get_or_compute("stats", 1, lambda: "x")
    cache.get_or_compute("stats", 1, lambda: "x")
    (stats,) = [s for s in cache.namespace_stats() if s.namespace == "stats"]
    assert (stats.hits, stats.misses, stats.loads) == (1, 1, 1)


def test_null_backend_never_hits() -> None:
    """NullCacheBackend disables caching while keeping the API."""
    service = CacheService(NullCacheBackend(), default_ttl=timedelta(seconds=1))
    calls = {"n": 0}
    for _ in range(3):
        service.get_or_compute("ns", "k", lambda: calls.__setitem__("n", calls["n"] + 1) or 1)
    assert calls["n"] == 3
