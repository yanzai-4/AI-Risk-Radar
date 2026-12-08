"""Current data version for cache keys, cached briefly so every request does not hit MySQL."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable

from risk_radar.core.logging import get_logger, kv
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork

_logger = get_logger(__name__)


class DataVersionProvider:
    """Returns `IngestionRunRepository.cache_version()` cached for `ttl_seconds` (thread-safe)."""

    def __init__(
        self,
        db: Database,
        *,
        ttl_seconds: float = 30,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Bind to a database; `monotonic` is injectable for tests."""
        if ttl_seconds < 0:
            raise ValueError("ttl_seconds must be >= 0")
        self._db = db
        self._ttl = ttl_seconds
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._value: str | None = None
        self._expires_at = 0.0

    def current(self) -> str:
        """Return the data version, reloading it once the TTL has expired."""
        with self._lock:
            now = self._monotonic()
            if self._value is not None and now < self._expires_at:
                return self._value
            with UnitOfWork(self._db) as uow:
                value = uow.runs.cache_version()
            if value != self._value:
                _logger.debug("data version loaded", extra=kv(data_version=value))
            self._value = value
            self._expires_at = now + self._ttl
            return value

    def invalidate(self) -> None:
        """Forget the cached version so the next call reloads it."""
        with self._lock:
            self._value = None
            self._expires_at = 0.0
