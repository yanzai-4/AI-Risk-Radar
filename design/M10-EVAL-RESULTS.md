# M10: risk-model evaluation results

Output of `tools/evaluate_risk_model.py` on the pinned AIID snapshot `20261123100712` (1,496
incidents with a tracker label, 336 without) with the embedding model `BAAI/bge-small-en-v1.5`.
Plan and gate: `design/M10-MODEL-EVAL-PLAN.md`. The tool is deterministic: a second run prints the
same numbers. The tables below are from v0.3.34, which serves `tfidf_wordchar_logreg` and blends
`0.85 * classifier + 0.15 * neighbour share`.

## Reading the tables
- Every method is scored on the same 25 folds (5 folds x 5 repeats, seed 42) and fitted inside the
  training split only. "Folds better" is a paired count on those folds.
- The single 5-fold run of the production trainer gives 0.640 for `tfidf_wordchar_logreg`, the
  number on the Model page. The 25-fold mean is 0.632, a tighter estimate of the same thing.
- The neighbour vote uses the production `neighbour_distribution` on the 10 most similar incidents.
  The labelled pool holds training incidents only. The production pool adds the 336 incidents
  without a tracker label, each with the label the fold's classifier predicts for it; this is what
  production does (`IncidentRepository._label` falls back to the active model's prediction; the
  plan's finding 3 assumed such incidents never vote).
- "Top-3" is the share of held-out incidents whose true type is among the three highest scores.
- All scores measure agreement with the tracker's labels on incident texts. User descriptions of a
  product are a different kind of text, and nothing here measures them.

## Findings
1. Adding character 3-5-grams to the word TF-IDF of the logistic regression lifts macro-F1 from
   0.600 to 0.632 and wins all 25 folds, which passes the gate for a new candidate (gain of at
   least 0.03, better in at least 20 folds). On a second set of 25 folds (seed 2027) the gain was
   0.030 in 23 folds. It became the candidate `tfidf_wordchar_logreg` in v0.3.34.
2. The blend weight: macro-F1 rises with the classifier weight up to about 0.85 and is flat from
   there to 1.0 (0.631 to 0.632 on the production pool). The original even blend scores 0.599,
   0.032 lower, with 74.8% accuracy against 76.9% and 94.0% top-3 against 94.7%. An inner 3-fold
   cross-validation that picks the weight on each training split chose a weight from 0.80 to 1.00
   in 47 of 50 outer folds (two seeds, served classifier, production pool) and never one below 0.65.
3. Production uses 0.85, the lowest weight on the flat part, so the similar incidents keep the
   largest share that costs nothing. The owner chose it over 0.5 and 0.75 after seeing the grid.
4. On label accuracy the neighbour vote adds nothing to this classifier: the blend at 0.85 scores
   the same as the classifier alone. The similar incidents are in the product as evidence the user
   can open, and that is the reason they stay in the score.
5. Embeddings do not help as classifier features: logistic regression on the 384-d embeddings
   scores 0.581, and word TF-IDF joined with the embeddings 0.619, below the served model.
6. With more weight on the classifier, a check shows slightly fewer High types (1.12 per check at
   0.85, 1.23 at 0.5) and the true type is at Elevated or High more often (95.5% against 93.6%).
7. Rare types stay weak under every method (social harm 0.07 to 0.28), so more labels for them
   remain the real fix.

## History
- v0.3.32: first run, with `tfidf_logreg` as the active model and a grid of five weights. Classifier
  0.600, neighbour vote 0.528, even blend 0.580 (0.574 on the production pool), 0.75 blend 0.608
  (0.603).
- v0.3.33: weights changed from 0.5 / 0.5 to 0.75 / 0.25 on that five-weight grid.
- v0.3.34: full grid in steps of 0.05 on both pools, the new candidate, weights 0.85 / 0.15. The
  second seed and the nested weight selection were one-off checks with throwaway scripts; the tool
  itself runs seed 42 only.

## Tool output (v0.3.34)
### Run (5 folds x 5 repeats, seed 42)

1496 labelled incidents, 336 without a source label, 10 neighbours per vote. First repeat (tfidf_wordchar_logreg): macro-F1 0.640.

#### Classifiers and the neighbour vote

| Method | Macro-F1 (mean ± std, 25 folds) | Accuracy | Top-3 hit rate | Gain vs `tfidf_wordchar_logreg` | Folds better |
|---|---|---|---|---|---|
| `tfidf_logreg` | 0.600 ± 0.041 | 0.741 | 0.937 | -0.032 | 0/25 |
| `tfidf_wordchar_logreg` | 0.632 ± 0.043 | 0.764 | 0.947 | +0.000 | 0/25 |
| `tfidf_linear_svc` | 0.584 ± 0.041 | 0.751 | 0.936 | -0.049 | 1/25 |
| `tfidf_complement_nb` | 0.568 ± 0.042 | 0.739 | 0.941 | -0.064 | 2/25 |
| `embedding_logreg` | 0.581 ± 0.033 | 0.704 | 0.922 | -0.051 | 2/25 |
| `tfidf_embedding_logreg` | 0.619 ± 0.041 | 0.754 | 0.943 | -0.013 | 8/25 |
| `neighbour_vote` | 0.528 ± 0.041 | 0.703 | 0.905 | -0.104 | 1/25 |
| `neighbour_vote_production_pool` | 0.526 ± 0.037 | 0.699 | 0.902 | -0.106 | 0/25 |

#### Blend `w * tfidf_wordchar_logreg + (1 - w) * neighbour share`, every weight

The labelled pool holds training incidents only; in the production pool incidents without a source label also vote, with the label the fold's classifier predicts. Production uses w = 0.85; the last two columns compare each weight with it on the production pool.

| w | Labelled pool: macro-F1 | Accuracy | Top-3 | Production pool: macro-F1 | Accuracy | Top-3 | Gain vs w = 0.85 | Folds better |
|---|---|---|---|---|---|---|---|---|
| 0.00 | 0.528 ± 0.041 | 0.703 | 0.905 | 0.526 ± 0.037 | 0.699 | 0.902 | -0.105 | 0/25 |
| 0.05 | 0.536 ± 0.041 | 0.712 | 0.926 | 0.536 ± 0.038 | 0.708 | 0.924 | -0.095 | 0/25 |
| 0.10 | 0.539 ± 0.041 | 0.712 | 0.926 | 0.537 ± 0.038 | 0.711 | 0.925 | -0.093 | 0/25 |
| 0.15 | 0.543 ± 0.040 | 0.715 | 0.927 | 0.541 ± 0.039 | 0.712 | 0.926 | -0.090 | 0/25 |
| 0.20 | 0.552 ± 0.043 | 0.720 | 0.927 | 0.553 ± 0.045 | 0.717 | 0.927 | -0.077 | 0/25 |
| 0.25 | 0.560 ± 0.044 | 0.725 | 0.928 | 0.557 ± 0.046 | 0.719 | 0.928 | -0.074 | 1/25 |
| 0.30 | 0.568 ± 0.041 | 0.729 | 0.930 | 0.563 ± 0.044 | 0.725 | 0.930 | -0.068 | 1/25 |
| 0.35 | 0.579 ± 0.043 | 0.736 | 0.931 | 0.569 ± 0.044 | 0.731 | 0.932 | -0.062 | 1/25 |
| 0.40 | 0.583 ± 0.043 | 0.741 | 0.933 | 0.576 ± 0.046 | 0.736 | 0.935 | -0.055 | 1/25 |
| 0.45 | 0.596 ± 0.038 | 0.744 | 0.936 | 0.590 ± 0.041 | 0.741 | 0.938 | -0.041 | 2/25 |
| 0.50 | 0.605 ± 0.037 | 0.750 | 0.937 | 0.599 ± 0.042 | 0.748 | 0.940 | -0.032 | 4/25 |
| 0.55 | 0.614 ± 0.036 | 0.755 | 0.939 | 0.609 ± 0.043 | 0.755 | 0.941 | -0.021 | 6/25 |
| 0.60 | 0.619 ± 0.037 | 0.760 | 0.941 | 0.612 ± 0.044 | 0.757 | 0.943 | -0.019 | 6/25 |
| 0.65 | 0.622 ± 0.038 | 0.763 | 0.941 | 0.613 ± 0.043 | 0.758 | 0.943 | -0.017 | 4/25 |
| 0.70 | 0.624 ± 0.038 | 0.764 | 0.943 | 0.619 ± 0.043 | 0.763 | 0.944 | -0.012 | 8/25 |
| 0.75 | 0.628 ± 0.039 | 0.767 | 0.945 | 0.624 ± 0.043 | 0.766 | 0.945 | -0.007 | 5/25 |
| 0.80 | 0.631 ± 0.042 | 0.768 | 0.945 | 0.627 ± 0.041 | 0.766 | 0.946 | -0.004 | 8/25 |
| 0.85 (production) | 0.635 ± 0.043 | 0.771 | 0.945 | 0.631 ± 0.040 | 0.769 | 0.947 | +0.000 | 0/25 |
| 0.90 | 0.635 ± 0.042 | 0.770 | 0.947 | 0.631 ± 0.041 | 0.768 | 0.947 | -0.000 | 11/25 |
| 0.95 | 0.633 ± 0.043 | 0.768 | 0.948 | 0.631 ± 0.042 | 0.768 | 0.948 | +0.001 | 13/25 |
| 1.00 | 0.632 ± 0.043 | 0.764 | 0.947 | 0.632 ± 0.043 | 0.764 | 0.947 | +0.001 | 10/25 |

#### Risk levels per check on the production pool (High >= 0.25, Elevated >= 0.12)

| w | Domains at High | Domains at Elevated or High | True domain at High | True domain at Elevated or High |
|---|---|---|---|---|
| 0.00 | 1.35 | 1.82 | 0.796 | 0.868 |
| 0.05 | 1.35 | 1.83 | 0.796 | 0.872 |
| 0.10 | 1.35 | 1.86 | 0.797 | 0.886 |
| 0.15 | 1.36 | 1.91 | 0.803 | 0.901 |
| 0.20 | 1.36 | 1.95 | 0.810 | 0.909 |
| 0.25 | 1.32 | 1.98 | 0.814 | 0.913 |
| 0.30 | 1.29 | 2.02 | 0.814 | 0.918 |
| 0.35 | 1.27 | 2.04 | 0.815 | 0.922 |
| 0.40 | 1.25 | 2.07 | 0.817 | 0.926 |
| 0.45 | 1.25 | 2.10 | 0.818 | 0.932 |
| 0.50 | 1.23 | 2.12 | 0.819 | 0.936 |
| 0.55 | 1.21 | 2.14 | 0.819 | 0.940 |
| 0.60 | 1.20 | 2.16 | 0.820 | 0.943 |
| 0.65 | 1.18 | 2.18 | 0.819 | 0.945 |
| 0.70 | 1.16 | 2.19 | 0.817 | 0.947 |
| 0.75 | 1.14 | 2.20 | 0.813 | 0.950 |
| 0.80 | 1.13 | 2.22 | 0.811 | 0.953 |
| 0.85 | 1.12 | 2.24 | 0.808 | 0.955 |
| 0.90 | 1.11 | 2.25 | 0.804 | 0.956 |
| 0.95 | 1.10 | 2.27 | 0.799 | 0.954 |
| 1.00 | 1.09 | 2.28 | 0.794 | 0.954 |

#### F1 per risk domain (pooled out-of-fold, mean over repeats)

| Risk domain | Incidents | `tfidf_wordchar_logreg` | `tfidf_logreg` | `tfidf_embedding_logreg` | `neighbour_vote_production_pool` | `blend_0.50_production_pool` | `blend_0.85_production_pool` |
|---|---|---|---|---|---|---|---|
| 1. Discrimination and Toxicity | 243 | 0.71 | 0.69 | 0.71 | 0.67 | 0.72 | 0.72 |
| 2. Privacy & Security | 112 | 0.68 | 0.66 | 0.71 | 0.49 | 0.62 | 0.68 |
| 3. Misinformation | 196 | 0.66 | 0.62 | 0.66 | 0.53 | 0.60 | 0.66 |
| 4. Malicious Actors & Misuse | 566 | 0.88 | 0.87 | 0.87 | 0.83 | 0.86 | 0.88 |
| 5. Human-Computer Interaction | 42 | 0.48 | 0.41 | 0.41 | 0.42 | 0.43 | 0.48 |
| 6. Socioeconomic & Environmental Harms | 24 | 0.28 | 0.25 | 0.24 | 0.07 | 0.24 | 0.26 |
| 7. AI system safety, failures, and limitations | 313 | 0.77 | 0.73 | 0.76 | 0.69 | 0.74 | 0.76 |

#### Gate

- `tfidf_logreg` vs `tfidf_wordchar_logreg`: gain -0.032 (need >= 0.03), better in 0/25 folds (need >= 20): no change
- `tfidf_linear_svc` vs `tfidf_wordchar_logreg`: gain -0.049 (need >= 0.03), better in 1/25 folds (need >= 20): no change
- `tfidf_complement_nb` vs `tfidf_wordchar_logreg`: gain -0.064 (need >= 0.03), better in 2/25 folds (need >= 20): no change
- `embedding_logreg` vs `tfidf_wordchar_logreg`: gain -0.051 (need >= 0.03), better in 2/25 folds (need >= 20): no change
- `tfidf_embedding_logreg` vs `tfidf_wordchar_logreg`: gain -0.013 (need >= 0.03), better in 8/25 folds (need >= 20): no change
- blend weight (production pool, need >= 0.02 macro-F1 over w = 0.85 and top-3 not lower): no other weight passes

Production trainer on the same rows (single 5-fold run): `tfidf_logreg` 0.609, `tfidf_wordchar_logreg` 0.640, `tfidf_linear_svc` 0.584, `tfidf_complement_nb` 0.565.

Last updated: v0.3.34
