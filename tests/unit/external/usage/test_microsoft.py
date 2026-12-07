"""MicrosoftUsageReader: Copilot IWA metrics, major-group means and diffusion countries."""

from __future__ import annotations

from pathlib import Path

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.microsoft import MicrosoftUsageReader
from risk_radar.ingestion.schema import DataQualityReport


@pytest.fixture
def reader(make_pin, geo) -> MicrosoftUsageReader:
    """Return the reader bound to the test pins and the packaged geo aliases."""
    return MicrosoftUsageReader(
        make_pin("ms_wwai_iwa", "v1.1"),
        make_pin("ms_wwai_soc", "v1.1"),
        make_pin("ms_wwai_applicability", "v1.1"),
        make_pin("ms_diffusion", "2026-Q2"),
        geo,
    )


def test_activity_metrics(reader: MicrosoftUsageReader, usage_paths: dict[str, Path]) -> None:
    """Three metrics per IWA; blank cells and unknown codes are dropped and counted."""
    quality = DataQualityReport()
    frame = reader.activity_frame(usage_paths, quality)
    USAGE_ACTIVITY_METRICS.validate(frame.assign(content_hash="x"))
    assert len(frame) == 10
    by = {(r.iwa_code, r.metric): r.value for r in frame.itertuples()}
    assert by[("4.A.1.a.1.I04", "share_user")] == pytest.approx(0.23218281587854345)
    assert ("4.A.3.a.2.I17", "completion_user") not in by
    assert quality.count(USAGE_ACTIVITY_METRICS.name, "microsoft_unknown_iwa") == 1
    assert quality.count(USAGE_ACTIVITY_METRICS.name, "microsoft_missing_metric_value") == 2


def test_occupation_means(reader: MicrosoftUsageReader, usage_paths: dict[str, Path]) -> None:
    """Unweighted major-group means of applicability and SOC metrics."""
    quality = DataQualityReport()
    frame = reader.occupation_frame(usage_paths, quality)
    USAGE_OCCUPATION_METRICS.validate(frame.assign(content_hash="x"))
    by = {(r.soc_code, r.metric): r.value for r in frame.itertuples()}
    assert by[("15-0000", "ai_applicability_score_mean")] == pytest.approx(
        (0.3126242495751441 + 0.2781568192011152) / 2
    )
    assert by[("43-0000", "coverage_user_mean")] == pytest.approx(0.7971951538274378)
    assert set(frame["soc_level"]) == {"major"}
    assert len(frame) == 8
    assert (
        frame[frame["soc_code"] == "15-0000"]["title"].iloc[0]
        == "Computer and Mathematical Occupations"
    )
    assert quality.count(USAGE_OCCUPATION_METRICS.name, "microsoft_invalid_soc") == 1


def test_display_frames(reader: MicrosoftUsageReader, usage_paths: dict[str, Path]) -> None:
    """Diffusion names resolve to alpha-2 (Mac Roman decoded); 'World' is ignored."""
    frames = reader.display_frames(usage_paths)
    diffusion = frames["diffusion"]
    assert diffusion["iso2"].unique().tolist() == ["AE", "SG", "TR", "CD"]
    assert diffusion.iloc[0].to_dict() == {
        "iso2": "AE",
        "name": "United Arab Emirates",
        "period": "H1 2025",
        "period_order": 0,
        "pct": 59.4,
    }
    assert len(frames["soc_applicability"]) == 3
    assert len(frames["iwa_metrics"]) == 5


def test_unmapped_economy_raises(
    reader: MicrosoftUsageReader, usage_paths: dict[str, Path], tmp_path: Path
) -> None:
    """A country name that is neither mapped nor ignored stops the build."""
    bad = tmp_path / "d.csv"
    bad.write_bytes("Economy,H1 2025 AI Diffusion\r\nAtlantis,1.0%\r\n".encode("mac_roman"))
    with pytest.raises(DataQualityError):
        reader.display_frames({**usage_paths, "ms_diffusion": bad})
