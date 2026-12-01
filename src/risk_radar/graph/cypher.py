"""Cypher statements (named constants) and pure row-to-parameter builders for the graph."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any, TypeVar

from risk_radar.domain.enums import EntityRole
from risk_radar.graph.base import (
    GraphEntity,
    GraphEntityLink,
    GraphIncident,
    GraphReportLink,
    GraphRiskLink,
)

T = TypeVar("T")

NODE_LABELS: tuple[str, ...] = ("Incident", "Entity", "RiskDomain", "RiskSubdomain", "Report")
REL_TYPES: tuple[str, ...] = (
    "DEPLOYED",
    "DEVELOPED",
    "HARMED",
    "IN_SUBDOMAIN",
    "PART_OF",
    "IN_DOMAIN",
    "ABOUT",
    "DUPLICATE_OF",
)

SCHEMA_STATEMENTS: tuple[str, ...] = (
    "CREATE CONSTRAINT incident_id_unique IF NOT EXISTS "
    "FOR (n:Incident) REQUIRE n.incident_id IS UNIQUE",
    "CREATE CONSTRAINT entity_slug_unique IF NOT EXISTS FOR (n:Entity) REQUIRE n.slug IS UNIQUE",
    "CREATE CONSTRAINT risk_domain_name_unique IF NOT EXISTS "
    "FOR (n:RiskDomain) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT risk_subdomain_name_unique IF NOT EXISTS "
    "FOR (n:RiskSubdomain) REQUIRE n.name IS UNIQUE",
    "CREATE CONSTRAINT report_number_unique IF NOT EXISTS "
    "FOR (n:Report) REQUIRE n.report_number IS UNIQUE",
    "CREATE INDEX incident_is_deleted IF NOT EXISTS FOR (n:Incident) ON (n.is_deleted)",
    "CREATE INDEX entity_is_deleted IF NOT EXISTS FOR (n:Entity) ON (n.is_deleted)",
    "CREATE INDEX report_is_deleted IF NOT EXISTS FOR (n:Report) ON (n.is_deleted)",
)

_LIVE = "n.sync_run_id = $run_id, n.is_deleted = false, n.deleted_at = null"
_LIVE_REL = "r.sync_run_id = $run_id, r.is_deleted = false, r.deleted_at = null"

MERGE_INCIDENTS = (
    "UNWIND $rows AS row MERGE (n:Incident {incident_id: row.incident_id}) "
    "SET n.title = row.title, n.incident_date = row.incident_date, n.year = row.year, "
    + _LIVE
    + " RETURN count(n) AS written"
)
MERGE_ENTITIES = (
    "UNWIND $rows AS row MERGE (n:Entity {slug: row.slug}) "
    "SET n.display_name = row.display_name, " + _LIVE + " RETURN count(n) AS written"
)
MERGE_RISK_DOMAINS = (
    "UNWIND $rows AS row MERGE (n:RiskDomain {name: row.name}) SET "
    + _LIVE
    + " RETURN count(n) AS written"
)
MERGE_RISK_SUBDOMAINS = (
    "UNWIND $rows AS row MERGE (n:RiskSubdomain {name: row.name}) SET "
    + _LIVE
    + " RETURN count(n) AS written"
)
MERGE_REPORTS = (
    "UNWIND $rows AS row MERGE (n:Report {report_number: row.report_number}) "
    "SET n.title = row.title, n.source_domain = row.source_domain, "
    + _LIVE
    + " RETURN count(n) AS written"
)

_ENTITY_TO_INCIDENT = (
    "UNWIND $rows AS row MATCH (e:Entity {slug: row.slug}) "
    "MATCH (i:Incident {incident_id: row.incident_id}) MERGE (e)-[r:%s]->(i) SET "
    + _LIVE_REL
    + " RETURN count(r) AS written"
)
MERGE_DEPLOYED = _ENTITY_TO_INCIDENT % "DEPLOYED"
MERGE_DEVELOPED = _ENTITY_TO_INCIDENT % "DEVELOPED"
MERGE_HARMED = (
    "UNWIND $rows AS row MATCH (e:Entity {slug: row.slug}) "
    "MATCH (i:Incident {incident_id: row.incident_id}) MERGE (i)-[r:HARMED]->(e) SET "
    + _LIVE_REL
    + " RETURN count(r) AS written"
)
MERGE_IN_SUBDOMAIN = (
    "UNWIND $rows AS row MATCH (i:Incident {incident_id: row.incident_id}) "
    "MATCH (s:RiskSubdomain {name: row.subdomain}) MERGE (i)-[r:IN_SUBDOMAIN]->(s) SET "
    + _LIVE_REL
    + " RETURN count(r) AS written"
)
MERGE_PART_OF = (
    "UNWIND $rows AS row MATCH (s:RiskSubdomain {name: row.subdomain}) "
    "MATCH (d:RiskDomain {name: row.domain}) MERGE (s)-[r:PART_OF]->(d) SET "
    + _LIVE_REL
    + " RETURN count(r) AS written"
)
MERGE_IN_DOMAIN = (
    "UNWIND $rows AS row MATCH (i:Incident {incident_id: row.incident_id}) "
    "MATCH (d:RiskDomain {name: row.domain}) MERGE (i)-[r:IN_DOMAIN]->(d) SET "
    + _LIVE_REL
    + " RETURN count(r) AS written"
)
MERGE_ABOUT = (
    "UNWIND $rows AS row MATCH (p:Report {report_number: row.report_number}) "
    "MATCH (i:Incident {incident_id: row.incident_id}) MERGE (p)-[r:ABOUT]->(i) SET "
    + _LIVE_REL
    + " RETURN count(r) AS written"
)
MERGE_DUPLICATE_OF = (
    "UNWIND $rows AS row MATCH (i:Incident {incident_id: row.incident_id}) "
    "MATCH (c:Incident {incident_id: row.canonical_incident_id}) "
    "MERGE (i)-[r:DUPLICATE_OF]->(c) SET " + _LIVE_REL + " RETURN count(r) AS written"
)

ENTITY_LINK_STATEMENTS: dict[EntityRole, str] = {
    EntityRole.DEPLOYER: MERGE_DEPLOYED,
    EntityRole.DEVELOPER: MERGE_DEVELOPED,
    EntityRole.HARMED: MERGE_HARMED,
}

SWEEP_NODES: dict[str, str] = {
    label: (
        f"MATCH (n:{label}) WHERE coalesce(n.sync_run_id, '') <> $run_id "
        "AND coalesce(n.is_deleted, false) = false "
        "SET n.is_deleted = true, n.deleted_at = datetime() RETURN count(n) AS deleted"
    )
    for label in NODE_LABELS
}
SWEEP_RELATIONSHIPS = (
    "MATCH ()-[r:" + "|".join(REL_TYPES) + "]->() "
    "WHERE coalesce(r.sync_run_id, '') <> $run_id AND coalesce(r.is_deleted, false) = false "
    "SET r.is_deleted = true, r.deleted_at = datetime() RETURN count(r) AS deleted"
)

LIVE_INCIDENT = (
    "MATCH (i:Incident {incident_id: $incident_id}) WHERE i.is_deleted = false "
    "RETURN i.incident_id AS incident_id"
)

_RELATED_BRANCH = (
    "MATCH {path} WHERE o <> i AND o.is_deleted = false AND x.is_deleted = false "
    "AND r1.is_deleted = false AND r2.is_deleted = false "
    "AND NOT EXISTS {{ MATCH (o)-[d:DUPLICATE_OF]->() WHERE d.is_deleted = false }} "
    "RETURN o, {weight} AS weight, '{prefix}:' + x.{key} AS reason"
)
RELATED_INCIDENTS = (
    "MATCH (i:Incident {incident_id: $incident_id}) WHERE i.is_deleted = false "
    "CALL (i) { "
    + " UNION ALL ".join(
        (
            _RELATED_BRANCH.format(
                path="(i)<-[r1:DEPLOYED]-(x:Entity)-[r2:DEPLOYED]->(o:Incident)",
                weight=3,
                prefix="deployer",
                key="slug",
            ),
            _RELATED_BRANCH.format(
                path="(i)<-[r1:DEVELOPED]-(x:Entity)-[r2:DEVELOPED]->(o:Incident)",
                weight=2,
                prefix="developer",
                key="slug",
            ),
            _RELATED_BRANCH.format(
                path="(i)-[r1:IN_SUBDOMAIN]->(x:RiskSubdomain)<-[r2:IN_SUBDOMAIN]-(o:Incident)",
                weight=1,
                prefix="subdomain",
                key="name",
            ),
            _RELATED_BRANCH.format(
                path="(i)-[r1:HARMED]->(x:Entity)<-[r2:HARMED]-(o:Incident)",
                weight=1,
                prefix="harmed",
                key="slug",
            ),
        )
    )
    + " } "
    "WITH o, sum(weight) AS score, collect(reason) AS reasons "
    "RETURN o.incident_id AS incident_id, o.title AS title, score, reasons "
    "ORDER BY score DESC, incident_id ASC LIMIT $limit"
)

LIVE_ENTITY = (
    "MATCH (e:Entity {slug: $slug}) WHERE e.is_deleted = false "
    "RETURN e.slug AS slug, e.display_name AS display_name"
)
_ORG_INCIDENTS = (
    "MATCH (e:Entity {slug: $slug})-[r:DEPLOYED|DEVELOPED|HARMED]-(i:Incident) "
    "WHERE r.is_deleted = false AND i.is_deleted = false "
)
ORG_INCIDENTS_BY_ROLE = (
    _ORG_INCIDENTS + "RETURN type(r) AS rel, count(DISTINCT i) AS incidents ORDER BY rel"
)
ORG_TOP_RISK_DOMAINS = (
    _ORG_INCIDENTS + "WITH DISTINCT i CALL (i) { "
    "MATCH (i)-[a:IN_SUBDOMAIN]->(:RiskSubdomain)-[b:PART_OF]->(d:RiskDomain) "
    "WHERE a.is_deleted = false AND b.is_deleted = false RETURN d.name AS domain "
    "UNION "
    "MATCH (i)-[a:IN_DOMAIN]->(d:RiskDomain) WHERE a.is_deleted = false RETURN d.name AS domain "
    "} "
    "RETURN domain, count(DISTINCT i) AS incidents ORDER BY incidents DESC, domain ASC "
    "LIMIT $limit"
)
ORG_CO_INVOLVED = (
    _ORG_INCIDENTS + "WITH DISTINCT e, i "
    "MATCH (i)-[r2:DEPLOYED|DEVELOPED|HARMED]-(o:Entity) "
    "WHERE o <> e AND r2.is_deleted = false AND o.is_deleted = false "
    "RETURN o.slug AS slug, count(DISTINCT i) AS incidents "
    "ORDER BY incidents DESC, slug ASC LIMIT $limit"
)

COUNT_LIVE_NODES = (
    "MATCH (n) WHERE n.is_deleted = false UNWIND labels(n) AS label RETURN label, count(*) AS total"
)
PING = "RETURN 1 AS ok"

REL_TO_ROLE: dict[str, EntityRole] = {
    "DEPLOYED": EntityRole.DEPLOYER,
    "DEVELOPED": EntityRole.DEVELOPER,
    "HARMED": EntityRole.HARMED,
}


def batched(rows: Sequence[T], size: int) -> Iterator[Sequence[T]]:
    """Yield consecutive slices of at most `size` rows."""
    if size < 1:
        raise ValueError("batch size must be >= 1")
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def incident_rows(incidents: Sequence[GraphIncident]) -> list[dict[str, Any]]:
    """Convert incidents to MERGE parameter rows."""
    return [
        {
            "incident_id": i.incident_id,
            "title": i.title,
            "incident_date": i.incident_date,
            "year": i.year,
        }
        for i in incidents
    ]


def duplicate_rows(incidents: Sequence[GraphIncident]) -> list[dict[str, Any]]:
    """Return DUPLICATE_OF rows for incidents pointing at a different canonical incident."""
    return [
        {"incident_id": i.incident_id, "canonical_incident_id": i.canonical_incident_id}
        for i in incidents
        if i.canonical_incident_id is not None and i.canonical_incident_id != i.incident_id
    ]


def entity_rows(entities: Sequence[GraphEntity]) -> list[dict[str, Any]]:
    """Convert entities to MERGE parameter rows."""
    return [{"slug": e.slug, "display_name": e.display_name} for e in entities]


def entity_link_rows(
    links: Sequence[GraphEntityLink],
) -> dict[EntityRole, list[dict[str, Any]]]:
    """Group entity links by role into de-duplicated parameter rows."""
    grouped: dict[EntityRole, dict[tuple[int, str], dict[str, Any]]] = {
        role: {} for role in EntityRole
    }
    for link in links:
        key = (link.incident_id, link.slug)
        grouped[EntityRole(link.role)][key] = {"incident_id": link.incident_id, "slug": link.slug}
    return {role: list(rows.values()) for role, rows in grouped.items()}


def risk_rows(links: Sequence[GraphRiskLink]) -> dict[str, list[dict[str, Any]]]:
    """Split risk links into domain/subdomain node rows and their three edge kinds."""
    domains: dict[str, None] = {}
    subdomains: dict[str, None] = {}
    part_of: dict[tuple[str, str], dict[str, Any]] = {}
    in_sub: dict[tuple[int, str], dict[str, Any]] = {}
    in_dom: dict[tuple[int, str], dict[str, Any]] = {}
    for link in links:
        domains[link.risk_domain] = None
        if link.risk_subdomain:
            subdomains[link.risk_subdomain] = None
            part_of[(link.risk_subdomain, link.risk_domain)] = {
                "subdomain": link.risk_subdomain,
                "domain": link.risk_domain,
            }
            in_sub[(link.incident_id, link.risk_subdomain)] = {
                "incident_id": link.incident_id,
                "subdomain": link.risk_subdomain,
            }
        else:
            in_dom[(link.incident_id, link.risk_domain)] = {
                "incident_id": link.incident_id,
                "domain": link.risk_domain,
            }
    return {
        "domains": [{"name": name} for name in domains],
        "subdomains": [{"name": name} for name in subdomains],
        "part_of": list(part_of.values()),
        "in_subdomain": list(in_sub.values()),
        "in_domain": list(in_dom.values()),
    }


def report_rows(reports: Sequence[GraphReportLink]) -> list[dict[str, Any]]:
    """Convert reports to node rows (the ABOUT edge uses the same rows)."""
    return [
        {
            "report_number": r.report_number,
            "incident_id": r.incident_id,
            "title": r.title,
            "source_domain": r.source_domain,
        }
        for r in reports
    ]
