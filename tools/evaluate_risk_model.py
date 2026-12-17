"""Evaluate the risk classifier, the neighbour vote and their blend offline (manual tool).

Usage: .venv/Scripts/python.exe tools/evaluate_risk_model.py [--repeats 5]
Needs MySQL with an ingested snapshot (the training frame) and the embedding model (downloaded on
first use). Read-only: no table, vector or model file is written. Prints Markdown.

Every method is scored on the same folds, `RepeatedStratifiedKFold(5, repeats, random_state=42)`,
and is fitted inside the training split only. A method gives each test incident one score per risk
domain; macro-F1, accuracy and the top-3 hit rate are computed from those scores, so the classifier,
the neighbour vote and their blend are compared like for like.

Methods:
- the production candidates (`DEFAULT_CANDIDATES`);
- logistic regression on the app's embeddings, and on word TF-IDF joined with the embeddings;
- the neighbour vote: the 10 most similar training incidents, weighted by cosine score with the
  production `neighbour_distribution`; a second row uses the production pool, where incidents
  without a source label also vote, with the label the fold's classifier predicts for them;
- the blend `w * classifier + (1 - w) * neighbour share` for `w` from 0 to 1 in steps of 0.05, on
  both neighbour pools; the production weight is `CLASSIFIER_WEIGHT`, and each blend also reports
  how many risk domains reach the High and Elevated levels of a risk check.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import RepeatedStratifiedKFold

from risk_radar.container import Container
from risk_radar.core.config import Settings
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import RiskLabelSource
from risk_radar.domain.models import IncidentSummary, RiskLabel, SimilarIncident
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.ml.candidates import DEFAULT_CANDIDATES
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.services.assessment import CLASSIFIER_WEIGHT, neighbour_distribution
from risk_radar.services.models import ELEVATED_RISK_SCORE, HIGH_RISK_SCORE
from risk_radar.vector.embedders import build_embedder

SEED = 42
SPLITS = 5
#: Similar incidents per risk check (`AssessmentRequest.k`).
NEIGHBOURS = 10
TOP_N = 3
#: The candidate production serves; the reference of every paired comparison.
ACTIVE = "tfidf_wordchar_logreg"
#: The candidate whose word TF-IDF features are joined with the embeddings.
WORD_TFIDF = "tfidf_logreg"
WEIGHTS: tuple[float, ...] = tuple(round(i * 0.05, 2) for i in range(21))
EMBEDDING = "embedding_logreg"
COMBINED = "tfidf_embedding_logreg"
VOTE = "neighbour_vote"
VOTE_PRODUCTION = "neighbour_vote_production_pool"
PRODUCTION_SUFFIX = "_production_pool"
#: Gate of `design/M10-MODEL-EVAL-PLAN.md`.
GATE_MODEL_GAIN = 0.03
GATE_MODEL_FOLDS = 0.8
GATE_BLEND_GAIN = 0.02


@dataclass(slots=True)
class MethodResult:
    """Per-fold metrics and pooled out-of-fold predictions of one method."""

    macro_f1: list[float] = field(default_factory=list)
    accuracy: list[float] = field(default_factory=list)
    top_n: list[float] = field(default_factory=list)
    predictions: list[np.ndarray] = field(default_factory=list)
    high: list[float] = field(default_factory=list)
    flagged: list[float] = field(default_factory=list)
    true_high: list[float] = field(default_factory=list)
    true_flagged: list[float] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Dataset:
    """Labelled incidents with both embeddings, plus the incidents without a source label."""

    ids: np.ndarray
    texts: np.ndarray
    y: np.ndarray
    docs: np.ndarray
    queries: np.ndarray
    extra_ids: np.ndarray
    extra_texts: np.ndarray
    extra_docs: np.ndarray


def blend_name(weight: float, *, production_pool: bool = False) -> str:
    """Return the result key of the blend with this classifier weight on one neighbour pool."""
    return f"blend_{weight:.2f}{PRODUCTION_SUFFIX if production_pool else ''}"


def load_frames(settings: Settings) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return the training frame and the frame of active incidents without a source label."""
    container = Container(settings)
    try:
        with UnitOfWork(container.db) as uow:
            training = uow.incidents.training_frame()
            unlabeled = uow.incidents.prediction_input_frame()
    finally:
        container.close()
    return (
        training.sort_values("incident_id", kind="stable", ignore_index=True),
        unlabeled.sort_values("incident_id", kind="stable", ignore_index=True),
    )


def load_dataset(settings: Settings) -> Dataset:
    """Read the frames and embed every text as a document and, for labelled rows, as a query."""
    training, unlabeled = load_frames(settings)
    unknown = sorted(set(training["label"]) - set(MIT_RISK_DOMAINS))
    if unknown:
        raise SystemExit(f"labels outside the MIT domains: {unknown}")
    embedder = build_embedder(settings.embedding, None)
    texts = [str(t) for t in training["text"]]
    extra_texts = [str(t) for t in unlabeled["text"]]
    print(
        f"Embedding {len(texts)} labelled and {len(extra_texts)} unlabelled incidents with"
        f" `{embedder.model_name}`...",
        file=sys.stderr,
    )
    index = {domain: i for i, domain in enumerate(MIT_RISK_DOMAINS)}
    docs = np.asarray(embedder.embed_documents(texts), dtype=np.float64)
    extra_docs = np.zeros((0, docs.shape[1]))
    if extra_texts:
        extra_docs = np.asarray(embedder.embed_documents(extra_texts), dtype=np.float64)
    return Dataset(
        ids=training["incident_id"].to_numpy(dtype=np.int64),
        texts=np.array(texts, dtype=object),
        y=np.array([index[str(label)] for label in training["label"]], dtype=np.int64),
        docs=docs,
        queries=np.asarray([embedder.embed_query(t) for t in texts], dtype=np.float64),
        extra_ids=unlabeled["incident_id"].to_numpy(dtype=np.int64),
        extra_texts=np.array(extra_texts, dtype=object),
        extra_docs=extra_docs,
    )


def aligned(probabilities: np.ndarray, classes: Sequence[int]) -> np.ndarray:
    """Spread classifier probabilities over all domains (a class absent in training gets 0)."""
    out = np.zeros((probabilities.shape[0], len(MIT_RISK_DOMAINS)))
    out[:, np.asarray(classes, dtype=np.int64)] = probabilities
    return out


def embedding_classifier() -> LogisticRegression:
    """Return the balanced logistic regression used on embedding features."""
    return LogisticRegression(class_weight="balanced", max_iter=2000, random_state=SEED)


def embedding_scores(data: Dataset, train: np.ndarray, test: np.ndarray) -> np.ndarray:
    """Score the test rows with logistic regression on the document embeddings."""
    model = embedding_classifier().fit(data.docs[train], data.y[train])
    return aligned(model.predict_proba(data.docs[test]), model.classes_)


def combined_scores(data: Dataset, train: np.ndarray, test: np.ndarray) -> np.ndarray:
    """Score the test rows with logistic regression on TF-IDF features joined with embeddings."""
    spec = next(c for c in DEFAULT_CANDIDATES if c.name == WORD_TFIDF)
    tfidf = spec.build(SEED).named_steps["tfidf"]
    x_train = hstack([tfidf.fit_transform(data.texts[train]), csr_matrix(data.docs[train])]).tocsr()
    x_test = hstack([tfidf.transform(data.texts[test]), csr_matrix(data.docs[test])]).tocsr()
    model = embedding_classifier().fit(x_train, data.y[train])
    return aligned(model.predict_proba(x_test), model.classes_)


def vote_scores(
    queries: np.ndarray, pool_docs: np.ndarray, pool_ids: np.ndarray, pool_labels: np.ndarray
) -> np.ndarray:
    """Return the production neighbour shares of each query over its most similar pool incidents."""
    similarity = queries @ pool_docs.T
    nearest = np.argsort(-similarity, axis=1, kind="stable")[:, :NEIGHBOURS]
    out = np.zeros((queries.shape[0], len(MIT_RISK_DOMAINS)))
    for row, columns in enumerate(nearest):
        similar = [
            SimilarIncident(
                incident=IncidentSummary(
                    incident_id=int(pool_ids[c]),
                    title="",
                    incident_date=None,
                    year=None,
                    risk=RiskLabel(
                        domain=MIT_RISK_DOMAINS[int(pool_labels[c])],
                        subdomain=None,
                        source=RiskLabelSource.HUMAN,
                    ),
                ),
                score=float(similarity[row, c]),
            )
            for c in columns
        ]
        shares, _, _ = neighbour_distribution(similar)
        out[row] = [shares.get(domain, 0.0) for domain in MIT_RISK_DOMAINS]
    return out


def record(result: MethodResult, scores: np.ndarray, y_true: np.ndarray) -> None:
    """Append one fold's macro-F1, accuracy, top-N hit rate and predictions to a method."""
    predicted = np.argmax(scores, axis=1)
    order = np.argsort(-scores, axis=1, kind="stable")[:, :TOP_N]
    hit = (order == y_true[:, None]) & (np.take_along_axis(scores, order, axis=1) > 0)
    labels = list(range(len(MIT_RISK_DOMAINS)))
    result.macro_f1.append(
        float(f1_score(y_true, predicted, labels=labels, average="macro", zero_division=0))
    )
    result.accuracy.append(float(np.mean(predicted == y_true)))
    result.top_n.append(float(np.mean(hit.any(axis=1))))
    result.predictions.append(predicted)
    true_scores = scores[np.arange(len(y_true)), y_true]
    result.high.append(float(np.mean((scores >= HIGH_RISK_SCORE).sum(axis=1))))
    result.flagged.append(float(np.mean((scores >= ELEVATED_RISK_SCORE).sum(axis=1))))
    result.true_high.append(float(np.mean(true_scores >= HIGH_RISK_SCORE)))
    result.true_flagged.append(float(np.mean(true_scores >= ELEVATED_RISK_SCORE)))


def evaluate(data: Dataset, repeats: int) -> tuple[dict[str, MethodResult], list[np.ndarray]]:
    """Run every method on the repeated folds; return the results and each fold's test index."""
    names = [c.name for c in DEFAULT_CANDIDATES] + [EMBEDDING, COMBINED, VOTE, VOTE_PRODUCTION]
    names += [blend_name(w, production_pool=pool) for pool in (False, True) for w in WEIGHTS]
    results = {name: MethodResult() for name in names}
    folds = RepeatedStratifiedKFold(n_splits=SPLITS, n_repeats=repeats, random_state=SEED)
    tests: list[np.ndarray] = []
    for number, (train, test) in enumerate(folds.split(data.texts, data.y), start=1):
        print(f"fold {number}/{SPLITS * repeats}", file=sys.stderr)
        y_true = data.y[test]
        tests.append(test)
        active_scores = np.empty((0, 0))
        extra_labels = np.empty(0, dtype=np.int64)
        for spec in DEFAULT_CANDIDATES:
            pipeline = spec.build(SEED).fit(data.texts[train], data.y[train])
            scores = aligned(pipeline.predict_proba(data.texts[test]), pipeline.classes_)
            record(results[spec.name], scores, y_true)
            if spec.name == ACTIVE:
                active_scores = scores
                if len(data.extra_texts):
                    extra = aligned(pipeline.predict_proba(data.extra_texts), pipeline.classes_)
                    extra_labels = np.argmax(extra, axis=1)
        record(results[EMBEDDING], embedding_scores(data, train, test), y_true)
        record(results[COMBINED], combined_scores(data, train, test), y_true)
        vote = vote_scores(data.queries[test], data.docs[train], data.ids[train], data.y[train])
        record(results[VOTE], vote, y_true)
        production_vote = vote_scores(
            data.queries[test],
            np.vstack([data.docs[train], data.extra_docs]),
            np.concatenate([data.ids[train], data.extra_ids]),
            np.concatenate([data.y[train], extra_labels]),
        )
        record(results[VOTE_PRODUCTION], production_vote, y_true)
        for weight in WEIGHTS:
            for pool, shares in ((False, vote), (True, production_vote)):
                blend = weight * active_scores + (1 - weight) * shares
                record(results[blend_name(weight, production_pool=pool)], blend, y_true)
    return results, tests


def paired(result: MethodResult, reference: MethodResult) -> tuple[float, int]:
    """Return the mean macro-F1 gain over the reference and the number of folds won."""
    gains = np.array(result.macro_f1) - np.array(reference.macro_f1)
    return float(gains.mean()), int((gains > 0).sum())


def summary_row(name: str, result: MethodResult, reference: MethodResult) -> str:
    """Return one Markdown row: scores of a method and its paired comparison with the reference."""
    gain, wins = paired(result, reference)
    return (
        f"| `{name}` | {np.mean(result.macro_f1):.3f} ± {np.std(result.macro_f1):.3f}"
        f" | {np.mean(result.accuracy):.3f} | {np.mean(result.top_n):.3f}"
        f" | {gain:+.3f} | {wins}/{len(result.macro_f1)} |"
    )


def per_type_f1(result: MethodResult, tests: list[np.ndarray], y: np.ndarray) -> np.ndarray:
    """Return each domain's F1 on pooled out-of-fold predictions, averaged over the repeats."""
    labels = list(range(len(MIT_RISK_DOMAINS)))
    scores = []
    for start in range(0, len(tests), SPLITS):
        predicted = np.empty(len(y), dtype=np.int64)
        for test, fold in zip(
            tests[start : start + SPLITS], result.predictions[start : start + SPLITS], strict=True
        ):
            predicted[test] = fold
        scores.append(f1_score(y, predicted, labels=labels, average=None, zero_division=0))
    return np.mean(scores, axis=0)


def print_report(
    data: Dataset, results: dict[str, MethodResult], tests: list[np.ndarray], repeats: int
) -> None:
    """Print the sanity check, the method table, the blend table, per-type F1 and the gate."""
    reference = results[ACTIVE]
    header = (
        f"| Method | Macro-F1 (mean ± std, {len(tests)} folds) | Accuracy | Top-{TOP_N} hit rate"
        f" | Gain vs `{ACTIVE}` | Folds better |\n|---|---|---|---|---|---|"
    )
    print(f"\n## Risk-model evaluation ({SPLITS} folds x {repeats} repeats, seed {SEED})\n")
    print(
        f"{len(data.y)} labelled incidents, {len(data.extra_ids)} without a source label,"
        f" {NEIGHBOURS} neighbours per vote. First repeat ({ACTIVE}): macro-F1"
        f" {np.mean(reference.macro_f1[:SPLITS]):.3f}.\n"
    )
    print("### Classifiers and the neighbour vote\n")
    print(header)
    for name in [c.name for c in DEFAULT_CANDIDATES] + [EMBEDDING, COMBINED, VOTE, VOTE_PRODUCTION]:
        print(summary_row(name, results[name], reference))
    print_weight_grid(results)
    print_levels(results)
    shown = [
        ACTIVE,
        WORD_TFIDF,
        COMBINED,
        VOTE_PRODUCTION,
        blend_name(0.5, production_pool=True),
        blend_name(CLASSIFIER_WEIGHT, production_pool=True),
    ]
    print("\n### F1 per risk domain (pooled out-of-fold, mean over repeats)\n")
    print("| Risk domain | Incidents | " + " | ".join(f"`{n}`" for n in shown) + " |")
    print("|---|---|" + "---|" * len(shown))
    columns = [per_type_f1(results[name], tests, data.y) for name in shown]
    for i, domain in enumerate(MIT_RISK_DOMAINS):
        cells = " | ".join(f"{column[i]:.2f}" for column in columns)
        print(f"| {domain} | {int((data.y == i).sum())} | {cells} |")
    print_gate(results)


def print_weight_grid(results: dict[str, MethodResult]) -> None:
    """Print every blend weight on both neighbour pools, compared with the production weight."""
    shipped = results[blend_name(CLASSIFIER_WEIGHT, production_pool=True)]
    print(f"\n### Blend `w * {ACTIVE} + (1 - w) * neighbour share`, every weight\n")
    print(
        "The labelled pool holds training incidents only; in the production pool incidents"
        " without a source label also vote, with the label the fold's classifier predicts."
        f" Production uses w = {CLASSIFIER_WEIGHT:.2f}; the last two columns compare each"
        " weight with it on the production pool.\n"
    )
    print(
        f"| w | Labelled pool: macro-F1 | Accuracy | Top-{TOP_N} | Production pool: macro-F1"
        f" | Accuracy | Top-{TOP_N} | Gain vs w = {CLASSIFIER_WEIGHT:.2f} | Folds better |\n"
        "|---|---|---|---|---|---|---|---|---|"
    )
    for weight in WEIGHTS:
        lab = results[blend_name(weight)]
        prod = results[blend_name(weight, production_pool=True)]
        gain, wins = paired(prod, shipped)
        mark = " (production)" if weight == CLASSIFIER_WEIGHT else ""
        print(
            f"| {weight:.2f}{mark} | {np.mean(lab.macro_f1):.3f} ± {np.std(lab.macro_f1):.3f}"
            f" | {np.mean(lab.accuracy):.3f} | {np.mean(lab.top_n):.3f}"
            f" | {np.mean(prod.macro_f1):.3f} ± {np.std(prod.macro_f1):.3f}"
            f" | {np.mean(prod.accuracy):.3f} | {np.mean(prod.top_n):.3f}"
            f" | {gain:+.3f} | {wins}/{len(shipped.macro_f1)} |"
        )


def print_levels(results: dict[str, MethodResult]) -> None:
    """Print how many risk domains each blend puts at the High and Elevated levels."""
    print(
        f"\n### Risk levels per check on the production pool (High >= {HIGH_RISK_SCORE},"
        f" Elevated >= {ELEVATED_RISK_SCORE})\n"
    )
    print(
        "| w | Domains at High | Domains at Elevated or High | True domain at High"
        " | True domain at Elevated or High |\n|---|---|---|---|---|"
    )
    for weight in WEIGHTS:
        r = results[blend_name(weight, production_pool=True)]
        print(
            f"| {weight:.2f} | {np.mean(r.high):.2f} | {np.mean(r.flagged):.2f}"
            f" | {np.mean(r.true_high):.3f} | {np.mean(r.true_flagged):.3f} |"
        )


def print_gate(results: dict[str, MethodResult]) -> None:
    """Print whether a new candidate or another blend weight passes the plan's gate."""
    reference = results[ACTIVE]
    print("\n### Gate\n")
    others = [c.name for c in DEFAULT_CANDIDATES if c.name != ACTIVE]
    for name in (*others, EMBEDDING, COMBINED):
        gain, wins = paired(results[name], reference)
        folds = len(reference.macro_f1)
        passed = gain >= GATE_MODEL_GAIN and wins >= GATE_MODEL_FOLDS * folds
        print(
            f"- `{name}` vs `{ACTIVE}`: gain {gain:+.3f} (need >= {GATE_MODEL_GAIN}), better in"
            f" {wins}/{folds} folds (need >= {GATE_MODEL_FOLDS * folds:.0f}):"
            f" {'PASS' if passed else 'no change'}"
        )
    shipped = results[blend_name(CLASSIFIER_WEIGHT, production_pool=True)]
    passing = []
    for weight in WEIGHTS:
        other = results[blend_name(weight, production_pool=True)]
        gain, _ = paired(other, shipped)
        if gain >= GATE_BLEND_GAIN and np.mean(other.top_n) >= np.mean(shipped.top_n):
            passing.append(f"{weight:.2f}")
    print(
        f"- blend weight (production pool, need >= {GATE_BLEND_GAIN} macro-F1 over"
        f" w = {CLASSIFIER_WEIGHT:.2f} and top-{TOP_N} not lower):"
        f" {'PASS for w = ' + ', '.join(passing) if passing else 'no other weight passes'}"
    )


def print_trainer_check(data: Dataset) -> None:
    """Print the production trainer's own numbers so the folds can be checked against them."""
    frame = pd.DataFrame(
        {
            "incident_id": data.ids,
            "text": data.texts,
            "label": [MIT_RISK_DOMAINS[i] for i in data.y],
        }
    )
    report = ModelTrainer(cv_folds=SPLITS, random_state=SEED).evaluate(frame)
    scores = ", ".join(
        f"`{name}` {metrics['macro_f1_mean']:.3f}" for name, metrics in report.candidates.items()
    )
    print(f"\nProduction trainer on the same rows (single {SPLITS}-fold run): {scores}.")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the evaluation and print the Markdown report."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--repeats", type=int, default=5, help="repeats of the 5-fold split")
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats must be at least 1")
    data = load_dataset(Settings())
    results, tests = evaluate(data, args.repeats)
    print_report(data, results, tests, args.repeats)
    print_trainer_check(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
