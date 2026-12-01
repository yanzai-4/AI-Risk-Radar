"""Cross-validated comparison of classifier candidates and training of the best one."""

from __future__ import annotations

import platform
from dataclasses import asdict, dataclass
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold, cross_val_predict, cross_validate

from risk_radar.core.errors import DataQualityError, InputValidationError
from risk_radar.core.hashing import fingerprint, sha256_hex
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.ml.base import TRAINING_COLUMNS
from risk_radar.ml.candidates import DEFAULT_CANDIDATES, CandidateSpec
from risk_radar.ml.model import SklearnRiskModel

_logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TrainingReport:
    """Evaluation results of every candidate plus details of the best one."""

    n_samples: int
    class_counts: dict[str, int]
    dropped_labels: list[str]
    cv_folds: int
    random_state: int
    candidates: dict[str, dict[str, float]]
    best_candidate: str
    best_params: dict[str, Any]
    confusion_labels: list[str]
    confusion_matrix: list[list[int]]
    per_class: dict[str, dict[str, float]]
    training_fingerprint: str
    library_versions: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dict of the report."""
        return asdict(self)


@dataclass(frozen=True, slots=True)
class _PreparedData:
    """Validated training rows plus bookkeeping."""

    texts: list[str]
    labels: np.ndarray
    class_counts: dict[str, int]
    dropped_labels: list[str]
    training_fingerprint: str


def library_versions() -> dict[str, str]:
    """Return the versions of the libraries that determine model behaviour."""
    return {
        "python": platform.python_version(),
        "scikit-learn": sklearn.__version__,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "joblib": joblib.__version__,
    }


class ModelTrainer:
    """Evaluates candidates with stratified CV and fits the best one on all rows."""

    def __init__(
        self,
        candidates: tuple[CandidateSpec, ...] = DEFAULT_CANDIDATES,
        *,
        cv_folds: int = 5,
        random_state: int = 42,
    ) -> None:
        """Configure the candidate set, fold count and seed."""
        if not candidates:
            raise InputValidationError("at least one candidate is required")
        names = [c.name for c in candidates]
        if len(set(names)) != len(names):
            raise InputValidationError("candidate names must be unique", details={"names": names})
        if cv_folds < 2:
            raise InputValidationError("cv_folds must be >= 2", details={"cv_folds": cv_folds})
        self._candidates = candidates
        self._cv_folds = cv_folds
        self._random_state = random_state

    def training_fingerprint(self, frame: pd.DataFrame) -> str:
        """Return the fingerprint of the rows that would be trained on (to skip retraining)."""
        return self._prepare(frame).training_fingerprint

    def evaluate(self, frame: pd.DataFrame) -> TrainingReport:
        """Cross-validate every candidate and return the report (best = highest macro-F1)."""
        return self._evaluate(self._prepare(frame))

    def train(self, frame: pd.DataFrame) -> tuple[TrainingReport, SklearnRiskModel]:
        """Evaluate, then fit the best candidate on all rows and wrap it as a model."""
        data = self._prepare(frame)
        report = self._evaluate(data)
        spec = next(c for c in self._candidates if c.name == report.best_candidate)
        version = fingerprint(
            [
                report.training_fingerprint,
                spec.name,
                spec.params,
                sklearn.__version__,
            ]
        )[:16]
        with log_duration(_logger, "fit best candidate", candidate=spec.name, version=version):
            pipeline = spec.build(self._random_state)
            pipeline.fit(data.texts, data.labels)
        labels = tuple(sorted(report.class_counts))
        return report, SklearnRiskModel(pipeline, labels, version)

    def _prepare(self, frame: pd.DataFrame) -> _PreparedData:
        """Validate the frame, drop blank labels and too-small classes, fingerprint the rows."""
        missing = [c for c in TRAINING_COLUMNS if c not in frame.columns]
        if missing:
            raise DataQualityError(
                "training frame is missing columns", details={"missing": missing}
            )
        if frame.empty:
            raise InputValidationError("training frame is empty")
        labels = frame["label"].astype("string").str.strip()
        rows = pd.DataFrame(
            {
                "incident_id": frame["incident_id"].astype("int64"),
                "text": frame["text"].astype("string").fillna(""),
                "label": labels,
            }
        )
        rows = rows[rows["label"].notna() & (rows["label"] != "")]
        if rows.empty:
            raise InputValidationError("training frame has no labelled rows")
        counts = rows["label"].value_counts()
        dropped = sorted(str(k) for k, v in counts.items() if v < self._cv_folds)
        if dropped:
            _logger.warning(
                "dropping classes with fewer samples than cv folds",
                extra=kv(dropped_labels=dropped, cv_folds=self._cv_folds),
            )
            rows = rows[~rows["label"].isin(dropped)]
        kept = rows["label"].value_counts()
        if len(kept) < 2:
            raise InputValidationError(
                "at least two classes with enough samples are required",
                details={"class_counts": {str(k): int(v) for k, v in counts.items()}},
            )
        rows = rows.sort_values(["incident_id", "label"], kind="stable").reset_index(drop=True)
        texts = [str(t) for t in rows["text"]]
        label_values = [str(v) for v in rows["label"]]
        fp = fingerprint(
            {
                "rows": [
                    [int(i), lab, sha256_hex(t)]
                    for i, lab, t in zip(rows["incident_id"], label_values, texts, strict=True)
                ],
                "candidates": [[c.name, c.params] for c in self._candidates],
                "cv_folds": self._cv_folds,
                "random_state": self._random_state,
                "library_versions": library_versions(),
            }
        )
        _logger.debug("training rows prepared", extra=kv(n_samples=len(rows), classes=len(kept)))
        return _PreparedData(
            texts=texts,
            labels=np.array(label_values, dtype=object),
            class_counts={str(k): int(kept[k]) for k in sorted(kept.index)},
            dropped_labels=dropped,
            training_fingerprint=fp,
        )

    def _evaluate(self, data: _PreparedData) -> TrainingReport:
        """Run cross-validation for every candidate on prepared data."""
        folds = StratifiedKFold(
            n_splits=self._cv_folds, shuffle=True, random_state=self._random_state
        )
        results: dict[str, dict[str, float]] = {}
        with log_duration(
            _logger, "evaluate candidates", n_samples=len(data.texts), cv_folds=self._cv_folds
        ) as out:
            for spec in self._candidates:
                scores = cross_validate(
                    spec.build(self._random_state),
                    data.texts,
                    data.labels,
                    cv=folds,
                    scoring=("f1_macro", "accuracy"),
                    n_jobs=1,
                    error_score="raise",
                )
                results[spec.name] = {
                    "macro_f1_mean": float(np.mean(scores["test_f1_macro"])),
                    "macro_f1_std": float(np.std(scores["test_f1_macro"])),
                    "accuracy_mean": float(np.mean(scores["test_accuracy"])),
                    "fit_seconds": float(np.sum(scores["fit_time"])),
                }
                _logger.debug(
                    "candidate evaluated", extra=kv(candidate=spec.name, **results[spec.name])
                )
            best = max(self._candidates, key=lambda c: results[c.name]["macro_f1_mean"])
            out["best_candidate"] = best.name
        labels = sorted(data.class_counts)
        predicted = cross_val_predict(
            best.build(self._random_state), data.texts, data.labels, cv=folds, n_jobs=1
        )
        matrix = confusion_matrix(data.labels, predicted, labels=labels)
        precision, recall, f1, support = precision_recall_fscore_support(
            data.labels, predicted, labels=labels, zero_division=0
        )
        per_class = {
            label: {
                "precision": float(precision[i]),
                "recall": float(recall[i]),
                "f1": float(f1[i]),
                "support": int(support[i]),
            }
            for i, label in enumerate(labels)
        }
        return TrainingReport(
            n_samples=len(data.texts),
            class_counts=data.class_counts,
            dropped_labels=data.dropped_labels,
            cv_folds=self._cv_folds,
            random_state=self._random_state,
            candidates=results,
            best_candidate=best.name,
            best_params=best.params,
            confusion_labels=labels,
            confusion_matrix=[[int(v) for v in row] for row in matrix],
            per_class=per_class,
            training_fingerprint=data.training_fingerprint,
            library_versions=library_versions(),
        )
