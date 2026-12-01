"""Unit tests for the pure graph row builders, batching and statement constants."""

from __future__ import annotations

import pytest

from risk_radar.domain.enums import EntityRole
from risk_radar.graph import cypher
from risk_radar.graph.base import (
    GraphEntity,
    GraphEntityLink,
    GraphIncident,
    GraphReportLink,
    GraphRiskLink,
)


def test_batched_splits_and_rejects_zero() -> None:
    """Batches cover all rows in order; size must be positive."""
    assert [list(b) for b in cypher.batched([1, 2, 3, 4, 5], 2)] == [[1, 2], [3, 4], [5]]
    assert list(cypher.batched([], 3)) == []
    with pytest.raises(ValueError, match="batch size"):
        list(cypher.batched([1], 0))


def test_incident_and_duplicate_rows() -> None:
    """Only real (non-self) canonical ids produce DUPLICATE_OF rows."""
    incidents = [
        GraphIncident(1, "a", "2020-01-01", 2020),
        GraphIncident(2, "b", None, None, canonical_incident_id=1),
        GraphIncident(3, "c", None, None, canonical_incident_id=3),
    ]
    assert cypher.incident_rows(incidents)[1] == {
        "incident_id": 2,
        "title": "b",
        "incident_date": None,
        "year": None,
    }
    assert cypher.duplicate_rows(incidents) == [{"incident_id": 2, "canonical_incident_id": 1}]


def test_entity_rows() -> None:
    """Entities map to slug/display_name rows."""
    assert cypher.entity_rows([GraphEntity("openai", "OpenAI")]) == [
        {"slug": "openai", "display_name": "OpenAI"}
    ]


def test_entity_link_rows_group_and_dedupe() -> None:
    """Links are grouped by role and duplicates removed; every role is present."""
    links = [
        GraphEntityLink(1, "openai", EntityRole.DEPLOYER),
        GraphEntityLink(1, "openai", EntityRole.DEPLOYER),
        GraphEntityLink(1, "openai", EntityRole.DEVELOPER),
    ]
    grouped = cypher.entity_link_rows(links)
    assert grouped[EntityRole.DEPLOYER] == [{"incident_id": 1, "slug": "openai"}]
    assert grouped[EntityRole.DEVELOPER] == [{"incident_id": 1, "slug": "openai"}]
    assert grouped[EntityRole.HARMED] == []


def test_risk_rows_split_subdomain_and_domain_only() -> None:
    """Subdomain links create IN_SUBDOMAIN + PART_OF; domain-only links create IN_DOMAIN."""
    rows = cypher.risk_rows(
        [
            GraphRiskLink(1, "D1", "S1"),
            GraphRiskLink(2, "D1", "S1"),
            GraphRiskLink(3, "D2", None),
        ]
    )
    assert rows["domains"] == [{"name": "D1"}, {"name": "D2"}]
    assert rows["subdomains"] == [{"name": "S1"}]
    assert rows["part_of"] == [{"subdomain": "S1", "domain": "D1"}]
    assert [r["incident_id"] for r in rows["in_subdomain"]] == [1, 2]
    assert rows["in_domain"] == [{"incident_id": 3, "domain": "D2"}]


def test_report_rows() -> None:
    """Reports keep their incident id for the ABOUT edge."""
    assert cypher.report_rows([GraphReportLink(7, 1, "t", None)]) == [
        {"report_number": 7, "incident_id": 1, "title": "t", "source_domain": None}
    ]


def test_statements_are_parameterised_and_cover_every_role() -> None:
    """Merge statements use $rows/$run_id and every role has a statement."""
    assert set(cypher.ENTITY_LINK_STATEMENTS) == set(EntityRole)
    for statement in (cypher.MERGE_INCIDENTS, *cypher.ENTITY_LINK_STATEMENTS.values()):
        assert "UNWIND $rows" in statement
        assert "$run_id" in statement
    assert set(cypher.SWEEP_NODES) == set(cypher.NODE_LABELS)
    assert "DETACH DELETE" not in " ".join(cypher.SWEEP_NODES.values())
