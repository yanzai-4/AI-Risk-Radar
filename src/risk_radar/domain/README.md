# risk_radar.domain

Pure, immutable types shared by repositories, services and the API. No I/O, no infrastructure imports.

| Module | Symbols |
|---|---|
| `enums.py` | `EntityRole`, `TaxonomyNamespace`, `RiskLabelSource`, `AuditAction`, `RunStatus`, `ChatRole`, `AnswerMode`, `Granularity` |
| `risk.py` | `MIT_RISK_DOMAINS` (the 7 labels exactly as in the AIID snapshot), `normalize_risk_domain`, `risk_domain_of_subdomain` |
| `models.py` | `SearchFilters` (with `validate()`), `IncidentSummary`, `IncidentDetail`, `ReportRef`, `OrganizationRef`, `RiskLabel`, `RiskPrediction`, `SimilarIncident`, `AuditEntry`, `Page[T]` |

Invariants
- All dataclasses are frozen; collections are tuples or read-only mappings.
- `SearchFilters.validate()` raises `InputValidationError` for reversed or out-of-range years and unknown risk domains.

Last updated: v0.0.1
