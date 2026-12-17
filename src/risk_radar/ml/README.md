# risk_radar.ml

Risk-domain text classifiers: candidate comparison, training, model registry and the active-model holder.

## Classes
- `base.py` (contract, main thread): `RiskModel`, `ActiveModelProvider`, `TRAINING_COLUMNS`, `PREDICTION_INPUT_COLUMNS`.
- `candidates.py`: `CandidateSpec(name, params, build)`; `build(random_state)` returns an unfitted `Pipeline`.
  `DEFAULT_CANDIDATES` = `tfidf_logreg`, `tfidf_wordchar_logreg` (word TF-IDF joined with character 3-5-gram
  TF-IDF in a `FeatureUnion`, same balanced logistic regression), `tfidf_linear_svc` (calibrated, so probabilities
  exist), `tfidf_complement_nb`. Adding a candidate means adding a spec. `tfidf_wordchar_logreg` was added in v0.3.34
  after `tools/evaluate_risk_model.py` showed +0.03 macro-F1 over `tfidf_logreg` on 25 folds
  (`design/M10-EVAL-RESULTS.md`).
- `model.py`: `SklearnRiskModel(pipeline, labels, version)` implements `RiskModel`; `predict_proba` returns one
  `{label: prob}` per text in `labels` order, renormalised to sum 1; empty input gives `[]`. Read-only, thread-safe.
- `trainer.py`: `ModelTrainer(candidates, *, cv_folds=5, random_state=42)`.
  `evaluate(frame) -> TrainingReport` runs shuffled `StratifiedKFold` CV (`n_jobs=1`) for every candidate; the best is
  the highest mean macro-F1 (ties: first listed). `train(frame)` also fits the best candidate on all rows.
  `training_fingerprint(frame)` lets callers skip retraining unchanged data.
- `baselines.py`: `chance_baselines(class_counts)` returns the expected `macro_f1` and `accuracy` of two no-model
  guessers, `majority` (always the most common class) and `random` (each class as often as it occurs, macro-F1 = 1/K).
  Fewer than two classes, a zero total or a negative count raise `InputValidationError`.
- `registry.py`: `ModelRegistry(db, models_dir)` stores joblib artifacts (`<version>.joblib`, written to a temp file then
  `os.replace`) and `ml_models` rows; `find_by_fingerprint`, `register` (idempotent), `activate` (exactly one active
  row, one transaction), `active_version`, `load`, `load_active`, `report`.
  `ActiveModelHolder` implements `ActiveModelProvider` with an RLock-protected reference swap (`current`, `swap`, `refresh`).

## Flow
`IncidentRepository.training_frame()` → `ModelTrainer.train` → `ModelRegistry.register` → `activate` →
`ActiveModelHolder.refresh` → services call `holder.current().predict_proba(...)`.

## Invariants
- Classes with fewer than `cv_folds` samples are dropped (WARNING, listed in `dropped_labels`); blank labels are ignored.
- `training_fingerprint` = fingerprint of the rows sorted by incident_id `(incident_id, label, sha256(text))` plus
  candidates (names + params), cv_folds, random_state and `library_versions()`; any change forces retraining.
- Version = first 16 hex of fingerprint(training_fingerprint, best name, best params, sklearn version):
  same data gives the same version and identical probabilities.
- Artifacts are loaded only from `models_dir`, and the embedded version must equal the requested one.

## Errors
- Missing training columns → `DataQualityError`; empty frame, no labelled rows or < 2 usable classes → `InputValidationError`.
- Unknown version or missing artifact file → `NotFoundError`; unreadable/mismatched artifact → `DataQualityError`.

Last updated: v0.3.34
