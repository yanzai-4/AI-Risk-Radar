# risk_radar.external.legal

Court decisions involving AI-hallucinated material, from Damien Charlotin's AI Hallucination Cases Database
(CC BY 4.0). Read only by the static builder (`tools/build_vendor_static.py` -> `legal-ai-cases.json`); nothing is
stored in MySQL.

## Modules
- `charlotin.py`: `read_cases(path) -> (frame, quality)` with columns `case_id`, `case_name`, `court`, `states`
  (tuple), `decision_date` (datetime64[s]), `parties` (tuple), `ai_tool`, `categories` (tuple of
  "Kind: Subject"), `outcome`, `monetary_penalty`, `legal_field`; sorted by decision date and case id.

## Invariants
- The `Details` column is never loaded, and item descriptions are discarded; only item categories are kept.
- `Party(ies)` / `State(s)` are `;`-separated; `Hallucination Items` are `||`-joined `Category | text` items.
- Repairs (`party_typo`, `ai_tool_case`) and drops (`invalid_case_id`, `missing_case_name`, `invalid_decision_date`,
  `duplicate_case_id`, `unparsed_item`) are counted in the report under table `legal_ai_cases` and logged once at
  WARNING.

Last updated: v0.2.11
