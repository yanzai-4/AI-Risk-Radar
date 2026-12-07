"""Vector rows of the vendor disclosure collection (`index_disclosures`)."""

from __future__ import annotations

from risk_radar.db.repositories.disclosures import DisclosureRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.base import VectorRow

#: Stage that loads vendor_disclosures (its latest run id drives the index fingerprint).
LOAD_DISCLOSURES_STAGE = "load_disclosures"


class DisclosureVectorRows:
    """VectorRowSource over vendor_disclosures (text = title + '. ' + summary)."""

    load_stage = LOAD_DISCLOSURES_STAGE

    def __init__(self, db: Database) -> None:
        """Bind to the database."""
        self._db = db

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active disclosure."""
        with UnitOfWork(self._db) as uow:
            return uow.repo(DisclosureRepository).vector_rows()

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted disclosures."""
        with UnitOfWork(self._db) as uow:
            return uow.repo(DisclosureRepository).inactive_point_ids()
