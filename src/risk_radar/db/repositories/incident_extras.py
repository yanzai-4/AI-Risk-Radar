"""Read access to M8 incident extras: OECD links, MIT Tracker ratings, causal labels, taxonomies."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.analytics.causal import CAUSAL_FRAME_COLUMNS
from risk_radar.db.models import Classification, Incident, IncidentLinkRow, IncidentRatingRow
from risk_radar.db.repositories._common import active_incident, chunked, unique_ints
from risk_radar.domain.external import CausalLabels, IncidentLink, IncidentRating
from risk_radar.external.incident_extras.taxonomy import causal_labels

#: Rating source whose highest severity is shown next to similar incidents.
SEVERITY_SOURCE = "mit_tracker"


class IncidentExtrasRepository:
    """Queries over incident links, ratings and labels; never returns soft-deleted rows."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def active_incident_ids(self) -> set[int]:
        """Return ids of active canonical incidents (not deleted, not a duplicate)."""
        stmt = select(Incident.incident_id).where(active_incident())
        return set(self._s.execute(stmt).scalars())

    def links_for(self, ids: Sequence[int]) -> dict[int, tuple[IncidentLink, ...]]:
        """Return active external links per incident id (ids without links are absent)."""
        out: dict[int, list[IncidentLink]] = defaultdict(list)
        for chunk in chunked(unique_ints(ids)):
            stmt = (
                select(
                    IncidentLinkRow.incident_id,
                    IncidentLinkRow.source,
                    IncidentLinkRow.url,
                    IncidentLinkRow.external_id,
                )
                .where(
                    IncidentLinkRow.incident_id.in_(chunk), IncidentLinkRow.is_deleted.is_(False)
                )
                .order_by(IncidentLinkRow.incident_id, IncidentLinkRow.source, IncidentLinkRow.url)
            )
            for incident_id, source, url, external_id in self._s.execute(stmt):
                out[incident_id].append(
                    IncidentLink(source=source, url=url, external_id=external_id)
                )
        return {k: tuple(v) for k, v in out.items()}

    def ratings_for(self, ids: Sequence[int]) -> dict[int, tuple[IncidentRating, ...]]:
        """Return active third-party ratings per incident id (ids without ratings are absent)."""
        out: dict[int, list[IncidentRating]] = defaultdict(list)
        for chunk in chunked(unique_ints(ids)):
            stmt = (
                select(IncidentRatingRow)
                .where(
                    IncidentRatingRow.incident_id.in_(chunk),
                    IncidentRatingRow.is_deleted.is_(False),
                )
                .order_by(IncidentRatingRow.incident_id, IncidentRatingRow.source)
            )
            for row in self._s.execute(stmt).scalars():
                out[row.incident_id].append(
                    IncidentRating(
                        source=row.source,
                        highest_severity=row.highest_severity,
                        llm_subdomain=row.llm_subdomain,
                        ai_system=row.ai_system,
                        snapshot_date=row.snapshot_date,
                    )
                )
        return {k: tuple(v) for k, v in out.items()}

    def severity_for(self, ids: Sequence[int]) -> dict[int, int]:
        """Return the MIT AI Incident Tracker highest severity (1-5) per incident id, when known."""
        out: dict[int, int] = {}
        for chunk in chunked(unique_ints(ids)):
            stmt = select(IncidentRatingRow.incident_id, IncidentRatingRow.highest_severity).where(
                IncidentRatingRow.incident_id.in_(chunk),
                IncidentRatingRow.source == SEVERITY_SOURCE,
                IncidentRatingRow.highest_severity.is_not(None),
                IncidentRatingRow.is_deleted.is_(False),
            )
            out.update({int(i): int(s) for i, s in self._s.execute(stmt)})
        return out

    def causal_for(self, ids: Sequence[int]) -> dict[int, CausalLabels]:
        """Return canonical human MIT causal labels per non-deleted incident id, when known."""
        out: dict[int, CausalLabels] = {}
        for chunk in chunked(unique_ints(ids)):
            stmt = select(
                Incident.incident_id, Incident.mit_entity, Incident.mit_intent, Incident.mit_timing
            ).where(Incident.incident_id.in_(chunk), Incident.is_deleted.is_(False))
            for incident_id, entity, intent, timing in self._s.execute(stmt):
                labels = causal_labels(entity, intent, timing)
                if labels is not None:
                    out[int(incident_id)] = labels
        return out

    def published_taxonomies(self, incident_id: int) -> dict[str, dict[str, Any]]:
        """Return attributes of the published, non-deleted classifications keyed by namespace."""
        stmt = select(Classification.namespace, Classification.attributes).where(
            Classification.incident_id == incident_id,
            Classification.published.is_(True),
            Classification.is_deleted.is_(False),
        )
        return {ns: dict(attrs or {}) for ns, attrs in self._s.execute(stmt)}

    def causal_frame(self) -> pd.DataFrame:
        """Return one row per active incident with year, month and canonical causal labels."""
        stmt = (
            select(
                Incident.incident_id,
                Incident.year,
                Incident.month,
                Incident.mit_entity,
                Incident.mit_intent,
                Incident.mit_timing,
            )
            .where(active_incident())
            .order_by(Incident.incident_id)
        )
        rows = []
        for incident_id, year, month, entity, intent, timing in self._s.execute(stmt):
            labels = causal_labels(entity, intent, timing)
            rows.append(
                (
                    incident_id,
                    year,
                    month,
                    None if labels is None else labels.entity,
                    None if labels is None else labels.intent,
                    None if labels is None else labels.timing,
                )
            )
        frame = pd.DataFrame(rows, columns=list(CAUSAL_FRAME_COLUMNS))
        return frame.astype(
            {
                "incident_id": "int64",
                "year": "Int64",
                "month": "Int64",
                "entity": "string",
                "intent": "string",
                "timing": "string",
            }
        )
