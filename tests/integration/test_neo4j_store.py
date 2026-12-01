"""Integration tests for Neo4jGraphStore against the throw-away neo4j-test container (7688)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from risk_radar.core.config import Neo4jSettings
from risk_radar.core.errors import NotFoundError
from risk_radar.domain.enums import EntityRole
from risk_radar.graph.base import (
    GraphEntity,
    GraphEntityLink,
    GraphIncident,
    GraphReportLink,
    GraphRiskLink,
    GraphSnapshot,
)
from risk_radar.graph.neo4j_store import Neo4jGraphStore, build_neo4j_driver

pytestmark = pytest.mark.integration


@pytest.fixture
def store(neo4j_test_settings: Neo4jSettings) -> Iterator[Neo4jGraphStore]:
    """Yield a store on a wiped test database."""
    assert neo4j_test_settings.uri.endswith(":7688"), "tests must never use the app graph"
    driver = build_neo4j_driver(neo4j_test_settings)
    driver.execute_query("MATCH (n) DETACH DELETE n", database_=neo4j_test_settings.database)
    s = Neo4jGraphStore(
        driver, database=neo4j_test_settings.database, batch_size=2, query_timeout_seconds=15
    )
    s.ensure_schema()
    yield s
    s.close()


def _snapshot(include_4: bool = True) -> GraphSnapshot:
    """Build a small snapshot; incident 4 can be dropped to test the sweep."""
    incidents = [
        GraphIncident(1, "Car crash", "2018-03-18", 2018),
        GraphIncident(2, "Car crash 2", "2020-01-01", 2020),
        GraphIncident(3, "Bias", None, 2021),
        GraphIncident(5, "Dup of 1", None, 2018, canonical_incident_id=1),
    ]
    links = [
        GraphEntityLink(1, "uber", EntityRole.DEPLOYER),
        GraphEntityLink(2, "uber", EntityRole.DEPLOYER),
        GraphEntityLink(5, "uber", EntityRole.DEPLOYER),
        GraphEntityLink(1, "volvo", EntityRole.DEVELOPER),
        GraphEntityLink(3, "volvo", EntityRole.DEVELOPER),
        GraphEntityLink(1, "pedestrians", EntityRole.HARMED),
        GraphEntityLink(2, "pedestrians", EntityRole.HARMED),
    ]
    risks = [
        GraphRiskLink(1, "7. Safety", "7.3 Lack of capability"),
        GraphRiskLink(2, "7. Safety", "7.3 Lack of capability"),
        GraphRiskLink(3, "1. Discrimination", None),
    ]
    reports = [GraphReportLink(10, 1, "r", "example.com")]
    if include_4:
        incidents.append(GraphIncident(4, "Removed later", None, 2022))
        links.append(GraphEntityLink(4, "uber", EntityRole.DEPLOYER))
        reports.append(GraphReportLink(11, 4, "r4", None))
    entities = [
        GraphEntity("uber", "Uber"),
        GraphEntity("volvo", "Volvo"),
        GraphEntity("pedestrians", "Pedestrians"),
    ]
    return GraphSnapshot(incidents, entities, links, risks, reports)


def _graph_state(store: Neo4jGraphStore) -> list[tuple]:
    """Return a comparable dump of every relationship with its flags."""
    records, _, _ = store._driver.execute_query(
        "MATCH (a)-[r]->(b) RETURN elementId(a) AS a, type(r) AS t, elementId(b) AS b, "
        "r.is_deleted AS d ORDER BY a, t, b"
    )
    return [tuple(r.values()) for r in records]


def test_ensure_schema_idempotent(store: Neo4jGraphStore) -> None:
    """Running ensure_schema twice is harmless."""
    store.ensure_schema()
    store.health()


def test_sync_idempotent(store: Neo4jGraphStore) -> None:
    """Second sync of the same snapshot soft-deletes nothing and keeps the graph identical."""
    first = store.sync(_snapshot(), run_id="r1")
    assert first.nodes_written == 5 + 3 + 2 + 1 + 2
    assert first.nodes_soft_deleted == 0
    state = _graph_state(store)
    second = store.sync(_snapshot(), run_id="r2")
    assert (second.nodes_soft_deleted, second.relationships_soft_deleted) == (0, 0)
    assert second.relationships_written == first.relationships_written
    assert _graph_state(store) == state
    assert store.counts() == {
        "Incident": 5,
        "Entity": 3,
        "RiskDomain": 2,
        "RiskSubdomain": 1,
        "Report": 2,
    }


def test_sweep_soft_deletes_removed_incident(store: Neo4jGraphStore) -> None:
    """Dropping incident 4 soft-deletes it, its report and their edges."""
    store.sync(_snapshot(), run_id="r1")
    stats = store.sync(_snapshot(include_4=False), run_id="r2")
    assert stats.nodes_soft_deleted == 2
    assert stats.relationships_soft_deleted == 2
    records, _, _ = store._driver.execute_query(
        "MATCH (i:Incident {incident_id: 4}) "
        "RETURN i.is_deleted AS d, i.deleted_at IS NOT NULL AS t"
    )
    assert records[0]["d"] is True
    assert records[0]["t"] is True
    assert store.counts()["Incident"] == 4
    with pytest.raises(NotFoundError):
        store.related_incidents(4)
    stats = store.sync(_snapshot(), run_id="r3")
    assert store.counts()["Incident"] == 5


def test_related_incidents_scoring(store: Neo4jGraphStore) -> None:
    """Shared deployer=3, developer=2, subdomain=1, harmed=1; duplicates excluded."""
    store.sync(_snapshot(), run_id="r1")
    related = {r.incident_id: r for r in store.related_incidents(1)}
    assert set(related) == {2, 3, 4}
    assert related[2].score == 5.0
    assert related[2].reasons == (
        "deployer:uber",
        "harmed:pedestrians",
        "subdomain:7.3 Lack of capability",
    )
    assert related[4].score == 3.0
    assert related[3].score == 2.0
    assert related[3].reasons == ("developer:volvo",)
    assert [r.incident_id for r in store.related_incidents(1, limit=1)] == [2]
    with pytest.raises(NotFoundError):
        store.related_incidents(999)


def test_organization_profile(store: Neo4jGraphStore) -> None:
    """Profile counts incidents by role, risk domains and co-involved entities."""
    store.sync(_snapshot(), run_id="r1")
    profile = store.organization_profile("uber")
    assert profile.display_name == "Uber"
    assert profile.incidents_by_role == {"deployer": 4}
    assert profile.top_risk_domains == [("7. Safety", 2)]
    assert profile.co_involved == [("pedestrians", 2), ("volvo", 1)]
    with pytest.raises(NotFoundError):
        store.organization_profile("nobody")
