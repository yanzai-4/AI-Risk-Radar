"""AI usage context: O*NET work activities matched to a text and the vendors' published metrics."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from types import MappingProxyType

from risk_radar.cache.service import CacheService
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, log_duration
from risk_radar.db.repositories.usage import UsageRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import VENDORS, ActivityUsage, UsageContext, VendorMetric
from risk_radar.services.search import normalize_text
from risk_radar.services.versions import DataVersionProvider
from risk_radar.services.work_activities import WorkActivityMatcher

_logger = get_logger(__name__)

USAGE_NAMESPACE = "usage"
ONET_SOURCE_ID = "onet"
#: Registry id of each vendor's usage data (read-only).
VENDOR_USAGE_SOURCE_IDS = MappingProxyType(
    {
        "openai": "openai_signals",
        "anthropic": "anthropic_aei",
        "google": "google_atlas",
        "microsoft": "ms_working_with_ai",
    }
)
#: Each vendor's usage-share metric, shown in preference to scores and rates (read-only).
USAGE_SHARE_METRICS = MappingProxyType(
    {"openai": "share_of_work_messages", "anthropic": "pct", "microsoft": "share_user"}
)
#: Datasets shown first when a vendor publishes several (Claude.ai before the 1P API).
PREFERRED_USAGE_DATASETS = frozenset({"claude_ai"})
#: Datasets that cover US users only (labelled "(US users)" wherever shown).
US_ONLY_DATASETS = frozenset({"signals_iwa_us", "copilot_conversations"})
WARN_NO_ACTIVITY = (
    "no O*NET work activity is close enough to the description; AI usage data omitted"
)


def latest_metrics(metrics: Iterable[VendorMetric]) -> tuple[VendorMetric, ...]:
    """Return the newest (period_end, release) of each vendor+dataset+metric, input order kept."""
    latest: dict[tuple[str, str, str], VendorMetric] = {}
    for m in metrics:
        key = (m.vendor, m.dataset, m.metric)
        seen = latest.get(key)
        if seen is None or (m.period_end, m.release) > (seen.period_end, seen.release):
            latest[key] = m
    return tuple(latest.values())


def headline_metrics(metrics: Iterable[VendorMetric], *, per_vendor: int) -> list[VendorMetric]:
    """Return up to `per_vendor` newest metrics per vendor in canonical vendor order.

    Within a vendor its usage-share metric comes first, then preferred datasets; vendors without
    a share metric keep their first metrics.
    """
    newest = latest_metrics(metrics)
    picked: list[VendorMetric] = []
    for vendor in VENDORS:
        own = [m for m in newest if m.vendor == vendor]
        own.sort(
            key=lambda m: (
                m.metric != USAGE_SHARE_METRICS.get(vendor),
                m.dataset not in PREFERRED_USAGE_DATASETS,
            )
        )
        picked += own[:per_vendor]
    return picked


def usage_source_ids(vendors: Iterable[str]) -> tuple[str, ...]:
    """Return 'onet' plus the usage source id of each given vendor in canonical order."""
    present = set(vendors)
    return (
        ONET_SOURCE_ID,
        *(
            VENDOR_USAGE_SOURCE_IDS[v]
            for v in VENDORS
            if v in present and v in VENDOR_USAGE_SOURCE_IDS
        ),
    )


class UsageService:
    """Describes how AI is used for the kind of work a text describes (no synthetic score)."""

    def __init__(
        self,
        matcher: WorkActivityMatcher,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        occupation_limit: int = 5,
    ) -> None:
        """Wire the work-activity matcher, database and cache."""
        if occupation_limit < 1:
            raise InputValidationError(
                "occupation_limit must be >= 1", details={"occupation_limit": occupation_limit}
            )
        self._matcher = matcher
        self._db = db
        self._cache = cache
        self._versions = versions
        self._occupation_limit = occupation_limit

    def context(self, text: str) -> UsageContext:
        """Return matched activities, their vendor metrics and linked occupation groups."""
        normalized = normalize_text(text or "")
        if not normalized:
            raise InputValidationError("text must not be blank")
        return self._cache.get_or_compute(
            USAGE_NAMESPACE,
            {"text": normalized, "occupations": self._occupation_limit},
            lambda: self._context(normalized),
            version=self._versions.current(),
        )

    def _context(self, text: str) -> UsageContext:
        """Run the uncached match and metric lookups."""
        with log_duration(_logger, "usage context") as out:
            matches = self._matcher.match(text)
            out["activities"] = len(matches)
            if not matches:
                return UsageContext(
                    activities=(), source_ids=(ONET_SOURCE_ID,), warnings=(WARN_NO_ACTIVITY,)
                )
            codes = [m.iwa_code for m in matches]
            with UnitOfWork(self._db) as uow:
                repo = uow.repo(UsageRepository)
                metrics = repo.activity_metrics(codes)
                top = repo.top_occupations(codes, limit=self._occupation_limit)
                found = repo.occupation_metrics([code for code, _ in top]) if top else {}
            activities = tuple(
                ActivityUsage(match=m, metrics=latest_metrics(metrics.get(m.iwa_code, ())))
                for m in matches
            )
            occupations = tuple(
                replace(found[code], metrics=latest_metrics(found[code].metrics))
                for code, _ in top
                if code in found
            )
            vendors = {x.vendor for a in activities for x in a.metrics}
            vendors |= {x.vendor for o in occupations for x in o.metrics}
            out["occupations"] = len(occupations)
        return UsageContext(
            activities=activities,
            occupations=occupations,
            source_ids=usage_source_ids(vendors),
        )


__all__ = [
    "USAGE_NAMESPACE",
    "USAGE_SHARE_METRICS",
    "US_ONLY_DATASETS",
    "VENDOR_USAGE_SOURCE_IDS",
    "WARN_NO_ACTIVITY",
    "UsageService",
    "headline_metrics",
    "latest_metrics",
    "usage_source_ids",
]
