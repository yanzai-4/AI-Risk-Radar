"""Tests for MitigationReader: every cleaning rule with exact counts, joins and errors."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.mitigations.reader import MitigationReader
from risk_radar.mitigations.schema import MITIGATIONS, mitigation_point_id

T = MITIGATIONS.name


def _clean(
    rows: list[dict[str, Any]], docs: pd.DataFrame
) -> tuple[pd.DataFrame, DataQualityReport]:
    """Run the cleaner on in-memory sheets."""
    quality = DataQualityReport()
    frame = MitigationReader().clean(pd.DataFrame(rows, dtype="object"), docs, quality)
    return frame, quality


def test_mini_workbook_counts(mini_workbook: Path) -> None:
    """The mini workbook yields the expected clean rows and issue counts."""
    result = MitigationReader().read(mini_workbook)
    q = result.quality
    assert q.raw_rows[T] == 27
    assert q.clean_rows[T] == len(result.frame) == 24
    assert q.count(T, "definition_from_additional_information") == 1
    assert q.count(T, "missing_name") == 1
    assert q.count(T, "missing_definition") == 1
    assert q.count(T, "duplicate_mitigation_id") == 1
    assert q.count(T, "domain_not_coded") == 1
    assert q.count(T, "domain_label_mismatch") == 1
    assert q.count(T, "unknown_source_id") == 1
    MITIGATIONS.validate(result.frame)


def test_mini_workbook_values(mini_workbook: Path) -> None:
    """Text is stripped, placeholders become NA, DOI fallback and point ids are set."""
    frame = MitigationReader().read(mini_workbook).frame.set_index("mitigation_id")
    assert frame.loc["Z0008_Synthetic", "name"] == "Padded name"
    assert frame.loc["Z0008_Synthetic", "definition"] == "Padded definition."
    assert pd.isna(frame.loc["Z0006_Synthetic", "actor"])
    assert pd.isna(frame.loc["Z0006_Synthetic", "nist_function"])
    assert pd.isna(frame.loc["Z0004_Synthetic", "risk_domain"])
    assert pd.isna(frame.loc["Z0004_Synthetic", "risk_subdomain"])
    assert pd.isna(frame.loc["Z0007_Synthetic", "source_reference"])
    assert frame.loc["A0001_Eisenberg2025", "source_url"].startswith("https://doi.org/10.")
    assert frame.loc["A0124_Pathan2025", "source_url"] == "https://doi.org/10.70389/pjai.100016"
    assert frame.loc["Z0001_Synthetic", "definition"] == "Repaired from additional information."
    assert pd.isna(frame.loc["Z0001_Synthetic", "additional_information"])
    assert frame.loc["A0043_Eisenberg2025", "name"] != "Duplicate of an earlier id"
    assert frame.loc["Z0005_Synthetic", "risk_domain"] == "3. Misinformation"
    assert int(frame.loc["A0001_Eisenberg2025", "point_id"]) == mitigation_point_id(
        "A0001_Eisenberg2025"
    )
    assert set(frame["risk_domain"].dropna()) >= {"1. Discrimination and Toxicity"}


def test_domain_code_maps_and_label_variants_match(make_row: Any, make_documents: Any) -> None:
    """Every code maps to its canonical label; '&'/'and' and plural variants are no mismatch."""
    rows = [
        make_row(
            "A1", **{"AI Risk Domain code": "1", "AI Risk Domain": "Discrimination & Toxicity"}
        ),
        make_row(
            "A6",
            **{"AI Risk Domain code": "6", "AI Risk Domain": "Socioeconomic & Environmental Harm"},
        ),
        make_row(
            "A7",
            **{
                "AI Risk Domain code": " 7 ",
                "AI Risk Domain": "AI System Safety, Failures, & Limitations",
            },
        ),
    ]
    frame, quality = _clean(rows, make_documents())
    assert frame["risk_domain"].tolist() == [
        "1. Discrimination and Toxicity",
        "6. Socioeconomic & Environmental Harms",
        "7. AI system safety, failures, and limitations",
    ]
    assert quality.count(T, "domain_label_mismatch") == 0


def test_unknown_and_blank_codes_are_not_coded(make_row: Any, make_documents: Any) -> None:
    """Codes 'X', blank and unknown digits give NA and are counted."""
    rows = [
        make_row("A1", **{"AI Risk Domain code": "X"}),
        make_row("A2", **{"AI Risk Domain code": None}),
        make_row("A3", **{"AI Risk Domain code": "9"}),
        make_row("A4"),
    ]
    frame, quality = _clean(rows, make_documents())
    assert frame["risk_domain"].isna().tolist() == [True, True, True, False]
    assert quality.count(T, "domain_not_coded") == 3
    assert quality.count(T, "domain_label_mismatch") == 0


def test_label_mismatch_counted_and_code_wins(make_row: Any, make_documents: Any) -> None:
    """A label from another family is counted; the code decides the domain."""
    rows = [make_row("A1", **{"AI Risk Domain code": "4", "AI Risk Domain": "Misinformation"})]
    frame, quality = _clean(rows, make_documents())
    assert frame["risk_domain"].tolist() == ["4. Malicious Actors & Misuse"]
    assert quality.count(T, "domain_label_mismatch") == 1


def test_drops_rows_missing_required_fields(make_row: Any, make_documents: Any) -> None:
    """Rows without id, name, definition (and no fallback) or source id are dropped."""
    rows = [
        make_row(None),
        make_row("A2", Name=" "),
        make_row("A3", Definition=None),
        make_row("A4", **{"Source ID": ""}),
        make_row("A5"),
    ]
    frame, quality = _clean(rows, make_documents())
    assert frame["mitigation_id"].tolist() == ["A5"]
    for rule in (
        "missing_mitigation_id",
        "missing_name",
        "missing_definition",
        "missing_source_id",
    ):
        assert quality.count(T, rule) == 1
    assert quality.raw_rows[T] == 5
    assert quality.clean_rows[T] == 1


def test_duplicate_ids_keep_first(make_row: Any, make_documents: Any) -> None:
    """Duplicate ids keep the first occurrence and are counted."""
    rows = [make_row("A1", Name="first"), make_row("A1", Name="second"), make_row(" A1 ")]
    frame, quality = _clean(rows, make_documents())
    assert frame["name"].tolist() == ["first"]
    assert quality.count(T, "duplicate_mitigation_id") == 2


def test_placeholders_become_na(make_row: Any, make_documents: Any) -> None:
    """'Unable to Classify' and blanks become NA in category columns."""
    rows = [
        make_row(
            "A1",
            **{
                "Implementing AI Actor": "Unable to Classify",
                "AI Lifecycle Stage": "unable to classify",
                "Mitigation Function": "  ",
                "AI Risk Subdomain": "Subdomain not coded",
            },
        )
    ]
    frame, _ = _clean(rows, make_documents())
    row = frame.iloc[0]
    for column in ("actor", "lifecycle_stage", "mitigation_function", "risk_subdomain"):
        assert pd.isna(row[column])
    assert row["nist_function"] == "Manage"


def test_documents_join_prefers_url_then_doi(make_row: Any, make_documents: Any) -> None:
    """URL wins; DOI (with or without resolver prefix) becomes a doi.org URL; else NA."""
    docs = make_documents(
        {"Source ID": "U", "Reference": "Ref U", "DOI": "10.1/u", "URL": "https://u.test"},
        {"Source ID": "D", "Reference": "Ref D", "DOI": "https://doi.org/10.1/d", "URL": None},
        {"Source ID": "N", "Reference": "Ref N", "DOI": None, "URL": None},
    )
    rows = [make_row(f"A{s}", **{"Source ID": s}) for s in ("U", "D", "N", "Q")]
    frame, quality = _clean(rows, docs)
    assert frame["source_url"].tolist()[:2] == ["https://u.test", "https://doi.org/10.1/d"]
    assert frame["source_url"].isna().tolist()[2:] == [True, True]
    assert frame["source_reference"].tolist()[:3] == ["Ref U", "Ref D", "Ref N"]
    assert quality.count(T, "unknown_source_id") == 1


def test_content_hash_changes_with_content(make_row: Any, make_documents: Any) -> None:
    """Content hashes are deterministic and differ when a payload field changes."""
    a, _ = _clean([make_row("A1")], make_documents())
    b, _ = _clean([make_row("A1")], make_documents())
    c, _ = _clean([make_row("A1", Definition="Other.")], make_documents())
    assert a["content_hash"].iloc[0] == b["content_hash"].iloc[0] != c["content_hash"].iloc[0]


def test_missing_columns_raise(make_row: Any, make_documents: Any) -> None:
    """Missing required columns raise DataQualityError listing them."""
    raw = pd.DataFrame([make_row("A1")]).drop(columns=["Definition", "AI Risk Domain code"])
    with pytest.raises(DataQualityError) as err:
        MitigationReader().clean(raw, make_documents(), DataQualityReport())
    assert err.value.details["missing"] == ["Definition", "AI Risk Domain code"]
    with pytest.raises(DataQualityError) as err:
        MitigationReader().clean(
            pd.DataFrame([make_row("A1")]),
            make_documents().drop(columns=["URL"]),
            DataQualityReport(),
        )
    assert err.value.details == {"sheet": "Documents", "missing": ["URL"]}


def test_unreadable_workbook_raises(tmp_path: Path) -> None:
    """A file that is not a workbook raises DataQualityError."""
    bad = tmp_path / "bad.xlsx"
    bad.write_bytes(b"not a workbook")
    with pytest.raises(DataQualityError):
        MitigationReader().read(bad)


def test_names_over_column_length_are_dropped(make_row: Any, make_documents: Any) -> None:
    """Names over 1024 chars are dropped and counted; a name of exactly 1024 chars is kept."""
    rows = [make_row("A1", Name="x" * 1025), make_row("A2", Name="y" * 1024)]
    frame, quality = _clean(rows, make_documents())
    assert frame["mitigation_id"].tolist() == ["A2"]
    assert frame.loc[0, "name"] == "y" * 1024
    assert quality.count(T, "name_too_long") == 1
