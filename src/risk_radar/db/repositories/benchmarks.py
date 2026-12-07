"""Read access to external organization ratings (FMTI, FLI) and Epoch AI model statistics."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from risk_radar.core.errors import InputValidationError
from risk_radar.db.models import AiModel, OrgRatingRow
from risk_radar.domain.external import OrgModelStats, OrgRating


def _slugs(slugs: Sequence[str]) -> tuple[str, ...]:
    """Return stripped, de-duplicated slugs; raise InputValidationError when empty or blank."""
    values = tuple(dict.fromkeys(slug.strip() for slug in slugs))
    if not values or "" in values:
        raise InputValidationError("slugs must be non-blank", details={"slugs": list(slugs)})
    return values


class BenchmarkRepository:
    """Queries over org_ratings and ai_models; soft-deleted rows are never returned."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def ratings_for(self, slugs: Sequence[str]) -> tuple[OrgRating, ...]:
        """Return the active ratings of the organizations, ordered by source, edition and metric."""
        stmt = (
            select(
                OrgRatingRow.source,
                OrgRatingRow.edition,
                OrgRatingRow.metric,
                OrgRatingRow.value_num,
                OrgRatingRow.value_text,
                OrgRatingRow.url,
                OrgRatingRow.organization_key,
            )
            .where(
                OrgRatingRow.organization_slug.in_(_slugs(slugs)),
                OrgRatingRow.is_deleted.is_(False),
            )
            .order_by(
                OrgRatingRow.source,
                OrgRatingRow.edition,
                OrgRatingRow.organization_key,
                OrgRatingRow.metric,
            )
        )
        return tuple(
            OrgRating(
                source=r.source,
                edition=r.edition,
                metric=r.metric,
                value_num=r.value_num,
                value_text=r.value_text,
                url=r.url,
                organization_key=r.organization_key,
            )
            for r in self._s.execute(stmt)
        )

    def model_stats(self, slugs: Sequence[str]) -> OrgModelStats | None:
        """Return Epoch AI model statistics over the organizations, or None without models."""
        active = (AiModel.organization_slug.in_(_slugs(slugs)), AiModel.is_deleted.is_(False))
        totals = self._s.execute(
            select(
                func.count(),
                func.coalesce(func.sum(case((AiModel.frontier.is_(True), 1), else_=0)), 0),
                func.max(AiModel.training_compute_flop),
            ).where(*active)
        ).one()
        if int(totals[0]) == 0:
            return None
        latest = self._s.execute(
            select(AiModel.name, AiModel.publication_date)
            .where(*active, AiModel.publication_date.is_not(None))
            .order_by(AiModel.publication_date.desc(), AiModel.name)
            .limit(1)
        ).first()
        return OrgModelStats(
            notable_models=int(totals[0]),
            frontier_models=int(totals[1]),
            latest_model=None if latest is None else latest.name,
            latest_model_date=None if latest is None else latest.publication_date,
            max_training_compute_flop=None if totals[2] is None else float(totals[2]),
        )
