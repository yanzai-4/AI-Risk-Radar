"""OpenAIUsageReader: US IWA shares, dropped buckets and display tables."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS
from risk_radar.external.usage.openai import OpenAIUsageReader
from risk_radar.ingestion.schema import DataQualityReport

T = USAGE_ACTIVITY_METRICS.name


@pytest.fixture
def reader(make_pin) -> OpenAIUsageReader:
    """Return the reader bound to the test pins."""
    return OpenAIUsageReader(make_pin("oai_signals", "v3.0"), make_pin("oai_jobs", "2026-04"))


def test_activity_rows_are_us_only(reader: OpenAIUsageReader, usage_paths: dict[str, Path]) -> None:
    """Six US rows survive; Other IWA, unknown codes and bad shares are counted."""
    quality = DataQualityReport()
    frame = reader.activity_frame(usage_paths, quality)
    USAGE_ACTIVITY_METRICS.validate(frame.assign(content_hash="x"))
    assert len(frame) == 6
    assert set(frame["dataset"]) == {"signals_iwa_us"}
    assert set(frame["unit"]) == {"share"}
    row = frame[(frame["iwa_code"] == "4.A.1.a.1.I04") & (frame["period_start"] == "2026-07-01")]
    assert row["value"].iloc[0] == pytest.approx(0.01829)
    assert row["period_end"].iloc[0].date() == date(2026, 9, 30)
    assert row["release"].iloc[0] == "v3.0"
    assert row["metric"].iloc[0] == "share_of_work_messages"
    assert quality.count(T, "openai_other_iwa_bucket") == 2
    assert quality.count(T, "openai_unknown_iwa") == 1
    assert quality.count(T, "openai_invalid_share") == 1
    # 2025-11-01 and 2025-02-01 do not start a calendar quarter
    assert quality.count(T, "openai_invalid_quarter") == 2


def test_no_occupation_rows(reader: OpenAIUsageReader, usage_paths: dict[str, Path]) -> None:
    """OpenAI publishes no SOC metrics."""
    assert len(reader.occupation_frame(usage_paths, DataQualityReport())) == 0


def test_display_frames(reader: OpenAIUsageReader, usage_paths: dict[str, Path]) -> None:
    """Monthly work share, ask/do/express, ranks and archetypes (malformed row dropped)."""
    frames = reader.display_frames(usage_paths)
    assert frames["work_share_month"].to_dict("records") == [
        {"month": "2026-08", "work_share": 0.295},
        {"month": "2026-09", "work_share": 0.322},
    ]
    ade = frames["ask_do_express_month"].to_dict("records")
    assert ade[1] == {
        "month": "2026-09",
        "work_related": True,
        "asking": 0.273,
        "doing": 0.478,
        "expressing": 0.248,
    }
    ranks = frames["country_rank"]
    assert ranks[ranks["quarter"] == "2026-07-01"]["iso2"].tolist() == ["SG", "DE", "US"]
    jobs = frames["archetypes"]
    assert jobs["soc_code"].tolist() == ["15-1211", "15-1252", "43-4051"]
    assert jobs["employment"].tolist() == [248900, 1654440, 2725930]
    assert set(jobs["soc_major"]) == {"15-0000", "43-0000"}
    assert len(frames["iwa_share_us"]) == 6


def test_missing_column_raises(
    reader: OpenAIUsageReader, tmp_path: Path, usage_paths: dict[str, Path]
) -> None:
    """A Signals archive without the IWA table fails loudly."""
    import zipfile

    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr(
            "public_release_csv/share_of_work_related_messages_by_onet_iwa_country_quarter.csv",
            "quarter,country,share_of_messages\n2026-07-01,US,0.1\n",
        )
    with pytest.raises(DataQualityError):
        reader.activity_frame({**usage_paths, "oai_signals": bad}, DataQualityReport())
