"""Legal labs aggregation: monthly decision counts and the last decision date."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.static.legal import legal_data


def _cases(rows: list[tuple]) -> pd.DataFrame:
    """Build a read_cases-shaped frame from (date, outcome)."""
    return pd.DataFrame(rows, columns=["decision_date", "outcome"])


def test_months_and_last_date() -> None:
    """Dated cases are counted per month; undated ones are skipped."""
    data = legal_data(
        _cases(
            [
                (date(2026, 11, 3), "Warning"),
                (date(2026, 11, 20), "warning"),
                (date(2026, 12, 4), None),
                (None, "Warning"),
            ]
        )
    )
    assert data == {
        "months": [{"month": "2026-11", "total": 2}, {"month": "2026-12", "total": 1}],
        "last_decision_date": "2026-12-04",
    }


def test_no_dated_cases_raises() -> None:
    """An empty or undated input cannot produce a last decision date."""
    with pytest.raises(DataQualityError):
        legal_data(_cases([(None, "Warning")]))


def test_datetime64_dates_from_read_cases() -> None:
    """read_cases yields datetime64 columns; the last date is still a plain ISO date."""
    cases = _cases([(date(2026, 12, 4), "Warning")])
    cases["decision_date"] = pd.to_datetime(cases["decision_date"]).astype("datetime64[s]")
    data = legal_data(cases)
    assert data["last_decision_date"] == "2026-12-04"
    assert data["months"] == [{"month": "2026-12", "total": 1}]
