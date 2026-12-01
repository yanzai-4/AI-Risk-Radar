"""Cache backend abstraction and its theine (Caffeine-style W-TinyLFU) implementation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Protocol

from theine import Cache as TheineCache


@dataclass(frozen=True, slots=True)
class CacheStats:
    """Point-in-time cache statistics."""

    requests: int
    hits: int
    size: int
    capacity: int

    @property
    def hit_rate(self) -> float:
        """Return hits / requests (0.0 when there were no requests)."""
        return self.hits / self.requests if self.requests else 0.0


class CacheBackend(Protocol):
    """Minimal thread-safe key/value cache with per-entry time-to-live."""

    def get(self, key: str) -> tuple[Any, bool]:
        """Return (value, found)."""
        ...

    def set(self, key: str, value: Any, ttl: timedelta | None) -> None:
        """Store a value; `ttl=None` means no expiry (eviction still applies)."""
        ...

    def delete(self, key: str) -> None:
        """Remove a key if present."""
        ...

    def clear(self) -> None:
        """Remove every entry."""
        ...

    def stats(self) -> CacheStats:
        """Return current statistics."""
        ...

    def close(self) -> None:
        """Release background resources."""
        ...


class TheineCacheBackend:
    """CacheBackend backed by theine: W-TinyLFU eviction, timer-wheel expiry, thread-safe."""

    def __init__(self, capacity: int) -> None:
        """Create a cache bounded to `capacity` entries."""
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self._capacity = capacity
        self._cache = TheineCache(capacity)

    def get(self, key: str) -> tuple[Any, bool]:
        """Return (value, found)."""
        return self._cache.get(key)

    def set(self, key: str, value: Any, ttl: timedelta | None) -> None:
        """Store a value with an optional time-to-live."""
        self._cache.set(key, value, ttl)

    def delete(self, key: str) -> None:
        """Remove a key if present."""
        self._cache.delete(key)

    def clear(self) -> None:
        """Remove every entry."""
        self._cache.clear()

    def stats(self) -> CacheStats:
        """Return request/hit counters and current size."""
        raw = self._cache.stats()
        return CacheStats(
            requests=raw.request_count,
            hits=raw.hit_count,
            size=len(self._cache),
            capacity=self._capacity,
        )

    def close(self) -> None:
        """Stop theine's expiry machinery for this cache."""
        self._cache.close()


class NullCacheBackend:
    """CacheBackend that stores nothing (disables caching without changing callers)."""

    def __init__(self) -> None:
        """Create the no-op backend."""
        self._requests = 0

    def get(self, key: str) -> tuple[Any, bool]:
        """Always report a miss."""
        self._requests += 1
        return None, False

    def set(self, key: str, value: Any, ttl: timedelta | None) -> None:
        """Discard the value."""

    def delete(self, key: str) -> None:
        """Do nothing."""

    def clear(self) -> None:
        """Do nothing."""

    def stats(self) -> CacheStats:
        """Return zero-hit statistics."""
        return CacheStats(requests=self._requests, hits=0, size=0, capacity=0)

    def close(self) -> None:
        """Do nothing."""
