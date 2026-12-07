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
from risk_radar.external.base import pinned_files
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


class _Clock:
    """Manually advanced monotonic clock."""

    def __init__(self) -> None:
        """Start at zero."""
        self.now = 0.0

    def __call__(self) -> float:
        """Return the current time."""
        return self.now


class _Model:
    """Minimal RiskModel stand-in carrying a version."""

    def __init__(self, version: str) -> None:
        """Remember the version."""
        self.version = version


class _Registry:
    """Model registry whose active version can be changed by "another process"."""

    def __init__(self, version: str | None) -> None:
        """Start with an active version."""
        self.version = version
        self.version_checks = 0

    def active_version(self) -> str | None:
        """Return the active version, counting the query."""
        self.version_checks += 1
        return self.version

    def load_active(self) -> _Model | None:
        """Load the active model."""
        return None if self.version is None else _Model(self.version)


def test_model_provider_follows_activation_in_other_process(settings: Settings) -> None:
    """A newly activated model is picked up after the check interval, and /ready reports it."""
    from risk_radar.container import RefreshingModelProvider
    from risk_radar.ml.registry import ActiveModelHolder

    clock = _Clock()
    registry = _Registry("v1")
    holder = ActiveModelHolder(_Model("v1"))  # type: ignore[arg-type]
    provider = RefreshingModelProvider(
        holder,
        registry,  # type: ignore[arg-type]
        interval_seconds=30,
        monotonic=clock,
    )
    assert provider.current().version == "v1"  # type: ignore[union-attr]
    registry.version = "v2"
    clock.now = 10
    assert provider.current().version == "v1"  # type: ignore[union-attr]
    assert registry.version_checks == 1
    clock.now = 31
    assert provider.current().version == "v2"  # type: ignore[union-attr]
    container = Container(settings)
    container.db.create_schema()
    container.override(model_provider=provider)
    registry.version = "v3"
    clock.now = 70
    assert container.readiness().active_model_version == "v3"
    container.close()


def test_slow_component_does_not_block_others(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A component stuck in its factory does not serialise creation of other components."""
    entered, release = threading.Event(), threading.Event()

    def slow_driver(neo4j_settings: Any) -> _Closable:
        """Block like a slow Neo4j connect."""
        entered.set()
        release.wait(5)
        return _Closable("neo4j", [])

    monkeypatch.setattr(container_module, "build_neo4j_driver", slow_driver)
    container = Container(settings)
    worker = threading.Thread(target=lambda: container.neo4j_driver)
    worker.start()
    assert entered.wait(5)
    start = time.perf_counter()
    _ = container.checklists
    elapsed = time.perf_counter() - start
    release.set()
    worker.join()
    container.close()
    assert elapsed < 1.0


def test_failed_creation_is_not_cached(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """A factory failure is retried on the next access."""
    calls: list[int] = []

    def flaky(neo4j_settings: Any) -> _Closable:
        """Fail the first time."""
        calls.append(1)
        if len(calls) == 1:
            raise GraphStoreError("down")
        return _Closable("neo4j", [])

    monkeypatch.setattr(container_module, "build_neo4j_driver", flaky)
    container = Container(settings)
    with pytest.raises(GraphStoreError):
        _ = container.neo4j_driver
    assert isinstance(container.neo4j_driver, _Closable)
    container.close()


def test_lazy_graph_store_backoff_and_config_errors() -> None:
    """Connect failures fail fast during the backoff; ConfigurationError becomes GraphStoreError."""
    clock = _Clock()
    calls: list[int] = []

    def resolve() -> Any:
        """Fail with a configuration (auth) error."""
        calls.append(1)
        raise ConfigurationError("neo4j authentication failed")

    store = LazyGraphStore(resolve, backoff_seconds=15, monotonic=clock)
    with pytest.raises(GraphStoreError) as first:
        store.health()
    assert isinstance(first.value.__cause__, ConfigurationError)
    clock.now = 10
    with pytest.raises(GraphStoreError, match="recent connection failure"):
        store.related_incidents(1)
    assert len(calls) == 1
    clock.now = 16
    with pytest.raises(GraphStoreError):
        store.health()
    assert len(calls) == 2


def test_pipeline_has_all_stages_in_order(settings: Settings) -> None:
    """The pipeline runs the 8 existing stages, then the 10 M8 stages in the planned order."""
    container = Container(settings)
    try:
        container.db.create_schema()
        names = list(container.pipeline.stage_names)
    finally:
        container.close()
    assert names[8:] == [
        "load_incident_links",
        "load_incident_ratings",
        "load_onet",
        "index_onet",
        "load_usage",
        "load_benchmarks",
        "load_atlas",
        "index_atlas",
        "load_disclosures",
        "index_disclosures",
    ]


def test_mitigations_wiring(settings: Settings) -> None:
    """Mitigation stages run after predict_risks; its store and cache are wired separately."""
    container = Container(settings)
    container.db.create_schema()
    assert container.pipeline.stage_names[5:8] == (
        "predict_risks",
        "load_mitigations",
        "index_mitigations",
    )
    store = container.mitigation_vector_store
    assert store.collection_name.startswith(settings.mitigation.collection_prefix)
    assert store.collection_name != container.vector_store.collection_name
    assert container.mitigation_service.per_domain == settings.mitigation.per_domain
    container.cache.set("mitigations", {"q": 1}, "cached")
    container.notify_data_changed()
    assert container.cache.get("mitigations", {"q": 1}) == (None, False)
    container.close()


def test_external_components_are_wired(settings: Settings) -> None:
    """M8 shared components exist and use their own collections and raw directory."""
    container = Container(settings)
    try:
        downloader = container.external_downloader
        assert downloader.path_of(pinned_files(settings.external)["onet"]).parent == (
            settings.paths.raw_dir / "external"
        )
        assert container.source_catalog.get("onet").category == "usage"
        vendors = {"openai", "anthropic", "google", "microsoft", "meta"}
        assert set(container.curated.disclosures) == vendors
        names = {
            container.onet_vector_store.collection_name,
            container.atlas_vector_store.collection_name,
            container.disclosure_vector_store.collection_name,
            container.mitigation_vector_store.collection_name,
        }
        assert len(names) == 4
        assert container.disclosure_vector_store.collection_name.startswith("disclosures__")
    finally:
        container.close()


def test_external_services_are_wired(settings: Settings) -> None:
    """M8 services exist, use their own collections and their caches are data namespaces."""
    from risk_radar.container import DATA_NAMESPACES
    from risk_radar.services.atlas import ATLAS_NAMESPACE, AtlasService
    from risk_radar.services.benchmarks import BENCHMARK_NAMESPACE, BenchmarkService
    from risk_radar.services.disclosures import DISCLOSURE_NAMESPACE, DisclosureService
    from risk_radar.services.usage import USAGE_NAMESPACE, UsageService
    from risk_radar.services.work_activities import WORK_ACTIVITY_NAMESPACE

    container = Container(settings)
    try:
        container.db.create_schema()
        assert isinstance(container.usage_service, UsageService)
        assert isinstance(container.disclosure_service, DisclosureService)
        assert isinstance(container.atlas_service, AtlasService)
        assert isinstance(container.benchmark_service, BenchmarkService)
        assert container.disclosure_service.top_k == settings.external.disclosure_top_k
        assert container.atlas_service.top_k == settings.external.atlas_top_k
        assessments = container.assessments
        assert assessments._usage is container.usage_service
        assert assessments._disclosures is container.disclosure_service
        assert assessments._sources is container.source_catalog
        assert container.report_exporter._sources is container.source_catalog
        tools = container.chat_service._agent._registry.names
        assert {"ai_usage", "vendor_disclosures", "atlas_techniques", "company_benchmarks"} <= set(
            tools
        )
    finally:
        container.close()
    assert {
        WORK_ACTIVITY_NAMESPACE,
        USAGE_NAMESPACE,
        DISCLOSURE_NAMESPACE,
        ATLAS_NAMESPACE,
        BENCHMARK_NAMESPACE,
    } <= set(DATA_NAMESPACES)
