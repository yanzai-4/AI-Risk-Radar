"""Tests for AnalyticsService."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.db.session import Database
from risk_radar.ml.registry import ModelRegistry
from risk_radar.ml.trainer import ModelTrainer
from risk_radar.services.analytics import AnalyticsService
from risk_radar.services.versions import DataVersionProvider


def _corpus() -> pd.DataFrame:
    """Return a tiny separable two-class training frame."""
    words = {
        "1. Discrimination and Toxicity": ["bias", "racist", "unfair"],
        "7. AI system safety, failures, and limitations": ["crash", "sensor", "brake"],
    }
    rows = [
        (len(words) * i + j, f"{w[i % 3]} {w[(i + 1) % 3]} report", label)
        for j, (label, w) in enumerate(words.items())
        for i in range(9)
    ]
    return pd.DataFrame(rows, columns=["incident_id", "text", "label"]).astype(
        {"incident_id": "int64", "text": "string", "label": "string"}
    )


@pytest.fixture
def registry(db: Database, tmp_path: Path) -> ModelRegistry:
    """Return a model registry writing to a temporary directory."""
    return ModelRegistry(db, tmp_path / "models")


@pytest.fixture
def service(
    db: Database, cache: CacheService, versions: DataVersionProvider, registry: ModelRegistry
) -> AnalyticsService:
    """Return the analytics service over the seeded database."""
    return AnalyticsService(db, cache, versions, registry, snapshot_date=date(2026, 11, 23))


def test_trend_delegates_and_is_json(service: AnalyticsService, cache: CacheService) -> None:
    """Trend rows are JSON-ready; frames are loaded once per data version."""
    table = service.trend(year_from=2017, year_to=2018)
    assert table.columns == ("period", "risk_domain", "label_source", "count")
    counts = {(r["period"], r["risk_domain"]): r["count"] for r in table.rows}
    assert counts[("2018", "7. AI system safety, failures, and limitations")] == 2
    assert table.extra["partial_period_end"] is None
    json.dumps(table.to_dict())
    service.label_coverage()
    stats = {s.namespace: s for s in cache.namespace_stats()}["analytics_frames"]
    assert (stats.loads, stats.hits) == (1, 1)


def test_other_views_delegate(service: AnalyticsService) -> None:
    """Top organizations, distribution, coverage and timeline return their documented columns."""
    top = service.top_organizations(role="deployer", n=3)
    assert top.rows[0]["organization_slug"] == "google"
    dist = service.risk_distribution()
    assert sum(r["share"] for r in dist.rows) == pytest.approx(1.0)
    assert "human_coverage" in service.label_coverage().columns
    timeline = service.organization_timeline("uber")
    assert [r["incident_id"] for r in timeline.rows] == [4, 4, 90001]
    assert timeline.rows[0]["incident_date"] == "2018-03-18"
    json.dumps(timeline.to_dict())


def test_validation_errors_propagate(service: AnalyticsService) -> None:
    """Invalid parameters raise InputValidationError from the analytics layer."""
    with pytest.raises(InputValidationError):
        service.top_organizations(n=0)
    with pytest.raises(InputValidationError):
        service.trend(year_from=2020, year_to=2010)


def test_model_report_not_found_without_model(service: AnalyticsService) -> None:
    """Without an active model the report raises NotFoundError."""
    with pytest.raises(NotFoundError):
        service.model_report()


def test_model_report_of_active_model(service: AnalyticsService, registry: ModelRegistry) -> None:
    """The active model's candidate scores, baselines and confusion matrix are returned."""
    report, model = ModelTrainer(cv_folds=3).train(_corpus())
    registry.activate(registry.register(report, model))
    result = service.model_report()
    assert result.model_version == model.version
    assert set(result.candidates) == set(report.candidates)
    for name, scores in result.candidates.items():
        assert scores == {
            key: report.candidates[name][key]
            for key in ("macro_f1_mean", "macro_f1_std", "accuracy_mean")
        }
    assert set(result.baselines) == {"majority", "random"}
    assert result.baselines["random"]["macro_f1"] == pytest.approx(1 / len(report.class_counts))
    assert result.confusion_labels == tuple(report.confusion_labels)
    assert [list(r) for r in result.confusion_matrix] == report.confusion_matrix
    json.dumps(result.to_dict())
