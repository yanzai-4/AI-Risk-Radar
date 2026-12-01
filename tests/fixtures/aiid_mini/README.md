# aiid_mini fixture

Small sample of the AI Incident Database snapshot `20261123100712`
(https://incidentdatabase.ai/research/snapshots/), licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Real rows are copied unchanged
except that `reports.csv` `text` and `description` are truncated to five words.

Real incidents: 1, 3, 4, 18, 23, 72, 88, 95, 112, 169, 637, 1057 with all their reports and
their MIT/GMF/CSETv1 classification rows. Real duplicates: 365→95, 342→88, 637→112, 88→1057.
Report 3447 (linked from incident 3) is a real row with an empty URL.

Synthetic quirk rows (ids ≥ 90000, `_id` starts with `SYNTHETIC`):
- incidents 90001: empty date, malformed deployer list `[navya, "uber"`, developers
  `["Facebook","meta"]` (alias + duplicate), padded title, orphan report link 99999.
- incidents 90002: impossible date `2020-13-45`, non-list deployer JSON `{"a": 1}`, empty
  description, reports cell `not a list 90503`, padded harmed slug.
- incidents 90003: blank title (dropped).
- reports 90501 (no title, no source_domain, no epoch date, upper-case URL host/language,
  comma-separated authors), 90502 (no date at all, JSON authors), 90503, x90504 (bad number).
- classifications_MIT: 90001 with unknown domain `9. Space hazards`; 90002 unpublished.
- classifications_GMF: row for unknown incident 99998; second row for incident 1 (duplicate key).
- duplicates: cycle 90010↔90011 and 90012→90010 feeding into it.
