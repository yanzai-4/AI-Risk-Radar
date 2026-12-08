"""Composition root: the only place that instantiates concrete classes (lazy, thread-safe)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, TypeVar

import httpx

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.clock import SystemClock
from risk_radar.core.config import Settings
from risk_radar.core.errors import (
    ConfigurationError,
    ErrorCode,
    GraphStoreError,
    RiskRadarError,
)
from risk_radar.core.logging import get_logger, kv
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.repositories.incident_extras import IncidentExtrasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.atlas.reader import AtlasSource
from risk_radar.external.atlas.vectors import AtlasVectorRows
from risk_radar.external.base import (
    ExternalTableSource,
    PinnedDownloader,
    VectorRowSource,
    pinned_files,
)
from risk_radar.external.benchmarks.source import BenchmarkSource
from risk_radar.external.disclosures.source import DisclosureSource
from risk_radar.external.disclosures.vectors import DisclosureVectorRows
from risk_radar.external.incident_extras.mit_tracker import MitTrackerSource
from risk_radar.external.incident_extras.oecd import OecdLinksSource
from risk_radar.external.onet.reference import OnetSource
from risk_radar.external.onet.vectors import OnetVectorRows
from risk_radar.external.usage.source import UsageSource, default_usage_readers
from risk_radar.graph.base import (
    GraphSnapshot,
    GraphStore,
    GraphSyncStats,
    OrganizationGraphProfile,
    RelatedIncident,
)
from risk_radar.graph.neo4j_store import Neo4jGraphStore, build_neo4j_driver
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.snapshot import (
    SnapshotCatalog,
    SnapshotDownloader,
    SnapshotExtractor,
    SnapshotSource,
)
from risk_radar.knowledge.checklists import ChecklistProvider
from risk_radar.knowledge.curated import CuratedData, CuratedLoader
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.llm.base import StructuredOutputPort
from risk_radar.llm.factory import build_structured_output
from risk_radar.llm.usage import AiUsageGuard, GuardedStructuredOutput
from risk_radar.mitigations.reader import MitigationReader
from risk_radar.mitigations.source import MitigationWorkbookSource
from risk_radar.ml.base import ActiveModelProvider, RiskModel
from risk_radar.ml.registry import ActiveModelHolder, ModelRegistry
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.pipeline import (
    AcquireStage,
    ExternalTableStage,
    IndexCollectionStage,
    IndexVectorsStage,
    IngestionPipeline,
    LoadRelationalStage,
    PredictRisksStage,
    Stage,
    SyncGraphStage,
    TrainModelStage,
)
from risk_radar.pipeline.mitigation_stages import IndexMitigationsStage, LoadMitigationsStage
from risk_radar.services.analytics import FRAMES_NAMESPACE, AnalyticsService
from risk_radar.services.assessment import ASSESSMENT_NAMESPACE, RiskAssessmentService
from risk_radar.services.atlas import ATLAS_NAMESPACE, AtlasService
from risk_radar.services.benchmarks import BENCHMARK_NAMESPACE, BenchmarkService
from risk_radar.services.disclosures import DISCLOSURE_NAMESPACE, DisclosureService
from risk_radar.services.incident_map import MAP_NAMESPACE, IncidentMapService
from risk_radar.services.incidents import COUNT_NAMESPACE, DETAIL_NAMESPACE, IncidentService
from risk_radar.services.mitigations import MITIGATION_NAMESPACE, MitigationService
from risk_radar.services.organizations import (
    NAMES_NAMESPACE,
    PROFILE_NAMESPACE,
    SEARCH_NAMESPACE,
    OrganizationService,
)
from risk_radar.services.report import ReportExporter
from risk_radar.services.search import SIMILAR_NAMESPACE, SimilarIncidentSearch
from risk_radar.services.stats import STATS_NAMESPACE, StatsService
from risk_radar.services.usage import USAGE_NAMESPACE, UsageService
from risk_radar.services.versions import DataVersionProvider
from risk_radar.services.work_activities import WORK_ACTIVITY_NAMESPACE, WorkActivityMatcher
from risk_radar.vector.base import Embedder, VectorStore
from risk_radar.vector.embedders import build_embedder
from risk_radar.vector.qdrant_store import (
    QdrantVectorStore,
    build_qdrant_client,
    collection_name_for,
)

_logger = get_logger(__name__)

T = TypeVar("T")

#: Longest time a request waits for the incident map before answering 503 (build continues).
INCIDENT_MAP_WAIT_SECONDS = 60.0

#: Cache namespaces whose content depends on the ingested data.
DATA_NAMESPACES: tuple[str, ...] = (
    DETAIL_NAMESPACE,
    SIMILAR_NAMESPACE,
    ASSESSMENT_NAMESPACE,
    SEARCH_NAMESPACE,
    PROFILE_NAMESPACE,
    FRAMES_NAMESPACE,
    MITIGATION_NAMESPACE,
    COUNT_NAMESPACE,
    STATS_NAMESPACE,
    MAP_NAMESPACE,
    NAMES_NAMESPACE,
    WORK_ACTIVITY_NAMESPACE,
    USAGE_NAMESPACE,
    DISCLOSURE_NAMESPACE,
    ATLAS_NAMESPACE,
    BENCHMARK_NAMESPACE,
)

_MISSING = object()


def snapshot_date_of(snapshot_id: str) -> date:
    """Return the calendar date encoded in a snapshot id's YYYYMMDD prefix."""
    return date(int(snapshot_id[:4]), int(snapshot_id[4:6]), int(snapshot_id[6:8]))


class LazyGraphStore:
    """GraphStore proxy that connects on first use, so a Neo4j outage never blocks startup.

    A failed connect is remembered for `backoff_seconds`; during that time every call fails
    fast with `GraphStoreError` instead of waiting for another connection timeout.
    """

    def __init__(
        self,
        resolve: Callable[[], GraphStore],
        *,
        backoff_seconds: float = 15.0,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Wrap the function that returns (and lazily creates) the real store."""
        self._resolve_store = resolve
        self._backoff = backoff_seconds
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._retry_at = 0.0

    def _resolve(self) -> GraphStore:
        """Return the connected store, or raise GraphStoreError (fast during the backoff)."""
        with self._lock:
            if self._monotonic() < self._retry_at:
                raise GraphStoreError(
                    "knowledge graph unavailable (recent connection failure)",
                    details={"retry_in_seconds": round(self._retry_at - self._monotonic(), 1)},
                )
        try:
            return self._resolve_store()
        except GraphStoreError:
            self._fail()
            raise
        except ConfigurationError as exc:
            self._fail()
            raise GraphStoreError(
                "knowledge graph unavailable: invalid Neo4j configuration or credentials",
                details={"cause": exc.message},
                retryable=False,
            ) from exc

    def _fail(self) -> None:
        """Start the backoff window after a failed connect."""
        with self._lock:
            self._retry_at = self._monotonic() + self._backoff
        _logger.warning("neo4j connect failed", extra=kv(backoff_seconds=self._backoff))

    def ensure_schema(self) -> None:
        """Delegate to the real store."""
        self._resolve().ensure_schema()

    def sync(self, snapshot: GraphSnapshot, *, run_id: str) -> GraphSyncStats:
        """Delegate to the real store."""
        return self._resolve().sync(snapshot, run_id=run_id)

    def related_incidents(self, incident_id: int, *, limit: int = 10) -> list[RelatedIncident]:
        """Delegate to the real store."""
        return self._resolve().related_incidents(incident_id, limit=limit)

    def organization_profile(self, slug: str, *, limit: int = 10) -> OrganizationGraphProfile:
        """Delegate to the real store."""
        return self._resolve().organization_profile(slug, limit=limit)

    def counts(self) -> dict[str, int]:
        """Delegate to the real store."""
        return self._resolve().counts()

    def health(self) -> None:
        """Delegate to the real store (connecting first when needed)."""
        self._resolve().health()

    def close(self) -> None:
        """Do nothing: the container owns and closes the driver."""


class RefreshingModelProvider:
    """ActiveModelProvider that follows model activations made by other processes.

    At most every `interval_seconds` it reads `registry.active_version()` (one cheap query) and
    swaps the holder via `holder.refresh(registry)` when the version changed.
    """

    def __init__(
        self,
        holder: ActiveModelHolder,
        registry: ModelRegistry,
        *,
        interval_seconds: float = 30.0,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Wrap the holder; the first `current()` call checks the registry."""
        self._holder = holder
        self._registry = registry
        self._interval = interval_seconds
        self._monotonic = monotonic
        self._lock = threading.Lock()
        self._next_check = 0.0

    def current(self) -> RiskModel | None:
        """Return the active model, refreshed when the registry's active version changed."""
        with self._lock:
            now = self._monotonic()
            if now >= self._next_check:
                self._next_check = now + self._interval
                self._sync()
        return self._holder.current()

    def _sync(self) -> None:
        """Swap the holder when the registry points at another version (errors keep the old)."""
        try:
            version = self._registry.active_version()
            model = self._holder.current()
            if version != (None if model is None else model.version):
                self._holder.refresh(self._registry)
                _logger.info("active model refreshed", extra=kv(version=version))
        except RiskRadarError as exc:
            _logger.warning(
                "active model check failed; keeping current model",
                extra=kv(code=exc.code.value, error=exc.message),
            )


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    """Dependency status shared by `GET /ready` and `risk-radar doctor`."""

    checks: dict[str, str]
    active_model_version: str | None
    data_version: str | None

    @property
    def ready(self) -> bool:
        """Return True when the system of record (MySQL) is reachable."""
        return self.checks.get("mysql") == "ok"


class Container:
    """Lazily builds and owns every component; `override` swaps components in tests."""

    def __init__(self, settings: Settings) -> None:
        """Bind the settings; nothing is created until first access."""
        self._settings = settings
        self._lock = threading.Lock()
        self._name_locks: dict[str, threading.RLock] = {}
        self._instances: dict[str, Any] = {}
        self._closers: list[tuple[str, Callable[[], None]]] = []
        self._closed = False

    @property
    def settings(self) -> Settings:
        """Return the application settings."""
        return self._settings

    @property
    def snapshot_date(self) -> date:
        """Return the date of the configured snapshot."""
        return snapshot_date_of(self._settings.snapshot.id)

    # ---------------------------------------------------------------- lifecycle

    def _lazy(
        self, name: str, factory: Callable[[], T], closer: Callable[[T], None] | None = None
    ) -> T:
        """Return the named singleton, creating it once under its own lock (double-checked).

        The registry lock is only held to look up the per-name lock and to publish the result,
        so a slow factory never blocks the creation of other components.
        """
        instance = self._instances.get(name, _MISSING)
        if instance is not _MISSING:
            return instance  # type: ignore[return-value]
        with self._lock:
            name_lock = self._name_locks.setdefault(name, threading.RLock())
        with name_lock:
            instance = self._instances.get(name, _MISSING)
            if instance is not _MISSING:
                return instance  # type: ignore[return-value]
            if self._closed:
                raise ConfigurationError("container is closed", details={"component": name})
            created = factory()
            with self._lock:
                closed = self._closed
                if not closed:
                    self._instances[name] = created
                    if closer is not None:
                        self._closers.append((name, lambda: closer(created)))
            if closed:
                if closer is not None:
                    closer(created)
                raise ConfigurationError("container is closed", details={"component": name})
            _logger.debug("component created", extra=kv(component=name))
            return created

    def override(self, **components: Any) -> None:
        """Replace components before first use; overridden components are not closed here."""
        with self._lock:
            for name, value in components.items():
                if not isinstance(getattr(type(self), name, None), property) or name in (
                    "settings",
                    "snapshot_date",
                ):
                    raise ConfigurationError("unknown component", details={"component": name})
                if name in self._instances:
                    raise ConfigurationError(
                        "component already created; override it before first use",
                        details={"component": name},
                    )
                self._instances[name] = value

    def close(self) -> None:
        """Release owned resources in reverse creation order; one failure never skips the rest."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            closers = list(reversed(self._closers))
            self._closers.clear()
        for name, close in closers:
            try:
                close()
            except Exception:
                _logger.warning("closing component failed", exc_info=True, extra=kv(component=name))
        _logger.info("container closed", extra=kv(components=len(closers)))

    def notify_data_changed(self) -> None:
        """Invalidate the data version and every data-dependent cache namespace."""
        self.versions.invalidate()
        for namespace in DATA_NAMESPACES:
            self.cache.invalidate_namespace(namespace)
        _logger.info("data changed: caches invalidated", extra=kv(namespaces=len(DATA_NAMESPACES)))

    def _active_incident_ids(self) -> set[int]:
        """Return ids of active incidents (used to drop external rows for unknown incidents)."""
        with UnitOfWork(self.db) as uow:
            return uow.repo(IncidentExtrasRepository).active_incident_ids()

    # ------------------------------------------------------------- infrastructure

    @property
    def cache(self) -> CacheService:
        """Return the in-process cache."""
        cfg = self._settings.cache
        return self._lazy(
            "cache",
            lambda: CacheService(
                TheineCacheBackend(cfg.capacity),
                default_ttl=timedelta(seconds=cfg.default_ttl_seconds),
                lock_timeout_seconds=cfg.lock_timeout_seconds,
            ),
            lambda c: c.close(),
        )

    @property
    def db(self) -> Database:
        """Return the database (audit hooks installed)."""
        return self._lazy(
            "db",
            lambda: Database.from_settings(
                self._settings.mysql, session_hooks=(install_audit_hooks,)
            ),
            lambda d: d.dispose(),
        )

    @property
    def embedder(self) -> Embedder:
        """Return the configured embedder with a query cache."""
        return self._lazy(
            "embedder",
            lambda: build_embedder(
                self._settings.embedding,
                self.cache,
                query_ttl=timedelta(seconds=self._settings.cache.default_ttl_seconds),
            ),
        )

    @property
    def qdrant_client(self) -> Any:
        """Return the Qdrant client."""
        return self._lazy(
            "qdrant_client",
            lambda: build_qdrant_client(self._settings.qdrant),
            lambda c: c.close(),
        )

    @property
    def vector_store(self) -> VectorStore:
        """Return the vector store over the collection of the configured embedding model."""

        def build() -> VectorStore:
            """Create the store bound to the model-specific collection."""
            embedder = self.embedder
            name = collection_name_for(
                self._settings.qdrant.collection_prefix, embedder.model_name, embedder.dimension
            )
            return QdrantVectorStore(
                self.qdrant_client,
                collection_name=name,
                dimension=embedder.dimension,
                retry=RetryPolicy(),
                upsert_batch_size=self._settings.qdrant.upsert_batch_size,
            )

        return self._lazy("vector_store", build)

    def _collection_store(self, name: str, prefix: str) -> VectorStore:
        """Return the lazily created vector store over `<prefix>__<model>__<dim>`."""

        def build() -> VectorStore:
            """Create the store bound to the model-specific collection."""
            embedder = self.embedder
            return QdrantVectorStore(
                self.qdrant_client,
                collection_name=collection_name_for(
                    prefix, embedder.model_name, embedder.dimension
                ),
                dimension=embedder.dimension,
                retry=RetryPolicy(),
                upsert_batch_size=self._settings.qdrant.upsert_batch_size,
            )

        return self._lazy(name, build)

    @property
    def mitigation_vector_store(self) -> VectorStore:
        """Return the vector store over the mitigation collection of the embedding model."""
        return self._collection_store(
            "mitigation_vector_store", self._settings.mitigation.collection_prefix
        )

    @property
    def onet_vector_store(self) -> VectorStore:
        """Return the vector store over the O*NET work activity collection."""
        return self._collection_store(
            "onet_vector_store", self._settings.external.onet_collection_prefix
        )

    @property
    def atlas_vector_store(self) -> VectorStore:
        """Return the vector store over the MITRE ATLAS collection."""
        return self._collection_store(
            "atlas_vector_store", self._settings.external.atlas_collection_prefix
        )

    @property
    def disclosure_vector_store(self) -> VectorStore:
        """Return the vector store over the vendor disclosure collection."""
        return self._collection_store(
            "disclosure_vector_store", self._settings.external.disclosure_collection_prefix
        )

    @property
    def external_downloader(self) -> PinnedDownloader:
        """Return the downloader for pinned external files (raw dir `external/`)."""
        ext = self._settings.external
        return self._lazy(
            "external_downloader",
            lambda: PinnedDownloader(
                self.http_client,
                RetryPolicy(max_attempts=1 + ext.download_retries),
                self._settings.paths.raw_dir / "external",
                timeout_seconds=ext.download_timeout_seconds,
            ),
        )

    @property
    def curated(self) -> CuratedData:
        """Return the validated curated M8 data."""
        return self._lazy("curated", lambda: CuratedLoader().load())

    @property
    def source_catalog(self) -> SourceCatalog:
        """Return the source registry."""
        return self._lazy("source_catalog", SourceCatalog)

    @property
    def neo4j_driver(self) -> Any:
        """Return the Neo4j driver (connects and verifies on first access)."""
        return self._lazy(
            "neo4j_driver",
            lambda: build_neo4j_driver(self._settings.neo4j),
            lambda d: d.close(),
        )

    @property
    def graph_store(self) -> GraphStore:
        """Return the graph store; the driver is only created when the graph is first used."""

        def resolve() -> GraphStore:
            """Return the connected Neo4j store, creating it on demand."""
            cfg = self._settings.neo4j
            return self._lazy(
                "neo4j_graph_store",
                lambda: Neo4jGraphStore(
                    self.neo4j_driver,
                    database=cfg.database,
                    batch_size=cfg.batch_size,
                    query_timeout_seconds=cfg.transaction_timeout_seconds,
                ),
            )

        return self._lazy("graph_store", lambda: LazyGraphStore(resolve))

    @property
    def llm_backend(self) -> StructuredOutputPort:
        """Return the unguarded structured-output port (disabled without an API key)."""
        return self._lazy(
            "llm_backend",
            lambda: build_structured_output(self._settings, cache=self.cache, db=self.db),
        )

    @property
    def ai_guard(self) -> AiUsageGuard:
        """Return the in-process public-traffic AI limiter."""
        return self._lazy("ai_guard", lambda: AiUsageGuard(self._settings.ai_limit))

    @property
    def llm(self) -> StructuredOutputPort:
        """Return the structured-output port services use, guarded by the AI usage limits."""
        return self._lazy("llm", lambda: GuardedStructuredOutput(self.llm_backend, self.ai_guard))

    @property
    def model_registry(self) -> ModelRegistry:
        """Return the model registry."""
        return self._lazy(
            "model_registry", lambda: ModelRegistry(self.db, self._settings.paths.models_dir)
        )

    @property
    def model_holder(self) -> ActiveModelHolder:
        """Return the active-model holder, loaded from the registry on first access."""

        def build() -> ActiveModelHolder:
            """Create the holder and load the active model."""
            holder = ActiveModelHolder()
            holder.refresh(self.model_registry)
            return holder

        return self._lazy("model_holder", build)

    @property
    def model_provider(self) -> ActiveModelProvider:
        """Return the model provider used by services (follows activations by other processes)."""
        return self._lazy(
            "model_provider",
            lambda: RefreshingModelProvider(self.model_holder, self.model_registry),
        )

    @property
    def versions(self) -> DataVersionProvider:
        """Return the data-version provider."""
        return self._lazy("versions", lambda: DataVersionProvider(self.db))

    @property
    def checklists(self) -> ChecklistProvider:
        """Return the checklist provider."""
        return self._lazy("checklists", ChecklistProvider)

    # ------------------------------------------------------------------ services

    @property
    def incidents(self) -> IncidentService:
        """Return the incident service."""
        return self._lazy(
            "incidents",
            lambda: IncidentService(
                self.db,
                self.cache,
                self.versions,
                max_page_size=self._settings.api.max_page_size,
            ),
        )

    @property
    def search(self) -> SimilarIncidentSearch:
        """Return the similar-incident search."""
        api = self._settings.api
        return self._lazy(
            "search",
            lambda: SimilarIncidentSearch(
                self.embedder,
                self.vector_store,
                self.db,
                self.cache,
                self.versions,
                max_k=api.max_k,
                max_text_chars=api.max_text_chars,
            ),
        )

    @property
    def mitigation_service(self) -> MitigationService:
        """Return the mitigation recommendation service."""
        return self._lazy(
            "mitigation_service",
            lambda: MitigationService(
                self.db,
                self.embedder,
                self.mitigation_vector_store,
                self.cache,
                self.versions,
                per_domain=self._settings.mitigation.per_domain,
                max_k=self._settings.api.max_k,
            ),
        )

    @property
    def work_activity_matcher(self) -> WorkActivityMatcher:
        """Return the O*NET work-activity matcher."""
        ext = self._settings.external
        return self._lazy(
            "work_activity_matcher",
            lambda: WorkActivityMatcher(
                self.embedder,
                self.onet_vector_store,
                self.db,
                self.cache,
                self.versions,
                top_k=ext.work_activity_top_k,
                min_score=ext.work_activity_min_score,
            ),
        )

    @property
    def usage_service(self) -> UsageService:
        """Return the AI usage context service."""
        return self._lazy(
            "usage_service",
            lambda: UsageService(self.work_activity_matcher, self.db, self.cache, self.versions),
        )

    @property
    def disclosure_service(self) -> DisclosureService:
        """Return the vendor disclosure service."""
        ext = self._settings.external
        return self._lazy(
            "disclosure_service",
            lambda: DisclosureService(
                self.db,
                self.embedder,
                self.disclosure_vector_store,
                self.cache,
                self.versions,
                top_k=ext.disclosure_top_k,
                min_score=ext.disclosure_min_score,
            ),
        )

    @property
    def atlas_service(self) -> AtlasService:
        """Return the MITRE ATLAS technique service."""
        ext = self._settings.external
        return self._lazy(
            "atlas_service",
            lambda: AtlasService(
                self.db,
                self.embedder,
                self.atlas_vector_store,
                self.cache,
                self.versions,
                top_k=ext.atlas_top_k,
                min_score=ext.atlas_min_score,
            ),
        )

    @property
    def benchmark_service(self) -> BenchmarkService:
        """Return the organization benchmark service."""
        return self._lazy(
            "benchmark_service",
            lambda: BenchmarkService(self.db, self.cache, self.versions, self.curated.org_map),
        )

    @property
    def assessments(self) -> RiskAssessmentService:
        """Return the risk assessment service."""
        return self._lazy(
            "assessments",
            lambda: RiskAssessmentService(
                self.search,
                self.model_provider,
                self.checklists,
                self.llm,
                self.db,
                self.cache,
                self.versions,
                clock=SystemClock(),
                mitigations=self.mitigation_service,
                usage=self.usage_service,
                atlas=self.atlas_service,
                disclosures=self.disclosure_service,
                sources=self.source_catalog,
            ),
        )

    @property
    def report_exporter(self) -> ReportExporter:
        """Return the Markdown report exporter."""
        return self._lazy("report_exporter", lambda: ReportExporter(self.source_catalog))

    @property
    def organizations(self) -> OrganizationService:
        """Return the organization service."""
        return self._lazy(
            "organizations",
            lambda: OrganizationService(self.db, self.graph_store, self.cache, self.versions),
        )

    @property
    def analytics(self) -> AnalyticsService:
        """Return the analytics service."""
        return self._lazy(
            "analytics",
            lambda: AnalyticsService(
                self.db,
                self.cache,
                self.versions,
                self.model_registry,
                snapshot_date=self.snapshot_date,
            ),
        )

    @property
    def stats(self) -> StatsService:
        """Return the overview statistics service."""
        return self._lazy(
            "stats",
            lambda: StatsService(
                self.db,
                self.cache,
                self.versions,
                self.model_registry,
                snapshot_id=self._settings.snapshot.id,
                snapshot_date=self.snapshot_date,
            ),
        )

    @property
    def incident_map(self) -> IncidentMapService:
        """Return the incident-map service (projection on its own single worker thread)."""
        return self._lazy(
            "incident_map",
            lambda: IncidentMapService(
                self.vector_store,
                self.cache,
                self.versions,
                self.incident_map_executor,
                wait_seconds=INCIDENT_MAP_WAIT_SECONDS,
            ),
        )

    @property
    def incident_map_executor(self) -> ThreadPoolExecutor:
        """Return the one-thread executor that builds the incident map."""
        return self._lazy(
            "incident_map_executor",
            lambda: ThreadPoolExecutor(max_workers=1, thread_name_prefix="incident-map"),
            lambda e: e.shutdown(wait=False, cancel_futures=True),
        )

    @property
    def agent_executor(self) -> ThreadPoolExecutor:
        """Return the bounded thread pool used by the chat agent's tools."""
        return self._lazy(
            "agent_executor",
            lambda: ThreadPoolExecutor(
                max_workers=self._settings.agent.max_workers, thread_name_prefix="agent-tool"
            ),
            lambda e: e.shutdown(wait=True, cancel_futures=True),
        )

    @property
    def chat_service(self) -> Any:
        """Return the chat service built by the agent package."""

        def build() -> Any:
            """Import the agent lazily and build the chat service."""
            from risk_radar.agent.factory import build_chat_service

            return build_chat_service(
                db=self.db,
                llm=self.llm,
                incidents=self.incidents,
                search=self.search,
                organizations=self.organizations,
                analytics=self.analytics,
                graph=self.graph_store,
                executor=self.agent_executor,
                settings=self._settings.agent,
                mitigations=self.mitigation_service,
                usage=self.usage_service,
                disclosures=self.disclosure_service,
                atlas=self.atlas_service,
                benchmarks=self.benchmark_service,
                sources=self.source_catalog,
            )

        return self._lazy("chat_service", build)

    # ----------------------------------------------------------------- ingestion

    @property
    def http_client(self) -> httpx.Client:
        """Return the HTTP client used to discover and download snapshots."""
        return self._lazy(
            "http_client",
            lambda: httpx.Client(
                timeout=self._settings.snapshot.download_timeout_seconds, follow_redirects=True
            ),
            lambda c: c.close(),
        )

    @property
    def pipeline(self) -> IngestionPipeline:
        """Return the ingestion pipeline with all eighteen stages wired."""

        def build() -> IngestionPipeline:
            """Wire the stages from the shared components."""
            snap = self._settings.snapshot
            retry = RetryPolicy(max_attempts=1 + snap.download_retries)
            catalog = SnapshotCatalog(snap, self.http_client, retry)
            source = SnapshotSource(
                catalog,
                SnapshotDownloader(
                    self.http_client, retry, timeout_seconds=snap.download_timeout_seconds
                ),
                SnapshotExtractor(),
                self._settings.paths.raw_dir,
            )
            aliases = AliasResolver.from_yaml()
            builder = CleanSnapshotBuilder(AiidCsvReader(), aliases)
            changed = self.notify_data_changed
            stages = [
                AcquireStage(source, catalog, self.db),
                LoadRelationalStage(
                    builder,
                    SnapshotLoader(BulkSynchronizer(self.db)),
                    changed,
                    aliases=aliases,
                ),
                IndexVectorsStage(
                    self.db,
                    self.embedder,
                    self.vector_store,
                    embed_batch_size=self._settings.embedding.index_chunk_size,
                ),
                SyncGraphStage(self.db, self.graph_store),
                TrainModelStage(
                    self.db, ModelTrainer(), self.model_registry, self.model_holder, changed
                ),
                PredictRisksStage(self.db, self.model_registry, self.model_holder, changed),
                LoadMitigationsStage(
                    MitigationWorkbookSource(
                        self._settings.mitigation,
                        self.http_client,
                        RetryPolicy(max_attempts=1 + self._settings.mitigation.download_retries),
                        raw_dir=self._settings.paths.raw_dir / "mit",
                    ),
                    MitigationReader(),
                    BulkSynchronizer(self.db),
                    on_data_changed=changed,
                ),
                IndexMitigationsStage(
                    self.db,
                    self.embedder,
                    self.mitigation_vector_store,
                    embed_batch_size=self._settings.embedding.index_chunk_size,
                ),
            ]
            stages.extend(self._external_stages(changed))
            return IngestionPipeline(stages, self.db, AdvisoryLocks(self.db))

        return self._lazy("pipeline", build)

    def _external_stages(self, changed: Callable[[], None]) -> list[Stage]:
        """Return the ten M8 stages (external tables and their vector indexes) in run order."""
        ext = self._settings.external
        pins = pinned_files(ext)
        downloader = self.external_downloader
        batch = self._settings.embedding.index_chunk_size

        def table(name: str, source: ExternalTableSource) -> ExternalTableStage:
            """Wire one external table stage with a fresh bulk synchroniser."""
            return ExternalTableStage(
                name, source, BulkSynchronizer(self.db), on_data_changed=changed
            )

        def index(name: str, rows: VectorRowSource, store: VectorStore) -> IndexCollectionStage:
            """Wire one vector index stage over the shared embedder."""
            return IndexCollectionStage(
                name, self.db, rows, self.embedder, store, embed_batch_size=batch
            )

        active = self._active_incident_ids
        return [
            table("load_incident_links", OecdLinksSource(downloader, pins["aiid_oecd"], active)),
            table(
                "load_incident_ratings", MitTrackerSource(downloader, pins["mit_tracker"], active)
            ),
            table("load_onet", OnetSource(downloader, ext)),
            index("index_onet", OnetVectorRows(self.db), self.onet_vector_store),
            table("load_usage", UsageSource(downloader, default_usage_readers(ext, self.curated))),
            table("load_benchmarks", BenchmarkSource(downloader, ext, self.curated)),
            table("load_atlas", AtlasSource(downloader, pins["mitre_atlas"])),
            index("index_atlas", AtlasVectorRows(self.db), self.atlas_vector_store),
            table("load_disclosures", DisclosureSource(self.curated, self.curated.org_map)),
            index("index_disclosures", DisclosureVectorRows(self.db), self.disclosure_vector_store),
        ]

    # ---------------------------------------------------------------- readiness

    def readiness(self) -> ReadinessReport:
        """Check every dependency; each is reported `ok`, `disabled` or `error: <code>`."""
        checks = {
            "mysql": _check(lambda: self.db.ping()),
            "qdrant": _check(lambda: self.vector_store.health()),
            "neo4j": _check(lambda: self.graph_store.health()),
            "llm": "ok" if _llm_available(self) else "disabled",
        }
        model_version: str | None = None
        data_version: str | None = None
        if checks["mysql"] == "ok":
            model_version = _optional(lambda: _model_version(self.model_provider), "model")
            data_version = _optional(lambda: self.versions.current(), "data_version")
        return ReadinessReport(checks, model_version, data_version)


def _llm_available(container: Container) -> bool:
    """Return True when the LLM port reports itself available."""
    try:
        return bool(container.llm.available)
    except RiskRadarError:
        return False


def _model_version(provider: ActiveModelProvider) -> str | None:
    """Return the active model version, if any."""
    model = provider.current()
    return None if model is None else model.version


def _check(probe: Callable[[], None]) -> str:
    """Run a health probe and map its outcome to `ok` or `error: <code>`."""
    try:
        probe()
    except RiskRadarError as exc:
        _logger.warning("readiness check failed", extra=kv(code=exc.code.value, error=exc.message))
        return f"error: {exc.code.value}"
    except Exception as exc:
        _logger.warning("readiness check failed", exc_info=True, extra=kv(error=str(exc)))
        return f"error: {ErrorCode.INTERNAL.value}"
    return "ok"


def _optional(load: Callable[[], str | None], what: str) -> str | None:
    """Return a readiness detail, or None (WARNING logged) when it cannot be read."""
    try:
        return load()
    except Exception:
        _logger.warning("readiness detail unavailable", exc_info=True, extra=kv(detail=what))
        return None


__all__ = ["DATA_NAMESPACES", "Container", "LazyGraphStore", "ReadinessReport", "snapshot_date_of"]
