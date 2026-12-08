"""Float columns in frame specs: dtype, record conversion and hashing."""

from __future__ import annotations

import pandas as pd

from risk_radar.ingestion.schema import (
    CONTENT_HASH,
    PANDAS_DTYPES,
    ColumnSpec,
    FrameSpec,
    frame_to_records,
    with_content_hash,
)

SPEC = FrameSpec(
    name="t",
    columns=(
        ColumnSpec("k", "str", False),
        ColumnSpec("v", "float"),
        ColumnSpec(CONTENT_HASH, "str", False),
    ),
    natural_key=("k",),
)


def _frame(values: list[float | None]) -> pd.DataFrame:
    """Build a two-row frame with the given float values."""
    return pd.DataFrame(
        {"k": pd.array(["a", "b"], dtype="string"), "v": pd.array(values, dtype="Float64")}
    )


def test_float_records_are_python_floats_or_none() -> None:
    """Float cells become float, missing cells become None."""
    records = frame_to_records(with_content_hash(_frame([0.25, None]), SPEC), SPEC)
    assert PANDAS_DTYPES["float"] == "Float64"
    assert records[0]["v"] == 0.25
    assert type(records[0]["v"]) is float
    assert records[1]["v"] is None


def test_float_changes_change_the_hash() -> None:
    """A different value yields a different content hash; the same value the same hash."""
    one = with_content_hash(_frame([0.25, 1.0]), SPEC)[CONTENT_HASH].tolist()
    same = with_content_hash(_frame([0.25, 1.0]), SPEC)[CONTENT_HASH].tolist()
    other = with_content_hash(_frame([0.26, 1.0]), SPEC)[CONTENT_HASH].tolist()
    assert one == same
    assert one[0] != other[0]
    assert one[1] == other[1]
