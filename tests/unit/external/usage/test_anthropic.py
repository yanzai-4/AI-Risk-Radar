"""AnthropicUsageReader: v6 global IWA / SOC rows, v4-v6 headline shares, country indexes."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.anthropic import AnthropicUsageReader
from risk_radar.ingestion.schema import DataQualityReport


@pytest.fixture
def reader(make_pin, geo) -> AnthropicUsageReader:
    """Return the reader bound to the test pins."""
    return AnthropicUsageReader(
        make_pin("aei_v6_claude_ai", "2026-06-26"),
        make_pin("aei_v6_1p_api", "2026-06-26"),
        make_pin("aei_v5_claude_ai", "2026-03-24"),
        make_pin("aei_v4_claude_ai", "2026-01-15"),
        geo,
    )


def test_activity_rows(reader: AnthropicUsageReader, usage_paths: dict[str, Path]) -> None:
    """Level-2 IWA rows of both sources; unknown codes and bad values are counted."""
    quality = DataQualityReport()
    frame = reader.activity_frame(usage_paths, quality)
    USAGE_ACTIVITY_METRICS.validate(frame.assign(content_hash="x"))
    assert len(frame) == 9
    assert frame.groupby("dataset").size().to_dict() == {"1p_api": 2, "claude_ai": 7}
    by = {(r.dataset, r.iwa_code, r.metric): (r.value, r.unit) for r in frame.itertuples()}
    assert by[("claude_ai", "4.A.1.a.1.I04", "automation_pct")] == (59.81, "pct")
    assert by[("claude_ai", "4.A.1.a.1.I04", "ai_autonomy_mean")] == (2.66, "score")
    may = frame[frame["iwa_code"] == "4.A.3.b.6.I12"].iloc[0]
    assert (may["period_start"].date(), may["period_end"].date()) == (
        date(2026, 5, 1),
        date(2026, 5, 31),
    )
    assert quality.count(USAGE_ACTIVITY_METRICS.name, "anthropic_unknown_iwa") == 1
    assert quality.count(USAGE_ACTIVITY_METRICS.name, "anthropic_invalid_value") == 1


def test_occupation_rows(reader: AnthropicUsageReader, usage_paths: dict[str, Path]) -> None:
    """SOC level 1 nodes become 'NN-0000' major groups."""
    quality = DataQualityReport()
    frame = reader.occupation_frame(usage_paths, quality)
    USAGE_OCCUPATION_METRICS.validate(frame.assign(content_hash="x"))
    assert sorted(zip(frame["soc_code"], frame["metric"], strict=True)) == [
        ("33-0000", "pct"),
        ("49-0000", "augmentation_pct"),
        ("49-0000", "pct"),
    ]
    # the soc '99' row and the row with an unparsable date_end
    assert quality.count(USAGE_OCCUPATION_METRICS.name, "anthropic_invalid_soc_row") == 2


def test_headline_from_raw_releases(
    reader: AnthropicUsageReader, usage_paths: dict[str, Path]
) -> None:
    """Raw buckets use v6's definition (shares of automation + augmentation, 'none' excluded)."""
    head = reader.display_frames(usage_paths)["headline"]
    raw = head[head["release"] != "2026-06-26"].set_index("release")
    v5, v4 = raw.loc["2026-03-24"], raw.loc["2026-01-15"]
    auto, aug = 32.636199999999995 + 11.5207, 22.3525 + 25.585 + 4.8566
    assert v5["automation_pct"] == pytest.approx(auto / (auto + aug) * 100)
    assert v5["augmentation_pct"] == pytest.approx(aug / (auto + aug) * 100)
    assert (v5["work_pct"], v5["personal_pct"], v5["coursework_pct"]) == pytest.approx(
        (45.2343, 42.2911, 12.4448)
    )
    assert v5["period_start"] == date(2026, 2, 5)
    assert v5["period_end"] == date(2026, 2, 12)
    # v4 lacks 'validation': the denominator is unknown, so both buckets are unknown
    assert pd.isna(v4["automation_pct"])
    assert pd.isna(v4["augmentation_pct"])
    v6 = {
        (r.dataset, r.period_start): r
        for r in head[head["release"] == "2026-06-26"].itertuples(index=False)
    }
    assert sorted(v6) == [
        ("1p_api", date(2026, 4, 1)),
        ("claude_ai", date(2026, 4, 1)),
        ("claude_ai", date(2026, 5, 1)),
    ]
    api = v6[("1p_api", date(2026, 4, 1))]
    assert api.work_pct == 82.19
    assert pd.isna(api.automation_pct)
    april, may = v6[("claude_ai", date(2026, 4, 1))], v6[("claude_ai", date(2026, 5, 1))]
    assert (april.automation_pct, april.augmentation_pct) == (48.98, 51.02)
    assert april.period_end == date(2026, 4, 30)
    assert (may.work_pct, may.personal_pct, may.coursework_pct) == (43.36, 40.2, 16.45)
    assert may.period_end == date(2026, 5, 31)


def test_gwa_soc_and_country_frames(
    reader: AnthropicUsageReader, usage_paths: dict[str, Path]
) -> None:
    """GWA (level 3) pct, SOC major pct and alpha-3 country indexes (subregions skipped)."""
    frames = reader.display_frames(usage_paths)
    gwa = frames["gwa_pct"]
    assert gwa[gwa["dataset"] == "claude_ai"]["gwa_code"].tolist() == [
        "4.A.2.a.1",
        "4.A.2.b.6",
        "4.A.3.b.4",
    ]
    assert frames["soc_major_pct"]["soc_major"].tolist() == ["49-0000", "33-0000"]
    assert frames["country_index"][["iso2", "index"]].values.tolist() == [["MT", 3.87], ["UG", 0.1]]


def test_large_file_is_scanned_once(
    reader: AnthropicUsageReader, usage_paths: dict[str, Path], monkeypatch
) -> None:
    """Activity, occupation and display reads share one cached scan per v6 file."""
    import risk_radar.external.usage.anthropic as module

    calls: list[str] = []
    real = module.iter_chunks

    def counting(path, columns, **kw):
        """Record which files are scanned."""
        calls.append(Path(path).name)
        return real(path, columns, **kw)

    monkeypatch.setattr(module, "iter_chunks", counting)
    reader.activity_frame(usage_paths, DataQualityReport())
    reader.occupation_frame(usage_paths, DataQualityReport())
    reader.display_frames(usage_paths)
    assert calls.count("aei_v6_claude_ai.csv") == 1


def test_missing_column_raises(
    reader: AnthropicUsageReader, usage_paths: dict[str, Path], tmp_path: Path
) -> None:
    """A v6 file without metric_id is rejected."""
    bad = tmp_path / "bad.csv"
    bad.write_text("date_start,geo_id\n2026-04-01,GLOBAL\n", encoding="utf-8")
    with pytest.raises(DataQualityError):
        reader.activity_frame({**usage_paths, "aei_v6_claude_ai": bad}, DataQualityReport())
