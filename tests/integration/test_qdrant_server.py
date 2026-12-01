"""Integration tests for QdrantVectorStore against the real Qdrant server."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest

from risk_radar.core.config import QdrantSettings
from risk_radar.core.errors import ConfigurationError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.domain.models import SearchFilters
from risk_radar.vector.base import VectorPoint
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore, build_qdrant_client

pytestmark = pytest.mark.integration

DIM = 32


@pytest.fixture
def store(qdrant_test_settings: QdrantSettings) -> Iterator[QdrantVectorStore]:
    """Yield a store on a throw-away collection and drop it afterwards."""
    client = build_qdrant_client(qdrant_test_settings)
    name = f"test__{uuid.uuid4().hex}"
    s = QdrantVectorStore(
        client, collection_name=name, dimension=DIM, retry=RetryPolicy(max_attempts=2)
    )
    s.ensure_collection()
    yield s
    client.delete_collection(name)
    client.close()


def test_server_roundtrip(store: QdrantVectorStore) -> None:
    """Ensure is idempotent, filters use server indexes and soft delete hides points."""
    store.ensure_collection()
    emb = HashingEmbedder(DIM)
    texts = {
        1: ("car crash", 2019, "A"),
        2: ("car crash at night", 2022, "B"),
        3: ("bias", 2022, "B"),
    }
    written = store.upsert(
        [
            VectorPoint(
                point_id=pid,
                vector=emb.embed_query(text),
                payload={"year": year, "mit_risk_domain": dom, "content_hash": f"h{pid}"},
            )
            for pid, (text, year, dom) in texts.items()
        ]
    )
    assert written == 3
    hits = store.search(emb.embed_query("car crash"), limit=3)
    assert hits[0].point_id == 1
    filtered = store.search(
        emb.embed_query("car crash"),
        limit=3,
        filters=SearchFilters(year_from=2020, risk_domains=("B",)),
    )
    assert {h.point_id for h in filtered} == {2, 3}
    assert store.content_hashes([1, 2, 42]) == {1: "h1", 2: "h2"}
    store.mark_deleted([1])
    assert store.count() == 2
    assert store.count(include_deleted=True) == 3
    assert 1 not in {h.point_id for h in store.search(emb.embed_query("car crash"), limit=3)}
    store.health()


def test_server_dimension_mismatch(
    store: QdrantVectorStore, qdrant_test_settings: QdrantSettings
) -> None:
    """Re-binding an existing collection with another size fails."""
    client = build_qdrant_client(qdrant_test_settings)
    other = QdrantVectorStore(
        client, collection_name=store.collection_name, dimension=DIM + 1, retry=RetryPolicy()
    )
    with pytest.raises(ConfigurationError):
        other.ensure_collection()
    client.close()
