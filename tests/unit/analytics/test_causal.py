"""causal_trend: yearly and monthly counts of human MIT causal labels."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.analytics.causal import CAUSAL_FRAME_COLUMNS, CAUSAL_TREND_COLUMNS, causal_trend
from risk_radar.core.errors import DataQualityError, InputValidationError


def _frame(
    rows: list[tuple[int, int | None, int | None, str | None, str | None, str | None]],
) -> pd.DataFrame:
    """Build a causal frame with the contract dtypes."""
    return pd.DataFrame(rows, columns=list(CAUSAL_FRAME_COLUMNS)).astype(
        {
            "incident_id": "int64",
            "year": "Int64",
            "month": "Int64",
            "entity": "string",
            "intent": "string",
            "timing": "string",
        }
    )


FRAME = _frame(
    [
        (1, 2017, 11, "Human", "Unintentional", "Post-deployment"),
        (2, 2017, 10, "AI", "Unintentional", "Post-deployment"),
        (3, 2017, 8, "Human", "Intentional", None),
        (4, 2018, None, "AI", None, "Pre-deployment"),
        (5, None, None, "AI", "Intentional", "Post-deployment"),
        (6, 2019, 2, None, None, None),
    ]
)


def test_yearly_counts_per_value() -> None:
    """Incidents without the label or without a year are excluded."""
    result = causal_trend(FRAME, "entity", granularity="year", snapshot_date=None)
    assert tuple(result.frame.columns) == CAUSAL_TREND_COLUMNS
    assert result.frame.values.tolist() == [
        ["2017", "AI", 1],
        ["2017", "Human", 2],
        ["2018", "AI", 1],
    ]
    assert result.total == 4
    assert result.partial_period_end is None


def test_monthly_counts_skip_missing_months() -> None:
    """Monthly periods are YYYY-MM; rows without a month are excluded."""
    result = causal_trend(FRAME, "timing", granularity="month", snapshot_date=None)
    assert result.frame.values.tolist() == [
        ["2017-10", "Post-deployment", 1],
        ["2017-11", "Post-deployment", 1],
    ]


def test_partial_period_when_snapshot_inside_range() -> None:
    """The snapshot date is reported when its year lies within the data's years."""
    inside = causal_trend(FRAME, "intent", granularity="year", snapshot_date=date(2017, 12, 1))
    outside = causal_trend(FRAME, "intent", granularity="year", snapshot_date=date(2026, 11, 23))
    assert inside.partial_period_end == date(2017, 12, 1)
    assert outside.partial_period_end is None


def test_empty_input_returns_documented_columns() -> None:
    """No labelled rows gives an empty frame with the trend columns and total 0."""
    result = causal_trend(_frame([]), "entity", granularity="year", snapshot_date=date(2026, 1, 1))
    assert result.frame.empty
    assert tuple(result.frame.columns) == CAUSAL_TREND_COLUMNS
    assert result.total == 0
    assert result.partial_period_end is None


def test_invalid_inputs() -> None:
    """Unknown dimension or granularity and missing columns are rejected."""
    with pytest.raises(InputValidationError, match="causal dimension"):
        causal_trend(FRAME, "color", granularity="year", snapshot_date=None)
    with pytest.raises(InputValidationError, match="granularity"):
        causal_trend(FRAME, "entity", granularity="week", snapshot_date=None)
    with pytest.raises(DataQualityError):
        causal_trend(
            FRAME.drop(columns=["timing"]), "entity", granularity="year", snapshot_date=None
        )
