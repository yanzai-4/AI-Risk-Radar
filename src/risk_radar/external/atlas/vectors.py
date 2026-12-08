"""Vector rows of the MITRE ATLAS collection: active techniques and mitigations (`index_atlas`)."""

from __future__ import annotations

from risk_radar.db.repositories.atlas import AtlasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.base import VectorRow

#: Stage that loads the atlas tables (its latest run id drives the index fingerprint).
LOAD_ATLAS_STAGE = "load_atlas"


class AtlasVectorRows:
    """VectorRowSource over atlas_objects (techniques and mitigations only)."""

    load_stage = LOAD_ATLAS_STAGE

    def __init__(self, db: Database) -> None:
        """Bind to the database."""
        self._db = db

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active technique and mitigation."""
        with UnitOfWork(self._db) as uow:
            return uow.repo(AtlasRepository).vector_rows()

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted techniques and mitigations."""
        with UnitOfWork(self._db) as uow:
            return uow.repo(AtlasRepository).inactive_point_ids()
