"""Neo4j-backed GraphStore: mark-and-sweep sync and traversal queries."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from neo4j import Driver, GraphDatabase, ManagedTransaction, Query, unit_of_work
from neo4j.exceptions import (
    AuthError,
    Neo4jError,
    ServiceUnavailable,
    SessionExpired,
    TransientError,
)

from risk_radar.core.config import Neo4jSettings
from risk_radar.core.errors import (
    ConfigurationError,
    GraphStoreError,
    NotFoundError,
    RiskRadarError,
)
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.graph import cypher
from risk_radar.graph.base import (
    GraphSnapshot,
    GraphSyncStats,
    OrganizationGraphProfile,
    RelatedIncident,
)

T = TypeVar("T")

_logger = get_logger(__name__)


def _translate(exc: Exception, operation: str) -> RiskRadarError:
    """Map a neo4j driver exception to a domain error."""
    details = {"operation": operation, "error": str(exc)}
    if isinstance(exc, AuthError):
        return ConfigurationError("neo4j authentication failed", details=details)
    if isinstance(exc, (ServiceUnavailable, SessionExpired, TransientError, OSError)):
        return GraphStoreError(f"neo4j {operation} failed", details=details, retryable=True)
    if isinstance(exc, Neo4jError):
        details["neo4j_code"] = exc.code or ""
        return GraphStoreError(f"neo4j {operation} failed", details=details, retryable=False)
    return GraphStoreError(f"neo4j {operation} failed", details=details, retryable=False)


def build_neo4j_driver(settings: Neo4jSettings) -> Driver:
    """Create a driver with timeouts and verify connectivity."""
    driver = GraphDatabase.driver(
        settings.uri,
        auth=(settings.user, settings.password.get_secret_value()),
        connection_timeout=settings.connection_timeout_seconds,
        max_transaction_retry_time=settings.max_transaction_retry_seconds,
    )
    try:
        driver.verify_connectivity()
    except Exception as exc:
        driver.close()
        raise _translate(exc, "verify_connectivity") from exc
    _logger.info("neo4j driver connected", extra=kv(uri=settings.uri))
    return driver


class Neo4jGraphStore:
    """GraphStore implementation over a Neo4j database."""

    def __init__(
        self,
        driver: Driver,
        *,
        database: str,
        batch_size: int,
        query_timeout_seconds: float,
    ) -> None:
        """Bind to `database` using an injected driver."""
        self._driver = driver
        self._database = database
        self._batch_size = batch_size
        self._timeout = query_timeout_seconds

    def _guard(self, operation: str, fn: Callable[[], T]) -> T:
        """Run `fn`, translating driver exceptions at the adapter boundary."""
        try:
            return fn()
        except RiskRadarError:
            raise
        except (Neo4jError, ServiceUnavailable, SessionExpired, OSError) as exc:
            raise _translate(exc, operation) from exc

    def _write(self, work: Callable[[ManagedTransaction], T], operation: str) -> T:
        """Run `work` in a managed (auto-retried) write transaction with the query timeout."""
        tx_fn = unit_of_work(timeout=self._timeout)(work)

        def run() -> T:
            """Open a session and execute the write."""
            with self._driver.session(database=self._database) as session:
                return session.execute_write(tx_fn)

        return self._guard(operation, run)

    def _read(self, work: Callable[[ManagedTransaction], T], operation: str) -> T:
        """Run `work` in a managed read transaction with the query timeout."""
        tx_fn = unit_of_work(timeout=self._timeout)(work)

        def run() -> T:
            """Open a session and execute the read."""
            with self._driver.session(database=self._database) as session:
                return session.execute_read(tx_fn)

        return self._guard(operation, run)

    def _read_rows(self, statement: str, operation: str, **params: Any) -> list[dict[str, Any]]:
        """Run a read statement and return its records as dicts."""

        def work(tx: ManagedTransaction) -> list[dict[str, Any]]:
            """Collect every record of the statement."""
            return [record.data() for record in tx.run(statement, params)]

        return self._read(work, operation)

    def ensure_schema(self) -> None:
        """Create uniqueness constraints and indexes if missing (idempotent)."""

        def run() -> None:
            """Execute each schema statement in an auto-commit transaction."""
            with self._driver.session(database=self._database) as session:
                for statement in cypher.SCHEMA_STATEMENTS:
                    session.run(Query(statement, timeout=self._timeout)).consume()

        self._guard("ensure_schema", run)
        _logger.info("neo4j schema ensured", extra=kv(statements=len(cypher.SCHEMA_STATEMENTS)))

    def _merge(self, statement: str, rows: Sequence[dict[str, Any]], run_id: str) -> int:
        """MERGE rows in batches, each batch in its own managed transaction."""
        written = 0
        for chunk in cypher.batched(rows, self._batch_size):
            batch = list(chunk)

            def work(tx: ManagedTransaction, rows_: list[dict[str, Any]] = batch) -> int:
                """Run one UNWIND batch and return the written count."""
                record = tx.run(statement, {"rows": rows_, "run_id": run_id}).single()
                return int(record["written"]) if record else 0

            written += self._write(work, "sync merge")
            _logger.debug("neo4j batch merged", extra=kv(size=len(batch)))
        return written

    def _sweep(self, statement: str, run_id: str) -> int:
        """Soft-delete everything of one label/type not touched by `run_id`."""

        def work(tx: ManagedTransaction) -> int:
            """Run the sweep statement and return the soft-deleted count."""
            record = tx.run(statement, {"run_id": run_id}).single()
            return int(record["deleted"]) if record else 0

        return self._write(work, "sync sweep")

    def sync(self, snapshot: GraphSnapshot, *, run_id: str) -> GraphSyncStats:
        """MERGE every node/edge tagged with `run_id`, then soft-delete untouched ones."""
        risk = cypher.risk_rows(snapshot.risk_links)
        reports = cypher.report_rows(snapshot.report_links)
        with log_duration(_logger, "neo4j sync", run_id=run_id) as result:
            nodes = self._merge(
                cypher.MERGE_INCIDENTS, cypher.incident_rows(snapshot.incidents), run_id
            )
            nodes += self._merge(
                cypher.MERGE_ENTITIES, cypher.entity_rows(snapshot.entities), run_id
            )
            nodes += self._merge(cypher.MERGE_RISK_DOMAINS, risk["domains"], run_id)
            nodes += self._merge(cypher.MERGE_RISK_SUBDOMAINS, risk["subdomains"], run_id)
            nodes += self._merge(cypher.MERGE_REPORTS, reports, run_id)
            rels = 0
            for role, rows in cypher.entity_link_rows(snapshot.entity_links).items():
                rels += self._merge(cypher.ENTITY_LINK_STATEMENTS[role], rows, run_id)
            rels += self._merge(cypher.MERGE_PART_OF, risk["part_of"], run_id)
            rels += self._merge(cypher.MERGE_IN_SUBDOMAIN, risk["in_subdomain"], run_id)
            rels += self._merge(cypher.MERGE_IN_DOMAIN, risk["in_domain"], run_id)
            rels += self._merge(cypher.MERGE_ABOUT, reports, run_id)
            rels += self._merge(
                cypher.MERGE_DUPLICATE_OF, cypher.duplicate_rows(snapshot.incidents), run_id
            )
            nodes_deleted = sum(
                self._sweep(statement, run_id) for statement in cypher.SWEEP_NODES.values()
            )
            rels_deleted = self._sweep(cypher.SWEEP_RELATIONSHIPS, run_id)
            result.update(
                nodes_written=nodes,
                relationships_written=rels,
                nodes_soft_deleted=nodes_deleted,
                relationships_soft_deleted=rels_deleted,
            )
        return GraphSyncStats(
            nodes_written=nodes,
            relationships_written=rels,
            nodes_soft_deleted=nodes_deleted,
            relationships_soft_deleted=rels_deleted,
        )

    def related_incidents(self, incident_id: int, *, limit: int = 10) -> list[RelatedIncident]:
        """Return incidents sharing deployers (3), developers (2), subdomain or harmed (1)."""
        if not self._read_rows(cypher.LIVE_INCIDENT, "related_incidents", incident_id=incident_id):
            raise NotFoundError("incident not in graph", details={"incident_id": incident_id})
        rows = self._read_rows(
            cypher.RELATED_INCIDENTS, "related_incidents", incident_id=incident_id, limit=limit
        )
        return [
            RelatedIncident(
                incident_id=int(row["incident_id"]),
                title=row["title"] or "",
                score=float(row["score"]),
                reasons=tuple(sorted(set(row["reasons"]))),
            )
            for row in rows
        ]

    def organization_profile(self, slug: str, *, limit: int = 10) -> OrganizationGraphProfile:
        """Return the graph profile of an organization; raise NotFoundError if unknown."""
        found = self._read_rows(cypher.LIVE_ENTITY, "organization_profile", slug=slug)
        if not found:
            raise NotFoundError("organization not in graph", details={"slug": slug})
        roles = self._read_rows(cypher.ORG_INCIDENTS_BY_ROLE, "organization_profile", slug=slug)
        domains = self._read_rows(
            cypher.ORG_TOP_RISK_DOMAINS, "organization_profile", slug=slug, limit=limit
        )
        co = self._read_rows(cypher.ORG_CO_INVOLVED, "organization_profile", slug=slug, limit=limit)
        return OrganizationGraphProfile(
            slug=found[0]["slug"],
            display_name=found[0]["display_name"] or slug,
            incidents_by_role={
                cypher.REL_TO_ROLE[row["rel"]].value: int(row["incidents"]) for row in roles
            },
            top_risk_domains=[(row["domain"], int(row["incidents"])) for row in domains],
            co_involved=[(row["slug"], int(row["incidents"])) for row in co],
        )

    def counts(self) -> dict[str, int]:
        """Return non-deleted node counts per label (zero for absent labels)."""
        rows = self._read_rows(cypher.COUNT_LIVE_NODES, "counts")
        totals = dict.fromkeys(cypher.NODE_LABELS, 0)
        for row in rows:
            totals[row["label"]] = int(row["total"])
        return totals

    def health(self) -> None:
        """Raise GraphStoreError if the graph is unreachable."""
        self._read_rows(cypher.PING, "health")

    def close(self) -> None:
        """Release the driver."""
        self._driver.close()


__all__ = ["Neo4jGraphStore", "build_neo4j_driver"]
