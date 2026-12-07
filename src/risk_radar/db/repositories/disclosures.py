"""Read access to curated vendor disclosures: vector rows, lookups, search and statistics."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from risk_radar.core.errors import InputValidationError
from risk_radar.db.dialect import fulltext_condition
from risk_radar.db.models import VendorDisclosure
from risk_radar.db.repositories._common import check_limit, chunked, dialect_of, unique_ints
from risk_radar.domain.external import (
    DISCLOSURE_KINDS,
    VENDORS,
    DisclosureCount,
    DisclosureLag,
    DisclosureRef,
    DisclosureStats,
)
from risk_radar.domain.models import Page
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.external.base import VectorRow

_D = VendorDisclosure
_REF_COLUMNS = (
    _D.id,
    _D.point_id,
    _D.disclosure_id,
    _D.vendor,
    _D.kind,
    _D.title,
    _D.summary,
    _D.mit_subdomain,
    _D.mit_risk_domain,
    _D.ai_role,
    _D.published_date,
    _D.report_title,
    _D.report_url,
    _D.page_ref,
    _D.category_vendor,
    _D.setting,
    _D.actor_origin,
    _D.incident_date,
    _D.discovered_date,
    _D.case_url,
    _D.models,
    _D.organization_slug,
)


def _ref(row: Any) -> DisclosureRef:
    """Build a DisclosureRef from a row selected with `_REF_COLUMNS`."""
    return DisclosureRef(
        disclosure_id=row.disclosure_id,
        vendor=row.vendor,
        kind=row.kind,
        title=row.title,
        summary=row.summary,
        mit_subdomain=row.mit_subdomain,
        mit_risk_domain=row.mit_risk_domain,
        ai_role=row.ai_role,
        published_date=row.published_date,
        report_title=row.report_title,
        report_url=row.report_url,
        page_ref=row.page_ref,
        category_vendor=row.category_vendor,
        setting=row.setting,
        actor_origin=row.actor_origin,
        incident_date=row.incident_date,
        discovered_date=row.discovered_date,
        case_url=row.case_url,
        models=tuple(row.models or ()),
        organization_slug=row.organization_slug,
    )


def _active() -> ColumnElement[bool]:
    """Return the condition for rows that are not soft-deleted."""
    return _D.is_deleted.is_(False)


def _allowed(name: str, values: Sequence[str], allowed: Sequence[str]) -> list[str]:
    """Return the distinct requested values or raise InputValidationError for unknown ones."""
    unknown = sorted(set(values) - set(allowed))
    if unknown:
        raise InputValidationError(
            f"unknown {name}", details={name: unknown, "allowed": list(allowed)}
        )
    return list(dict.fromkeys(values))


def _decode_cursor(cursor: str) -> tuple[date, int]:
    """Parse a '<YYYY-MM-DD>:<id>' cursor."""
    day, sep, ident = cursor.partition(":")
    if sep and ident.isdigit():
        try:
            return date.fromisoformat(day), int(ident)
        except ValueError as exc:
            raise InputValidationError("invalid cursor", details={"cursor": cursor}) from exc
    raise InputValidationError("invalid cursor", details={"cursor": cursor})


def _encode_cursor(published: date, row_id: int) -> str:
    """Return the cursor that continues after the given row."""
    return f"{published.isoformat()}:{row_id}"


class DisclosureRepository:
    """Queries over vendor_disclosures; soft-deleted rows are never returned as results."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def vector_rows(self) -> list[VectorRow]:
        """Return one vector row (title + summary, filter payload) per active disclosure."""
        stmt = (
            select(
                _D.point_id,
                _D.content_hash,
                _D.disclosure_id,
                _D.vendor,
                _D.kind,
                _D.title,
                _D.summary,
                _D.mit_risk_domain,
                _D.published_date,
            )
            .where(_active())
            .order_by(_D.id)
        )
        return [
            VectorRow(
                point_id=int(r.point_id),
                content_hash=r.content_hash,
                text=f"{r.title}. {r.summary}",
                payload={
                    "disclosure_id": r.disclosure_id,
                    "vendor": r.vendor,
                    "kind": r.kind,
                    "mit_risk_domain": r.mit_risk_domain,
                    "published_date": r.published_date.isoformat(),
                },
            )
            for r in self._s.execute(stmt)
        ]

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted disclosures (to hide in the vector index)."""
        stmt = select(_D.point_id).where(_D.is_deleted.is_(True)).order_by(_D.point_id)
        return [int(p) for p in self._s.execute(stmt).scalars()]

    def by_point_ids(self, point_ids: Sequence[int]) -> dict[int, DisclosureRef]:
        """Return active disclosures keyed by point id (missing or deleted ids are omitted)."""
        found: dict[int, DisclosureRef] = {}
        for chunk in chunked(unique_ints(point_ids)):
            stmt = select(*_REF_COLUMNS).where(_D.point_id.in_(chunk), _active())
            for row in self._s.execute(stmt):
                found[int(row.point_id)] = _ref(row)
        return found

    def _conditions(
        self,
        vendors: Sequence[str],
        kinds: Sequence[str],
        risk_domains: Sequence[str],
        query: str | None,
    ) -> list[ColumnElement[bool]]:
        """Return the WHERE conditions shared by search and count."""
        conditions = [_active()]
        if vendors:
            conditions.append(_D.vendor.in_(_allowed("vendors", vendors, VENDORS)))
        if kinds:
            conditions.append(_D.kind.in_(_allowed("kinds", kinds, DISCLOSURE_KINDS)))
        if risk_domains:
            conditions.append(
                _D.mit_risk_domain.in_(_allowed("risk_domains", risk_domains, MIT_RISK_DOMAINS))
            )
        if query is not None:
            if not query.strip():
                raise InputValidationError("search query must not be blank")
            conditions.append(
                fulltext_condition([_D.title, _D.summary], query, dialect=dialect_of(self._s))
            )
        return conditions

    def search(
        self,
        *,
        vendors: Sequence[str] = (),
        kinds: Sequence[str] = (),
        risk_domains: Sequence[str] = (),
        query: str | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> Page[DisclosureRef]:
        """Keyset-paginated search, newest first (published_date desc, id desc)."""
        check_limit(limit)
        stmt = select(*_REF_COLUMNS).where(*self._conditions(vendors, kinds, risk_domains, query))
        if cursor is not None:
            published, row_id = _decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    _D.published_date < published,
                    and_(_D.published_date == published, _D.id < row_id),
                )
            )
        stmt = stmt.order_by(_D.published_date.desc(), _D.id.desc()).limit(limit + 1)
        rows = self._s.execute(stmt).all()
        has_more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = None
        if has_more:
            next_cursor = _encode_cursor(rows[-1].published_date, int(rows[-1].id))
        return Page(items=[_ref(r) for r in rows], next_cursor=next_cursor)

    def count(
        self,
        *,
        vendors: Sequence[str] = (),
        kinds: Sequence[str] = (),
        risk_domains: Sequence[str] = (),
        query: str | None = None,
    ) -> int:
        """Return the number of active disclosures matching the search filters."""
        stmt = (
            select(func.count())
            .select_from(_D)
            .where(*self._conditions(vendors, kinds, risk_domains, query))
        )
        return int(self._s.execute(stmt).scalar_one())

    def stats(self) -> DisclosureStats:
        """Return counts per vendor category and MIT domain, incident lags and vendor totals."""
        by_category = tuple(
            DisclosureCount(vendor=v, key=k, count=int(n))
            for v, k, n in self._s.execute(
                select(_D.vendor, _D.category_vendor, func.count())
                .where(_active(), _D.category_vendor.is_not(None))
                .group_by(_D.vendor, _D.category_vendor)
                .order_by(_D.vendor, _D.category_vendor)
            )
        )
        by_domain = tuple(
            DisclosureCount(vendor=v, key=k, count=int(n))
            for v, k, n in self._s.execute(
                select(_D.vendor, _D.mit_risk_domain, func.count())
                .where(_active())
                .group_by(_D.vendor, _D.mit_risk_domain)
                .order_by(_D.vendor, _D.mit_risk_domain)
            )
        )
        lags = tuple(
            DisclosureLag(
                disclosure_id=r.disclosure_id,
                vendor=r.vendor,
                title=r.title,
                incident_date=r.incident_date,
                published_date=r.published_date,
                lag_days=(r.published_date - r.incident_date).days,
            )
            for r in self._s.execute(
                select(_D.disclosure_id, _D.vendor, _D.title, _D.incident_date, _D.published_date)
                .where(_active(), _D.kind == "self_incident", _D.incident_date.is_not(None))
                .order_by(_D.published_date.desc(), _D.disclosure_id)
            )
        )
        totals = dict.fromkeys(VENDORS, 0)
        for vendor, n in self._s.execute(
            select(_D.vendor, func.count()).where(_active()).group_by(_D.vendor)
        ):
            totals[vendor] = int(n)
        return DisclosureStats(
            by_category=by_category, by_domain=by_domain, lags=lags, totals=totals
        )
