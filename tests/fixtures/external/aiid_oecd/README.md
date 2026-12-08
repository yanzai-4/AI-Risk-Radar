# aiid_oecd fixture

Sample of `site/gatsby-site/migrations/data/oecd_relationships_2026_07_30.json` from the AI Incident
Database repository (https://github.com/responsible-ai-collaborative/aiid, commit a4ab271),
AIID data licensed CC BY-SA 4.0. Rows 1-6 are real and unchanged (incidents 112, 209 x3, 208, 210).

Synthetic quirk rows:
- row 7: exact duplicate of row 1 (`duplicate_key`).
- row 8: non-integer incident id `"abc"` (`invalid_row`).
- row 9: incident 4 linked to a non-OECD host (`invalid_url`).
- row 10: incident 95 with namespace `AIAAIC` (`other_namespace`).
- row 11: incident 1 without `sameAs` / `source_namespace` (`invalid_row`).
