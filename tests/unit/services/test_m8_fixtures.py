"""The shared M8 sample data loads and indexes into every external table and collection."""

from __future__ import annotations

from types import SimpleNamespace

from qdrant_client import QdrantClient
from sqlalchemy import func, select

from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.models import AtlasObject, OnetActivity, OrgRatingRow, VendorDisclosure
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore


def test_seed_writes_rows_and_index_fills_collections(m8: SimpleNamespace) -> None:
    """Seeding is idempotent; indexing writes every active vector row."""
    db = Database.sqlite()
    db.create_schema()
    m8.seed(db)
    m8.seed(db)
    with UnitOfWork(db) as uow:
        count = lambda model: uow.session.scalar(select(func.count()).select_from(model))  # noqa: E731
        assert (count(VendorDisclosure), count(AtlasObject), count(OnetActivity)) == (3, 5, 2)
        assert count(OrgRatingRow) == 2
    client = QdrantClient(":memory:")
    stores = {
        name: QdrantVectorStore(
            client, collection_name=name, dimension=64, retry=RetryPolicy(max_attempts=1)
        )
        for name in ("d", "a", "o")
    }
    m8.index(db, HashingEmbedder(64), disclosures=stores["d"], atlas=stores["a"], onet=stores["o"])
    # 3 disclosures; 2 techniques + 1 mitigation; 1 IWA.
    assert [stores[n].count() for n in ("d", "a", "o")] == [3, 3, 1]
    client.close()
    db.dispose()
