"""Tests for SimilarIncidentSearch."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.db.session import Database
from risk_radar.domain.models import SearchFilters
from risk_radar.services.search import SimilarIncidentSearch, normalize_text
from risk_radar.services.versions import DataVersionProvider

SAFETY = "7. AI system safety, failures, and limitations"


def test_results_ranked_and_hydrated(similar_search: SimilarIncidentSearch) -> None:
    """The self-driving query ranks the autonomous-vehicle incident first with MySQL data."""
    results = similar_search.search("Uber AV killed pedestrian in Arizona", k=3)
    assert results[0].incident.incident_id == 4
    assert results[0].incident.risk is not None
    assert results[0].incident.risk.domain == SAFETY
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)
    assert len(results) == 3


def test_filters_are_applied(similar_search: SimilarIncidentSearch) -> None:
    """Domain and year filters restrict the hits."""
    results = similar_search.search(
        "Uber AV killed pedestrian in Arizona",
        k=10,
        filters=SearchFilters(year_from=2015, year_to=2017, risk_domains=(SAFETY,)),
    )
    assert results
    assert {r.incident.incident_id for r in results} <= {23, 72}


def test_cache_hit_skips_embedding(
    similar_search: SimilarIncidentSearch, embedder, cache: CacheService
) -> None:
    """Same normalised text, k and filters hit the cache: one embedding only."""
    first = similar_search.search("autonomous  bus accident", k=2)
    second = similar_search.search("  autonomous bus accident ", k=2)
    assert first == second
    assert embedder.queries == 1
    similar_search.search("autonomous bus accident", k=3)
    assert embedder.queries == 2
    stats = {s.namespace: s for s in cache.namespace_stats()}["similar"]
    assert stats.loads == 2
    assert stats.hits == 1


def test_new_data_version_invalidates_cache(
    similar_search: SimilarIncidentSearch, embedder, db: Database, fakes: SimpleNamespace
) -> None:
    """A new relational load changes the version and forces a new search."""
    similar_search.search("autonomous bus accident", k=2)
    fakes.record_load(db)
    similar_search.search("autonomous bus accident", k=2)
    assert embedder.queries == 2


def test_stale_hit_dropped_with_warning(
    embedder,
    store,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    fakes: SimpleNamespace,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A vector hit absent from MySQL is dropped and logged as a stale index."""
    search = SimilarIncidentSearch(
        embedder,
        fakes.ExtraHitStore(store, 777777),
        db,
        cache,
        versions,
        max_k=5,
        max_text_chars=500,
    )
    with caplog.at_level(logging.WARNING):
        results = search.search("pedestrian killed", k=3)
    assert 777777 not in {r.incident.incident_id for r in results}
    assert len(results) == 2
    assert "vector index is stale" in caplog.text


@pytest.mark.parametrize(
    ("text", "k", "filters", "message"),
    [
        ("   ", 3, None, "blank"),
        ("x" * 501, 3, None, "too long"),
        ("ok", 0, None, "k out of range"),
        ("ok", 21, None, "k out of range"),
        ("ok", 3, SearchFilters(year_from=2020, year_to=2010), "year_from"),
        ("ok", 3, SearchFilters(risk_domains=("nope",)), "unknown risk domain"),
    ],
)
def test_invalid_input(
    similar_search: SimilarIncidentSearch, text: str, k: int, filters, message: str
) -> None:
    """Blank/long text, k out of range and invalid filters raise InputValidationError."""
    with pytest.raises(InputValidationError, match=message):
        similar_search.search(text, k=k, filters=filters)


def test_normalize_text() -> None:
    """Whitespace runs collapse and ends are stripped."""
    assert normalize_text("  a \n\t b  ") == "a b"
