# M10 T2: risk-model evaluation results

Output of `tools/evaluate_risk_model.py`, run on 2026-12-16 against the pinned AIID snapshot
`20261123100712` (1,496 incidents with a tracker label, 336 without) with the embedding model
`BAAI/bge-small-en-v1.5`, while production still blended the classifier and the similar incidents
50/50. Plan and gate: `design/M10-MODEL-EVAL-PLAN.md`. The run is deterministic: a second run printed
the same numbers.

## Reading the tables
- Every method is scored on the same 25 folds (5 folds x 5 repeats, seed 42) and fitted inside the
  training split only. "Folds better" is a paired count against `tfidf_logreg`, the active model.
- The single 5-fold run of the production trainer gives 0.609 for `tfidf_logreg`, the number on the
  Model page. The 25-fold mean is 0.600, a tighter estimate of the same thing.
- `neighbour_vote` uses the production `neighbour_distribution` on the 10 most similar training
  incidents. `..._production_pool` adds the 336 incidents without a tracker label to the pool, each
  with the label the fold's classifier predicts for it. This is what production does: the plan's
  finding 3 assumed that such incidents never vote, but `IncidentRepository._label` falls back to
  the active model's prediction, so they do. The effect is small (0.574 against 0.580 at `w = 0.5`).
- "Top-3 hit rate" is the share of held-out incidents whose true type is among the three highest
  scores.

## Findings
1. The classifier alone (0.600) beats the neighbour vote alone (0.528), and the 50/50 blend (0.580)
   was worse than the classifier alone.
2. A blend that gives the classifier 0.75 scores 0.608 with a top-3 hit rate of 0.941. It beats the
   50/50 blend by 0.028 macro-F1 and is better in 23 of the 25 folds. The gate for a new blend
   weight (gain of at least 0.02, top-3 not lower) passes.
3. No new candidate passes its gate. Logistic regression on the embeddings alone is worse (0.581).
   TF-IDF joined with the embeddings gains 0.019 and wins 21 of 25 folds, short of the required
   0.03.
4. With more weight on the classifier, a check shows slightly fewer High types (1.06 per check
   instead of 1.19) and more Elevated ones; the true type is at Elevated or High for 95.5% of
   held-out incidents instead of 93.8%, and at High for 77.4% instead of 79.8%.
5. Rare types stay weak under every method (social harm 0.12 to 0.25), so more labels for them
   remain the real fix.

## Tool output
### Run (5 folds x 5 repeats, seed 42)

1496 labelled incidents, 336 without a source label, 10 neighbours per vote. First repeat (tfidf_logreg): macro-F1 0.609.

#### Classifiers and the neighbour vote

| Method | Macro-F1 (mean ± std, 25 folds) | Accuracy | Top-3 hit rate | Gain vs `tfidf_logreg` | Folds better |
|---|---|---|---|---|---|
| `tfidf_logreg` | 0.600 ± 0.041 | 0.741 | 0.937 | +0.000 | 0/25 |
| `tfidf_linear_svc` | 0.584 ± 0.041 | 0.751 | 0.936 | -0.017 | 8/25 |
| `tfidf_complement_nb` | 0.568 ± 0.042 | 0.739 | 0.941 | -0.032 | 6/25 |
| `embedding_logreg` | 0.581 ± 0.033 | 0.704 | 0.922 | -0.019 | 6/25 |
| `tfidf_embedding_logreg` | 0.619 ± 0.041 | 0.754 | 0.943 | +0.019 | 21/25 |
| `neighbour_vote` | 0.528 ± 0.041 | 0.703 | 0.905 | -0.073 | 1/25 |
| `neighbour_vote_production_pool` | 0.522 ± 0.036 | 0.696 | 0.904 | -0.079 | 0/25 |

#### Blend `w * tfidf_logreg + (1 - w) * neighbour_vote`

| Method | Macro-F1 (mean ± std, 25 folds) | Accuracy | Top-3 hit rate | Gain vs `tfidf_logreg` | Folds better |
|---|---|---|---|---|---|
| `blend_0.00` | 0.528 ± 0.041 | 0.703 | 0.905 | -0.073 | 1/25 |
| `blend_0.25` | 0.545 ± 0.044 | 0.714 | 0.928 | -0.055 | 3/25 |
| `blend_0.50` | 0.580 ± 0.037 | 0.731 | 0.934 | -0.020 | 6/25 |
| `blend_0.75` | 0.608 ± 0.039 | 0.748 | 0.941 | +0.007 | 19/25 |
| `blend_1.00` | 0.600 ± 0.041 | 0.741 | 0.937 | +0.000 | 0/25 |
| `blend_0.50_production_pool` | 0.574 ± 0.041 | 0.726 | 0.934 | -0.027 | 3/25 |

#### Risk levels per check (High >= 0.25, Elevated >= 0.12)

| Method | Domains at High | Domains at Elevated or High | True domain at High | True domain at Elevated or High |
|---|---|---|---|---|
| `blend_0.00` | 1.35 | 1.84 | 0.797 | 0.869 |
| `blend_0.25` | 1.33 | 2.00 | 0.805 | 0.914 |
| `blend_0.50` | 1.19 | 2.21 | 0.798 | 0.938 |
| `blend_0.75` | 1.06 | 2.43 | 0.774 | 0.955 |
| `blend_1.00` | 0.93 | 2.77 | 0.707 | 0.964 |
| `blend_0.50_production_pool` | 1.20 | 2.18 | 0.798 | 0.933 |

#### F1 per risk domain (pooled out-of-fold, mean over repeats)

| Risk domain | Incidents | `tfidf_logreg` | `embedding_logreg` | `tfidf_embedding_logreg` | `neighbour_vote` | `blend_0.50` | `blend_0.50_production_pool` |
|---|---|---|---|---|---|---|---|
| 1. Discrimination and Toxicity | 243 | 0.69 | 0.67 | 0.71 | 0.66 | 0.69 | 0.70 |
| 2. Privacy & Security | 112 | 0.66 | 0.65 | 0.71 | 0.46 | 0.60 | 0.58 |
| 3. Misinformation | 196 | 0.62 | 0.60 | 0.66 | 0.52 | 0.56 | 0.57 |
| 4. Malicious Actors & Misuse | 566 | 0.87 | 0.84 | 0.87 | 0.83 | 0.85 | 0.85 |
| 5. Human-Computer Interaction | 42 | 0.41 | 0.36 | 0.41 | 0.42 | 0.44 | 0.42 |
| 6. Socioeconomic & Environmental Harms | 24 | 0.25 | 0.22 | 0.24 | 0.12 | 0.21 | 0.19 |
| 7. AI system safety, failures, and limitations | 313 | 0.73 | 0.72 | 0.76 | 0.71 | 0.73 | 0.71 |

#### Gate

- `embedding_logreg` vs `tfidf_logreg`: gain -0.019 (need >= 0.03), better in 6/25 folds (need >= 20): no change
- `tfidf_embedding_logreg` vs `tfidf_logreg`: gain +0.019 (need >= 0.03), better in 21/25 folds (need >= 20): no change
- blend w=0.00 vs w=0.50: macro-F1 -0.052 (need >= 0.02), top-3 -0.029 (need >= 0), better in 1/25 folds: no change
- blend w=0.25 vs w=0.50: macro-F1 -0.035 (need >= 0.02), top-3 -0.007 (need >= 0), better in 1/25 folds: no change
- blend w=0.75 vs w=0.50: macro-F1 +0.028 (need >= 0.02), top-3 +0.007 (need >= 0), better in 23/25 folds: PASS
- blend w=1.00 vs w=0.50: macro-F1 +0.020 (need >= 0.02), top-3 +0.003 (need >= 0), better in 19/25 folds: PASS

Production trainer on the same rows (single 5-fold run): `tfidf_logreg` 0.609, `tfidf_linear_svc` 0.584, `tfidf_complement_nb` 0.565.

## After the change (v0.3.33)
T3 set `CLASSIFIER_WEIGHT = 0.75` and `NEIGHBOUR_WEIGHT = 0.25`. The tool reads those constants, so a
rerun compares every other weight against the new one. All numbers above are unchanged, and:
- no other weight passes the gate: against 0.75, w=0.5 is 0.028 lower (better in 2 of 25 folds) and
  w=1.0, the classifier alone, is 0.007 lower (better in 6 of 25 folds);
- with the production pool (incidents without a tracker label vote with their predicted label), the
  shipped blend scores 0.603 ± 0.044 macro-F1, accuracy 0.743 and top-3 0.941; the same pool scored
  0.574 and 0.934 with the old weights.

Last updated: v0.3.33
