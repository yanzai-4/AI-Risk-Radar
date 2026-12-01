# risk_radar.ingestion

Turns an AIID snapshot into a validated `CleanSnapshot` of pandas frames.

Contract (owned by the main thread): `schema.py`
- `FrameSpec` / `ColumnSpec` per frame (`INCIDENTS`, `ORGANIZATIONS`, `INCIDENT_ENTITIES`, `REPORTS`, `INCIDENT_REPORTS`, `CLASSIFICATIONS`, `DUPLICATES`), in foreign-key-safe order `FRAME_SPECS`.
- `CleanSnapshot` (frames + `DataQualityReport`), `with_content_hash`, `frame_to_records` / `iter_records` (pandas NA/NaT -> None, typed per spec).

Implementation modules are added in step S2.1 (see `PLAN.md`).

Last updated: v0.0.1
