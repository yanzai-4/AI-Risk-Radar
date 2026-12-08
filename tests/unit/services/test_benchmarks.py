"""Tests for BenchmarkService: ratings, Epoch stats, empty data, unknown organizations."""

from __future__ import annotations

from datetime import date

import pytest

from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.domain.external import OrgModelStats
from risk_radar.services.benchmarks import BenchmarkService


def test_ratings_and_models_for_known_org(benchmark_service: BenchmarkService) -> None:
    """Google shows its FMTI score plus the FLI grade and Epoch model filed under DeepMind."""
    found = benchmark_service.for_organization("google")
    assert found.slug == "google"
    rated = {
        (r.source, r.metric, r.value_num, r.value_text, r.organization_key) for r in found.ratings
    }
    assert rated == {
        ("fmti", "total", 41.0, None, "Google"),
        ("fli_index", "overall_grade", None, "C-", "Google DeepMind"),
    }
    assert found.models == OrgModelStats(
        notable_models=1,
        frontier_models=1,
        latest_model="Gemini 2.5 Pro",
        latest_model_date=date(2025, 3, 25),
        max_training_compute_flop=5e25,
    )
    assert found.source_ids == ("fmti", "fli_index", "epoch")
    assert benchmark_service.for_organization(" Google ") is found


def test_org_without_data_is_empty(benchmark_service: BenchmarkService) -> None:
    """An existing organization without external data has no ratings, no models, no sources."""
    found = benchmark_service.for_organization("youtube")
    assert (found.ratings, found.models, found.source_ids) == ((), None, ())


def test_unknown_org_is_not_found(benchmark_service: BenchmarkService) -> None:
    """An unknown slug raises NotFoundError."""
    with pytest.raises(NotFoundError):
        benchmark_service.for_organization("no-such-org")


@pytest.mark.parametrize("slug", ["", "   "])
def test_blank_slug_rejected(benchmark_service: BenchmarkService, slug: str) -> None:
    """A blank slug is a validation error."""
    with pytest.raises(InputValidationError):
        benchmark_service.for_organization(slug)
