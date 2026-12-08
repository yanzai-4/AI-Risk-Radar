"""Static labs formatting: rounding, cleaning, envelope and deterministic bytes."""

from __future__ import annotations

import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from risk_radar.external.static.fmt import clean, dumps, envelope, round_sig


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.0, 0.0), (0.123456, 0.1235), (123456.7, 123500.0), (-0.00012341, -0.0001234), (59.4, 59.4)],
)
def test_round_sig(value: float, expected: float) -> None:
    """Floats keep four significant digits."""
    assert math.isclose(round_sig(value), expected)


def test_clean_handles_pandas_and_numpy() -> None:
    """NA becomes null, numpy scalars become Python values, dates become ISO strings."""
    got = clean(
        {
            "a": np.float64(0.333333),
            "b": np.int64(3),
            "c": pd.NA,
            "d": float("nan"),
            "e": date(2026, 4, 1),
            "f": pd.Timestamp("2026-05-01"),
            "g": (np.bool_(True), "x"),
        }
    )
    assert got == {
        "a": 0.3333,
        "b": 3,
        "c": None,
        "d": None,
        "e": "2026-04-01",
        "f": "2026-05-01",
        "g": [True, "x"],
    }
    with pytest.raises(TypeError):
        clean(object())


def test_dumps_is_deterministic_and_sorted() -> None:
    """Same content in any key order gives identical bytes with sorted keys and a newline."""
    one = envelope(
        registry_sha256="0" * 64,
        source_ids=["b", "a", "a"],
        inputs={"y": "1", "x": "2"},
        data={"z": 1.0, "k": [0.5]},
    )
    two = envelope(
        registry_sha256="0" * 64,
        source_ids=["a", "b"],
        inputs={"x": "2", "y": "1"},
        data={"k": [0.5], "z": 1.0},
    )
    assert dumps(one) == dumps(two)
    text = dumps(one).decode("utf-8")
    assert text.endswith("\n")
    assert json.loads(text)["source_ids"] == ["a", "b"]
    assert text.index('"data"') < text.index('"inputs"') < text.index('"schema_version"')
