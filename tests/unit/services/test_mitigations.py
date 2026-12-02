"""Tests for MitigationService: per-domain recommendations, filters, caching, paging."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.db.session import Database
from risk_radar.domain.models import SearchFilters
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import VectorHit
from risk_radar.vector.qdrant_store import QdrantVectorStore

SAFETY = "7. AI system safety, failures, and limitations"
DT = "1. Discrimination and Toxicity"
MISINFO = "3. Misinformation"
TEXT = "Self-driving shuttle with pedestrian detection"


class GhostStore:
    """Store wrapper that ranks a point missing in MySQL first."""

    def __init__(self, inner: QdrantVectorStore) -> None:
        """Wrap the real store."""
        self._inner = inner

    def search(
        self, vector: Sequence[float], *, limit: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        """Return a ghost hit followed by the real hits."""
        hits = self._inner.search(vector, limit=limit, filters=filters)
        return [VectorHit(point_id=12345, score=0.99, payload={}), *hits]


def test_recommend_per_domain_keeps_order_and_deployer_actors(
    mitigation_service: MitigationService,
) -> None:
    """Domains keep request order; governance-only mitigations are filtered by default."""
    found = mitigation_service.recommend(TEXT, [SAFETY, DT, MISINFO])
    assert list(found) == [SAFETY, DT, MISINFO]
    assert {m.mitigation_id for m in found[SAFETY]} == {"M1", "M2"}
    assert [m.mitigation_id for m in found[DT]] == ["M4"]
    assert found[MISINFO] == []
    scores = [m.score for m in found[SAFETY]]
    assert all(s is not None for s in scores)
    assert scores == sorted(scores, reverse=True)
    assert found[SAFETY][0].source_url
    assert found[SAFETY][0].risk_domain == SAFETY


def test_recommend_empty_actor_filter_keeps_all_and_cuts_to_per_domain(
    mitigation_service: MitigationService,
) -> None:
    """`actors=()` keeps every actor; `per_domain` caps the list."""
    every = mitigation_service.recommend(TEXT, [SAFETY], actors=(), per_domain=3)
    assert {m.mitigation_id for m in every[SAFETY]} == {"M1", "M2", "M3"}
    one = mitigation_service.recommend(TEXT, [SAFETY], actors=(), per_domain=1)
    assert len(one[SAFETY]) == 1


def test_recommend_is_cached(mitigation_service: MitigationService, embedder) -> None:
    """A repeated request is served from the cache without embedding again."""
    first = mitigation_service.recommend(TEXT, [SAFETY])
    before = embedder.queries
    assert mitigation_service.recommend(TEXT, [SAFETY]) == first
    assert embedder.queries == before


@pytest.mark.parametrize(
    ("text", "domains", "per_domain"),
    [
        ("  ", [SAFETY], None),
        (TEXT, ["8. Unknown"], None),
        (TEXT, [SAFETY], 11),
        (TEXT, [SAFETY], 0),
    ],
)
def test_recommend_rejects_invalid_input(
    mitigation_service: MitigationService,
    text: str,
    domains: list[str],
    per_domain: int | None,
) -> None:
    """Blank text, unknown domains and out-of-range sizes raise InputValidationError."""
    with pytest.raises(InputValidationError):
        mitigation_service.recommend(text, domains, per_domain=per_domain)


def test_recommend_no_domains_is_empty(mitigation_service: MitigationService) -> None:
    """No requested domain yields an empty mapping."""
    assert mitigation_service.recommend(TEXT, []) == {}


def test_stale_hits_are_dropped(
    db: Database,
    embedder,
    mitigation_store: QdrantVectorStore,
    cache: CacheService,
    versions: DataVersionProvider,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Hits missing in MySQL are dropped with a warning."""
    service = MitigationService(
        db, embedder, GhostStore(mitigation_store), cache, versions, per_domain=2, max_k=10
    )
    with caplog.at_level("WARNING"):
        found = service.recommend(TEXT, [SAFETY])
    assert {m.mitigation_id for m in found[SAFETY]} == {"M1", "M2"}
    assert "stale" in caplog.text


def test_similar_without_domain_searches_all(mitigation_service: MitigationService) -> None:
    """Without a domain, uncoded mitigations are reachable too; with one, the filter holds."""
    every = mitigation_service.similar("Not tied to a risk domain", actors=(), limit=5)
    assert "M5" in {m.mitigation_id for m in every}
    only = mitigation_service.similar(TEXT, risk_domain=DT, limit=5)
    assert [m.mitigation_id for m in only] == ["M4"]
    with pytest.raises(InputValidationError):
        mitigation_service.similar(TEXT, risk_domain="nope")


def test_search_pages_with_filters(mitigation_service: MitigationService) -> None:
    """Search delegates to the repository with domain/actor filters and keyset paging."""
    page = mitigation_service.search(risk_domains=[SAFETY], limit=2)
    assert len(page.items) == 2
    assert page.next_cursor is not None
    rest = mitigation_service.search(risk_domains=[SAFETY], cursor=page.next_cursor, limit=2)
    ids = {m.mitigation_id for m in [*page.items, *rest.items]}
    assert ids == {"M1", "M2", "M3"}
    deployers = mitigation_service.search(actors=["Deployer"], limit=10)
    assert {m.mitigation_id for m in deployers.items} == {"M2", "M4", "M5"}
    with pytest.raises(InputValidationError):
        mitigation_service.search(risk_domains=["bogus"])


def test_constructor_rejects_bad_limits(
    db: Database, embedder, mitigation_store, cache, versions
) -> None:
    """per_domain must lie within 1..max_k."""
    with pytest.raises(InputValidationError):
        MitigationService(db, embedder, mitigation_store, cache, versions, per_domain=5, max_k=4)
