"""Shared fixtures for service tests: seeded SQLite, in-memory Qdrant, fakes for ports."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError
from qdrant_client import QdrantClient

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.errors import LLMFormatError, RiskRadarError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.audit import install_audit_hooks
from risk_radar.db.bulk import BulkSynchronizer, SnapshotLoader
from risk_radar.db.models import Mitigation
from risk_radar.db.repositories.runs import LOAD_RELATIONAL_STAGE
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import WorkActivityMatch
from risk_radar.domain.models import SearchFilters
from risk_radar.graph.base import OrganizationGraphProfile
from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.builder import CleanSnapshotBuilder
from risk_radar.ingestion.readers import AiidCsvReader
from risk_radar.ingestion.schema import CleanSnapshot
from risk_radar.ingestion.snapshot import REQUIRED_CSVS
from risk_radar.knowledge.checklists import ChecklistProvider
from risk_radar.knowledge.curated import OrgMap, OrgMapFile
from risk_radar.llm.base import LLMMessage, StructuredResult
from risk_radar.mitigations.schema import mitigation_point_id
from risk_radar.services.atlas import AtlasService
from risk_radar.services.benchmarks import BenchmarkService
from risk_radar.services.disclosures import DisclosureService
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.search import SimilarIncidentSearch
from risk_radar.services.usage import UsageService
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import (
    PAYLOAD_CONTENT_HASH,
    PAYLOAD_DEPLOYERS,
    PAYLOAD_INCIDENT_DATE,
    PAYLOAD_INCIDENT_ID,
    PAYLOAD_RISK_DOMAIN,
    PAYLOAD_TITLE,
    PAYLOAD_YEAR,
    VectorHit,
    VectorPoint,
)
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore

FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "aiid_mini"
SNAPSHOT_ID = "20261123100712"
DIM = 64
FIXED_NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
SAFETY = "7. AI system safety, failures, and limitations"
DISCRIMINATION = "1. Discrimination and Toxicity"


@pytest.fixture(scope="session")
def mini_snapshot() -> CleanSnapshot:
    """Build the aiid_mini snapshot once per session."""
    builder = CleanSnapshotBuilder(AiidCsvReader(), AliasResolver.from_yaml())
    return builder.build(SNAPSHOT_ID, {name: FIXTURE_DIR / name for name in REQUIRED_CSVS})


def record_load(db: Database) -> str:
    """Record a successful relational load run and return its run id."""
    with UnitOfWork(db) as uow:
        run_id = uow.runs.start(
            pipeline_run_id="p1",
            stage=LOAD_RELATIONAL_STAGE,
            snapshot_id=SNAPSHOT_ID,
            input_fingerprint=f"fp-{datetime.now(UTC).timestamp()}",
        )
        uow.runs.succeed(run_id, {})
    return run_id


@pytest.fixture
def db(mini_snapshot: CleanSnapshot) -> Iterator[Database]:
    """Return an audited in-memory SQLite database loaded with the mini snapshot."""
    database = Database.sqlite(session_hooks=(install_audit_hooks,))
    database.create_schema()
    SnapshotLoader(BulkSynchronizer(database)).load(mini_snapshot, snapshot_id=SNAPSHOT_ID)
    record_load(database)
    yield database
    database.dispose()


@pytest.fixture
def cache() -> CacheService:
    """Return a fresh in-process cache."""
    return CacheService(TheineCacheBackend(1000), default_ttl=timedelta(minutes=5))


@pytest.fixture
def versions(db: Database) -> DataVersionProvider:
    """Return a data-version provider with caching disabled (always current)."""
    return DataVersionProvider(db, ttl_seconds=0)


class CountingEmbedder:
    """HashingEmbedder wrapper that counts query embeddings."""

    def __init__(self) -> None:
        """Wrap a 64-dim hashing embedder."""
        self.inner = HashingEmbedder(DIM)
        self.queries = 0

    @property
    def model_name(self) -> str:
        """Return the inner model name."""
        return self.inner.model_name

    @property
    def dimension(self) -> int:
        """Return the inner dimension."""
        return self.inner.dimension

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed documents with the inner embedder."""
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        """Embed a query and count the call."""
        self.queries += 1
        return self.inner.embed_query(text)


@pytest.fixture
def embedder() -> CountingEmbedder:
    """Return a counting hashing embedder."""
    return CountingEmbedder()


@pytest.fixture
def store(db: Database, embedder: CountingEmbedder) -> Iterator[QdrantVectorStore]:
    """Return an in-memory Qdrant store indexed with every active incident."""
    client = QdrantClient(":memory:")
    s = QdrantVectorStore(
        client, collection_name="t", dimension=DIM, retry=RetryPolicy(max_attempts=1)
    )
    s.ensure_collection()
    with UnitOfWork(db) as uow:
        rows = uow.incidents.vector_rows()
    vectors = embedder.embed_documents([f"{r['title']}. {r['description']}" for r in rows])
    s.upsert(
        [
            VectorPoint(
                point_id=r["incident_id"],
                vector=v,
                payload={
                    PAYLOAD_INCIDENT_ID: r["incident_id"],
                    PAYLOAD_TITLE: r["title"],
                    PAYLOAD_YEAR: r["year"],
                    PAYLOAD_INCIDENT_DATE: r["incident_date"],
                    PAYLOAD_RISK_DOMAIN: r["mit_risk_domain"],
                    PAYLOAD_DEPLOYERS: r["deployers"],
                    PAYLOAD_CONTENT_HASH: r["content_hash"],
                },
            )
            for r, v in zip(rows, vectors, strict=True)
        ]
    )
    yield s
    client.close()


@pytest.fixture
def similar_search(
    embedder: CountingEmbedder,
    store: QdrantVectorStore,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
) -> SimilarIncidentSearch:
    """Return the similar-incident search wired to the seeded stores."""
    return SimilarIncidentSearch(embedder, store, db, cache, versions, max_k=20, max_text_chars=500)


class ExtraHitStore:
    """VectorStore wrapper that appends a hit for an incident absent from MySQL."""

    def __init__(self, inner: QdrantVectorStore, ghost_id: int) -> None:
        """Wrap a real store."""
        self._inner = inner
        self._ghost = ghost_id

    def search(
        self, vector: Sequence[float], *, limit: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        """Return the real hits with the ghost hit ranked first."""
        hits = self._inner.search(vector, limit=limit, filters=filters)
        return [VectorHit(point_id=self._ghost, score=0.99, payload={}), *hits][:limit]


@pytest.fixture
def ghost_store_factory() -> Callable[[QdrantVectorStore, int], ExtraHitStore]:
    """Return a factory of stale-index store wrappers."""
    return ExtraHitStore


class FixedClock:
    """Clock returning a constant time."""

    def now(self) -> datetime:
        """Return FIXED_NOW."""
        return FIXED_NOW


@pytest.fixture
def clock() -> FixedClock:
    """Return a fixed clock."""
    return FixedClock()


class FixedModel:
    """RiskModel returning the same probabilities for every text."""

    def __init__(self, probabilities: dict[str, float], version: str = "abc123") -> None:
        """Store the probability map."""
        self._probs = probabilities
        self._version = version
        self.calls = 0

    @property
    def version(self) -> str:
        """Return the model version."""
        return self._version

    @property
    def labels(self) -> tuple[str, ...]:
        """Return the label set."""
        return tuple(self._probs)

    def predict_proba(self, texts: Sequence[str]) -> list[dict[str, float]]:
        """Return the fixed map per text."""
        self.calls += 1
        return [dict(self._probs) for _ in texts]


@dataclass
class FixedModelProvider:
    """ActiveModelProvider returning a given model (or None)."""

    model: FixedModel | None = None

    def current(self) -> FixedModel | None:
        """Return the model."""
        return self.model


@dataclass
class ScriptedLLM:
    """StructuredOutputPort fake: returns a scripted value (after validators) or raises."""

    available: bool = True
    value: Any = None
    error: RiskRadarError | None = None
    calls: list[list[LLMMessage]] = field(default_factory=list)

    def run(self, *, purpose: str, schema: Any, messages: Any, validators: Any = (), **_: Any):
        """Record the call, then raise the scripted error or return the validated value."""
        self.calls.append(list(messages))
        if self.error is not None:
            raise self.error
        try:
            value = schema.model_validate(self.value)
        except ValidationError as exc:
            raise LLMFormatError("schema validation failed", details={"reason": str(exc)}) from exc
        for validate in validators:
            try:
                validate(value)
            except ValueError as exc:
                raise LLMFormatError("validator failed", details={"reason": str(exc)}) from exc
        return StructuredResult(value=value, model="fake", attempts=1)


@pytest.fixture
def checklists() -> ChecklistProvider:
    """Return the packaged checklist provider."""
    return ChecklistProvider()


class FakeGraph:
    """GraphStore fake with a scripted organization profile or error."""

    def __init__(self, error: Exception | None = None) -> None:
        """Store the error to raise, if any."""
        self.error = error
        self.calls = 0

    def organization_profile(self, slug: str, *, limit: int = 10) -> OrganizationGraphProfile:
        """Return a small profile or raise the scripted error."""
        self.calls += 1
        if self.error is not None:
            raise self.error
        return OrganizationGraphProfile(
            slug=slug,
            display_name=slug.title(),
            incidents_by_role={"deployer": 2},
            top_risk_domains=[("1. Discrimination and Toxicity", 2)],
            co_involved=[("women", 1)],
        )


@pytest.fixture
def fakes() -> SimpleNamespace:
    """Expose the fake classes and helpers to test modules (no cross-module imports)."""
    return SimpleNamespace(
        FixedModel=FixedModel,
        FakeMatcher=FakeMatcher,
        FixedModelProvider=FixedModelProvider,
        ScriptedLLM=ScriptedLLM,
        FakeGraph=FakeGraph,
        ExtraHitStore=ExtraHitStore,
        record_load=record_load,
        seed_mitigations=seed_mitigations,
        FIXED_NOW=FIXED_NOW,
    )


#: (mitigation_id, name, definition, domain, actor) rows seeded for mitigation tests.
MITIGATION_ROWS: tuple[tuple[str, str, str, str | None, str], ...] = (
    ("M1", "Pedestrian detection testing", "Test perception on pedestrians.", SAFETY, "Developer"),
    (
        "M2",
        "Operational design domain limits",
        "Restrict where shuttles drive.",
        SAFETY,
        "Deployer",
    ),
    ("M3", "Safety regulation", "Regulators require crash reporting.", SAFETY, "Governance Actor"),
    ("M4", "Bias audits", "Audit outputs for discrimination.", DISCRIMINATION, "Deployer"),
    ("M5", "Uncoded mitigation", "Not tied to a risk domain.", None, "Deployer"),
)


def seed_mitigations(db: Database) -> list[int]:
    """Bulk-sync MITIGATION_ROWS into `mitigations` and return their point ids."""
    records = [
        {
            "mitigation_id": mid,
            "point_id": mitigation_point_id(mid),
            "name": name,
            "definition": definition,
            "additional_information": None,
            "risk_domain": domain,
            "risk_subdomain": None,
            "mitigation_domain": None,
            "mitigation_function": None,
            "actor": actor,
            "lifecycle_stage": "Deploy",
            "nist_function": None,
            "risk_classified_by": None,
            "source_id": f"S{mid}",
            "source_reference": f"Author ({mid}) Paper",
            "source_url": f"https://example.org/{mid}",
            "content_hash": f"h-{mid}",
        }
        for mid, name, definition, domain, actor in MITIGATION_ROWS
    ]
    BulkSynchronizer(db).sync(Mitigation, records, snapshot_id="mit-test")
    return [r["point_id"] for r in records]


@pytest.fixture
def mitigation_store(db: Database, embedder: CountingEmbedder) -> Iterator[QdrantVectorStore]:
    """Return an in-memory Qdrant mitigation collection indexed with MITIGATION_ROWS."""
    seed_mitigations(db)
    client = QdrantClient(":memory:")
    s = QdrantVectorStore(
        client, collection_name="m", dimension=DIM, retry=RetryPolicy(max_attempts=1)
    )
    s.ensure_collection()
    vectors = embedder.embed_documents([f"{r[1]}. {r[2]}" for r in MITIGATION_ROWS])
    s.upsert(
        [
            VectorPoint(
                point_id=mitigation_point_id(mid),
                vector=v,
                payload={
                    **({PAYLOAD_RISK_DOMAIN: domain} if domain else {}),
                    PAYLOAD_CONTENT_HASH: f"h-{mid}",
                    "mitigation_id": mid,
                    "actor": actor,
                    "name": name,
                },
            )
            for (mid, name, _, domain, actor), v in zip(MITIGATION_ROWS, vectors, strict=True)
        ]
    )
    yield s
    client.close()


@pytest.fixture
def mitigation_service(
    db: Database,
    embedder: CountingEmbedder,
    mitigation_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> MitigationService:
    """Return the mitigation service wired to the seeded stores."""
    return MitigationService(
        db, embedder, mitigation_store, cache, versions, per_domain=2, max_k=10
    )


@pytest.fixture
def m8_db(db: Database, m8: Any) -> Database:
    """Return the mini-snapshot database with the M8 sample rows."""
    m8.seed(db)
    return db


def _memory_store(name: str) -> tuple[QdrantClient, QdrantVectorStore]:
    """Return an in-memory Qdrant client and an empty store over one collection."""
    client = QdrantClient(":memory:")
    store = QdrantVectorStore(
        client, collection_name=name, dimension=DIM, retry=RetryPolicy(max_attempts=1)
    )
    return client, store


@pytest.fixture
def disclosure_store(
    m8_db: Database, embedder: CountingEmbedder, m8: Any
) -> Iterator[QdrantVectorStore]:
    """Return an in-memory disclosure collection indexed with the sample disclosures."""
    client, store = _memory_store("disclosures")
    m8.index(m8_db, embedder, disclosures=store)
    yield store
    client.close()


@pytest.fixture
def atlas_store(
    m8_db: Database, embedder: CountingEmbedder, m8: Any
) -> Iterator[QdrantVectorStore]:
    """Return an in-memory ATLAS collection indexed with the sample techniques and mitigation."""
    client, store = _memory_store("atlas")
    m8.index(m8_db, embedder, atlas=store)
    yield store
    client.close()


class FakeMatcher:
    """WorkActivityMatcher stand-in returning fixed matches (or raising a scripted error)."""

    def __init__(
        self, matches: tuple[WorkActivityMatch, ...], error: Exception | None = None
    ) -> None:
        """Store the matches to return."""
        self.matches = matches
        self.error = error
        self.calls = 0

    def match(self, text: str) -> tuple[WorkActivityMatch, ...]:
        """Return the fixed matches."""
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.matches


@pytest.fixture
def fake_matcher(m8: Any) -> FakeMatcher:
    """Return a matcher that always matches the sample IWA."""
    return FakeMatcher(
        (WorkActivityMatch(m8.IWA_CODE, m8.IWA_TITLE, m8.GWA_CODE, m8.GWA_TITLE, 0.8),)
    )


@pytest.fixture
def usage_service(
    m8_db: Database, cache: CacheService, versions: DataVersionProvider, fake_matcher: FakeMatcher
) -> UsageService:
    """Return the usage service over the sample usage tables."""
    return UsageService(fake_matcher, m8_db, cache, versions)


@pytest.fixture
def disclosure_service(
    m8_db: Database,
    embedder: CountingEmbedder,
    disclosure_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> DisclosureService:
    """Return the disclosure service with a 0.0 threshold (hashing scores are low)."""
    return DisclosureService(
        m8_db, embedder, disclosure_store, cache, versions, top_k=3, min_score=0.0
    )


@pytest.fixture
def atlas_service(
    m8_db: Database,
    embedder: CountingEmbedder,
    atlas_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> AtlasService:
    """Return the ATLAS service with a 0.0 threshold."""
    return AtlasService(m8_db, embedder, atlas_store, cache, versions, top_k=3, min_score=0.0)


@pytest.fixture
def benchmark_service(
    m8_db: Database, cache: CacheService, versions: DataVersionProvider
) -> BenchmarkService:
    """Return the benchmark service over the sample ratings and models, with the Google family."""
    org_map = OrgMap(OrgMapFile(version=1, families=(("google", "google-deepmind"),)))
    return BenchmarkService(m8_db, cache, versions, org_map)
