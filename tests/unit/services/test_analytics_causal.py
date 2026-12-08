"""AnalyticsService.causal over the mini snapshot."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.db.session import Database
from risk_radar.ml.registry import ModelRegistry
from risk_radar.services.analytics import FRAMES_NAMESPACE, AnalyticsService
from risk_radar.services.versions import DataVersionProvider


@pytest.fixture
def service(
    db: Database, cache: CacheService, versions: DataVersionProvider, tmp_path: Path
) -> AnalyticsService:
    """Return the analytics service over the mini database."""
    registry = ModelRegistry(db, tmp_path / "models")
    return AnalyticsService(db, cache, versions, registry, snapshot_date=date(2026, 11, 23))


def _rows(table: object) -> list[tuple[str, str, int]]:
    """Return (period, value, incidents) tuples of a table."""
    return [(r["period"], r["value"], r["incidents"]) for r in table.rows]  # type: ignore[attr-defined]


def test_entity_by_year(service: AnalyticsService) -> None:
    """Human entity labels of active incidents are counted per year."""
    table = service.causal("entity")
    assert table.columns == ("period", "value", "incidents")
    assert _rows(table) == [
        ("2012", "AI", 1),
        ("2015", "AI", 2),
        ("2017", "AI", 1),
        ("2017", "Human", 2),
        ("2018", "AI", 3),
        ("2019", "AI", 1),
    ]
    assert table.extra["total"] == 10
    assert table.extra["partial_period_end"] is None


def test_intent_and_month_granularity(service: AnalyticsService) -> None:
    """Other dimensions and monthly periods use the same frame."""
    assert ("2017", "Intentional", 1) in _rows(service.causal("intent"))
    assert ("2017", "Unintentional", 2) in _rows(service.causal("intent"))
    monthly = [
        r for r in _rows(service.causal("entity", granularity="month")) if r[0].startswith("2017")
    ]
    assert monthly == [("2017-08", "Human", 1), ("2017-10", "AI", 1), ("2017-11", "Human", 1)]


def test_causal_frame_is_cached(service: AnalyticsService, cache: CacheService) -> None:
    """Two dimensions share one cached frame load."""
    service.causal("entity")
    service.causal("timing")
    stats = {s.namespace: s for s in cache.namespace_stats()}[FRAMES_NAMESPACE]
    assert stats.loads == 1


def test_invalid_dimension_and_granularity(service: AnalyticsService) -> None:
    """Unknown values are input errors."""
    with pytest.raises(InputValidationError):
        service.causal("color")
    with pytest.raises(InputValidationError):
        service.causal("entity", granularity="week")
