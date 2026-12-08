"""Read access to MITRE ATLAS objects: vector rows and technique lookups."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.core.hashing import fingerprint
from risk_radar.db.models import AtlasObject, AtlasRelation
from risk_radar.db.repositories._common import chunked, unique_ints
from risk_radar.domain.external import AtlasMitigationRef, AtlasTechniqueRef
from risk_radar.external.atlas.reader import VECTOR_KINDS, vector_text
from risk_radar.external.base import VectorRow


def _display_name(name: str, parent_name: str | None) -> str:
    """Return 'Parent: Sub' for sub-techniques, else the name itself."""
    return f"{parent_name}: {name}" if parent_name else name


class AtlasRepository:
    """Queries over atlas_objects / atlas_relations; soft-deleted rows are never used."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active technique and mitigation, ordered by atlas id."""
        stmt = (
            select(
                AtlasObject.atlas_id,
                AtlasObject.kind,
                AtlasObject.name,
                AtlasObject.description,
                AtlasObject.point_id,
                AtlasObject.content_hash,
            )
            .where(AtlasObject.kind.in_(VECTOR_KINDS), AtlasObject.is_deleted.is_(False))
            .order_by(AtlasObject.atlas_id)
        )
        rows = list(self._s.execute(stmt))
        parents = self._parents([r.atlas_id for r in rows if r.kind == "technique"])
        names = self._names(set(parents.values()))
        out: list[VectorRow] = []
        for r in rows:
            parent = parents.get(r.atlas_id)
            name = _display_name(r.name, names.get(parent) if parent else None)
            out.append(
                VectorRow(
                    point_id=int(r.point_id),
                    content_hash=fingerprint({"row": r.content_hash, "name": name}),
                    text=vector_text(name, r.description),
                    payload={"atlas_id": r.atlas_id, "kind": r.kind, "name": name},
                )
            )
        return out

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted techniques and mitigations."""
        stmt = (
            select(AtlasObject.point_id)
            .where(AtlasObject.kind.in_(VECTOR_KINDS), AtlasObject.is_deleted.is_(True))
            .order_by(AtlasObject.point_id)
        )
        return [int(p) for p in self._s.execute(stmt).scalars()]

    def techniques_by_point_ids(self, point_ids: Sequence[int]) -> dict[int, AtlasTechniqueRef]:
        """Return active techniques keyed by point id with tactics and mitigations resolved."""
        rows = []
        for chunk in chunked(unique_ints(point_ids)):
            stmt = select(
                AtlasObject.atlas_id,
                AtlasObject.name,
                AtlasObject.description,
                AtlasObject.platforms,
                AtlasObject.maturity,
                AtlasObject.point_id,
            ).where(
                AtlasObject.point_id.in_(chunk),
                AtlasObject.kind == "technique",
                AtlasObject.is_deleted.is_(False),
            )
            rows.extend(self._s.execute(stmt))
        if not rows:
            return {}
        parents = self._parents([r.atlas_id for r in rows])
        scope = sorted({r.atlas_id for r in rows} | set(parents.values()))
        tactics = self._tactics(scope)
        mitigations = self._mitigations(scope)
        parent_names = self._names(set(parents.values()))
        found: dict[int, AtlasTechniqueRef] = {}
        for r in rows:
            parent = parents.get(r.atlas_id)
            found[int(r.point_id)] = AtlasTechniqueRef(
                atlas_id=r.atlas_id,
                name=_display_name(r.name, parent_names.get(parent) if parent else None),
                description=r.description,
                score=0.0,
                tactics=tactics.get(r.atlas_id) or (tactics.get(parent, ()) if parent else ()),
                platforms=tuple(r.platforms or ()),
                maturity=r.maturity,
                mitigations=mitigations.get(r.atlas_id)
                or (mitigations.get(parent, ()) if parent else ()),
            )
        return found

    def _parents(self, ids: Sequence[str]) -> dict[str, str]:
        """Return sub-technique id -> active parent technique id."""
        out: dict[str, str] = {}
        for chunk in chunked(list(ids)):
            stmt = (
                select(AtlasRelation.source_id, AtlasRelation.target_id)
                .join(AtlasObject, AtlasObject.atlas_id == AtlasRelation.target_id)
                .where(
                    AtlasRelation.relation == "specializes",
                    AtlasRelation.source_id.in_(chunk),
                    AtlasRelation.is_deleted.is_(False),
                    AtlasObject.is_deleted.is_(False),
                )
            )
            out.update({r.source_id: r.target_id for r in self._s.execute(stmt)})
        return out

    def _names(self, ids: Collection[str]) -> dict[str, str]:
        """Return atlas id -> name for active objects."""
        out: dict[str, str] = {}
        for chunk in chunked(sorted(ids)):
            stmt = select(AtlasObject.atlas_id, AtlasObject.name).where(
                AtlasObject.atlas_id.in_(chunk), AtlasObject.is_deleted.is_(False)
            )
            out.update({r.atlas_id: r.name for r in self._s.execute(stmt)})
        return out

    def _tactics(self, technique_ids: Sequence[str]) -> dict[str, tuple[str, ...]]:
        """Return technique id -> names of the active tactics it achieves (by tactic id)."""
        grouped: dict[str, list[str]] = defaultdict(list)
        for chunk in chunked(list(technique_ids)):
            stmt = (
                select(AtlasRelation.source_id, AtlasObject.name)
                .join(AtlasObject, AtlasObject.atlas_id == AtlasRelation.target_id)
                .where(
                    AtlasRelation.relation == "achieves",
                    AtlasRelation.source_id.in_(chunk),
                    AtlasRelation.is_deleted.is_(False),
                    AtlasObject.is_deleted.is_(False),
                    AtlasObject.kind == "tactic",
                )
                .order_by(AtlasRelation.source_id, AtlasObject.atlas_id)
            )
            for r in self._s.execute(stmt):
                grouped[r.source_id].append(r.name)
        return {k: tuple(v) for k, v in grouped.items()}

    def _mitigations(
        self, technique_ids: Sequence[str]
    ) -> dict[str, tuple[AtlasMitigationRef, ...]]:
        """Return technique id -> active mitigations that mitigate it (by mitigation id)."""
        grouped: dict[str, list[AtlasMitigationRef]] = defaultdict(list)
        for chunk in chunked(list(technique_ids)):
            stmt = (
                select(
                    AtlasRelation.target_id,
                    AtlasObject.atlas_id,
                    AtlasObject.name,
                    AtlasObject.categories,
                )
                .join(AtlasObject, AtlasObject.atlas_id == AtlasRelation.source_id)
                .where(
                    AtlasRelation.relation == "mitigates",
                    AtlasRelation.target_id.in_(chunk),
                    AtlasRelation.is_deleted.is_(False),
                    AtlasObject.is_deleted.is_(False),
                    AtlasObject.kind == "mitigation",
                )
                .order_by(AtlasRelation.target_id, AtlasObject.atlas_id)
            )
            for r in self._s.execute(stmt):
                grouped[r.target_id].append(
                    AtlasMitigationRef(r.atlas_id, r.name, tuple(r.categories or ()))
                )
        return {k: tuple(v) for k, v in grouped.items()}
