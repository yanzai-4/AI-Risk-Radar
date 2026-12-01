"""Tests for MitigationRepository on SQLite with the mini workbook loaded."""

from __future__ import annotations

from pathlib import Path

import pytest

from risk_radar.core.errors import InputValidationError
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import Mitigation
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.mitigations.reader import MitigationReader
from risk_radar.mitigations.schema import MITIGATIONS, mitigation_point_id

MINI = Path(__file__).resolve().parents[2] / "fixtures" / "mit_mini" / "mitigations_mini.xlsx"
DELETED = "A0001_Eisenberg2025"


@pytest.fixture
def db(sqlite_db: Database) -> Database:
    """Load the mini workbook, then soft-delete one mitigation by syncing without it."""
    records = frame_to_records(MitigationReader().read(MINI).frame, MITIGATIONS)
    sync = BulkSynchronizer(sqlite_db)
    sync.sync(Mitigation, records, snapshot_id="mit-a")
    sync.sync(
        Mitigation, [r for r in records if r["mitigation_id"] != DELETED], snapshot_id="mit-b"
    )
    return sqlite_db


def test_count_and_vector_rows(db: Database) -> None:
    """Only active rows are counted and returned with the vector fields."""
    with UnitOfWork(db) as uow:
        assert uow.mitigations.count_active() == 23
        rows = uow.mitigations.vector_rows()
    assert len(rows) == 23
    assert DELETED not in {r["mitigation_id"] for r in rows}
    assert set(rows[0]) == {
        "point_id",
        "mitigation_id",
        "name",
        "definition",
        "risk_domain",
        "actor",
        "content_hash",
    }
    assert all(r["point_id"] == mitigation_point_id(r["mitigation_id"]) for r in rows)


def test_inactive_point_ids(db: Database) -> None:
    """Soft-deleted mitigations are reported by point id."""
    with UnitOfWork(db) as uow:
        assert uow.mitigations.inactive_point_ids() == [mitigation_point_id(DELETED)]


def test_by_point_ids_active_only(db: Database) -> None:
    """Lookups return active rows as MitigationRef and skip deleted or unknown ids."""
    live = mitigation_point_id("A0124_Pathan2025")
    with UnitOfWork(db) as uow:
        found = uow.mitigations.by_point_ids([live, live, mitigation_point_id(DELETED), 42])
        assert uow.mitigations.by_point_ids([]) == {}
    assert list(found) == [live]
    ref = found[live]
    assert ref.mitigation_id == "A0124_Pathan2025"
    assert ref.source_url == "https://doi.org/10.70389/pjai.100016"
    assert ref.score is None


def test_search_keyset_pages_until_end(db: Database) -> None:
    """Pages are id-descending, disjoint, and the last page has no cursor."""
    seen: list[str] = []
    cursor = None
    with UnitOfWork(db) as uow:
        while True:
            page = uow.mitigations.search(cursor=cursor, limit=10)
            seen.extend(m.mitigation_id for m in page.items)
            if page.next_cursor is None:
                break
            cursor = page.next_cursor
        last = uow.mitigations.search(limit=23)
    assert len(seen) == len(set(seen)) == 23
    assert DELETED not in seen
    assert seen[0] == "Z0008_Synthetic"
    assert last.next_cursor is None
    assert len(last.items) == 23


def test_search_filters(db: Database) -> None:
    """Domain, actor and text filters combine with AND."""
    with UnitOfWork(db) as uow:
        repo = uow.mitigations
        misinfo = repo.search(risk_domains=["3. Misinformation"], limit=50).items
        assert {m.risk_domain for m in misinfo} == {"3. Misinformation"}
        assert len(misinfo) == 3
        deployers = repo.search(actors=["Deployer"], limit=50).items
        assert len(deployers) == 8
        assert {m.actor for m in deployers} == {"Deployer"}
        both = repo.search(risk_domains=["3. Misinformation"], actors=["Deployer"], limit=50)
        assert {m.mitigation_id for m in both.items} <= {m.mitigation_id for m in misinfo}
        text = repo.search(query="PADDED definition", limit=50).items
        assert [m.mitigation_id for m in text] == ["Z0008_Synthetic"]
        assert repo.search(query="zzzunmatched", limit=50).items == []


def test_search_rejects_bad_input(db: Database) -> None:
    """Blank queries and out-of-range limits raise InputValidationError."""
    with UnitOfWork(db) as uow:
        for kwargs in ({"query": "  "}, {"limit": 0}, {"limit": 201}):
            with pytest.raises(InputValidationError):
                uow.mitigations.search(**kwargs)  # type: ignore[arg-type]
