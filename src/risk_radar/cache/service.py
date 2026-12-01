"""Namespaced, versioned cache facade with single-flight loading on top of a CacheBackend."""

from __future__ import annotations

import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, TypeVar

from risk_radar.cache.backend import CacheBackend, CacheStats
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.core.resilience import KeyedLock

T = TypeVar("T")

_logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class NamespaceStats:
    """Hit/miss counters for one cache namespace."""

    namespace: str
    hits: int
    misses: int
    loads: int


class CacheService:
    """Cache facade: `namespace:generation:version:hash(params)` keys and single-flight loads.

    Values are shared between threads and must be treated as read-only by callers.
    """

    def __init__(
        self,
        backend: CacheBackend,
        *,
        default_ttl: timedelta,
        lock_timeout_seconds: float | None = 120.0,
    ) -> None:
        """Wrap `backend`; `default_ttl` applies when a call does not pass its own ttl."""
        self._backend = backend
        self._default_ttl = default_ttl
        self._lock_timeout = lock_timeout_seconds
        self._locks = KeyedLock()
        self._meta_lock = threading.Lock()
        self._generations: dict[str, int] = defaultdict(int)
        self._counters: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])

    def build_key(self, namespace: str, params: Any, *, version: str = "") -> str:
        """Return the backend key for a namespace, its current generation and the params."""
        if not namespace or ":" in namespace:
            raise ValueError("namespace must be non-empty and must not contain ':'")
        with self._meta_lock:
            generation = self._generations[namespace]
        return f"{namespace}:g{generation}:v{version}:{fingerprint(params)}"

    def _count(self, namespace: str, index: int) -> None:
        """Increment hit (0), miss (1) or load (2) counter for a namespace."""
        with self._meta_lock:
            self._counters[namespace][index] += 1

    def get(self, namespace: str, params: Any, *, version: str = "") -> tuple[Any, bool]:
        """Return (value, found) for the namespaced params."""
        value, found = self._backend.get(self.build_key(namespace, params, version=version))
        self._count(namespace, 0 if found else 1)
        return value, found

    def set(
        self,
        namespace: str,
        params: Any,
        value: Any,
        *,
        version: str = "",
        ttl: timedelta | None = None,
    ) -> None:
        """Store a value under the namespaced params."""
        key = self.build_key(namespace, params, version=version)
        self._backend.set(key, value, ttl or self._default_ttl)

    def get_or_compute(
        self,
        namespace: str,
        params: Any,
        loader: Callable[[], T],
        *,
        version: str = "",
        ttl: timedelta | None = None,
        cache_none: bool = False,
    ) -> T:
        """Return the cached value or compute it exactly once even under concurrent misses."""
        key = self.build_key(namespace, params, version=version)
        value, found = self._backend.get(key)
        if found:
            self._count(namespace, 0)
            _logger.debug("cache hit", extra=kv(namespace=namespace))
            return value
        with self._locks.hold(key, timeout_seconds=self._lock_timeout):
            value, found = self._backend.get(key)
            if found:
                self._count(namespace, 0)
                return value
            self._count(namespace, 1)
            _logger.debug("cache miss, loading", extra=kv(namespace=namespace))
            value = loader()
            self._count(namespace, 2)
            if value is not None or cache_none:
                self._backend.set(key, value, ttl or self._default_ttl)
            return value

    def invalidate_namespace(self, namespace: str) -> None:
        """Invalidate every entry of a namespace in O(1) by bumping its generation."""
        with self._meta_lock:
            self._generations[namespace] += 1
        _logger.info("cache namespace invalidated", extra=kv(namespace=namespace))

    def namespace_stats(self) -> list[NamespaceStats]:
        """Return per-namespace hit/miss/load counters."""
        with self._meta_lock:
            return [
                NamespaceStats(namespace=ns, hits=c[0], misses=c[1], loads=c[2])
                for ns, c in sorted(self._counters.items())
            ]

    def stats(self) -> CacheStats:
        """Return backend-level statistics."""
        return self._backend.stats()

    def clear(self) -> None:
        """Drop every cached entry."""
        self._backend.clear()

    def close(self) -> None:
        """Release backend resources."""
        self._backend.close()
