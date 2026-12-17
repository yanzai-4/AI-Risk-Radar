# M10: risk-model evaluation and label provenance

Status: done 2026-12-16. T0 and T1 in v0.3.32 (ruling with sources in `PROGRESS.md`), T2 in v0.3.32
(results in `design/M10-EVAL-RESULTS.md`), T3 in v0.3.33: the blend weight passed the gate and is now
0.75 / 0.25; no new candidate passed, so the embedding candidate was not built. Finding 3 below was
wrong on one point: incidents without a tracker label do vote, with the model's predicted label.
The text below is the plan as written.

## Why another round, and what it is not

The class rubric does not grade model accuracy, and the presentation already explains macro-F1 0.61
honestly (backup B3, v0.3.32). So this round is **not** about chasing a higher number. It has two
goals, in this order:

1. **Make our claims true.** We call the training labels "human labels" on the deck, the site, the
   README and the report. That is very likely wrong (see Finding 1). An instructor who asks "who
   labeled them?" would catch it. This is the highest-value item and costs about an hour.
2. **Measure the score we actually ship.** The risk score is `0.5 × classifier + 0.5 × similar
   incidents`, but we only ever evaluated the classifier half. Measuring the neighbour half and the
   blend tells us whether 50/50 is justified, and is a stronger validation story than any model swap.

Only if goal 2 shows a clear gain (gate below) do we change the production model or the weights.

## Current numbers (production, `GET /api/v1/models/active`, model `304c18936aa4db64`)

| Candidate | Macro-F1 (mean ± std over 5 folds) | Accuracy (fold mean) |
|---|---|---|
| TF-IDF + logistic regression (active) | 0.609 ± 0.041 | 0.744 |
| TF-IDF + linear SVM (calibrated) | 0.584 ± 0.057 | 0.746 |
| TF-IDF + complement naive Bayes | 0.565 ± 0.060 | 0.738 |
| Always guess the most common type | 0.078 | 0.378 |
| Random guess by type frequency | 0.143 | 0.237 |

Per type (pooled out-of-fold, logistic regression): misuse 0.87 (566), safety 0.74 (313),
discrimination 0.69 (243), privacy 0.66 (112), misinformation 0.63 (196), human-computer
interaction 0.44 (42), socioeconomic 0.25 (24). Training data: 1,496 incidents, text =
`f"{title}. {description}"` (`IncidentRepository.training_frame`), seed 42, `StratifiedKFold(5)`.

## Findings that drive the plan

1. **The labels come from an LLM pipeline, not from people.** `IncidentCleaner._join_mit`
   (`ingestion/cleaning.py`) takes `Risk Domain` from the AIID snapshot's MIT classification file
   (rows with `Published == true`). That classification is Simon Mylius's AI Incident Tracker, which
   AIID and MIT describe as produced by "an LLM-based tool" making two calls per incident to Claude
   Sonnet, with spot checks only:
   - https://incidentdatabase.ai/blog/scalable-ai-incident-classification
   - https://airisk.mit.edu/ai-incident-tracker/incident-timeline ("classified by Arcola AI's LLM pipeline")
   - https://simonmylius.com/ai-incident-tracker

   To confirm in T0: what `Published` means in the snapshot (editor approval of the record, or a
   human review of the label?). Until then, treat "human-labeled" as false.

   Consequence for the story: our classifier learns to imitate the tracker's labels from the short
   title and description, while the tracker's LLM read every raw news report. Part of the 0.61 gap is
   that information gap, and part is label noise we cannot measure without a human-checked sample.

2. **The model spread is larger than the gaps between models.** All three candidates are within one
   fold std. Five folds is a noisy estimate; repeated CV gives a tighter one.

3. **The neighbour half has never been evaluated.** `neighbour_distribution`
   (`services/assessment.py`) weights the MIT domains of the 10 most similar incidents by cosine
   score. Similar incidents come from Qdrant over all incidents; the payload carries
   `mit_risk_domain` (`pipeline/stages.py`), so unlabeled incidents contribute nothing. Confirm in T2
   that model predictions never enter the neighbour vote.

## Tasks

Priorities: P0 before the presentation; P1 when there is a free half day; P2 only if P1 passes the
gate. Each task is one commit (`vX.Y.Z 📌 ...`), with a `PROGRESS.md` row; docs/deck-only commits keep
the current version (existing ruling), anything under `src/` bumps the patch version and deploys.

### T0 (P0, ~30 min): confirm label provenance
- Open the snapshot's MIT classification CSV after ingest (see "Setup"; the acquire stage in
  `pipeline/stages.py` shows where it lands) and list its columns; check whether anything besides
  `Published` records a reviewer.
- Read the AIID taxonomy page https://incidentdatabase.ai/taxonomy/mit/ and the tracker's methodology
  page for any human-review statement.
- Write the answer as a `Ruling:` line in `PROGRESS.md` with the source URLs.

### T1 (P0, ~1 h): fix the wording everywhere users see it
Replace "human-labeled" with an accurate phrase, for example "labeled by the MIT AI Incident Tracker
(an LLM pipeline, published in AIID)", short form "tracker-labeled". User-facing places found with
`grep -rn "human-labeled\|labeled by hand\|human label\|human-assigned"`:
- `presentation/build_deck.py`: B3 card `"human-labeled incidents"` and B3 notes; check slide 1-3 and
  15 notes too. Rebuild, render slides, copy the deck to the shared folder.
- `frontend/src/i18n/areas/trends.ts`: `model.what.3` ("Learned from incidents that people labeled by
  hand"), plus any trends/legend text that says "human".
- `README.md` line 39 ("1,496 human labels").
- `docs/report/report.md` (lines 15, 101, 162) and rebuild both PDFs the way the v0.3.30 (docs) row
  describes.
- Keep the internal identifier `label_source = "human"` (API values, column names): renaming it is an
  API change for no user benefit. Record that as a `Ruling:` and document the meaning ("source label
  from the MIT tracker") in `analytics/README.md`.
- Update the B3 speaker answer: "trained on 1,496 incidents labeled by the MIT tracker's LLM
  pipeline; our model only sees the title and description, the tracker read every news report".
- Note: the web change only goes live once Amplify deploys again (see PROGRESS known issues).

### T2 (P1, ~half day): offline evaluation tool, no production change
New manual tool `tools/evaluate_risk_model.py` (same style as `tools/calibrate_work_activities.py`:
module docstring with usage, builds a `Container`, prints Markdown). It reads
`uow.incidents.training_frame()` and embeds texts with `build_embedder` (the same fastembed model the
app uses, 384-d). All comparisons use the **same folds**: `RepeatedStratifiedKFold(n_splits=5,
n_repeats=5, random_state=42)`, everything fitted inside the training split only.

Report, per method: macro-F1 mean ± std over the 25 folds, accuracy, per-type F1, and **top-3 hit
rate** (true type among the 3 highest scores; the result page leads with the top risks, so this is
closer to what users see).

Methods:
1. The three existing candidates (`DEFAULT_CANDIDATES`), for the tighter estimate.
2. Logistic regression on the embeddings (`class_weight="balanced"`), and TF-IDF features
   concatenated with the embeddings.
3. Neighbour vote: for each test incident, the 10 training incidents with the highest cosine
   similarity, weighted by score, exactly like `neighbour_distribution` (import and reuse it, or
   reuse its arithmetic through a small adapter; do not copy the logic).
4. Blend `w × classifier + (1 − w) × neighbour share` for `w ∈ {0, 0.25, 0.5, 0.75, 1}`, using the
   active candidate's out-of-fold probabilities; `w = 0.5` is what production does.
5. Optional: TF-IDF text with the first N characters of the incident's news reports appended (does
   more text help the rare types?). Only if 1-4 finish quickly.

Paste the tables into a new `PROGRESS.md` row. No unit test is required for a manual tool, but keep
it deterministic (fixed seeds, sorted inputs) and runnable offline after the first model download.

### Gate after T2
Change production only when the gain is clear relative to the noise:
- New candidate: mean macro-F1 gain ≥ 0.03 over the active model **and** better in at least 20 of
  the 25 folds (paired comparison on the same folds).
- Blend weight: the best `w` beats `w = 0.5` by ≥ 0.02 macro-F1 and does not lower top-3 hit rate.
Otherwise keep everything, and use the T2 numbers only in the deck ("the blend scores X, the
classifier alone Y, the neighbours alone Z").

### T3 (P2, only if the gate passes)
- Blend weight: change `CLASSIFIER_WEIGHT` / `NEIGHBOUR_WEIGHT` in `services/assessment.py`, update
  the B1 slide ("½ and ½"), the Model page formula (`model.formula.*`, `ModelPage.tsx` split bar), the
  report and the assessment tests that assert 0.5.
- Embedding candidate: add a `CandidateSpec` in `ml/candidates.py` whose pipeline gets vectors from
  the app's `Embedder` Protocol. Design points to settle first: the joblib artifact must not pickle
  the fastembed model (inject the embedder at load time, or store only the classifier and embed in
  `SklearnRiskModel`); the training fingerprint must include the embedder model name; unit tests use
  `HashingEmbedder`; prediction latency on the result page must stay acceptable. This touches the ML
  contract (`ml/base.py`), so it is main-thread work.
- Retrain in production with the pipeline (`risk-radar ingest --stages train_model,predict_risks`
  on the host, or let the next deploy's ingest run it), then refresh every number on the deck (B3,
  15 notes), the report and `PROGRESS.md`.

## Not recommended now
- Hand-labeling the rare types: the right long-term fix (and our slide 14 next step), but it takes
  days and its benefit cannot be shown before the presentation. If someone does it, a human-checked
  sample of ~100 incidents per rare type would also measure the tracker's label noise.
- Multi-label classification (a deepfake scam is misuse and misinformation): a data-model change
  across ingestion, API and UI.
- Hyperparameter searches over the TF-IDF candidates: expected gains are below the fold noise and
  risk overfitting to CV.

## Setup on another computer
1. `git clone https://github.com/yanzai-4/AI-Risk-Radar.git`, then `py -3 -m venv .venv` and
   `.venv/Scripts/python.exe -m pip install -r requirements.txt` and `-e . --no-deps`.
2. Copy `.env.example` to `.env` (LF line endings), fill the passwords; no API keys are needed for
   T0-T2.
3. `docker compose up -d`, then `.venv/Scripts/risk-radar.exe init-db` and
   `.venv/Scripts/risk-radar.exe ingest` (downloads the pinned AIID snapshot; first run ~2 minutes
   plus the embedding model download).
4. Sanity check: the training stage log should report 1,496 training rows, and the tool's 5-fold
   numbers for the active candidate must reproduce 0.609 macro-F1 (`random_state=42`). The model
   version hash may differ because the fingerprint includes the Python and library versions.
5. Deck: `cd presentation`, own venv, `pip install -r requirements.txt`, `build_deck.py`
   (see `presentation/README.md`).

Last updated: v0.3.34
