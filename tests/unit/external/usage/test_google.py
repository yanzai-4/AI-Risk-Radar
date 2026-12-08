"""GoogleUsageReader: GLOBAL SOC major metrics, broad shares and the country table."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.schema import USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.google import GoogleUsageReader
from risk_radar.ingestion.schema import DataQualityReport


@pytest.fixture
def reader(make_pin, geo) -> GoogleUsageReader:
    """Return the reader bound to the test pin."""
    return GoogleUsageReader(make_pin("google_atlas", "v1.0"), geo)


def test_occupation_rows(reader: GoogleUsageReader, usage_paths: dict[str, Path]) -> None:
    """Only GLOBAL major groups are stored, four metrics each; US and broad rows are not."""
    quality = DataQualityReport()
    frame = reader.occupation_frame(usage_paths, quality)
    USAGE_OCCUPATION_METRICS.validate(frame.assign(content_hash="x"))
    by = {(r.soc_code, r.metric): r.value for r in frame.itertuples()}
    assert len(by) == 8
    assert by[("43-0000", "full_automation_pct")] == 30.3
    assert by[("15-0000", "non_negligible_ai_use_pct")] == 46.36
    assert quality.count(USAGE_OCCUPATION_METRICS.name, "google_invalid_soc") == 1
    assert len(reader.activity_frame(usage_paths, DataQualityReport())) == 0


def test_display_frames(reader: GoogleUsageReader, usage_paths: dict[str, Path]) -> None:
    """Broad shares keep their own level; countries carry quintiles and top-3 lists."""
    frames = reader.display_frames(usage_paths)
    broad = frames["occupations_broad"].set_index("soc_code")
    assert broad.loc["15-1250", "share_pct"] == 7.07
    assert broad.loc["15-1250", "soc_major"] == "15-0000"
    geo = frames["geography"].set_index("iso2")
    assert list(geo.index) == ["AD", "AE", "XK"]
    assert geo.loc["AE", "top_languages"] == [
        ["English", 59.38],
        ["Arabic", 25.68],
        ["Hindi", 3.97],
    ]
    assert geo.loc["AD", "top_languages"] == []
    assert geo.loc["AD", "intensity_quintile"] == 1


def test_missing_column_raises(
    reader: GoogleUsageReader, usage_paths: dict[str, Path], tmp_path: Path
) -> None:
    """An ATLAS occupations file without its required columns is rejected."""
    bad = tmp_path / "bad_atlas.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("atlas_v1_work_occupations.csv", "geo_id,soc_code\nGLOBAL,15-0000\n")
    with pytest.raises(DataQualityError):
        reader.occupation_frame({**usage_paths, "google_atlas": bad}, DataQualityReport())
