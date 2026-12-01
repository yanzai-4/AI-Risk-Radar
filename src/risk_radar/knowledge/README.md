# risk_radar.knowledge

Curated, versioned knowledge shipped with the package.

## Contents
- `checklists.yaml`: one pre-deployment mitigation section per MIT AI Risk Repository domain (`domain`, `summary`,
  `items[id, title, detail]`). Wording is original guidance, not legal advice.
- `checklists.py`: `ChecklistItem`, `ChecklistSection` (frozen pydantic models with `to_dict()`), and
  `ChecklistProvider(path=None)`:
  - `all()` returns every section in file order;
  - `for_domains(domains)` returns the sections in the requested order (duplicates collapsed, known domains without
    a section skipped).

## Invariants
- The file is read and validated once per provider, lazily, under a lock (double-checked); later file changes are
  not picked up until a new provider is created.
- Domains must be canonical labels from `risk_radar.domain.risk.MIT_RISK_DOMAINS`; domains and item ids are unique;
  every section has at least one item.

## Errors
- Unreadable file, invalid YAML, unknown domain, duplicate domain or item id, empty items -> `ConfigurationError`
  (with the validation errors in `details`).
- `for_domains` with a label that is not an MIT domain -> `InputValidationError`.

Last updated: v0.0.8
