"""Tests for candidates, ModelTrainer and SklearnRiskModel."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier
from sklearn.pipeline import Pipeline

from risk_radar.core.errors import DataQualityError, InputValidationError
from risk_radar.ml.candidates import DEFAULT_CANDIDATES, CandidateSpec
from risk_radar.ml.model import SklearnRiskModel
from risk_radar.ml.trainer import ModelTrainer, TrainingReport

TINY = "5. Human-Computer Interaction"
TEXTS = ["password leak breach", "autopilot crash collision", "racist toxic slur", ""]


def _dummy_spec() -> CandidateSpec:
    """Return a candidate that always predicts the prior (worst macro-F1)."""
    from sklearn.feature_extraction.text import CountVectorizer

    return CandidateSpec(
        name="dummy_prior",
        params={"type": "dummy"},
        build=lambda _rs: Pipeline(
            [("v", CountVectorizer()), ("clf", DummyClassifier(strategy="prior"))]
        ),
    )


def test_default_candidates_have_expected_names() -> None:
    """The four documented candidates exist and build pipelines with probabilities."""
    assert [c.name for c in DEFAULT_CANDIDATES] == [
        "tfidf_logreg",
        "tfidf_wordchar_logreg",
        "tfidf_linear_svc",
        "tfidf_complement_nb",
    ]
    for spec in DEFAULT_CANDIDATES:
        assert hasattr(spec.build(1), "predict_proba")


def test_train_is_deterministic(corpus: pd.DataFrame, trained) -> None:
    """Training twice on the same data yields the same version and probabilities."""
    report, model = trained
    report2, model2 = ModelTrainer(cv_folds=3).train(corpus)
    assert model.version == model2.version
    assert len(model.version) == 16
    assert report.training_fingerprint == report2.training_fingerprint
    assert model.predict_proba(TEXTS) == model2.predict_proba(TEXTS)


def test_probabilities_sum_to_one_in_label_order(trained) -> None:
    """Each prediction covers every label in order and sums to 1."""
    _, model = trained
    for probs in model.predict_proba(TEXTS):
        assert tuple(probs) == model.labels
        assert math.isclose(sum(probs.values()), 1.0, abs_tol=1e-9)


def test_predictions_follow_vocabulary(trained) -> None:
    """Distinct vocabulary is classified into the right domain."""
    _, model = trained
    probs = model.predict_proba(["password privacy breach leak"])[0]
    assert max(probs, key=probs.__getitem__) == "2. Privacy & Security"


def test_empty_input_returns_empty_list(trained) -> None:
    """No texts gives no predictions."""
    assert trained[1].predict_proba([]) == []


def test_tiny_class_dropped(trained) -> None:
    """Classes with fewer samples than folds are dropped and reported."""
    report, model = trained
    assert report.dropped_labels == [TINY]
    assert TINY not in model.labels
    assert TINY not in report.class_counts
    assert report.n_samples == 88


def test_report_contents(trained) -> None:
    """The report lists every candidate, confusion matrix and per-class metrics."""
    report, _ = trained
    d = report.to_dict()
    assert set(d["candidates"]) == {c.name for c in DEFAULT_CANDIDATES}
    best = report.best_candidate
    assert d["candidates"][best]["macro_f1_mean"] == max(
        v["macro_f1_mean"] for v in d["candidates"].values()
    )
    matrix = np.array(report.confusion_matrix)
    assert matrix.shape == (4, 4)
    assert matrix.sum() == report.n_samples
    assert set(report.per_class) == set(report.confusion_labels)
    assert "scikit-learn" in report.library_versions


def test_best_candidate_by_macro_f1(corpus: pd.DataFrame) -> None:
    """A useless candidate listed first loses to a real one."""
    trainer = ModelTrainer((_dummy_spec(), DEFAULT_CANDIDATES[0]), cv_folds=3)
    report = trainer.evaluate(corpus)
    assert report.best_candidate == "tfidf_logreg"
    assert (
        report.candidates["dummy_prior"]["macro_f1_mean"]
        < report.candidates["tfidf_logreg"]["macro_f1_mean"]
    )


def test_version_changes_when_data_changes(corpus: pd.DataFrame, trained) -> None:
    """Changing one text changes fingerprint and version."""
    changed = corpus.copy()
    changed.loc[0, "text"] = "Report bias racist. Something new happened"
    trainer = ModelTrainer(cv_folds=3)
    assert trainer.training_fingerprint(changed) != trained[0].training_fingerprint
    assert trainer.train(changed)[1].version != trained[1].version


def test_fingerprint_ignores_row_order(corpus: pd.DataFrame, trained) -> None:
    """Shuffled rows have the same fingerprint."""
    shuffled = corpus.sample(frac=1.0, random_state=3)
    assert (
        ModelTrainer(cv_folds=3).training_fingerprint(shuffled) == trained[0].training_fingerprint
    )


def test_fingerprint_depends_on_training_setup(corpus: pd.DataFrame, trained) -> None:
    """Same data with different candidate params, folds or seed gives a different fingerprint."""
    base = trained[0].training_fingerprint
    assert ModelTrainer(cv_folds=3).training_fingerprint(corpus) == base
    spec = DEFAULT_CANDIDATES[0]
    tweaked = CandidateSpec(spec.name, {**spec.params, "extra": 1}, spec.build)
    changed = (tweaked, *DEFAULT_CANDIDATES[1:])
    assert ModelTrainer(changed, cv_folds=3).training_fingerprint(corpus) != base
    assert ModelTrainer(cv_folds=4).training_fingerprint(corpus) != base
    assert ModelTrainer(cv_folds=3, random_state=7).training_fingerprint(corpus) != base


def test_input_not_mutated(corpus: pd.DataFrame) -> None:
    """Fingerprinting does not modify the caller's frame."""
    before = corpus.copy()
    ModelTrainer(cv_folds=3).training_fingerprint(corpus)
    pd.testing.assert_frame_equal(corpus, before)


def test_missing_columns_raise_data_quality() -> None:
    """Frames without the training columns are rejected."""
    with pytest.raises(DataQualityError):
        ModelTrainer().evaluate(pd.DataFrame({"incident_id": [1], "text": ["x"]}))


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame({"incident_id": pd.Series([], dtype="int64"), "text": [], "label": []}),
        pd.DataFrame({"incident_id": [1, 2], "text": ["a", "b"], "label": ["  ", None]}),
        pd.DataFrame(
            {"incident_id": range(10), "text": ["a b"] * 10, "label": ["3. Misinformation"] * 10}
        ),
    ],
    ids=["empty", "blank_labels", "one_class"],
)
def test_invalid_frames_raise_input_validation(frame: pd.DataFrame) -> None:
    """Empty frames, blank labels only and single-class data are rejected."""
    with pytest.raises(InputValidationError):
        ModelTrainer(cv_folds=3).evaluate(frame)


def test_all_classes_too_small_raise(corpus: pd.DataFrame) -> None:
    """If dropping small classes leaves < 2 classes, training is rejected."""
    with pytest.raises(InputValidationError):
        ModelTrainer(cv_folds=50).evaluate(corpus)


def test_trainer_rejects_bad_configuration() -> None:
    """Empty candidates, duplicate names and cv_folds < 2 are rejected."""
    with pytest.raises(InputValidationError):
        ModelTrainer(())
    with pytest.raises(InputValidationError):
        ModelTrainer((DEFAULT_CANDIDATES[0], DEFAULT_CANDIDATES[0]))
    with pytest.raises(InputValidationError):
        ModelTrainer(cv_folds=1)


def test_model_rejects_mismatched_labels(trained) -> None:
    """A model whose labels differ from the pipeline classes cannot be built."""
    _, model = trained
    with pytest.raises(InputValidationError):
        SklearnRiskModel(model.pipeline, ("a", "b"), "0" * 16)


def test_model_reorders_probabilities(trained) -> None:
    """Probabilities follow the declared label order, not the pipeline class order."""
    _, model = trained
    reversed_model = SklearnRiskModel(model.pipeline, tuple(reversed(model.labels)), model.version)
    a = model.predict_proba(TEXTS[:1])[0]
    b = reversed_model.predict_proba(TEXTS[:1])[0]
    assert tuple(b) == tuple(reversed(model.labels))
    assert a.keys() == b.keys()
    assert all(a[k] == pytest.approx(b[k], rel=1e-12) for k in a)


def test_report_type(trained) -> None:
    """train returns a TrainingReport."""
    assert isinstance(trained[0], TrainingReport)
