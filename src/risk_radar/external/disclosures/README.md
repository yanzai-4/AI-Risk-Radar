# risk_radar.external.disclosures

Curated AI-vendor disclosures (threat cases, self-reported model incidents, notices) from
`knowledge/disclosures/<vendor>.yaml`, loaded into `vendor_disclosures` and indexed into the
`disclosures__<model>__<dim>` collection.

## Modules
- `source.py`: `DisclosureSource(curated, org_map)` implements `ExternalTableSource` for the `load_disclosures`
  stage. One row per curated entry; `point_id = disclosure_point_id(disclosure_id)`, `mit_risk_domain` derived from
  the subdomain, `organization_slug = org_map.resolve(vendor)`. Inputs are the hashes of the five vendor files and
  `org_map.yaml` (`curated/<relative path>`), so editing any of them reloads the stage. Snapshot id
  `disclosures-<16 hex>`.
- `vectors.py`: `DisclosureVectorRows(db)` (VectorRowSource, `load_stage="load_disclosures"`) for
  `IndexCollectionStage("index_disclosures", ...)`; text `title. summary`, payload `{disclosure_id, vendor, kind,
  mit_risk_domain, published_date}` (+ `content_hash` added by the stage).

## Invariants
- Validation (enums, dates, URLs, summary length, unique ids) happens in `knowledge.curated`; an invalid file fails
  `CuratedLoader` before anything is written.
- Vendors without an organization mapping keep their rows (`organization_slug` null) and are counted as
  `vendor_unmapped` in the quality report.
- Disclosure vectors live only in the `disclosures__…` collection, never in `incidents__…`; disclosures never feed
  the risk score or the LLM summary prompt.

Last updated: v0.2.6
