"""Charlotin AI hallucination cases: multi-valued fields, repairs, drops and the Details column."""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import FIELDS_ATTR
from risk_radar.external.legal.charlotin import COLUMNS, read_cases

MINI = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "external"
    / "charlotin"
    / "hallucinations_mini.csv"
)
HEADER = MINI.read_text(encoding="utf-8").splitlines()[0]


def _row(case_id: str, name: str, day: str, items: str = "Fabricated: Case Law | x") -> str:
    """Build one CSV line with the fixture header layout."""
    tail = "Warning,,No,No,No,,,/d.pdf,DETAILS,tort,\n"
    return f'{case_id},"{name}",Court,USA,{day},Lawyer,Implied,{items},{tail}'


def test_fixture_cases_are_parsed() -> None:
    """Six cases with split parties/states, item categories and typed columns."""
    frame, quality = read_cases(MINI)
    assert tuple(frame.columns) == COLUMNS
    assert list(frame["case_id"]) == [612, 2260, 2826, 3011, 3130, 3105]
    cases = {int(r["case_id"]): r for r in frame.to_dict("records")}
    assert cases[3105]["categories"] == (
        "Fabricated: Case Law",
        "False Quotes: Case Law",
        "Misrepresented: Case Law",
    )
    assert cases[3105]["monetary_penalty"] == "500 USD"
    assert cases[3105]["decision_date"].date() == date(2026, 12, 3)
    assert cases[3011]["parties"] == ("Lawyer", "Pro Se Litigant")
    assert cases[2826]["states"] == ("Namibia", "UK")
    assert pd.isna(cases[2826]["outcome"])
    assert cases[2260]["parties"] == ("Government Lawyer",)
    assert cases[612]["ai_tool"] == "Implied"
    assert cases[3130]["categories"] == ()
    assert pd.isna(cases[3130]["legal_field"])
    assert quality.count("legal_ai_cases", "party_typo") == 1
    assert quality.count("legal_ai_cases", "ai_tool_case") == 1
    assert quality.raw_rows["legal_ai_cases"] == 6
    assert quality.clean_rows["legal_ai_cases"] == 6


def test_details_column_is_never_loaded() -> None:
    """The long Details text is not part of the frame."""
    frame, _ = read_cases(MINI)
    assert "Details" not in frame.columns
    assert not frame.astype(str).apply(lambda col: col.str.contains("DETAILS-SENTINEL")).any().any()


def test_bad_rows_are_dropped_and_counted(tmp_path: Path) -> None:
    """Bad ids, blank names, invalid dates and duplicate ids are dropped; free-text items too."""
    path = tmp_path / "cases.csv"
    path.write_text(
        HEADER
        + "\n"
        + _row("1", "Good v. Case", "2026-01-02", "Fabricated: Case Law | a || no category here")
        + _row("abc", "Bad Id v. Case", "2026-01-02")
        + _row("2", "", "2026-01-02")
        + _row("3", "Bad Date v. Case", "2026-02-30")
        + _row("1", "Duplicate v. Case", "2026-01-03"),
        encoding="utf-8",
    )
    frame, quality = read_cases(path)
    assert list(frame["case_id"]) == [1]
    assert frame.iloc[0]["categories"] == ("Fabricated: Case Law",)
    for rule in (
        "invalid_case_id",
        "missing_case_name",
        "invalid_decision_date",
        "duplicate_case_id",
        "unparsed_item",
    ):
        assert quality.count("legal_ai_cases", rule) == 1, rule


def test_missing_column_raises(tmp_path: Path) -> None:
    """A file without a required column fails loudly."""
    path = tmp_path / "cases.csv"
    path.write_text(HEADER.replace(",Date,", ",Decided,") + "\n", encoding="utf-8")
    with pytest.raises(DataQualityError):
        read_cases(path)


def test_missing_file_raises(tmp_path: Path) -> None:
    """An unreadable file becomes DataQualityError."""
    with pytest.raises(DataQualityError):
        read_cases(tmp_path / "nope.csv")


def test_repairs_are_logged_as_warning(caplog: pytest.LogCaptureFixture) -> None:
    """The fixture's party typo and lowercase tool are logged once at WARNING."""
    with caplog.at_level(logging.WARNING, logger="risk_radar"):
        read_cases(MINI)
    records = [r for r in caplog.records if r.getMessage() == "charlotin rows repaired or dropped"]
    assert len(records) == 1
    rules = {issue[1] for issue in getattr(records[0], FIELDS_ATTR)["issues"]}
    assert {"party_typo", "ai_tool_case"} <= rules
