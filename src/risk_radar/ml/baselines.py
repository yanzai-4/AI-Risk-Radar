"""Expected scores of trivial guessers, the floor a trained classifier must beat."""

from __future__ import annotations

from collections.abc import Mapping

from risk_radar.core.errors import InputValidationError


def chance_baselines(class_counts: Mapping[str, int]) -> dict[str, dict[str, float]]:
    """Return the expected macro-F1 and accuracy of the majority and frequency-random guessers."""
    counts = [int(c) for c in class_counts.values()]
    total = sum(counts)
    if len(counts) < 2 or total <= 0 or min(counts) < 0:
        raise InputValidationError(
            "baselines need at least two classes and a positive total",
            details={"class_counts": dict(class_counts)},
        )
    shares = [c / total for c in counts]
    top = max(shares)
    return {
        # Always predicts the most common class: only that class gets a non-zero F1.
        "majority": {"macro_f1": 2 * top / (1 + top) / len(shares), "accuracy": top},
        # Guesses each class as often as it occurs: per-class precision = recall = F1 = its share.
        "random": {"macro_f1": 1 / len(shares), "accuracy": sum(s * s for s in shares)},
    }
