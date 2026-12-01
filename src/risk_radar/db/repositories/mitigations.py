"""Read access to MIT AI Risk Mitigation Repository rows (vector rows, lookups, search)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from risk_radar.core.errors import InputValidationError
from risk_radar.db.dialect import fulltext_condition
from risk_radar.db.models import Mitigation
from risk_radar.db.repositories._common import check_limit, chunked, dialect_of, unique_ints
from risk_radar.domain.models import MitigationRef, Page

_REF_COLUMNS = (
    Mitigation.id,
    Mitigation.point_id,
    Mitigation.mitigation_id,
    Mitigation.name,
    Mitigation.definition,
    Mitigation.risk_domain,
    Mitigation.risk_subdomain,
    Mitigation.actor,
    Mitigation.lifecycle_stage,
    Mitigation.nist_function,
    Mitigation.source_reference,
    Mitigation.source_url,
)


def _ref(row: Any) -> MitigationRef:
    """Build a MitigationRef from a row selected with `_REF_COLUMNS`."""
    return MitigationRef(
        mitigation_id=row.mitigation_id,
        name=row.name,
        definition=row.definition,
        risk_domain=row.risk_domain,
        risk_subdomain=row.risk_subdomain,
        actor=row.actor,
        lifecycle_stage=row.lifecycle_stage,
        nist_function=row.nist_function,
        source_reference=row.source_reference,
        source_url=row.source_url,
    )


class MitigationRepository:
    """Queries over mitigations; soft-deleted rows are never returned as results."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def count_active(self) -> int:
        """Return the number of non-deleted mitigations."""
        stmt = select(func.count()).select_from(Mitigation).where(Mitigation.is_deleted.is_(False))
        return int(self._s.execute(stmt).scalar_one())

    def vector_rows(self) -> list[dict[str, Any]]:
        """Return the fields the vector index needs for every active mitigation."""
        stmt = (
            select(
                Mitigation.point_id,
                Mitigation.mitigation_id,
                Mitigation.name,
                Mitigation.definition,
                Mitigation.risk_domain,
                Mitigation.actor,
                Mitigation.content_hash,
            )
            .where(Mitigation.is_deleted.is_(False))
            .order_by(Mitigation.id)
        )
        return [dict(row) for row in self._s.execute(stmt).mappings()]

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted mitigations (to hide in the vector index)."""
        stmt = (
            select(Mitigation.point_id)
            .where(Mitigation.is_deleted.is_(True))
            .order_by(Mitigation.point_id)
        )
        return list(self._s.execute(stmt).scalars())

    def by_point_ids(self, point_ids: Sequence[int]) -> dict[int, MitigationRef]:
        """Return active mitigations keyed by point id (missing or deleted ids are omitted)."""
        found: dict[int, MitigationRef] = {}
        for chunk in chunked(unique_ints(point_ids)):
            stmt = select(*_REF_COLUMNS).where(
                Mitigation.point_id.in_(chunk), Mitigation.is_deleted.is_(False)
            )
            for row in self._s.execute(stmt):
                found[row.point_id] = _ref(row)
        return found

    def search(
        self,
        *,
        risk_domains: Sequence[str] = (),
        actors: Sequence[str] = (),
        query: str | None = None,
        cursor: int | None = None,
        limit: int = 20,
    ) -> Page[MitigationRef]:
        """Keyset-paginated search (id descending) by domain, actor and full text."""
        check_limit(limit)
        stmt = select(*_REF_COLUMNS).where(Mitigation.is_deleted.is_(False))
        if query is not None:
            if not query.strip():
                raise InputValidationError("search query must not be blank")
            stmt = stmt.where(
                fulltext_condition(
                    [Mitigation.name, Mitigation.definition], query, dialect=dialect_of(self._s)
                )
            )
        if risk_domains:
            stmt = stmt.where(Mitigation.risk_domain.in_(list(risk_domains)))
        if actors:
            stmt = stmt.where(Mitigation.actor.in_(list(actors)))
        if cursor is not None:
            stmt = stmt.where(Mitigation.id < cursor)
        rows = self._s.execute(stmt.order_by(Mitigation.id.desc()).limit(limit + 1)).all()
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = int(rows[-1].id) if has_more else None
        return Page(items=[_ref(r) for r in rows], next_cursor=next_cursor)
