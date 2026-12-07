"""Legal labs aggregation: monthly counts by party and category, normalised outcomes."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.static import legal
from risk_radar.external.static.legal import legal_data


def _cases(rows: list[tuple]) -> pd.DataFrame:
    """Build a read_cases-shaped frame from (date, parties, categories, outcome)."""
    return pd.DataFrame(rows, columns=["decision_date", "parties", "categories", "outcome"])


def test_months_and_outcomes() -> None:
    """Counts per month; parties and categories once per case; outcome labels merged by case."""
    data = legal_data(
        _cases(
            [
                (
                    date(2026, 11, 3),
                    ("Lawyer",),
                    ("Fabricated", "False Quotes"),
                    "Warning; Monetary Sanction",
                ),
                (date(2026, 11, 20), ("Pro Se Litigant", "Lawyer"), ("Fabricated",), "warning"),
                (date(2026, 12, 4), ("Lawyer",), ("Fabricated", "Fabricated"), None),
                (None, ("Judge",), (), "Warning"),
            ]
        )
    )
    assert data["months"] == [
        {
            "month": "2026-11",
            "total": 2,
            "by_party": {"Lawyer": 2, "Pro Se Litigant": 1},
            "by_category": {"Fabricated": 2, "False Quotes": 1},
        },
        {
            "month": "2026-12",
            "total": 1,
            "by_party": {"Lawyer": 1},
            "by_category": {"Fabricated": 1},
        },
    ]
    assert data["outcomes"] == {"Warning": 3, "Monetary Sanction": 1, "Not stated": 1}
    assert data["last_decision_date"] == "2026-12-04"


def test_rare_outcomes_fold_into_other(monkeypatch: pytest.MonkeyPatch) -> None:
    """Labels beyond the top N are counted as Other."""
    monkeypatch.setattr(legal, "TOP_OUTCOMES", 1)
    data = legal_data(
        _cases(
            [
                (date(2026, 1, 1), (), (), "A; B"),
                (date(2026, 1, 2), (), (), "A; C"),
            ]
        )
    )
    assert data["outcomes"] == {"A": 2, "Other": 2}


def test_no_dated_cases_raises() -> None:
    """An empty or undated input cannot produce a last decision date."""
    with pytest.raises(DataQualityError):
        legal_data(_cases([(None, (), (), "Warning")]))


def test_datetime64_dates_from_read_cases() -> None:
    """read_cases yields datetime64 columns; the last date is still a plain ISO date."""
    cases = _cases([(date(2026, 12, 4), ("Lawyer",), (), "Warning")])
    cases["decision_date"] = pd.to_datetime(cases["decision_date"]).astype("datetime64[s]")
    data = legal_data(cases)
    assert data["last_decision_date"] == "2026-12-04"
    assert data["months"][0]["month"] == "2026-12"


def test_missing_outcome_as_pandas_na_is_not_stated() -> None:
    """read_cases stores missing outcomes as pd.NA; they count as Not stated."""
    cases = _cases([(date(2026, 12, 4), (), (), "Warning")])
    cases["outcome"] = pd.Series([pd.NA], dtype="string")
    assert legal_data(cases)["outcomes"] == {"Not stated": 1}
