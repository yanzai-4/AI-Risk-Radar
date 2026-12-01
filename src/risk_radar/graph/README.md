# risk_radar.graph

Neo4j knowledge graph of incidents, organizations, MIT risk domains and reports.

## Modules
| File | Contents |
|---|---|
| `base.py` | Contract (main thread): `GraphStore` protocol, `GraphSnapshot` rows, `GraphSyncStats`, `RelatedIncident`, `OrganizationGraphProfile`. |
| `cypher.py` | Every Cypher statement as a named constant plus pure row→parameter builders (`incident_rows`, `entity_link_rows`, `risk_rows`, ...) and `batched`. |
| `neo4j_store.py` | `Neo4jGraphStore`, `build_neo4j_driver(settings)`. |

## Model
Labels `Incident(incident_id)`, `Entity(slug)`, `RiskDomain(name)`, `RiskSubdomain(name)`, `Report(report_number)`
(uniqueness constraints; `is_deleted` indexes). Relationships: `(Entity)-[:DEPLOYED|DEVELOPED]->(Incident)`,
`(Incident)-[:HARMED]->(Entity)`, `(Incident)-[:IN_SUBDOMAIN]->(RiskSubdomain)-[:PART_OF]->(RiskDomain)`,
`(Incident)-[:IN_DOMAIN]->(RiskDomain)` (no subdomain), `(Report)-[:ABOUT]->(Incident)`,
`(Incident)-[:DUPLICATE_OF]->(Incident)`.

## Sync (mark and sweep)
`sync(snapshot, run_id)` MERGEs nodes then relationships with `UNWIND $rows` in batches of `batch_size`, each batch
in a managed write transaction, stamping `sync_run_id=$run_id, is_deleted=false`. It then soft-deletes
(`is_deleted=true, deleted_at=datetime()`) every node/relationship of the known labels/types not stamped by this
run. Nothing is ever physically deleted; a re-appearing item is revived by MERGE. Syncing the same snapshot twice
yields an identical graph and zero soft-deletes.

## Queries
- `related_incidents(id, limit)`: other live, non-duplicate incidents scored by shared deployers (3), developers (2),
  risk subdomain (1), harmed parties (1); `reasons` such as `deployer:openai`.
- `organization_profile(slug, limit)`: incidents per role, top risk domains, top co-involved entities.
- `counts()` (live nodes per label), `health()`, `close()`.
All statements are parameterised; managed transactions carry the query timeout via `unit_of_work(timeout=...)`,
auto-commit schema statements via `neo4j.Query(..., timeout=...)`.

## Errors
`AuthError` → `ConfigurationError`; `ServiceUnavailable`/`SessionExpired`/`TransientError` → retryable
`GraphStoreError`; other `Neo4jError` (e.g. `ClientError`) → non-retryable `GraphStoreError`; unknown incident or
slug → `NotFoundError`.

Last updated: v0.0.5
