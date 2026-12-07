"""Usage aggregations: shares sum to 1, no cross-level sums, joins by alpha-2, top lists."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.external.static.usage import (
    activities_data,
    automation_data,
    geography_data,
    occupations_data,
    work_share_data,
)


def test_activities_series_sum_to_one(frames) -> None:
    """Each vendor series is normalised over known GWAs; unknown GWAs are dropped."""
    data = activities_data(
        frames.gwas,
        frames.openai,
        frames.microsoft,
        frames.anthropic,
        openai_release="v3.0",
        microsoft_release="v1.1",
    )
    assert [g["code"] for g in data["gwa"]] == ["4.A.1.a.1", "4.A.3.b.1"]
    by = {(s["vendor"], s["period_start"]): s for s in data["series"]}
    assert by[("openai", "2026-07-01")]["values"] == pytest.approx(
        {"4.A.1.a.1": 0.4, "4.A.3.b.1": 0.6}
    )
    assert by[("openai", "2026-07-01")]["period_end"] == "2026-09-30"
    assert by[("microsoft", "2024-01-01")]["values"] == pytest.approx(
        {"4.A.1.a.1": 0.75, "4.A.3.b.1": 0.25}
    )
    assert by[("anthropic", "2026-04-01")]["values"] == pytest.approx(
        {"4.A.1.a.1": 0.75, "4.A.3.b.1": 0.25}
    )


def test_automation_keeps_complete_rows_only(frames) -> None:
    """Anthropic rows need both buckets; Microsoft GWA means are share-weighted."""
    data = automation_data(
        frames.gwas, frames.anthropic, frames.openai, frames.google, frames.microsoft
    )
    assert [r["release"] for r in data["anthropic"]] == ["2026-03-24"]
    assert data["anthropic"][0]["source"] == "claude_ai"
    assert data["google_full_automation"][0]["title"] == "Computer and Mathematical Occupations"
    gwa = {r["gwa_code"]: r for r in data["microsoft_gwa"]}
    assert gwa["4.A.1.a.1"]["completion_user"] == pytest.approx(0.8)
    assert "4.A.3.b.1" not in gwa


def test_work_share(frames) -> None:
    """Claude.ai rows only; Google median over reporting countries."""
    data = work_share_data(frames.openai, frames.anthropic, frames.google)
    assert [r["release"] for r in data["anthropic"]] == ["2026-03-24"]
    assert data["google"] == {
        "countries_reporting": 2,
        "median_work_share_pct": pytest.approx(10.88),
    }
    assert data["openai"] == [{"month": "2026-09", "work_share": 0.322}]


def test_geography_joins_by_alpha2(frames) -> None:
    """Countries from any vendor appear once, with the latest rank and index."""
    data = geography_data(frames.microsoft, frames.google, frames.anthropic, frames.openai)
    assert data["ms_periods"] == ["H1 2025", "H2 2025"]
    rows = {c["iso2"]: c for c in data["countries"]}
    assert list(rows) == ["AD", "MT", "US"]
    assert rows["US"]["openai_rank"] == {"quarter": "2026-07-01", "rank": 49}
    assert rows["US"]["ms_diffusion"] == {"H1 2025": 26.3, "H2 2025": 28.3}
    assert rows["MT"]["name"] == "MT"
    assert rows["MT"]["google"] is None
    assert rows["AD"]["google"]["intensity_quintile"] == 1


def test_occupations_never_sum_google_levels(frames) -> None:
    """Major rows carry Google's own major metric; broad shares stay in their own list."""
    data = occupations_data(frames.google, frames.anthropic, frames.microsoft, frames.openai)
    major = {r["code"]: r for r in data["soc_major"]}
    assert set(major) == {"15-0000", "43-0000"}
    assert major["15-0000"]["google_non_negligible_pct"] == 46.36
    assert major["15-0000"]["ms_applicability"] == pytest.approx(0.3)
    assert major["15-0000"]["openai_archetype_employment"] == {"Grow": 300}
    assert [r["soc_code"] for r in data["google_broad_top"]] == ["15-1250", "15-1210"]
    assert data["ms_top"][0]["soc_code"] == "43-4051"
    assert data["openai_archetypes"] == [
        {"archetype": "Grow", "employment": 300, "share": 0.75},
        {"archetype": "Risk", "employment": 100, "share": 0.25},
    ]


def test_latest_month_does_not_fill_from_older_months(frames) -> None:
    """Keys absent from the newest month stay null instead of taking an older value."""
    anthropic = dict(frames.anthropic)
    anthropic["country_index"] = pd.DataFrame(
        {
            "iso2": ["US", "MT"],
            "period_start": [date(2026, 3, 1), date(2026, 4, 1)],
            "index": [3.6, 3.87],
        }
    )
    anthropic["soc_major_pct"] = pd.DataFrame(
        {
            "dataset": ["claude_ai"] * 2,
            "period_start": [date(2026, 3, 1), date(2026, 4, 1)],
            "soc_major": ["43-0000", "15-0000"],
            "pct": [9.0, 35.5],
        }
    )
    rows = {
        c["iso2"]: c
        for c in geography_data(frames.microsoft, frames.google, anthropic, frames.openai)[
            "countries"
        ]
    }
    assert rows["US"]["anthropic_usage_index"] is None
    assert rows["MT"]["anthropic_usage_index"] == 3.87
    major = {
        r["code"]: r
        for r in occupations_data(frames.google, anthropic, frames.microsoft, frames.openai)[
            "soc_major"
        ]
    }
    assert major["43-0000"]["anthropic_pct"] is None
    assert major["15-0000"]["anthropic_pct"] == 35.5
