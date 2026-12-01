"""Shared synthetic corpus and trained-model fixtures for ml tests."""

from __future__ import annotations

import pandas as pd
import pytest

from risk_radar.ml.model import SklearnRiskModel
from risk_radar.ml.trainer import ModelTrainer, TrainingReport

_VOCAB: dict[str, list[str]] = {
    "1. Discrimination and Toxicity": ["bias", "racist", "gender", "toxic", "slur", "unfair"],
    "2. Privacy & Security": ["privacy", "leak", "breach", "surveillance", "password", "tracking"],
    "3. Misinformation": ["deepfake", "hoax", "fabricated", "rumor", "propaganda", "false"],
    "7. AI system safety, failures, and limitations": [
        "crash",
        "autopilot",
        "malfunction",
        "collision",
        "sensor",
        "brake",
    ],
}
TINY_LABEL = "5. Human-Computer Interaction"


def make_corpus(per_class: int = 22, tiny: int = 2) -> pd.DataFrame:
    """Build a deterministic corpus with distinct vocabulary per class and one tiny class."""
    rows: list[tuple[int, str, str]] = []
    next_id = 1
    for label, words in _VOCAB.items():
        for i in range(per_class):
            a, b, c = words[i % 6], words[(i + 1) % 6], words[(i + 3) % 6]
            rows.append((next_id, f"Report {a} {b}. The system showed {c} and {a}", label))
            next_id += 1
    for i in range(tiny):
        rows.append((next_id, f"chatbot companion attachment story {i}", TINY_LABEL))
        next_id += 1
    return pd.DataFrame(
        {
            "incident_id": pd.Series([r[0] for r in rows], dtype="int64"),
            "text": pd.Series([r[1] for r in rows], dtype="string"),
            "label": pd.Series([r[2] for r in rows], dtype="string"),
        }
    )


@pytest.fixture(scope="session")
def corpus() -> pd.DataFrame:
    """Return the synthetic training corpus."""
    return make_corpus()


@pytest.fixture(scope="session")
def trained(corpus: pd.DataFrame) -> tuple[TrainingReport, SklearnRiskModel]:
    """Return a report and model trained once on the synthetic corpus."""
    return ModelTrainer(cv_folds=3).train(corpus)
