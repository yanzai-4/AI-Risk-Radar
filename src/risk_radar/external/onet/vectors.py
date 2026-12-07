"""Vector rows of the O*NET IWA collection (`index_onet`)."""

from __future__ import annotations

from risk_radar.db.repositories.usage import UsageRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.external.base import VectorRow

#: Stage whose latest successful run drives the `index_onet` fingerprint.
LOAD_ONET_STAGE = "load_onet"


class OnetVectorRows:
    """Active IWAs as vector rows; soft-deleted IWAs as point ids to hide."""

    load_stage = LOAD_ONET_STAGE

    def __init__(self, db: Database) -> None:
        """Bind to the database."""
        self._db = db

    def vector_rows(self) -> list[VectorRow]:
        """Return one row per active IWA."""
        with UnitOfWork(self._db) as uow:
            return uow.repo(UsageRepository).onet_vector_rows()

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted IWAs."""
        with UnitOfWork(self._db) as uow:
            return uow.repo(UsageRepository).onet_inactive_point_ids()
