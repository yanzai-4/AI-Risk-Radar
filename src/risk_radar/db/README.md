# risk_radar.db

MySQL system of record (SQLite in unit tests).

Contract (owned by the main thread): `types.py`, `base.py`, `models.py`, public API of `session.py`
- Mixins: `AuditMixin` (created/updated at+by, optimistic-lock `version`), `SoftDeleteMixin` (`is_deleted`, `deleted_at`, `deleted_by`), `IngestedMixin` (`content_hash`, `source_snapshot_id`, `last_ingest_run_id`).
- Every model declares `__natural_key__`; `AuditLog` and `LLMCallLog` are append-only.
- `Database`: `from_settings`, `sqlite`, `session()` (commit/rollback; maps `StaleDataError` -> `ConflictError`, operational errors -> `DatabaseError`), `create_schema`, `ping`, `dispose`.

Audit listener, dialect helpers, bulk sync and repositories are added in step S2.2.

Last updated: v0.0.1
