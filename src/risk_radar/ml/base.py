"""Risk-model abstractions consumed by services (shared contract)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

#: Training frame columns: incident_id int64, text string (title + ". " + description),
#: label string (human MIT risk domain). Produced by IncidentRepository.training_frame().
TRAINING_COLUMNS: tuple[str, ...] = ("incident_id", "text", "label")

#: Prediction-input frame columns: incident_id int64, text string.
PREDICTION_INPUT_COLUMNS: tuple[str, ...] = ("incident_id", "text")


class RiskModel(Protocol):
    """A trained, read-only risk-domain classifier (safe to call from many threads)."""

    @property
    def version(self) -> str:
        """Return the model version (content hash of data + params + library versions)."""
        ...

    @property
    def labels(self) -> tuple[str, ...]:
        """Return the label set in probability-vector order."""
        ...

    def predict_proba(self, texts: Sequence[str]) -> list[dict[str, float]]:
        """Return one label->probability map per text (probabilities sum to 1)."""
        ...


class ActiveModelProvider(Protocol):
    """Gives access to the currently active model, which may be swapped atomically."""

    def current(self) -> RiskModel | None:
        """Return the active model, or None when no model has been trained yet."""
        ...
