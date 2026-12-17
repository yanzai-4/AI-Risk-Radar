"""Classifier candidate specifications compared by the trainer (add a spec to add a candidate)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

_TFIDF_PARAMS: dict[str, Any] = {
    "ngram_range": (1, 2),
    "min_df": 2,
    "max_df": 0.9,
    "sublinear_tf": True,
    "stop_words": "english",
}
#: Character n-grams inside word boundaries; they match word variants and partial names that
#: the word features miss.
_CHAR_TFIDF_PARAMS: dict[str, Any] = {
    "analyzer": "char_wb",
    "ngram_range": (3, 5),
    "min_df": 2,
    "sublinear_tf": True,
}


@dataclass(frozen=True, slots=True)
class CandidateSpec:
    """A named, parameterised pipeline factory; `build(random_state)` gives an unfitted Pipeline."""

    name: str
    params: dict[str, Any] = field(hash=False)
    build: Callable[[int], Pipeline] = field(hash=False, compare=False)


def _tfidf() -> TfidfVectorizer:
    """Return the shared TF-IDF vectoriser configuration."""
    return TfidfVectorizer(**_TFIDF_PARAMS)


def _build_logreg(random_state: int) -> Pipeline:
    """Build TF-IDF + balanced logistic regression."""
    return Pipeline(
        [
            ("tfidf", _tfidf()),
            (
                "clf",
                LogisticRegression(
                    class_weight="balanced", max_iter=2000, random_state=random_state
                ),
            ),
        ]
    )


def _build_wordchar_logreg(random_state: int) -> Pipeline:
    """Build word TF-IDF joined with character n-gram TF-IDF + balanced logistic regression."""
    features = FeatureUnion([("word", _tfidf()), ("char", TfidfVectorizer(**_CHAR_TFIDF_PARAMS))])
    return Pipeline(
        [
            ("tfidf", features),
            (
                "clf",
                LogisticRegression(
                    class_weight="balanced", max_iter=3000, random_state=random_state
                ),
            ),
        ]
    )


def _build_linear_svc(random_state: int) -> Pipeline:
    """Build TF-IDF + calibrated balanced linear SVM (calibration yields probabilities)."""
    svc = LinearSVC(class_weight="balanced", random_state=random_state)
    return Pipeline([("tfidf", _tfidf()), ("clf", CalibratedClassifierCV(svc, cv=3))])


def _build_complement_nb(_random_state: int) -> Pipeline:
    """Build TF-IDF + complement naive Bayes (deterministic, ignores the seed)."""
    return Pipeline([("tfidf", _tfidf()), ("clf", ComplementNB())])


_TFIDF_DESC: dict[str, Any] = {**_TFIDF_PARAMS, "ngram_range": [1, 2]}
_CHAR_TFIDF_DESC: dict[str, Any] = {**_CHAR_TFIDF_PARAMS, "ngram_range": [3, 5]}

DEFAULT_CANDIDATES: tuple[CandidateSpec, ...] = (
    CandidateSpec(
        name="tfidf_logreg",
        params={
            "tfidf": _TFIDF_DESC,
            "clf": {"type": "LogisticRegression", "class_weight": "balanced", "max_iter": 2000},
        },
        build=_build_logreg,
    ),
    CandidateSpec(
        name="tfidf_wordchar_logreg",
        params={
            "tfidf": {"word": _TFIDF_DESC, "char": _CHAR_TFIDF_DESC},
            "clf": {"type": "LogisticRegression", "class_weight": "balanced", "max_iter": 3000},
        },
        build=_build_wordchar_logreg,
    ),
    CandidateSpec(
        name="tfidf_linear_svc",
        params={
            "tfidf": _TFIDF_DESC,
            "clf": {
                "type": "CalibratedClassifierCV(LinearSVC)",
                "class_weight": "balanced",
                "cv": 3,
            },
        },
        build=_build_linear_svc,
    ),
    CandidateSpec(
        name="tfidf_complement_nb",
        params={"tfidf": _TFIDF_DESC, "clf": {"type": "ComplementNB"}},
        build=_build_complement_nb,
    ),
)
