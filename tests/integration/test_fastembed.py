"""Integration test for the real fastembed BAAI/bge-small-en-v1.5 model."""

from __future__ import annotations

from pathlib import Path

import pytest

from risk_radar.core.resilience import RetryPolicy
from risk_radar.vector.embedders import FastEmbedEmbedder

pytestmark = pytest.mark.integration

CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "models" / "fastembed"


def test_bge_small_dimension_and_similarity() -> None:
    """The model yields 384-dim vectors and ranks a related pair above an unrelated one."""
    emb = FastEmbedEmbedder(
        "BAAI/bge-small-en-v1.5",
        dimension=384,
        cache_dir=CACHE_DIR,
        batch_size=8,
        retry=RetryPolicy(max_attempts=2),
    )
    docs = emb.embed_documents(
        ["An autonomous vehicle struck a pedestrian.", "A recipe for chocolate cake."]
    )
    query = emb.embed_query("self-driving car accident")
    assert len(query) == 384
    assert all(len(d) == 384 for d in docs)

    def dot(a: list[float], b: list[float]) -> float:
        """Return the dot product."""
        return sum(x * y for x, y in zip(a, b, strict=True))

    assert dot(query, docs[0]) > dot(query, docs[1])
