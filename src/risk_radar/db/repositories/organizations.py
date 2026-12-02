"""Read access to organizations: prefix search, alias resolution, incident links."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.db.models import Incident, IncidentEntity, Organization
from risk_radar.db.repositories._common import active_incident, check_limit
from risk_radar.domain.enums import EntityRole
from risk_radar.domain.models import OrganizationRef


def _role_value(role: str | EntityRole) -> str:
    """Validate a role and return its string value."""
    try:
        return EntityRole(role).value
    except ValueError as exc:
        raise InputValidationError("unknown entity role", details={"role": str(role)}) from exc


def _escape_like(term: str) -> str:
    """Escape LIKE wildcards in a prefix."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class OrganizationRepository:
    """Queries over canonical organizations; aliases resolve to their canonical slug."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def search(self, prefix: str, *, limit: int = 10) -> list[OrganizationRef]:
        """Return canonical organizations whose slug or name starts with `prefix`."""
        check_limit(limit)
        term = prefix.strip().lower()
        if not term:
            raise InputValidationError("prefix must not be blank")
        pattern = f"{_escape_like(term)}%"
        member = aliased(Organization)
        counts = (
            select(
                member.canonical_slug.label("slug"),
                func.count(func.distinct(IncidentEntity.incident_id)).label("n"),
            )
            .join(IncidentEntity, IncidentEntity.organization_slug == member.slug)
            .join(Incident, Incident.incident_id == IncidentEntity.incident_id)
            .where(
                member.is_deleted.is_(False),
                IncidentEntity.is_deleted.is_(False),
                active_incident(),
            )
            .group_by(member.canonical_slug)
            .subquery()
        )
        n = func.coalesce(counts.c.n, 0)
        stmt = (
            select(Organization.slug, Organization.display_name)
            .outerjoin(counts, counts.c.slug == Organization.slug)
            .where(
                Organization.slug == Organization.canonical_slug,
                Organization.is_deleted.is_(False),
                or_(
                    func.lower(Organization.slug).like(pattern, escape="\\"),
                    func.lower(Organization.display_name).like(pattern, escape="\\"),
                ),
            )
            .order_by(n.desc(), Organization.slug)
            .limit(limit)
        )
        return [OrganizationRef(slug, name) for slug, name in self._s.execute(stmt)]

    def names(self, slugs: Sequence[str]) -> dict[str, str]:
        """Return `{slug: display_name}` for the live organizations among `slugs` (one query)."""
        wanted = sorted({s for s in slugs if s})
        if not wanted:
            return {}
        stmt = select(Organization.slug, Organization.display_name).where(
            Organization.slug.in_(wanted), Organization.is_deleted.is_(False)
        )
        return {str(slug): str(name) for slug, name in self._s.execute(stmt).tuples()}

    def _canonical(self, slug: str) -> Organization:
        """Return the canonical organization for a slug or alias; NotFoundError if unknown."""
        org = self._s.execute(
            select(Organization).where(
                Organization.slug == slug, Organization.is_deleted.is_(False)
            )
        ).scalar_one_or_none()
        if org is None:
            raise NotFoundError("organization not found", details={"slug": slug})
        if org.canonical_slug == org.slug:
            return org
        canonical = self._s.execute(
            select(Organization).where(
                Organization.slug == org.canonical_slug, Organization.is_deleted.is_(False)
            )
        ).scalar_one_or_none()
        return canonical or org

    def get(self, slug: str) -> OrganizationRef:
        """Return the canonical organization reference for a slug or alias."""
        org = self._canonical(slug)
        return OrganizationRef(org.canonical_slug, org.display_name)

    def _links(self, canonical_slug: str):  # type: ignore[no-untyped-def]
        """Return a select of (incident_id, role) for active incidents of a canonical org."""
        return (
            select(IncidentEntity.incident_id, IncidentEntity.role)
            .join(Organization, Organization.slug == IncidentEntity.organization_slug)
            .join(Incident, Incident.incident_id == IncidentEntity.incident_id)
            .where(
                Organization.canonical_slug == canonical_slug,
                Organization.is_deleted.is_(False),
                IncidentEntity.is_deleted.is_(False),
                active_incident(),
            )
        )

    def incident_ids(self, slug: str, *, role: str | EntityRole | None = None) -> list[int]:
        """Return distinct active incident ids linked to an organization, newest id first."""
        canonical = self.get(slug).slug
        links = self._links(canonical)
        if role is not None:
            links = links.where(IncidentEntity.role == _role_value(role))
        sub = links.subquery()
        stmt = select(sub.c.incident_id).distinct().order_by(sub.c.incident_id.desc())
        return list(self._s.execute(stmt).scalars())

    def role_counts(self, slug: str) -> dict[str, int]:
        """Return the number of distinct active incidents per role for an organization."""
        canonical = self.get(slug).slug
        sub = self._links(canonical).subquery()
        stmt = select(sub.c.role, func.count(func.distinct(sub.c.incident_id))).group_by(sub.c.role)
        return {role: int(n) for role, n in self._s.execute(stmt)}
