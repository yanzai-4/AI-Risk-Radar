"""Static builder fixtures: small vendor display frames shaped like the readers' output."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

GWAS = pd.DataFrame(
    {"code": ["4.A.1.a.1", "4.A.3.b.1"], "title": ["Getting Information", "Working with Computers"]}
)
OPENAI = {
    "iwa_share_us": pd.DataFrame(
        {
            "quarter_start": [date(2026, 7, 1)] * 3,
            "iwa_code": ["4.A.1.a.1.I04", "4.A.1.a.1.I02", "4.A.3.b.1.I01"],
            "share": [0.02, 0.02, 0.06],
        }
    ),
    "work_share_month": pd.DataFrame({"month": ["2026-09"], "work_share": [0.322]}),
    "ask_do_express_month": pd.DataFrame(
        {
            "month": ["2026-09"],
            "work_related": [True],
            "asking": [0.273],
            "doing": [0.478],
            "expressing": [0.248],
        }
    ),
    "country_rank": pd.DataFrame(
        {"quarter": ["2026-04-01", "2026-07-01"], "iso2": ["US", "US"], "rank": [58, 49]}
    ),
    "archetypes": pd.DataFrame(
        {
            "soc_code": ["15-1252", "43-4051"],
            "soc_major": ["15-0000", "43-0000"],
            "archetype": ["Grow", "Risk"],
            "employment": [300, 100],
        }
    ),
}
MICROSOFT = {
    "iwa_metrics": pd.DataFrame(
        {
            "iwa_code": ["4.A.1.a.1.I04", "4.A.3.b.1.I01", "4.A.9.z.1.I01"],
            "share_user": [0.75, 0.25, 0.5],
            "completion_user": [0.8, None, 0.1],
            "impact_scope_user": [0.6, 0.4, 0.1],
        }
    ),
    "soc_applicability": pd.DataFrame(
        {
            "soc_code": ["15-1252", "15-1211", "43-4051"],
            "soc_major": ["15-0000", "15-0000", "43-0000"],
            "title": ["Software Developers", "Computer Systems Analysts", "CSR"],
            "score": [0.2, 0.4, 0.5],
        }
    ),
    "diffusion": pd.DataFrame(
        {
            "iso2": ["US", "US"],
            "name": ["United States", "United States"],
            "period": ["H1 2025", "H2 2025"],
            "period_order": [0, 1],
            "pct": [26.3, 28.3],
        }
    ),
}
ANTHROPIC = {
    "gwa_pct": pd.DataFrame(
        {
            "dataset": ["claude_ai"] * 2,
            "release": ["2026-06-26"] * 2,
            "period_start": [date(2026, 4, 1)] * 2,
            "period_end": [date(2026, 4, 30)] * 2,
            "gwa_code": ["4.A.1.a.1", "4.A.3.b.1"],
            "pct": [30.0, 10.0],
        }
    ),
    "soc_major_pct": pd.DataFrame(
        {
            "dataset": ["claude_ai"],
            "period_start": [date(2026, 4, 1)],
            "soc_major": ["15-0000"],
            "pct": [35.5],
        }
    ),
    "headline": pd.DataFrame(
        {
            "release": ["2026-03-24", "2026-06-26"],
            "dataset": ["claude_ai", "1p_api"],
            "period_start": [date(2026, 2, 5), date(2026, 4, 1)],
            "period_end": [date(2026, 2, 12), date(2026, 4, 30)],
            "automation_pct": [44.16, None],
            "augmentation_pct": [52.79, None],
            "work_pct": [45.23, 82.19],
            "personal_pct": [42.29, 14.7],
            "coursework_pct": [12.44, None],
        }
    ),
    "country_index": pd.DataFrame(
        {"iso2": ["US", "MT"], "period_start": [date(2026, 4, 1)] * 2, "index": [3.6, 3.87]}
    ),
}
GOOGLE = {
    "occupations_major": pd.DataFrame(
        {
            "soc_code": ["15-0000"],
            "non_negligible_pct": [46.36],
            "full_automation_pct": [15.94],
            "non_routine_cognitive_pct": [89.45],
        }
    ),
    "occupations_broad": pd.DataFrame(
        {
            "soc_code": ["15-1250", "15-1210"],
            "soc_major": ["15-0000"] * 2,
            "share_pct": [7.07, 2.0],
            "non_negligible_pct": [63.95, 50.0],
            "saturation_tier": [5.0, 4.0],
        }
    ),
    "geography": pd.DataFrame(
        {
            "iso2": ["US", "AD"],
            "name": ["United States", "Andorra"],
            "work_share_pct": [12.0, 9.76],
            "intensity_quintile": [5, 1],
            "top_languages": [[["English", 90.0]], []],
            "top_occupations": [[], []],
        }
    ),
}


@pytest.fixture
def frames() -> SimpleNamespace:
    """Return the sample GWA list and display frames of the four vendors."""
    return SimpleNamespace(
        gwas=GWAS, openai=OPENAI, microsoft=MICROSOFT, anthropic=ANTHROPIC, google=GOOGLE
    )
