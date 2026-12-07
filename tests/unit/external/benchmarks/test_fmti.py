"""FMTI reader: three layouts, domain mapping, Total-row checks and invalid input."""

from __future__ import annotations

from pathlib import Path

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.benchmarks.fmti import URL, read_fmti
from risk_radar.external.benchmarks.ratings import fli_records, ratings_frame
from risk_radar.external.schema import ORG_RATINGS
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.knowledge.curated import CuratedData, OrgMap


def _values(rows: list[dict]) -> dict[tuple[str, str, str], float]:
    """Index rows by (edition, organization_key, metric)."""
    return {(r["edition"], r["organization_key"], r["metric"]): r["value_num"] for r in rows}


def test_three_editions_produce_totals_and_domains(
    fmti_paths: dict[str, Path], org_map: OrgMap
) -> None:
    """Every company gets a total and one row per domain present in its edition."""
    quality = DataQualityReport()
    rows = read_fmti(fmti_paths, org_map, quality)
    got = _values(rows)
    assert len(rows) == 28
    assert got[("2023-10", "OpenAI", "total")] == 2.0
    assert got[("2023-10", "Stability AI", "domain:Model")] == 2.0
    assert got[("2024-05", "Stability AI", "total")] == 5.0
    assert got[("2024-05", "OpenAI", "domain:Downstream")] == 1.0
    assert got[("2025-12", "Anthropic", "domain:Model")] == 1.0
    assert got[("2025-12", "xAI", "total")] == 0.0
    assert all(r["source"] == "fmti" and r["url"] == URL and r["value_text"] is None for r in rows)
    slugs = {r["organization_key"]: r["organization_slug"] for r in rows}
    assert "Stability" not in slugs
    assert slugs["Stability AI"] == "stability-ai"
    stability = {r["edition"] for r in rows if r["organization_key"] == "Stability AI"}
    assert stability == {"2023-10", "2024-05"}
    assert quality.issues == []


def test_may2024_uses_october_domains_before_december(
    fmti_paths: dict[str, Path], org_map: OrgMap
) -> None:
    """'Versioning protocol' is Downstream in 2023/2024 and Model in 2025 (same as each edition)."""
    got = _values(read_fmti(fmti_paths, org_map, DataQualityReport()))
    assert got[("2024-05", "OpenAI", "domain:Model")] == 1.0
    assert got[("2024-05", "OpenAI", "domain:Downstream")] == 1.0
    assert got[("2025-12", "OpenAI", "domain:Downstream")] == 1.0


def test_unmatched_indicator_counts_in_total_only(
    tmp_path: Path, fmti_paths: dict[str, Path], org_map: OrgMap
) -> None:
    """An indicator found in no domain list is kept in the total and reported."""
    may = tmp_path / "may.csv"
    may.write_text(
        "Indicator,OpenAI\nData size,1\nMystery indicator,1\nTotal,2\n", encoding="utf-8"
    )
    quality = DataQualityReport()
    got = _values(read_fmti({**fmti_paths, "fmti_2024_05": may}, org_map, quality))
    assert got[("2024-05", "OpenAI", "total")] == 2.0
    assert got[("2024-05", "OpenAI", "domain:Upstream")] == 1.0
    assert ("2024-05", "OpenAI", "domain:Model") not in got
    assert quality.count("org_ratings", "fmti_indicator_without_domain") == 1


def test_invalid_cells_and_total_mismatch_are_reported(
    tmp_path: Path, fmti_paths: dict[str, Path], org_map: OrgMap
) -> None:
    """Cells other than 0/1 count as 0; a disagreeing Total row is reported, our sum wins."""
    dec = tmp_path / "dec.csv"
    dec.write_text(
        "Indicator,OpenAI\nCrawling,x\nVersioning protocol,2\nWhistleblower protection,1\n",
        encoding="utf-8",
    )
    oct_ = tmp_path / "oct.csv"
    oct_.write_text(
        "\ufeffDomain,Subdomain,Indicator,OpenAI,Total\nUpstream,Data,Data size,1,1\n,,Total,9,\n",
        encoding="utf-8",
    )
    quality = DataQualityReport()
    paths = {**fmti_paths, "fmti_2025_12": dec, "fmti_2023_10": oct_}
    got = _values(read_fmti(paths, org_map, quality))
    assert got[("2025-12", "OpenAI", "total")] == 1.0
    assert got[("2023-10", "OpenAI", "total")] == 1.0
    assert quality.count("org_ratings", "fmti_invalid_score") == 2
    assert quality.count("org_ratings", "fmti_total_row_mismatch") == 1


@pytest.mark.parametrize(
    ("file_id", "content"),
    [
        ("fmti_2025_12", "Name,OpenAI\nCrawling,1\n"),
        ("fmti_2025_12", "Indicator\nCrawling\n"),
        ("fmti_2023_10", "Subdomain,Indicator,OpenAI\nData,Data size,1\n"),
        ("fmti_2025_12_indicators", "Subdomain,Indicator\nData,Crawling\n"),
    ],
)
def test_layout_errors_raise(
    tmp_path: Path, fmti_paths: dict[str, Path], org_map: OrgMap, file_id: str, content: str
) -> None:
    """Missing key columns or no company columns fail loudly."""
    bad = tmp_path / "bad.csv"
    bad.write_text(content, encoding="utf-8")
    with pytest.raises(DataQualityError):
        read_fmti({**fmti_paths, file_id: bad}, org_map, DataQualityReport())


def test_missing_file_raises(tmp_path: Path, fmti_paths: dict[str, Path], org_map: OrgMap) -> None:
    """An unreadable file becomes DataQualityError."""
    with pytest.raises(DataQualityError):
        read_fmti(
            {**fmti_paths, "fmti_2024_05": tmp_path / "nope.csv"}, org_map, DataQualityReport()
        )


def test_ratings_frame_matches_spec(
    fmti_paths: dict[str, Path], org_map: OrgMap, curated: CuratedData
) -> None:
    """FMTI and FLI records together form a valid org_ratings frame."""
    records = [
        *read_fmti(fmti_paths, org_map, DataQualityReport()),
        *fli_records(curated.fli, curated.org_map),
    ]
    frame = ratings_frame(records)
    ORG_RATINGS.validate(frame)
    fli = frame.loc[frame["source"] == "fli_index"]
    assert len(fli) == 4
    grade = fli.loc[fli["metric"] == "overall_grade"].iloc[0]
    assert grade["value_text"] == "C+"
    assert grade["organization_slug"] == "anthropic"
    score = fli.loc[fli["metric"] == "overall_score"].iloc[0]
    assert score["value_num"] == 2.66
    assert score["url"].endswith("summer-2026/")
    assert set(fli["metric"]) == {
        "overall_grade",
        "overall_score",
        "domain:Risk Assessment",
        "domain:Existential Safety",
    }


def test_empty_ratings_frame_is_valid() -> None:
    """No records still yields a frame with every spec column."""
    frame = ratings_frame([])
    ORG_RATINGS.validate(frame)
    assert frame.empty


def test_unknown_blank_and_duplicate_indicators_are_reported(
    tmp_path: Path, fmti_paths: dict[str, Path], org_map: OrgMap
) -> None:
    """Unknown domains count in the total only; blank and duplicate indicators are dropped."""
    oct_ = tmp_path / "oct.csv"
    oct_.write_text(
        "Domain,Subdomain,Indicator,OpenAI\n"
        "Upstream,Data,Data size,1\n"
        "Elsewhere,Misc,Odd indicator,1\n"
        "Upstream,Data,,1\n"
        "Upstream,Data,DATA  size,1\n",
        encoding="utf-8",
    )
    quality = DataQualityReport()
    got = _values(read_fmti({**fmti_paths, "fmti_2023_10": oct_}, org_map, quality))
    assert got[("2023-10", "OpenAI", "total")] == 2.0
    assert got[("2023-10", "OpenAI", "domain:Upstream")] == 1.0
    assert quality.count("org_ratings", "fmti_unknown_domain") == 1
    assert quality.count("org_ratings", "fmti_unnamed_indicator") == 1
    assert quality.count("org_ratings", "fmti_duplicate_indicator") == 1
