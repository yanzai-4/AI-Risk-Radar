"""WorkActivityMatcher: ranking, threshold, hydration, staleness, validation and caching."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

import pytest
from qdrant_client import QdrantClient

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import OnetActivity
from risk_radar.db.session import Database
from risk_radar.domain.models import SearchFilters
from risk_radar.external.onet.vectors import OnetVectorRows
from risk_radar.external.schema import onet_point_id
from risk_radar.services.versions import DataVersionProvider
from risk_radar.services.work_activities import WorkActivityMatcher
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH, VectorHit, VectorPoint
from risk_radar.vector.qdrant_store import QdrantVectorStore

ACTIVITIES = (
    ("4.A.4.a.8", "GWA", "Performing for or Working Directly with the Public", None),
    ("4.A.3.b.1", "GWA", "Working with Computers", None),
    ("4.A.4.a.8.I03", "IWA", "Respond to customer problems or inquiries.", "4.A.4.a.8"),
    ("4.A.3.b.1.I01", "IWA", "Program computer systems or production equipment.", "4.A.3.b.1"),
)
QUERY = (
    "Respond to customer problems or inquiries."
    " (Performing for or Working Directly with the Public)"
)


class GhostStore:
    """Store wrapper that adds a high-scoring point missing in MySQL."""

    def __init__(self, inner: QdrantVectorStore) -> None:
        """Wrap the real store."""
        self._inner = inner

    def search(
        self, vector: Sequence[float], *, limit: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        """Return a ghost hit followed by the real hits."""
        return [
            VectorHit(point_id=12345, score=0.999, payload={}),
            *self._inner.search(vector, limit=limit),
        ]


@pytest.fixture
def onet_store(db: Database, embedder) -> Iterator[QdrantVectorStore]:
    """Seed two GWAs and two IWAs and index the IWAs with the counting hashing embedder."""
    BulkSynchronizer(db).sync(
        OnetActivity,
        [
            {
                "code": c,
                "level": lv,
                "title": t,
                "parent_code": p,
                "point_id": onet_point_id(c),
                "content_hash": f"h-{c}",
            }
            for c, lv, t, p in ACTIVITIES
        ],
        snapshot_id="onet-test",
    )
    client = QdrantClient(":memory:")
    store = QdrantVectorStore(
        client, collection_name="o", dimension=embedder.dimension, retry=RetryPolicy(max_attempts=1)
    )
    store.ensure_collection()
    rows = OnetVectorRows(db).vector_rows()
    vectors = embedder.embed_documents([r.text for r in rows])
    store.upsert(
        [
            VectorPoint(r.point_id, v, {**r.payload, PAYLOAD_CONTENT_HASH: r.content_hash})
            for r, v in zip(rows, vectors, strict=True)
        ]
    )
    yield store
    client.close()


def _matcher(db, embedder, store, cache, versions, min_score: float = 0.5) -> WorkActivityMatcher:
    """Build a matcher with top_k 5."""
    return WorkActivityMatcher(embedder, store, db, cache, versions, top_k=5, min_score=min_score)


def test_best_match_first_with_gwa(
    db: Database,
    embedder,
    onet_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """The identical text ranks its IWA first with the GWA and a rounded score."""
    found = _matcher(db, embedder, onet_store, cache, versions).match(QUERY)
    assert found[0].iwa_code == "4.A.4.a.8.I03"
    assert found[0].gwa_title == "Performing for or Working Directly with the Public"
    assert found[0].score == pytest.approx(1.0, abs=1e-4)
    assert all(m.score >= 0.5 for m in found)


def test_threshold_drops_weak_matches(
    db: Database,
    embedder,
    onet_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """With a very high threshold only the identical activity remains; unrelated text: nothing."""
    strict = _matcher(db, embedder, onet_store, cache, versions, min_score=0.99)
    assert [m.iwa_code for m in strict.match(QUERY)] == ["4.A.4.a.8.I03"]
    assert strict.match("zebra quantum lullaby") == ()


def test_stale_hits_are_dropped(
    db: Database,
    embedder,
    onet_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """A vector hit without a MySQL row is ignored."""
    found = _matcher(db, embedder, GhostStore(onet_store), cache, versions).match(QUERY)
    assert 12345 not in {onet_point_id(m.iwa_code) for m in found}
    assert found[0].iwa_code == "4.A.4.a.8.I03"


def test_results_are_cached(
    db: Database,
    embedder,
    onet_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """A repeated (whitespace-different) request does not embed again."""
    matcher = _matcher(db, embedder, onet_store, cache, versions)
    first = matcher.match(QUERY)
    before = embedder.queries
    assert matcher.match("  " + QUERY.replace(" ", "  ")) == first
    assert embedder.queries == before


@pytest.mark.parametrize("text", ["", "   ", None])
def test_blank_text_is_rejected(
    text,
    db: Database,
    embedder,
    onet_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """Blank input raises InputValidationError."""
    with pytest.raises(InputValidationError):
        _matcher(db, embedder, onet_store, cache, versions).match(text)


@pytest.mark.parametrize(("top_k", "min_score"), [(0, 0.5), (5, 1.5), (5, -0.1)])
def test_invalid_limits(
    top_k: int, min_score: float, db: Database, embedder, cache, versions
) -> None:
    """Out-of-range limits are rejected at construction."""
    with pytest.raises(InputValidationError):
        WorkActivityMatcher(embedder, None, db, cache, versions, top_k=top_k, min_score=min_score)
