"""Tests for the chance baselines of the risk-type classifier."""

from __future__ import annotations

import pytest

from risk_radar.core.errors import InputValidationError
from risk_radar.ml.baselines import chance_baselines

#: Class counts of the production training set (1,496 labeled incidents, 7 risk types).
PRODUCTION_COUNTS = {"1": 243, "2": 112, "3": 196, "4": 566, "5": 42, "6": 24, "7": 313}


def test_production_counts() -> None:
    """The production class counts give the published floors (0.08 and 0.14 macro-F1)."""
    result = chance_baselines(PRODUCTION_COUNTS)
    assert result["majority"]["accuracy"] == pytest.approx(566 / 1496)
    assert result["majority"]["macro_f1"] == pytest.approx(0.0784, abs=1e-4)
    assert result["random"]["macro_f1"] == pytest.approx(1 / 7)
    assert result["random"]["accuracy"] == pytest.approx(0.2371, abs=1e-4)


def test_balanced_classes() -> None:
    """With equal classes both guessers score accuracy 1/K."""
    result = chance_baselines({"a": 5, "b": 5})
    assert result["majority"] == pytest.approx({"macro_f1": 1 / 3, "accuracy": 0.5})
    assert result["random"] == pytest.approx({"macro_f1": 0.5, "accuracy": 0.5})


@pytest.mark.parametrize("counts", [{}, {"a": 3}, {"a": 0, "b": 0}, {"a": 4, "b": -1}])
def test_invalid_counts(counts: dict[str, int]) -> None:
    """Fewer than two classes, a zero total or a negative count raise InputValidationError."""
    with pytest.raises(InputValidationError):
        chance_baselines(counts)
