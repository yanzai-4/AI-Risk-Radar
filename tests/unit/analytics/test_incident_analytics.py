"""Tests for IncidentAnalytics with known answers."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from risk_radar.analytics.incident_analytics import IncidentAnalytics
from risk_radar.core.errors import DataQualityError, InputValidationError
from risk_radar.domain.enums import EntityRole, Granularity

D1 = "1. Discrimination and Toxicity"
D2 = "2. Privacy & Security"
D7 = "7. AI system safety, failures, and limitations"


def _rows(frame: pd.DataFrame) -> list[tuple]:
    """Return frame rows as plain tuples."""
    return [tuple(r) for r in frame.itertuples(index=False)]


def test_yearly_trend_counts(analytics: IncidentAnalytics) -> None:
    """Yearly trend counts human labels and marks the rest unlabeled."""
    result = analytics.trend(granularity=Granularity.YEAR)
    assert _rows(result.frame) == [
        ("2024", D1, "human", 1),
        ("2024", D2, "human", 1),
        ("2024", "Unlabeled", "none", 1),
        ("2025", D1, "human", 1),
        ("2026", "Unlabeled", "none", 1),
    ]
    assert result.total == 5
    assert list(result.frame.columns) == ["period", "risk_domain", "label_source", "count"]


def test_monthly_trend_with_predictions(analytics: IncidentAnalytics) -> None:
    """Monthly trend uses predictions only for unlabelled incidents; human wins."""
    result = analytics.trend(granularity="month", year_to=2024, include_predicted=True)
    assert _rows(result.frame) == [
        ("2024-01", D1, "human", 1),
        ("2024-01", D2, "human", 1),
        ("2024-03", D7, "model", 1),
    ]


def test_trend_domain_filter(analytics: IncidentAnalytics) -> None:
    """Risk-domain filter keeps only matching effective domains."""
    result = analytics.trend(granularity=Granularity.YEAR, risk_domains=(D1,))
    assert _rows(result.frame) == [("2024", D1, "human", 1), ("2025", D1, "human", 1)]


def test_partial_period_end(analytics: IncidentAnalytics) -> None:
    """partial_period_end is set only when the snapshot year is inside the range."""
    snap = date(2026, 11, 23)
    assert analytics.trend(granularity=Granularity.YEAR).partial_period_end == snap
    assert analytics.trend(granularity="year", year_to=2025).partial_period_end is None
    assert analytics.trend(granularity="year", year_from=2026).partial_period_end == snap


def test_partial_period_end_without_snapshot(incidents, entities) -> None:
    """No snapshot date means no partial period."""
    a = IncidentAnalytics(incidents, entities, snapshot_date=None)
    assert a.trend(granularity=Granularity.YEAR).partial_period_end is None


def test_top_organizations(analytics: IncidentAnalytics) -> None:
    """Distinct incidents per organization, sorted desc then by slug."""
    out = analytics.top_organizations()
    assert _rows(out) == [
        ("openai", "OpenAI", 3),
        ("meta", "Meta", 2),
        ("tesla", "Tesla", 1),
        ("users", "Users", 1),
    ]
    assert _rows(analytics.top_organizations(n=2)) == [("openai", "OpenAI", 3), ("meta", "Meta", 2)]


def test_top_organizations_filters(analytics: IncidentAnalytics) -> None:
    """Role, year and domain filters narrow the counts."""
    assert _rows(analytics.top_organizations(role=EntityRole.DEVELOPER)) == [
        ("openai", "OpenAI", 2),
        ("tesla", "Tesla", 1),
    ]
    assert _rows(analytics.top_organizations(year_from=2025)) == [
        ("openai", "OpenAI", 1),
        ("users", "Users", 1),
    ]
    assert _rows(analytics.top_organizations(risk_domain=D2)) == [
        ("meta", "Meta", 1),
        ("openai", "OpenAI", 1),
    ]


def test_risk_distribution_domain(analytics: IncidentAnalytics) -> None:
    """Shares are computed over labelled incidents only."""
    out = analytics.risk_distribution()
    assert _rows(out) == [(D1, "human", 2, 2 / 3), (D2, "human", 1, 1 / 3)]
    with_pred = analytics.risk_distribution(include_predicted=True)
    assert _rows(with_pred) == [
        (D1, "human", 2, 0.4),
        (D2, "human", 1, 0.2),
        (D2, "model", 1, 0.2),
        (D7, "model", 1, 0.2),
    ]


def test_risk_distribution_subdomain(analytics: IncidentAnalytics) -> None:
    """Subdomain level uses human labels only and honours year bounds."""
    assert _rows(analytics.risk_distribution(level="subdomain", year_to=2024)) == [
        ("1.1. Unfair discrimination", "human", 1, 0.5),
        ("2.1. Compromise of privacy", "human", 1, 0.5),
    ]


def test_label_coverage(analytics: IncidentAnalytics) -> None:
    """Coverage per year splits human, model and unlabelled incidents."""
    assert _rows(analytics.label_coverage()) == [
        (2024, 3, 2, 1, 0, 2 / 3),
        (2025, 1, 1, 0, 0, 1.0),
        (2026, 1, 0, 0, 1, 0.0),
    ]


def test_organization_timeline(analytics: IncidentAnalytics) -> None:
    """Timeline lists every link of the organization sorted by date."""
    out = analytics.organization_timeline("meta")
    assert list(out.columns) == [
        "incident_id",
        "incident_date",
        "year",
        "risk_domain",
        "label_source",
        "role",
    ]
    assert list(out["incident_id"]) == [2, 3]
    assert list(out["risk_domain"]) == [D2, D7]
    assert list(out["label_source"]) == ["human", "model"]
    assert analytics.organization_timeline("unknown").empty


@pytest.mark.parametrize(
    "call",
    [
        lambda a: a.trend(granularity="year", year_from=2025, year_to=2024),
        lambda a: a.trend(granularity="year", year_from=1800),
        lambda a: a.trend(granularity="week"),
        lambda a: a.trend(granularity="year", risk_domains=("9. Nope",)),
        lambda a: a.top_organizations(n=0),
        lambda a: a.top_organizations(n=101),
        lambda a: a.top_organizations(role="bystander"),
        lambda a: a.top_organizations(risk_domain="bogus"),
        lambda a: a.top_organizations(year_to=2200),
        lambda a: a.risk_distribution(level="topic"),
        lambda a: a.risk_distribution(year_from=2026, year_to=2020),
        lambda a: a.organization_timeline("  "),
    ],
)
def test_validation_errors(analytics: IncidentAnalytics, call) -> None:
    """Invalid parameters raise InputValidationError."""
    with pytest.raises(InputValidationError):
        call(analytics)


def test_missing_columns(incidents, entities) -> None:
    """Frames lacking schema columns raise DataQualityError."""
    with pytest.raises(DataQualityError):
        IncidentAnalytics(incidents.drop(columns=["year"]), entities, snapshot_date=None)
    with pytest.raises(DataQualityError):
        IncidentAnalytics(incidents, entities.drop(columns=["role"]), snapshot_date=None)


def test_empty_inputs(incidents, entities) -> None:
    """Empty frames give empty results with the right columns."""
    a = IncidentAnalytics(incidents.iloc[0:0], entities.iloc[0:0], snapshot_date=date(2026, 1, 1))
    trend = a.trend(granularity=Granularity.MONTH)
    assert trend.frame.empty
    assert trend.total == 0
    assert trend.partial_period_end is None
    assert list(trend.frame.columns) == ["period", "risk_domain", "label_source", "count"]
    assert list(a.top_organizations().columns) == ["organization_slug", "display_name", "incidents"]
    assert list(a.risk_distribution().columns) == ["label", "label_source", "count", "share"]
    assert a.label_coverage().empty
    assert a.organization_timeline("openai").empty


def test_inputs_not_mutated(incidents, entities) -> None:
    """No method changes the caller's frames."""
    inc_before, ent_before = incidents.copy(), entities.copy()
    a = IncidentAnalytics(incidents, entities, snapshot_date=date(2026, 11, 23))
    a.trend(granularity="month", include_predicted=True)
    a.top_organizations(role="deployer", year_from=2024)
    a.risk_distribution(include_predicted=True)
    a.risk_distribution(level="subdomain")
    a.label_coverage()
    a.organization_timeline("openai")
    pd.testing.assert_frame_equal(incidents, inc_before)
    pd.testing.assert_frame_equal(entities, ent_before)
