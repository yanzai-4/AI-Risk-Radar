"""Unit tests for QdrantVectorStore against the in-memory Qdrant client."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from qdrant_client import QdrantClient

from risk_radar.core.config import QdrantSettings
from risk_radar.core.errors import ConfigurationError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.domain.models import SearchFilters
from risk_radar.vector.base import VectorPoint
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import (
    QdrantVectorStore,
    build_qdrant_client,
    collection_name_for,
)

DIM = 64
TEXTS = {
    1: ("self driving car crash pedestrian", 2018, "7. AI System Safety, Failures, & Limitations"),
    2: ("self driving car crash at night", 2021, "7. AI System Safety, Failures, & Limitations"),
    3: ("facial recognition wrongful arrest bias", 2020, "1. Discrimination & Toxicity"),
    4: ("chatbot medical advice harmful", 2023, "3. Misinformation"),
}


@pytest.fixture
def client() -> Iterator[QdrantClient]:
    """Return a fresh in-memory client."""
    c = QdrantClient(":memory:")
    yield c
    c.close()


@pytest.fixture
def store(client: QdrantClient) -> QdrantVectorStore:
    """Return an ensured store loaded with four points."""
    s = QdrantVectorStore(
        client,
        collection_name="t",
        dimension=DIM,
        retry=RetryPolicy(max_attempts=1),
        upsert_batch_size=3,
    )
    s.ensure_collection()
    emb = HashingEmbedder(DIM)
    s.upsert(
        [
            VectorPoint(
                point_id=pid,
                vector=emb.embed_query(text),
                payload={
                    "incident_id": pid,
                    "year": year,
                    "mit_risk_domain": domain,
                    "content_hash": f"h{pid}",
                    "is_deleted": True,
                },
            )
            for pid, (text, year, domain) in TEXTS.items()
        ]
    )
    return s


def _query(text: str) -> list[float]:
    """Embed a query text."""
    return HashingEmbedder(DIM).embed_query(text)


@pytest.mark.parametrize(
    ("prefix", "model", "dim", "expected"),
    [
        ("incidents", "BAAI/bge-small-en-v1.5", 384, "incidents__bge-small-en-v1_5__384"),
        ("inc", "hashing-v1", 64, "inc__hashing-v1__64"),
        ("a b", "x:y z", 8, "a_b__x_y_z__8"),
    ],
)
def test_collection_name_for(prefix: str, model: str, dim: int, expected: str) -> None:
    """Names are sanitised to [A-Za-z0-9_-]."""
    assert collection_name_for(prefix, model, dim) == expected


def test_build_client_memory() -> None:
    """A location setting builds a local client."""
    c = build_qdrant_client(QdrantSettings(location=":memory:"))
    assert c.get_collections().collections == []
    c.close()


def test_ensure_is_idempotent(store: QdrantVectorStore) -> None:
    """A second ensure keeps data and does not fail."""
    store.ensure_collection()
    assert store.count() == 4


def test_dimension_mismatch(store: QdrantVectorStore, client: QdrantClient) -> None:
    """An existing collection with another size is a configuration error."""
    other = QdrantVectorStore(client, collection_name="t", dimension=8, retry=RetryPolicy())
    with pytest.raises(ConfigurationError):
        other.ensure_collection()


def test_upsert_forces_not_deleted_and_orders(store: QdrantVectorStore) -> None:
    """Upsert resets is_deleted and search ranks the closest text first."""
    hits = store.search(_query("self driving car crash pedestrian"), limit=4)
    assert [h.point_id for h in hits][:2] == [1, 2]
    assert all(h.payload["is_deleted"] is False for h in hits)
    assert hits[0].score >= hits[1].score


def test_year_filter(store: QdrantVectorStore) -> None:
    """Year bounds are inclusive."""
    hits = store.search(
        _query("car"), limit=10, filters=SearchFilters(year_from=2020, year_to=2021)
    )
    assert {h.point_id for h in hits} == {2, 3}


def test_domain_and_exclude_filters(store: QdrantVectorStore) -> None:
    """Domain any-of and id exclusions combine."""
    filters = SearchFilters(
        risk_domains=("7. AI System Safety, Failures, & Limitations", "3. Misinformation"),
        exclude_incident_ids=(1,),
    )
    hits = store.search(_query("car"), limit=10, filters=filters)
    assert {h.point_id for h in hits} == {2, 4}


def test_mark_deleted_hides_and_counts(store: QdrantVectorStore) -> None:
    """Soft-deleted points vanish from search and default counts."""
    assert store.mark_deleted([1, 1, 3]) == 2
    assert store.count() == 2
    assert store.count(include_deleted=True) == 4
    hits = store.search(_query("self driving car crash pedestrian"), limit=10)
    assert {h.point_id for h in hits} == {2, 4}


def test_content_hashes(store: QdrantVectorStore) -> None:
    """Missing ids are omitted."""
    assert store.content_hashes([1, 4, 99]) == {1: "h1", 4: "h4"}
    assert store.content_hashes([]) == {}


def test_search_zero_limit(store: QdrantVectorStore) -> None:
    """A non-positive limit returns nothing."""
    assert store.search(_query("car"), limit=0) == []


def test_health(store: QdrantVectorStore) -> None:
    """Health passes on a working client."""
    store.health()


def test_restore_after_delete_reupserts(store: QdrantVectorStore) -> None:
    """Deleting blanks the hash, so a restored identical incident is re-upserted and found."""
    store.mark_deleted([1])
    assert store.content_hashes([1]) == {1: ""}
    store.upsert(
        [
            VectorPoint(
                point_id=1,
                vector=_query(TEXTS[1][0]),
                payload={"incident_id": 1, "year": 2018, "content_hash": "h1"},
            )
        ]
    )
    hits = store.search(_query(TEXTS[1][0]), limit=1)
    assert hits[0].point_id == 1
    assert store.content_hashes([1]) == {1: "h1"}
