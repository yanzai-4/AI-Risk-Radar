"""Unit tests for the hashing, cached and factory embedders."""

from __future__ import annotations

import math
import threading
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

import pytest

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.config import EmbeddingSettings
from risk_radar.core.errors import InputValidationError
from risk_radar.core.resilience import RetryPolicy
from risk_radar.vector.embedders import (
    CachedEmbedder,
    FastEmbedEmbedder,
    HashingEmbedder,
    build_embedder,
)


def _cos(a: Sequence[float], b: Sequence[float]) -> float:
    """Return the dot product of two unit vectors."""
    return sum(x * y for x, y in zip(a, b, strict=True))


def _cache() -> CacheService:
    """Build a fresh in-process cache service."""
    return CacheService(TheineCacheBackend(1000), default_ttl=timedelta(minutes=5))


class CountingEmbedder(HashingEmbedder):
    """Hashing embedder that counts (slow) query calls."""

    def __init__(self) -> None:
        """Create a 16-dim counting embedder."""
        super().__init__(16)
        self.calls = 0
        self._lock = threading.Lock()
        self.gate = threading.Event()

    def embed_query(self, text: str) -> list[float]:
        """Count the call and wait on the gate to force concurrency."""
        with self._lock:
            self.calls += 1
        self.gate.wait(1)
        return super().embed_query(text)


def test_hashing_is_deterministic_and_normalised() -> None:
    """Same text gives the same unit-length vector across instances."""
    a = HashingEmbedder(64).embed_query("Facial recognition misidentifies people")
    b = HashingEmbedder(64).embed_documents(["Facial recognition misidentifies people"])[0]
    assert a == b
    assert len(a) == 64
    assert math.isclose(math.sqrt(sum(x * x for x in a)), 1.0)


def test_hashing_known_value_is_stable() -> None:
    """Hashing uses hashlib, so a known text maps to a fixed non-zero pattern."""
    vec = HashingEmbedder(8).embed_query("hello")
    assert sorted(abs(x) for x in vec) == [0.0] * 7 + [1.0]
    assert vec == HashingEmbedder(8).embed_query("HELLO!")


def test_hashing_similar_beats_unrelated() -> None:
    """Texts sharing words are closer than unrelated texts."""
    emb = HashingEmbedder(256)
    q = emb.embed_query("self driving car crash pedestrian")
    near = emb.embed_query("a self driving car hit a pedestrian in a crash")
    far = emb.embed_query("chatbot gives harmful medical advice")
    assert _cos(q, near) > _cos(q, far)


def test_hashing_empty_text_is_zero_vector() -> None:
    """Text without tokens yields an all-zero vector rather than NaNs."""
    assert HashingEmbedder(4).embed_query("  !! ") == [0.0] * 4


def test_hashing_rejects_bad_dimension() -> None:
    """Non-positive dimensions are invalid."""
    with pytest.raises(InputValidationError):
        HashingEmbedder(0)


def test_cached_embedder_counts_hits() -> None:
    """Repeated queries hit the cache; documents bypass it."""
    inner = CountingEmbedder()
    inner.gate.set()
    cache = _cache()
    emb = CachedEmbedder(inner, cache, ttl=timedelta(minutes=1))
    first = emb.embed_query("x y")
    assert emb.embed_query("x y") == first
    emb.embed_query("other")
    assert inner.calls == 2
    stats = {s.namespace: s for s in cache.namespace_stats()}["embed_query"]
    assert (stats.hits, stats.loads) == (1, 2)
    assert emb.embed_documents(["x y"]) == inner.embed_documents(["x y"])
    assert emb.model_name == "hashing-v1"
    assert emb.dimension == 16


def test_cached_embedder_single_flight() -> None:
    """Eight concurrent identical queries compute the vector once."""
    inner = CountingEmbedder()
    emb = CachedEmbedder(inner, _cache(), ttl=timedelta(minutes=1))
    results: list[list[float]] = []
    threads = [
        threading.Thread(target=lambda: results.append(emb.embed_query("same"))) for _ in range(8)
    ]
    for t in threads:
        t.start()
    inner.gate.set()
    for t in threads:
        t.join()
    assert inner.calls == 1
    assert len(results) == 8
    assert all(r == results[0] for r in results)


def test_build_embedder_variants(tmp_path: Path) -> None:
    """The factory honours backend and wraps with a cache when given."""
    hashing = EmbeddingSettings(backend="hashing", dimension=32)
    assert isinstance(build_embedder(hashing, None), HashingEmbedder)
    assert isinstance(build_embedder(hashing, _cache()), CachedEmbedder)
    fast = EmbeddingSettings(backend="fastembed", cache_dir=tmp_path)
    built = build_embedder(fast, None, retry=RetryPolicy(max_attempts=1))
    assert isinstance(built, FastEmbedEmbedder)
    assert built.dimension == 384


def test_fastembed_empty_documents_does_not_load(tmp_path: Path) -> None:
    """Embedding no documents returns [] without loading a model."""
    emb = FastEmbedEmbedder(
        "BAAI/bge-small-en-v1.5",
        dimension=384,
        cache_dir=tmp_path,
        batch_size=4,
        retry=RetryPolicy(max_attempts=1),
    )
    assert emb.embed_documents([]) == []


class _LengthModel:
    """Fake fastembed model: vector = [len(text)], records the order texts were embedded in."""

    embedding_size = 1

    def __init__(self) -> None:
        """Start with no recorded calls."""
        self.seen: list[str] = []

    def passage_embed(self, texts: list[str], batch_size: int):  # type: ignore[no-untyped-def]
        """Yield one-element vectors in the given order."""
        for text in texts:
            self.seen.append(text)
            yield [float(len(text))]


def test_fastembed_sorts_by_length_and_restores_order(tmp_path: Path) -> None:
    """Texts are embedded shortest-first, but vectors come back in the caller's order."""
    emb = FastEmbedEmbedder(
        "fake", dimension=1, cache_dir=tmp_path, batch_size=2, retry=RetryPolicy(max_attempts=1)
    )
    fake = _LengthModel()
    emb._model = fake
    texts = ["ccc", "a", "bbbb", "dd"]
    assert emb.embed_documents(texts) == [[3.0], [1.0], [4.0], [2.0]]
    assert fake.seen == ["a", "dd", "ccc", "bbbb"]
