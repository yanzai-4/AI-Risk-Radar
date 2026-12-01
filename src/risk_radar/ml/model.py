"""scikit-learn implementation of the RiskModel protocol."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from sklearn.pipeline import Pipeline

from risk_radar.core.errors import InputValidationError


class SklearnRiskModel:
    """A fitted scikit-learn pipeline exposed as a read-only, thread-safe RiskModel."""

    def __init__(self, pipeline: Pipeline, labels: tuple[str, ...], version: str) -> None:
        """Wrap a fitted pipeline whose classes must equal `labels` (as a set)."""
        classes = [str(c) for c in pipeline.classes_]
        if sorted(classes) != sorted(labels) or len(set(labels)) != len(labels):
            raise InputValidationError(
                "model labels do not match pipeline classes",
                details={"labels": list(labels), "classes": classes},
            )
        self._pipeline = pipeline
        self._labels = tuple(labels)
        self._version = version
        position = {c: i for i, c in enumerate(classes)}
        self._order = np.array([position[label] for label in self._labels], dtype=np.intp)

    @property
    def version(self) -> str:
        """Return the model version."""
        return self._version

    @property
    def labels(self) -> tuple[str, ...]:
        """Return the label set in probability-vector order."""
        return self._labels

    @property
    def pipeline(self) -> Pipeline:
        """Return the underlying fitted pipeline (do not mutate)."""
        return self._pipeline

    def predict_proba(self, texts: Sequence[str]) -> list[dict[str, float]]:
        """Return one label->probability map per text, renormalised to sum to 1."""
        if len(texts) == 0:
            return []
        raw = np.asarray(self._pipeline.predict_proba(list(texts)), dtype=np.float64)
        probs = raw[:, self._order]
        sums = probs.sum(axis=1, keepdims=True)
        uniform = np.full_like(probs, 1.0 / len(self._labels))
        probs = np.where(sums > 0, probs / np.where(sums > 0, sums, 1.0), uniform)
        return [dict(zip(self._labels, map(float, row), strict=True)) for row in probs]
