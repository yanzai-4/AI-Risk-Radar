"""Read access to O*NET activities, occupation weights and vendor usage metrics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from risk_radar.core.hashing import fingerprint
from risk_radar.db.models import (
    OccupationActivity,
    OnetActivity,
    UsageActivityMetric,
    UsageOccupationMetric,
)
from risk_radar.db.repositories._common import check_limit, chunked, unique_ints
from risk_radar.domain.external import OccupationUsage, VendorMetric, WorkActivityMatch
from risk_radar.external.base import VectorRow

#: Largest accepted `top_occupations` limit.
MAX_OCCUPATIONS = 50

_Gwa = aliased(OnetActivity)


def _iwa_with_gwa():
    """Return a select of active IWAs joined to their active GWA."""
    return (
        select(
            OnetActivity.point_id,
            OnetActivity.code,
            OnetActivity.title,
            OnetActivity.content_hash,
            _Gwa.code.label("gwa_code"),
            _Gwa.title.label("gwa_title"),
            _Gwa.content_hash.label("gwa_hash"),
        )
        .join(_Gwa, _Gwa.code == OnetActivity.parent_code)
        .where(
            OnetActivity.level == "IWA",
            OnetActivity.is_deleted.is_(False),
            _Gwa.level == "GWA",
            _Gwa.is_deleted.is_(False),
        )
    )


def _metric(row: UsageActivityMetric | UsageOccupationMetric) -> VendorMetric:
    """Build a VendorMetric from a metric row."""
    return VendorMetric(
        vendor=row.vendor,
        dataset=row.dataset,
        release=row.release,
        period_start=row.period_start,
        period_end=row.period_end,
        metric=row.metric,
        value=float(row.value),
        unit=row.unit,
    )


def _order(metric: VendorMetric) -> tuple[str, str, str, object, str]:
    """Sort key: vendor, dataset, release, period, metric."""
    return (metric.vendor, metric.dataset, metric.release, metric.period_start, metric.metric)


class UsageRepository:
    """Queries over O*NET and usage tables; soft-deleted rows are never returned."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def onet_vector_rows(self) -> list[VectorRow]:
        """Return one vector row per active IWA (text = 'IWA title (GWA title)')."""
        rows = self._s.execute(_iwa_with_gwa().order_by(OnetActivity.code)).all()
        return [
            VectorRow(
                point_id=int(r.point_id),
                content_hash=fingerprint([r.content_hash, r.gwa_hash]),
                text=f"{r.title} ({r.gwa_title})",
                payload={"code": r.code, "gwa_code": r.gwa_code},
            )
            for r in rows
        ]

    def onet_inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted IWAs (to hide in the vector index)."""
        stmt = (
            select(OnetActivity.point_id)
            .where(OnetActivity.level == "IWA", OnetActivity.is_deleted.is_(True))
            .order_by(OnetActivity.point_id)
        )
        return [int(p) for p in self._s.execute(stmt).scalars()]

    def activities_by_point_ids(self, point_ids: Sequence[int]) -> dict[int, WorkActivityMatch]:
        """Return active IWAs keyed by point id with their GWA (score 0.0; missing ids omitted)."""
        found: dict[int, WorkActivityMatch] = {}
        for chunk in chunked(unique_ints(point_ids)):
            for r in self._s.execute(_iwa_with_gwa().where(OnetActivity.point_id.in_(chunk))):
                found[int(r.point_id)] = WorkActivityMatch(
                    iwa_code=r.code,
                    title=r.title,
                    gwa_code=r.gwa_code,
                    gwa_title=r.gwa_title,
                    score=0.0,
                )
        return found

    def activity_metrics(self, iwa_codes: Sequence[str]) -> dict[str, tuple[VendorMetric, ...]]:
        """Return the active metrics of each IWA (vendor, dataset, period, metric order)."""
        grouped: dict[str, list[VendorMetric]] = defaultdict(list)
        for chunk in chunked(dict.fromkeys(iwa_codes)):
            stmt = select(UsageActivityMetric).where(
                UsageActivityMetric.iwa_code.in_(chunk), UsageActivityMetric.is_deleted.is_(False)
            )
            for row in self._s.execute(stmt).scalars():
                grouped[row.iwa_code].append(_metric(row))
        return {code: tuple(sorted(items, key=_order)) for code, items in grouped.items()}

    def top_occupations(
        self, iwa_codes: Sequence[str], *, limit: int = 5
    ) -> list[tuple[str, float]]:
        """Return SOC major groups ('NN-0000') ranked by the summed weight of the given IWAs."""
        check_limit(limit, maximum=MAX_OCCUPATIONS)
        codes = list(dict.fromkeys(iwa_codes))
        if not codes:
            return []
        totals: dict[str, float] = defaultdict(float)
        major = func.substr(OccupationActivity.soc_code, 1, 2)
        for chunk in chunked(codes):
            stmt = (
                select(major.label("major"), func.sum(OccupationActivity.weight).label("weight"))
                .where(
                    OccupationActivity.iwa_code.in_(chunk),
                    OccupationActivity.is_deleted.is_(False),
                )
                .group_by(major)
            )
            for r in self._s.execute(stmt):
                totals[f"{r.major}-0000"] += float(r.weight)
        ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        return ranked[:limit]

    def occupation_metrics(self, soc_codes: Sequence[str]) -> dict[str, OccupationUsage]:
        """Return the active metrics and title of each SOC code (codes without rows omitted)."""
        grouped: dict[str, list[VendorMetric]] = defaultdict(list)
        titles: dict[str, str | None] = {}
        for chunk in chunked(dict.fromkeys(soc_codes)):
            stmt = select(UsageOccupationMetric).where(
                UsageOccupationMetric.soc_code.in_(chunk),
                UsageOccupationMetric.is_deleted.is_(False),
            )
            for row in self._s.execute(stmt).scalars():
                grouped[row.soc_code].append(_metric(row))
                titles[row.soc_code] = titles.get(row.soc_code) or row.title
        return {
            code: OccupationUsage(
                soc_code=code, title=titles.get(code), metrics=tuple(sorted(items, key=_order))
            )
            for code, items in grouped.items()
        }
