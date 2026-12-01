"""Tests for OrganizationService."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import GraphStoreError, InputValidationError, NotFoundError
from risk_radar.db.session import Database
from risk_radar.services.organizations import (
    WARN_GRAPH_MISSING,
    WARN_GRAPH_UNAVAILABLE,
    OrganizationService,
)
from risk_radar.services.versions import DataVersionProvider


@pytest.fixture
def make(db: Database, cache: CacheService, versions: DataVersionProvider):
    """Return a factory of services bound to a given graph fake."""
    return lambda graph: OrganizationService(db, graph, cache, versions)


def test_profile_combines_mysql_and_graph(make, fakes: SimpleNamespace) -> None:
    """Role counts and recent incidents come from MySQL; the graph part is attached."""
    graph = fakes.FakeGraph()
    profile = make(graph).profile("google")
    assert profile.organization.slug == "google"
    assert profile.incidents_by_role == {"deployer": 2, "developer": 2}
    assert [i.incident_id for i in profile.recent_incidents] == [1057, 18]
    assert profile.incident_count == 2
    assert profile.graph is not None
    assert profile.graph.incidents_by_role == {"deployer": 2}
    assert profile.warnings == ()
    assert profile.to_dict()["graph"]["top_risk_domains"] == [["1. Discrimination and Toxicity", 2]]


def test_profile_is_cached(make, fakes: SimpleNamespace) -> None:
    """A second call is served from the cache without touching the graph."""
    graph = fakes.FakeGraph()
    service = make(graph)
    assert service.profile("google") is service.profile("google")
    assert graph.calls == 1


def test_profile_survives_graph_failure(make, fakes: SimpleNamespace) -> None:
    """GraphStoreError returns the MySQL part with a warning and is not cached."""
    graph = fakes.FakeGraph(error=GraphStoreError("down"))
    service = make(graph)
    profile = service.profile("google")
    assert profile.graph is None
    assert profile.warnings == (WARN_GRAPH_UNAVAILABLE,)
    assert profile.incidents_by_role["deployer"] == 2
    service.profile("google")
    assert graph.calls == 2


def test_profile_missing_in_graph(make, fakes: SimpleNamespace) -> None:
    """An organization unknown to the graph yields a warning, not an error."""
    profile = make(fakes.FakeGraph(error=NotFoundError("x"))).profile("google")
    assert profile.warnings == (WARN_GRAPH_MISSING,)


def test_profile_errors(make, fakes: SimpleNamespace) -> None:
    """Unknown slugs raise NotFoundError and blank slugs InputValidationError."""
    service = make(fakes.FakeGraph())
    with pytest.raises(NotFoundError):
        service.profile("nobody-at-all")
    with pytest.raises(InputValidationError):
        service.profile("  ")


def test_search_prefix(make, fakes: SimpleNamespace, cache: CacheService) -> None:
    """Prefix search is case-insensitive, cached and validates its input."""
    service = make(fakes.FakeGraph())
    refs = service.search("GOO", limit=5)
    assert [r.slug for r in refs][:1] == ["google"]
    assert service.search("goo", limit=5) == refs
    stats = {s.namespace: s for s in cache.namespace_stats()}["org_search"]
    assert stats.hits == 1
    with pytest.raises(InputValidationError):
        service.search(" ")
    with pytest.raises(InputValidationError):
        service.search("x" * 101)
    with pytest.raises(InputValidationError):
        service.search("g", limit=0)
