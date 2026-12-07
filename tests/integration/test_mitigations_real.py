"""Integration test: real mitigation workbook -> MySQL test db + throw-away Qdrant collection."""

from __future__ import annotations

import json
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from risk_radar.core.config import QdrantSettings, Settings
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.dialect import AdvisoryLocks
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import RunStatus
from risk_radar.mitigations.reader import MitigationReader
from risk_radar.mitigations.source import WORKBOOK_NAME, MitigationWorkbookSource
from risk_radar.pipeline import IndexMitigationsStage, IngestionPipeline, LoadMitigationsStage
from risk_radar.vector.embedders import HashingEmbedder
from risk_radar.vector.qdrant_store import QdrantVectorStore, build_qdrant_client

pytestmark = pytest.mark.integration

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw" / "mit"
DIM = 128


@pytest.fixture
def vectors(qdrant_test_settings: QdrantSettings) -> Iterator[QdrantVectorStore]:
    """Yield a store on a throw-away collection and drop it afterwards."""
    client = build_qdrant_client(qdrant_test_settings)
    name = f"test_mitigations_{uuid.uuid4().hex[:8]}"
    yield QdrantVectorStore(
        client, collection_name=name, dimension=DIM, retry=RetryPolicy(max_attempts=2)
    )
    client.delete_collection(name)


def test_real_workbook_pipeline(
    real_settings: Settings, mysql_db: Database, vectors: QdrantVectorStore, tmp_path: Path
) -> None:
    """The real workbook loads, indexes, and a second run writes nothing."""
    if not (RAW_DIR / WORKBOOK_NAME).exists():
        pytest.skip("real mitigation workbook not downloaded")
    # Work on a copy: acquire() writes a provenance record next to the workbook.
    shutil.copy2(RAW_DIR / WORKBOOK_NAME, tmp_path / WORKBOOK_NAME)
    with httpx.Client() as http:
        source = MitigationWorkbookSource(real_settings.mitigation, http, RetryPolicy(), tmp_path)
        changes: list[int] = []
        stages = [
            LoadMitigationsStage(
                source,
                MitigationReader(),
                BulkSynchronizer(mysql_db),
                on_data_changed=lambda: changes.append(1),
            ),
            IndexMitigationsStage(mysql_db, HashingEmbedder(DIM), vectors, embed_batch_size=256),
        ]
        pipeline = IngestionPipeline(stages, mysql_db, AdvisoryLocks(mysql_db))
        first = pipeline.run("mit", force=True)
        second = pipeline.run("mit")
    load = first.outcome("load_mitigations")
    print(json.dumps(load.stats["quality"], indent=1))
    quality = load.stats["quality"]
    assert load.stats["workbook_reused"] is True
    assert quality["raw_rows"] == {"mitigations": 2206}
    clean = quality["clean_rows"]["mitigations"]
    assert clean == 2124
    assert first.outcome("index_mitigations").stats["active"] == clean
    assert vectors.count() == clean
    assert second.statuses() == {
        "load_mitigations": RunStatus.SKIPPED.value,
        "index_mitigations": RunStatus.SKIPPED.value,
    }
    with UnitOfWork(mysql_db) as uow:
        assert uow.mitigations.count_active() == clean
        page = uow.mitigations.search(query="red teaming", limit=5)
        assert page.items
        deployer = uow.mitigations.search(
            risk_domains=["2. Privacy & Security"], actors=["Deployer"], limit=200
        )
        assert deployer.items
        assert all(m.actor == "Deployer" for m in deployer.items)
