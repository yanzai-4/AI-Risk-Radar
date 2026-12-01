"""Hand-built analytics frames with known answers."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.analytics.incident_analytics import IncidentAnalytics

D1 = "1. Discrimination and Toxicity"
D2 = "2. Privacy & Security"
D7 = "7. AI system safety, failures, and limitations"


def make_incidents() -> pd.DataFrame:
    """Return six incidents across 2024-2026 with human, model and missing labels."""
    rows = [
        # id, date, human domain, subdomain, predicted domain
        (1, "2024-01-15", D1, "1.1. Unfair discrimination", None),
        (2, "2024-01-20", D2, "2.1. Compromise of privacy", D1),
        (3, "2024-03-02", None, None, D7),
        (4, "2025-06-10", D1, "1.1. Unfair discrimination", None),
        (5, "2026-11-01", None, None, None),
        (6, None, None, None, D2),
    ]
    dates = pd.to_datetime(pd.Series([r[1] for r in rows])).astype("datetime64[s]")
    return pd.DataFrame(
        {
            "incident_id": pd.Series([r[0] for r in rows], dtype="int64"),
            "incident_date": dates,
            "year": pd.array([d.year if pd.notna(d) else None for d in dates], dtype="Int64"),
            "month": pd.array([d.month if pd.notna(d) else None for d in dates], dtype="Int64"),
            "mit_risk_domain": pd.Series([r[2] for r in rows], dtype="string"),
            "mit_risk_subdomain": pd.Series([r[3] for r in rows], dtype="string"),
            "predicted_domain": pd.Series([r[4] for r in rows], dtype="string"),
            "predicted_confidence": pd.array(
                [0.9 if r[4] else None for r in rows], dtype="Float64"
            ),
        }
    )


def make_entities() -> pd.DataFrame:
    """Return organization links: openai (3 incidents), meta (2), tesla (1)."""
    rows = [
        (1, "openai", "OpenAI", "developer"),
        (1, "openai", "OpenAI", "deployer"),
        (2, "openai", "OpenAI", "developer"),
        (4, "openai", "OpenAI", "deployer"),
        (2, "meta", "Meta", "deployer"),
        (3, "meta", "Meta", "deployer"),
        (3, "tesla", "Tesla", "developer"),
        (5, "users", "Users", "harmed"),
    ]
    return pd.DataFrame(
        {
            "incident_id": pd.Series([r[0] for r in rows], dtype="int64"),
            "organization_slug": pd.Series([r[1] for r in rows], dtype="string"),
            "display_name": pd.Series([r[2] for r in rows], dtype="string"),
            "role": pd.Series([r[3] for r in rows], dtype="string"),
        }
    )


@pytest.fixture
def incidents() -> pd.DataFrame:
    """Return the incidents frame."""
    return make_incidents()


@pytest.fixture
def entities() -> pd.DataFrame:
    """Return the entities frame."""
    return make_entities()


@pytest.fixture
def analytics(incidents: pd.DataFrame, entities: pd.DataFrame) -> IncidentAnalytics:
    """Return analytics with a snapshot inside 2026."""
    return IncidentAnalytics(incidents, entities, snapshot_date=date(2026, 11, 23))
