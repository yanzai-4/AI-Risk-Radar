"""Read access to incidents: summaries, details, search, vector/analytics/training frames."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import pandas as pd
from sqlalchemy import Select, and_, func, select
from sqlalchemy.orm import Session, aliased

from risk_radar.analytics.schema import ANALYTICS_ENTITY_COLUMNS, ANALYTICS_INCIDENT_COLUMNS
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.db.dialect import fulltext_condition
from risk_radar.db.models import (
    Classification,
    Incident,
    IncidentEntity,
    IncidentReport,
    Organization,
    Report,
    RiskPredictionRow,
)
from risk_radar.db.repositories._common import (
    active_incident,
    active_model_version,
    check_limit,
    chunked,
    dialect_of,
    unique_ints,
)
from risk_radar.domain.enums import EntityRole, RiskLabelSource
from risk_radar.domain.models import (
    IncidentDetail,
    IncidentSummary,
    Page,
    ReportRef,
    RiskLabel,
    SearchFilters,
)
from risk_radar.ml.base import PREDICTION_INPUT_COLUMNS, TRAINING_COLUMNS

_SUMMARY_COLUMNS = (
    Incident.incident_id,
    Incident.title,
    Incident.incident_date,
    Incident.year,
    Incident.mit_risk_domain,
    Incident.mit_risk_subdomain,
)


def _text(title: str, description: str) -> str:
    """Build the classifier input text from title and description."""
    return f"{title}. {description}"


class IncidentRepository:
    """Queries over incidents and their links; never returns soft-deleted rows by default."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    # ----------------------------------------------------------------- single rows

    def get(self, incident_id: int, *, include_deleted: bool = False) -> Incident | None:
        """Return the incident row, or None when missing (or soft-deleted by default)."""
        stmt = select(Incident).where(Incident.incident_id == incident_id)
        if not include_deleted:
            stmt = stmt.where(Incident.is_deleted.is_(False))
        return self._s.execute(stmt).scalar_one_or_none()

    def require(self, incident_id: int) -> Incident:
        """Return the non-deleted incident or raise NotFoundError."""
        incident = self.get(incident_id)
        if incident is None:
            raise NotFoundError("incident not found", details={"incident_id": incident_id})
        return incident

    def count_active(self) -> int:
        """Return the number of active canonical incidents."""
        stmt = select(func.count()).select_from(Incident).where(active_incident())
        return int(self._s.execute(stmt).scalar_one())

    def overview_counts(self) -> dict[str, int]:
        """Return active incidents, human-labelled active incidents and non-deleted reports."""
        incidents = select(func.count(), func.count(Incident.mit_risk_domain)).where(
            active_incident()
        )
        total, labeled = self._s.execute(incidents).one()
        reports = select(func.count()).select_from(Report).where(Report.is_deleted.is_(False))
        return {
            "incidents": int(total),
            "labeled_incidents": int(labeled),
            "reports": int(self._s.execute(reports).scalar_one()),
        }

    # ----------------------------------------------------------------- summaries

    def _predictions(self, ids: Sequence[int]) -> dict[int, RiskLabel]:
        """Return model labels of the active model for the given incidents."""
        version = active_model_version(self._s)
        if version is None or not ids:
            return {}
        labels: dict[int, RiskLabel] = {}
        for chunk in chunked(ids):
            stmt = select(
                RiskPredictionRow.incident_id,
                RiskPredictionRow.predicted_domain,
                RiskPredictionRow.confidence,
            ).where(
                RiskPredictionRow.model_version == version,
                RiskPredictionRow.is_deleted.is_(False),
                RiskPredictionRow.incident_id.in_(chunk),
            )
            for incident_id, domain, confidence in self._s.execute(stmt):
                labels[incident_id] = RiskLabel(
                    domain=domain,
                    subdomain=None,
                    source=RiskLabelSource.MODEL,
                    model_version=version,
                    confidence=float(confidence),
                )
        return labels

    def _entity_slugs(
        self, ids: Sequence[int], roles: Iterable[str]
    ) -> dict[tuple[int, str], tuple[str, ...]]:
        """Return sorted distinct canonical slugs per (incident_id, role)."""
        found: dict[tuple[int, str], set[str]] = defaultdict(set)
        role_list = list(roles)
        for chunk in chunked(ids):
            stmt = (
                select(IncidentEntity.incident_id, IncidentEntity.role, Organization.canonical_slug)
                .join(Organization, Organization.slug == IncidentEntity.organization_slug)
                .where(
                    IncidentEntity.incident_id.in_(chunk),
                    IncidentEntity.role.in_(role_list),
                    IncidentEntity.is_deleted.is_(False),
                    Organization.is_deleted.is_(False),
                )
            )
            for incident_id, role, slug in self._s.execute(stmt):
                found[(incident_id, role)].add(slug)
        return {key: tuple(sorted(slugs)) for key, slugs in found.items()}

    @staticmethod
    def _label(row: Mapping[str, Any], predictions: Mapping[int, RiskLabel]) -> RiskLabel | None:
        """Prefer the human MIT label; fall back to the active model's prediction."""
        if row["mit_risk_domain"]:
            return RiskLabel(
                domain=row["mit_risk_domain"],
                subdomain=row["mit_risk_subdomain"],
                source=RiskLabelSource.HUMAN,
            )
        return predictions.get(row["incident_id"])

    def _summaries_from_rows(self, rows: Sequence[Mapping[str, Any]]) -> list[IncidentSummary]:
        """Build summaries for already-fetched incident rows with two batched lookups."""
        ids = [row["incident_id"] for row in rows]
        unlabeled = [row["incident_id"] for row in rows if not row["mit_risk_domain"]]
        predictions = self._predictions(unlabeled)
        deployers = self._entity_slugs(ids, [EntityRole.DEPLOYER.value])
        return [
            IncidentSummary(
                incident_id=row["incident_id"],
                title=row["title"],
                incident_date=row["incident_date"],
                year=row["year"],
                risk=self._label(row, predictions),
                deployers=deployers.get((row["incident_id"], EntityRole.DEPLOYER.value), ()),
            )
            for row in rows
        ]

    def summaries(self, ids: Iterable[int]) -> dict[int, IncidentSummary]:
        """Return summaries of the non-deleted incidents among `ids` keyed by incident id."""
        wanted = unique_ints(ids)
        rows: list[Mapping[str, Any]] = []
        for chunk in chunked(wanted):
            stmt = select(*_SUMMARY_COLUMNS).where(
                Incident.incident_id.in_(chunk), Incident.is_deleted.is_(False)
            )
            rows.extend(self._s.execute(stmt).mappings().all())
        return {s.incident_id: s for s in self._summaries_from_rows(rows)}

    # ----------------------------------------------------------------- detail

    def _reports(self, incident_id: int) -> tuple[ReportRef, ...]:
        """Return report references of an incident, newest first."""
        stmt = (
            select(Report)
            .join(IncidentReport, IncidentReport.report_number == Report.report_number)
            .where(
                IncidentReport.incident_id == incident_id,
                IncidentReport.is_deleted.is_(False),
                Report.is_deleted.is_(False),
            )
            .order_by(
                Report.date_published.is_(None),
                Report.date_published.desc(),
                Report.report_number.desc(),
            )
        )
        return tuple(
            ReportRef(
                report_number=r.report_number,
                title=r.title,
                url=r.url,
                source_domain=r.source_domain,
                date_published=r.date_published,
                language=r.language,
            )
            for r in self._s.execute(stmt).scalars()
        )

    def _classifications(self, incident_id: int) -> dict[str, dict[str, Any]]:
        """Return taxonomy attributes of an incident keyed by namespace."""
        stmt = select(Classification.namespace, Classification.attributes).where(
            Classification.incident_id == incident_id, Classification.is_deleted.is_(False)
        )
        return {ns: dict(attrs or {}) for ns, attrs in self._s.execute(stmt)}

    def detail(self, incident_id: int) -> IncidentDetail:
        """Return the full incident view or raise NotFoundError."""
        incident = self.require(incident_id)
        row = {c.key: getattr(incident, c.key) for c in _SUMMARY_COLUMNS}
        summary = self._summaries_from_rows([row])[0]
        roles = self._entity_slugs(
            [incident_id], [EntityRole.DEVELOPER.value, EntityRole.HARMED.value]
        )
        return IncidentDetail(
            summary=summary,
            description=incident.description,
            developers=roles.get((incident_id, EntityRole.DEVELOPER.value), ()),
            harmed_parties=roles.get((incident_id, EntityRole.HARMED.value), ()),
            reports=self._reports(incident_id),
            classifications=self._classifications(incident_id),
            canonical_incident_id=incident.canonical_incident_id,
        )

    # ----------------------------------------------------------------- search

    def _apply_filters(
        self, stmt: Select[Any], filters: SearchFilters, organization_slug: str | None
    ) -> Select[Any]:
        """Add year, domain, exclusion and organization conditions to a select."""
        if filters.year_from is not None:
            stmt = stmt.where(Incident.year >= filters.year_from)
        if filters.year_to is not None:
            stmt = stmt.where(Incident.year <= filters.year_to)
        if filters.risk_domains:
            stmt = stmt.where(Incident.mit_risk_domain.in_(list(filters.risk_domains)))
        if filters.exclude_incident_ids:
            stmt = stmt.where(Incident.incident_id.not_in(list(filters.exclude_incident_ids)))
        if organization_slug:
            canonical = self._canonical_slug(organization_slug)
            alias = aliased(Organization)
            linked = (
                select(IncidentEntity.incident_id)
                .join(alias, alias.slug == IncidentEntity.organization_slug)
                .where(
                    alias.canonical_slug == canonical,
                    alias.is_deleted.is_(False),
                    IncidentEntity.is_deleted.is_(False),
                )
            )
            stmt = stmt.where(Incident.incident_id.in_(linked))
        return stmt

    def _canonical_slug(self, slug: str) -> str:
        """Resolve a slug or alias to its canonical slug; NotFoundError if unknown."""
        stmt = select(Organization.canonical_slug).where(
            Organization.slug == slug, Organization.is_deleted.is_(False)
        )
        canonical = self._s.execute(stmt).scalar_one_or_none()
        if canonical is None:
            raise NotFoundError("organization not found", details={"slug": slug})
        return canonical

    def search(
        self,
        *,
        query: str | None = None,
        filters: SearchFilters | None = None,
        organization_slug: str | None = None,
        cursor: int | None = None,
        limit: int = 20,
    ) -> Page[IncidentSummary]:
        """Keyset-paginated incident search ordered by incident_id descending."""
        check_limit(limit)
        stmt = self._matching(select(*_SUMMARY_COLUMNS), query, filters, organization_slug)
        if cursor is not None:
            stmt = stmt.where(Incident.incident_id < cursor)
        stmt = stmt.order_by(Incident.incident_id.desc()).limit(limit + 1)
        rows = self._s.execute(stmt).mappings().all()
        has_more = len(rows) > limit
        rows = rows[:limit]
        items = self._summaries_from_rows(rows)
        next_cursor = items[-1].incident_id if has_more and items else None
        return Page(items=items, next_cursor=next_cursor)

    def count(
        self,
        *,
        query: str | None = None,
        filters: SearchFilters | None = None,
        organization_slug: str | None = None,
    ) -> int:
        """Return how many active incidents match the same conditions as `search`."""
        base = select(func.count()).select_from(Incident)
        stmt = self._matching(base, query, filters, organization_slug)
        return int(self._s.execute(stmt).scalar_one())

    def _matching(
        self,
        stmt: Select[Any],
        query: str | None,
        filters: SearchFilters | None,
        organization_slug: str | None,
    ) -> Select[Any]:
        """Restrict a select to active incidents matching the query, filters and organization."""
        filters = (filters or SearchFilters()).validate()
        stmt = stmt.where(active_incident())
        if query is not None:
            if not query.strip():
                raise InputValidationError("search query must not be blank")
            stmt = stmt.where(
                fulltext_condition(
                    [Incident.title, Incident.description], query, dialect=dialect_of(self._s)
                )
            )
        return self._apply_filters(stmt, filters, organization_slug)

    # ----------------------------------------------------------------- derived stores

    def vector_rows(self) -> list[dict[str, Any]]:
        """Return payload rows of active canonical incidents for the vector index."""
        stmt = (
            select(
                Incident.incident_id,
                Incident.title,
                Incident.description,
                Incident.incident_date,
                Incident.year,
                Incident.mit_risk_domain,
                Incident.content_hash,
            )
            .where(active_incident())
            .order_by(Incident.incident_id)
        )
        rows = self._s.execute(stmt).mappings().all()
        ids = [r["incident_id"] for r in rows]
        deployers = self._entity_slugs(ids, [EntityRole.DEPLOYER.value])
        return [
            {
                "incident_id": r["incident_id"],
                "title": r["title"],
                "description": r["description"],
                "incident_date": r["incident_date"].isoformat() if r["incident_date"] else None,
                "year": r["year"],
                "mit_risk_domain": r["mit_risk_domain"],
                "deployers": list(deployers.get((r["incident_id"], EntityRole.DEPLOYER.value), ())),
                "content_hash": r["content_hash"],
            }
            for r in rows
        ]

    def inactive_ids(self) -> list[int]:
        """Return ids of soft-deleted or duplicate incidents (to hide in derived stores)."""
        stmt = select(Incident.incident_id).where(~active_incident()).order_by(Incident.incident_id)
        return list(self._s.execute(stmt).scalars())

    # ----------------------------------------------------------------- frames

    def analytics_frames(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Return (incidents_df, entities_df) exactly per `analytics/schema.py`."""
        version = active_model_version(self._s)
        pred = aliased(RiskPredictionRow)
        stmt = select(
            Incident.incident_id,
            Incident.incident_date,
            Incident.year,
            Incident.month,
            Incident.mit_risk_domain,
            Incident.mit_risk_subdomain,
            pred.predicted_domain,
            pred.confidence,
        ).where(active_incident())
        stmt = stmt.outerjoin(
            pred,
            and_(
                pred.incident_id == Incident.incident_id,
                pred.model_version == version,
                pred.is_deleted.is_(False),
            ),
        ).order_by(Incident.incident_id)
        rows = self._s.execute(stmt).all()
        incidents = pd.DataFrame(rows, columns=list(ANALYTICS_INCIDENT_COLUMNS))
        incidents = incidents.astype(
            {
                "incident_id": "int64",
                "year": "Int64",
                "month": "Int64",
                "mit_risk_domain": "string",
                "mit_risk_subdomain": "string",
                "predicted_domain": "string",
                "predicted_confidence": "Float64",
            }
        )
        incidents["incident_date"] = pd.to_datetime(
            incidents["incident_date"], errors="coerce"
        ).astype("datetime64[s]")
        return incidents, self._entities_frame()

    def _entities_frame(self) -> pd.DataFrame:
        """Return canonical (incident, organization, role) links of active incidents."""
        canonical = aliased(Organization)
        stmt = (
            select(
                IncidentEntity.incident_id,
                Organization.canonical_slug,
                func.coalesce(canonical.display_name, Organization.display_name),
                IncidentEntity.role,
            )
            .join(Incident, Incident.incident_id == IncidentEntity.incident_id)
            .join(Organization, Organization.slug == IncidentEntity.organization_slug)
            .outerjoin(
                canonical,
                and_(
                    canonical.slug == Organization.canonical_slug, canonical.is_deleted.is_(False)
                ),
            )
            .where(
                active_incident(),
                IncidentEntity.is_deleted.is_(False),
                Organization.is_deleted.is_(False),
            )
            .order_by(IncidentEntity.incident_id, Organization.canonical_slug, IncidentEntity.role)
        )
        frame = pd.DataFrame(self._s.execute(stmt).all(), columns=list(ANALYTICS_ENTITY_COLUMNS))
        frame = frame.drop_duplicates(subset=["incident_id", "organization_slug", "role"])
        return frame.reset_index(drop=True).astype(
            {
                "incident_id": "int64",
                "organization_slug": "string",
                "display_name": "string",
                "role": "string",
            }
        )

    def training_frame(self) -> pd.DataFrame:
        """Return human-labelled active incidents per `TRAINING_COLUMNS`."""
        stmt = (
            select(
                Incident.incident_id, Incident.title, Incident.description, Incident.mit_risk_domain
            )
            .where(active_incident(), Incident.mit_risk_domain.is_not(None))
            .order_by(Incident.incident_id)
        )
        data = [
            (incident_id, _text(title, description), label)
            for incident_id, title, description, label in self._s.execute(stmt)
        ]
        frame = pd.DataFrame(data, columns=list(TRAINING_COLUMNS))
        return frame.astype({"incident_id": "int64", "text": "string", "label": "string"})

    def prediction_input_frame(self, *, only_unlabeled: bool = True) -> pd.DataFrame:
        """Return active incidents to classify per `PREDICTION_INPUT_COLUMNS`."""
        stmt = select(Incident.incident_id, Incident.title, Incident.description).where(
            active_incident()
        )
        if only_unlabeled:
            stmt = stmt.where(Incident.mit_risk_domain.is_(None))
        stmt = stmt.order_by(Incident.incident_id)
        data = [
            (incident_id, _text(title, description))
            for incident_id, title, description in self._s.execute(stmt)
        ]
        frame = pd.DataFrame(data, columns=list(PREDICTION_INPUT_COLUMNS))
        return frame.astype({"incident_id": "int64", "text": "string"})
