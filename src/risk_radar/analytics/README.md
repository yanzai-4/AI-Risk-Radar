# risk_radar.analytics

pandas analytics over active incidents: trends, top organizations, risk distribution, label coverage, timelines.

## Classes
- `schema.py` (contract, main thread): column contract of the input frames produced by the db repositories.
- `incident_analytics.py`: `IncidentAnalytics(incidents, entities, *, snapshot_date)`; `TrendResult(frame,
  partial_period_end, total)`.
  - `trend(granularity, year_from, year_to, risk_domains, include_predicted)` → [period, risk_domain, label_source, count];
    period is `YYYY` or `YYYY-MM`; incidents without a year (or month, for monthly) are excluded.
  - `top_organizations(role, n, year_from, year_to, risk_domain)` → [organization_slug, display_name, incidents]
    (distinct incidents, sorted desc then slug; `risk_domain` matches human labels).
  - `risk_distribution(level, year_from, year_to, include_predicted)` → [label, label_source, count, share].
  - `label_coverage()` → [year, total, human_labeled, model_labeled, unlabeled, human_coverage].
  - `organization_timeline(slug)` → [incident_id, incident_date, year, risk_domain, label_source, role] by date.
- `causal.py`: `CAUSAL_FRAME_COLUMNS` (input frame contract owned by this module);
  `causal_trend(frame, dimension, *, granularity, snapshot_date)` → [period, value, incidents] from human MIT causal
  labels only.

## Invariants
- Input frames are never mutated (pandas Copy-on-Write, only derived frames are built).
- `label_source = "human"` (and `human_labeled`, `human_coverage`, "human label" in this package) means the source
  label: the MIT risk domain or causal label that the AIID snapshot publishes for the incident. Those labels come
  from the MIT AI Incident Tracker, an LLM classification pipeline with spot checks; no person labeled them. The
  identifier is kept because it is part of the API (see the ruling in `PROGRESS.md`). `model` is our own classifier.
- The effective label is the human MIT domain (`human`); a prediction (`model`) is used only when there is no human
  label and `include_predicted` is true (timelines always include predictions); otherwise `Unlabeled` / `none`.
- Shares are computed over labelled rows only; the subdomain level uses human labels only.
- `partial_period_end` equals `snapshot_date` when the snapshot year lies inside the result's year range
  (explicit bounds, else the data's range), so the UI can flag the last period as partial.
- Empty inputs return empty frames with the documented columns.

## Errors
- Missing input columns → `DataQualityError`.
- Unknown causal dimension → `InputValidationError`.
- Reversed or out-of-range years, unknown risk domain, `n` outside 1..100, unknown role/granularity/level, blank slug →
  `InputValidationError`.

Last updated: v0.3.34
