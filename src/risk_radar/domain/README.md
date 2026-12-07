# risk_radar.domain

Pure, immutable types shared by repositories, services and the API. No I/O, no infrastructure imports.

| Module | Symbols |
|---|---|
| `enums.py` | `EntityRole`, `TaxonomyNamespace`, `RiskLabelSource`, `AuditAction`, `RunStatus`, `ChatRole`, `AnswerMode`, `Granularity` |
| `risk.py` | `MIT_RISK_DOMAINS` (the 7 labels exactly as in the AIID snapshot), `MIT_RISK_SUBDOMAINS` (all 24 subdomains of the taxonomy, including 7.2, 7.5 and 7.6 that the snapshot never uses), `normalize_risk_domain`, `normalize_risk_subdomain`, `risk_domain_of_subdomain` |
| `models.py` | `SearchFilters` (with `validate()`), `IncidentSummary`, `IncidentDetail` (optional M8 extras: `links`, `ratings`, `causal`, `gmf`, `cset`), `ReportRef`, `OrganizationRef`, `RiskLabel`, `RiskPrediction`, `SimilarIncident` (optional MIT Tracker `severity`), `AuditEntry`, `Page[T]` (`next_cursor` is an int, or a string for date-ordered pages) |
| `external.py` | M8 constants (`VENDORS`, `DISCLOSURE_KINDS`, `AI_ROLES`, `DISCLOSURE_SETTINGS`, `CAUSAL_DIMENSIONS`) and DTOs for incident links/ratings, causal/GMF/CSET labels, vendor disclosures, MITRE ATLAS techniques, work-activity usage and organization benchmarks |

Invariants
- All dataclasses are frozen; collections are tuples or read-only mappings.
- `SearchFilters.validate()` raises `InputValidationError` for reversed or out-of-range years and unknown risk domains.

Last updated: v0.2.4
