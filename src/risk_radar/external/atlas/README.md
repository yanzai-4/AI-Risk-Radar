# risk_radar.external.atlas

MITRE ATLAS (release pinned in `ExternalSourcesSettings.mitre_atlas`, v6 YAML format) loaded by `load_atlas`
into `atlas_objects` / `atlas_relations` and embedded by `index_atlas` into the `atlas__...` collection.

## Modules
- `reader.py`: `read_atlas(path, quality) -> AtlasFrames`; `load_atlas_yaml(path)` (parse + v6 layout check, errors as `DataQualityError`; also used by `tools/build_vendor_static.py`); `AtlasSource(downloader, pinned)` (ExternalTableSource,
  snapshot id `atlas-<version>`); `plain_text` / `vector_text` (name + Markdown-free description, max 1200 chars).
- `vectors.py`: `AtlasVectorRows(db)` (VectorRowSource, `load_stage="load_atlas"`) for `IndexCollectionStage("index_atlas", ...)`;
  payload `{atlas_id, kind, name}` (+ `content_hash` added by the stage); only techniques and mitigations are embedded.
  The vector-row hash covers the row hash and the display name ("Parent: Sub"), so renaming or re-parenting a
  parent technique re-embeds its sub-techniques.

## Invariants
- Objects: kinds `tactic`, `technique` (incl. sub-techniques), `mitigation`, `case_study`; `platforms` and
  `maturity` only on techniques, `categories` only on mitigations; `point_id = atlas_point_id(atlas_id)`.
- Relations kept with fixed direction: `achieves` technique->tactic, `mitigates` mitigation->technique,
  `specializes` sub-technique->parent, `employs` case study->technique (duplicate triples removed).
  `sequences` (matrix column order, source `ATLAS-matrix`) is not stored. Dangling or kind-mismatched relations
  are dropped and counted. `AtlasSource.load` logs every quality issue except the deliberate
  `relation_type_skipped` in one WARNING (the generic `ExternalTableStage` WARNING lists every dropped rule,
  including that one); a release version that differs from the pin also gets its own WARNING.
- Release 2026.09: 337 objects (16 / 208 / 40 / 73) and 1,302 relations.

Last updated: v0.3.21
