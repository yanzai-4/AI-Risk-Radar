"""Composition root: lazy thread-safe singletons, overrides, close order and degradation."""

from __future__ import annotations

import logging
import threading
import time
from datetime import date
from typing import Any

import pytest

import risk_radar.container as container_module
from risk_radar.cache.backend import NullCacheBackend
from risk_radar.container import Container, LazyGraphStore, snapshot_date_of
from risk_radar.core.config import Settings
from risk_radar.core.errors import ConfigurationError, GraphStoreError
from risk_radar.services.organizations import OrganizationService


class CountingBackend(NullCacheBackend):
    """Cache backend counting constructions and recording close calls."""

    created = 0
    lock = threading.Lock()

    def __init__(self, capacity: int, log: list[str] | None = None) -> None:
        """Count the construction slowly so racing threads overlap."""
        time.sleep(0.05)
        with CountingBackend.lock:
            CountingBackend.created += 1
        self.log = log

    def close(self) -> None:
        """Record the close."""
        if self.log is not None:
            self.log.append("cache")


@pytest.fixture
def counting(monkeypatch: pytest.MonkeyPatch) -> type[CountingBackend]:
    """Replace the cache backend with the counting one."""
    CountingBackend.created = 0
    monkeypatch.setattr(container_module, "TheineCacheBackend", CountingBackend)
    return CountingBackend


def test_nothing_is_created_eagerly(settings: Settings, counting: type[CountingBackend]) -> None:
    """Constructing the container creates no component."""
    Container(settings).close()
    assert counting.created == 0


def test_lazy_singleton_created_once_under_16_threads(
    settings: Settings, counting: type[CountingBackend]
) -> None:
    """Concurrent first access creates exactly one instance shared by every thread."""
    container = Container(settings)
    barrier = threading.Barrier(16)
    results: list[Any] = []
    lock = threading.Lock()

    def access() -> None:
        """Wait for all threads, then read the cache component."""
        barrier.wait()
        value = container.cache
        with lock:
            results.append(value)

    threads = [threading.Thread(target=access) for _ in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    container.close()
    assert counting.created == 1
    assert len(results) == 16
    assert all(r is results[0] for r in results)


def test_override_before_use(settings: Settings) -> None:
    """An override replaces the component and is not closed by the container."""
    container = Container(settings)
    fake = object()
    container.override(report_exporter=fake)
    assert container.report_exporter is fake
    container.close()


def test_override_after_use_or_unknown_raises(settings: Settings) -> None:
    """Overriding a created component or an unknown name raises ConfigurationError."""
    container = Container(settings)
    _ = container.checklists
    with pytest.raises(ConfigurationError, match="already created"):
        container.override(checklists=object())
    with pytest.raises(ConfigurationError, match="unknown component"):
        container.override(not_a_component=object())
    with pytest.raises(ConfigurationError, match="unknown component"):
        container.override(settings=object())
    container.close()


class _Closable:
    """Component recording its close and optionally failing."""

    def __init__(self, name: str, log: list[str], fail: bool = False) -> None:
        """Remember the name, the shared log and whether to fail."""
        self.name = name
        self.log = log
        self.fail = fail

    def close(self) -> None:
        """Record and optionally raise."""
        self.log.append(self.name)
        if self.fail:
            raise RuntimeError(f"{self.name} close failed")

    def dispose(self) -> None:
        """Database-style close."""
        self.close()


def test_close_reverse_order_and_resilient(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Close runs in reverse creation order; a failing step does not skip the others."""
    log: list[str] = []
    monkeypatch.setattr(
        container_module, "TheineCacheBackend", lambda capacity: CountingBackend(capacity, log)
    )

    class FakeDatabase:
        """Database factory returning a recording stand-in."""

        @staticmethod
        def from_settings(*args: Any, **kwargs: Any) -> _Closable:
            """Return the recording database."""
            return _Closable("db", log)

    monkeypatch.setattr(container_module, "Database", FakeDatabase)
    monkeypatch.setattr(
        container_module, "build_qdrant_client", lambda s: _Closable("qdrant", log, fail=True)
    )
    container = Container(settings)
    _ = container.cache
    _ = container.db
    _ = container.qdrant_client
    with caplog.at_level(logging.WARNING, logger="risk_radar"):
        container.close()
    assert log == ["qdrant", "db", "cache"]
    assert any("closing component failed" in r.getMessage() for r in caplog.records)
    container.close()
    assert log == ["qdrant", "db", "cache"]
    with pytest.raises(ConfigurationError, match="closed"):
        _ = container.checklists


def test_graph_outage_does_not_block_services(settings: Settings) -> None:
    """With Neo4j unreachable, services are built and readiness reports the graph error."""
    neo4j = settings.neo4j.model_copy(
        update={"uri": "bolt://127.0.0.1:1", "connection_timeout_seconds": 1.0}
    )
    container = Container(settings.model_copy(update={"neo4j": neo4j}))
    container.db.create_schema()
    assert isinstance(container.graph_store, LazyGraphStore)
    assert isinstance(container.organizations, OrganizationService)
    with pytest.raises(GraphStoreError):
        container.graph_store.health()
    report = container.readiness()
    container.close()
    assert report.checks["neo4j"] == "error: graph_store_error"
    assert report.checks["mysql"] == "ok"
    assert report.checks["qdrant"] == "ok"
    assert report.checks["llm"] == "disabled"
    assert report.ready


def test_notify_data_changed_invalidates_data_namespaces(settings: Settings) -> None:
    """Data changes drop cached entries of data-dependent namespaces only."""
    container = Container(settings)
    container.db.create_schema()
    container.cache.set("similar", {"q": 1}, "cached")
    container.cache.set("embed_query", {"q": 1}, "kept")
    container.notify_data_changed()
    assert container.cache.get("similar", {"q": 1}) == (None, False)
    assert container.cache.get("embed_query", {"q": 1}) == ("kept", True)
    container.close()


def test_snapshot_date(settings: Settings) -> None:
    """The analytics snapshot date comes from the snapshot id prefix."""
    assert snapshot_date_of("20261123100712") == date(2026, 11, 23)
    container = Container(settings)
    assert container.snapshot_date == date(2026, 11, 23)
    container.close()
