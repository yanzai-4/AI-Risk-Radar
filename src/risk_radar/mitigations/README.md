# risk_radar.mitigations

MIT AI Risk Mitigation Repository (snapshot 2026-10-08, 2,206 mitigations from 47 source documents,
CC BY 4.0, https://airisk.mit.edu/ai-risk-mitigations): pinned download, cleaning and the frame contract.

## Modules
- Contract (owned by the main thread): `schema.py`
  - `MITIGATIONS` frame spec (columns of the `mitigations` table, natural key `mitigation_id`).
  - `mitigation_point_id(mitigation_id)`: stable 63-bit integer used as the Qdrant point id.
  - `RISK_DOMAIN_BY_CODE`: workbook "AI Risk Domain code" 1–7 → canonical `MIT_RISK_DOMAINS` label ('X' → none).
  - `DEPLOYER_ACTORS`: implementing actors relevant to teams deploying AI.
  - `ATTRIBUTION`: the CC BY 4.0 credit line every export must include.
- `source.py`: `MitigationWorkbookSource(settings, http, retry, raw_dir).acquire() -> AcquiredWorkbook(path, sha256,
  reused)`, a thin wrapper over `risk_radar.external.base.PinnedDownloader` (pinned mode): reuses
  `raw_dir/AI-Risk-Mitigation-Repository.xlsx` when its sha256 equals the pinned `settings.sha256`; otherwise streams
  the pinned URL (timeout from settings, `RetryPolicy` on 5xx/429/transport errors) into a `.part` file, verifies the
  hash and renames atomically. A `<file>.provenance.json` record is written next to the workbook. `data_version`
  exposes the pinned version.
- `reader.py`: `MitigationReader().read(path) -> MitigationFrame(frame, quality)` (pandas + openpyxl, stateless).
  `clean(raw, documents, quality)` is the pure cleaning step used by `read`.

## Cleaning rules (table `mitigations` in the `DataQualityReport`)
| Rule | Action |
|---|---|
| required columns of the Mitigations / Documents sheets missing | `DataQualityError` listing them |
| all text stripped; blank → NA | — |
| `definition_from_additional_information`: blank definition, "Additional information" present | repaired (moved) |
| `missing_mitigation_id` / `missing_name` / `missing_definition` / `missing_source_id` | dropped |
| `duplicate_mitigation_id` | dropped (first kept) |
| `name_too_long`: name longer than the 1024-char column | dropped |
| `domain_not_coded`: code 'X', blank or unknown | kept, `risk_domain` NA (subdomain NA too) |
| `domain_label_mismatch`: label text not of the code's family ('&' = 'and', plural-insensitive) | kept, code wins |
| 'Unable to Classify' / 'Subdomain not coded' in category columns | NA |
| `unknown_source_id`: Source ID absent from Documents | kept, reference/URL NA |

`source_reference` = Documents "Reference"; `source_url` = URL, else `https://doi.org/<DOI>`. `point_id` and
`content_hash` are computed, then `MITIGATIONS.validate` runs. On the pinned workbook: 2,206 raw rows → 2,124 clean
(402 definitions repaired, 82 dropped without any definition, 24 domain not coded).

## Errors
`DataQualityError` (missing columns, unreadable workbook, downloaded hash mismatch with expected/actual — the existing
file is never replaced and the `.part` file is removed), `NotFoundError` (HTTP 404), `ExternalServiceError`
(other HTTP/transport failures; 4xx other than 429 are not retried).

Last updated: v0.2.4
