"""Tests for UsageService: matched activities, vendor metrics, occupations, attribution ids."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.db.session import Database
from risk_radar.services.usage import WARN_NO_ACTIVITY, UsageService
from risk_radar.services.versions import DataVersionProvider


def test_context_lists_metrics_occupations_and_sources(
    usage_service: UsageService, m8: Any
) -> None:
    """Matched IWA carries both vendors' metrics; the SOC major group carries Google's."""
    ctx = usage_service.context("  write   software for machines ")
    assert [a.match.iwa_code for a in ctx.activities] == [m8.IWA_CODE]
    metrics = {(m.vendor, m.metric, m.value) for m in ctx.activities[0].metrics}
    assert metrics == {("anthropic", "pct", 2.5), ("microsoft", "share_user", 0.012)}
    assert [o.soc_code for o in ctx.occupations] == ["15-0000"]
    assert ctx.occupations[0].title == "Computer and Mathematical Occupations"
    assert [m.metric for m in ctx.occupations[0].metrics] == ["full_automation_pct"]
    assert ctx.source_ids == ("onet", "anthropic_aei", "google_atlas", "ms_working_with_ai")
    assert ctx.warnings == ()


def test_context_is_cached_by_normalised_text(
    usage_service: UsageService, fake_matcher: Any
) -> None:
    """Whitespace variants share one cache entry; the matcher runs once."""
    first = usage_service.context("write software")
    assert usage_service.context(" write\tsoftware ") is first
    assert fake_matcher.calls == 1


def test_no_match_gives_empty_context_with_warning(
    m8_db: Database, cache: CacheService, versions: DataVersionProvider, fakes: SimpleNamespace
) -> None:
    """Below the threshold nothing matches: empty activities, O*NET only, one warning."""
    service = UsageService(fakes.FakeMatcher(()), m8_db, cache, versions)
    ctx = service.context("weather poems")
    assert (ctx.activities, ctx.occupations) == ((), ())
    assert ctx.source_ids == ("onet",)
    assert ctx.warnings == (WARN_NO_ACTIVITY,)


def test_activity_without_metrics_is_kept(
    m8_db: Database, cache: CacheService, versions: DataVersionProvider, fakes: SimpleNamespace
) -> None:
    """An IWA without vendor rows stays in the list with no metrics and no vendor sources."""
    from risk_radar.domain.external import WorkActivityMatch

    match = WorkActivityMatch("4.A.1.a.1.I01", "Read documents.", "4.A.1.a.1", "Getting Info", 0.7)
    ctx = UsageService(fakes.FakeMatcher((match,)), m8_db, cache, versions).context("read")
    assert ctx.activities[0].metrics == ()
    assert ctx.occupations == ()
    assert ctx.source_ids == ("onet",)


@pytest.mark.parametrize("text", ["", "   ", None])
def test_blank_text_rejected(usage_service: UsageService, text: Any) -> None:
    """Blank text is a validation error."""
    with pytest.raises(InputValidationError):
        usage_service.context(text)


def test_invalid_occupation_limit(
    m8_db: Database, cache: CacheService, versions: DataVersionProvider, fake_matcher: Any
) -> None:
    """The occupation limit must be positive."""
    with pytest.raises(InputValidationError):
        UsageService(fake_matcher, m8_db, cache, versions, occupation_limit=0)


def test_context_keeps_only_latest_period_per_metric(
    m8_db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    fakes: SimpleNamespace,
    m8: Any,
) -> None:
    """Older periods of the same vendor/dataset/metric are dropped from the context."""
    from datetime import date

    from risk_radar.db.bulk import BulkSynchronizer
    from risk_radar.db.models import UsageActivityMetric
    from risk_radar.domain.external import WorkActivityMatch

    old = {
        "vendor": "anthropic",
        "dataset": "claude_ai",
        "release": "2025-09-15",
        "period_start": date(2025, 8, 1),
        "period_end": date(2025, 8, 31),
        "iwa_code": m8.IWA_CODE,
        "metric": "pct",
        "value": 1.0,
        "unit": "pct",
        "content_hash": "old",
    }
    BulkSynchronizer(m8_db).sync(
        UsageActivityMetric, [old], snapshot_id="x", soft_delete_missing=False
    )
    match = WorkActivityMatch(m8.IWA_CODE, m8.IWA_TITLE, m8.GWA_CODE, m8.GWA_TITLE, 0.8)
    ctx = UsageService(fakes.FakeMatcher((match,)), m8_db, cache, versions).context("code")
    anthropic = [m for m in ctx.activities[0].metrics if m.vendor == "anthropic"]
    assert [(m.release, m.value) for m in anthropic] == [("2026-06-26", 2.5)]
