"""AtlasRepository on SQLite: vector rows, inactive ids and technique lookups."""

from __future__ import annotations

from pathlib import Path

import pytest

from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import AtlasObject, AtlasRelation
from risk_radar.db.repositories.atlas import AtlasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.external import AtlasMitigationRef
from risk_radar.external.atlas.reader import read_atlas
from risk_radar.external.schema import ATLAS_OBJECTS, ATLAS_RELATIONS, atlas_point_id
from risk_radar.ingestion.schema import DataQualityReport, frame_to_records, with_content_hash

MINI = Path(__file__).resolve().parents[2] / "fixtures" / "external" / "atlas" / "atlas_mini.yaml"
GUARDRAILS = AtlasMitigationRef("AML.M0020", "Generative AI Guardrails", ("Technical - AI",))
TELEMETRY = AtlasMitigationRef("AML.M0024", "AI Telemetry Logging", ("Technical - Cyber",))


def _load(
    db: Database, *, without: str | None = None, rename: tuple[str, str] | None = None
) -> None:
    """Sync the mini release, optionally leaving one object out (soft delete on re-sync)."""
    frames = read_atlas(MINI, DataQualityReport())
    raw = frames.objects
    if rename is not None:
        raw = raw.copy()
        raw.loc[raw["atlas_id"] == rename[0], "name"] = rename[1]
    objects = with_content_hash(raw, ATLAS_OBJECTS)
    if without is not None:
        objects = objects.loc[objects["atlas_id"] != without]
    sync = BulkSynchronizer(db)
    sync.sync(AtlasObject, frame_to_records(objects, ATLAS_OBJECTS), snapshot_id="atlas-test")
    relations = with_content_hash(frames.relations, ATLAS_RELATIONS)
    sync.sync(AtlasRelation, frame_to_records(relations, ATLAS_RELATIONS), snapshot_id="atlas-test")


@pytest.fixture
def db(sqlite_db: Database) -> Database:
    """The mini release loaded once."""
    _load(sqlite_db)
    return sqlite_db


def _lookup(db: Database, *atlas_ids: str) -> dict:
    """Look techniques up by the point ids of the given atlas ids."""
    with UnitOfWork(db) as uow:
        found = uow.repo(AtlasRepository).techniques_by_point_ids(
            [atlas_point_id(i) for i in atlas_ids]
        )
    return {ref.atlas_id: ref for ref in found.values()}


def test_vector_rows_cover_techniques_and_mitigations(db: Database) -> None:
    """Six rows (4 techniques, 2 mitigations) with display names and payloads."""
    with UnitOfWork(db) as uow:
        rows = uow.repo(AtlasRepository).vector_rows()
    by_id = {r.payload["atlas_id"]: r for r in rows}
    assert sorted(by_id) == [
        "AML.M0020",
        "AML.M0024",
        "AML.T0051",
        "AML.T0051.000",
        "AML.T0051.001",
        "AML.T0052",
    ]
    direct = by_id["AML.T0051.000"]
    assert direct.point_id == atlas_point_id("AML.T0051.000")
    assert direct.payload == {
        "atlas_id": "AML.T0051.000",
        "kind": "technique",
        "name": "LLM Prompt Injection: Direct",
    }
    assert direct.text.startswith("LLM Prompt Injection: Direct. An adversary may inject")
    assert len(direct.content_hash) == 64


def test_techniques_resolve_tactics_and_mitigations(db: Database) -> None:
    """Own tactics/mitigations are used; non-technique and unknown ids are omitted."""
    found = _lookup(db, "AML.T0051", "AML.T0051.000", "AML.M0020", "AML.TA0005", "AML.T9999")
    assert set(found) == {"AML.T0051", "AML.T0051.000"}
    parent = found["AML.T0051"]
    assert parent.score == 0.0
    assert parent.tactics == ("Execution",)
    assert parent.mitigations == (GUARDRAILS, TELEMETRY)
    assert parent.platforms == ("Generative AI", "Agentic AI")
    assert parent.maturity == "Realized"
    direct = found["AML.T0051.000"]
    assert direct.name == "LLM Prompt Injection: Direct"
    assert direct.mitigations == (TELEMETRY,)


def test_sub_technique_inherits_from_parent(db: Database) -> None:
    """A sub-technique without own tactics or mitigations inherits its parent's."""
    indirect = _lookup(db, "AML.T0051.001")["AML.T0051.001"]
    assert indirect.tactics == ("Execution",)
    assert indirect.mitigations == (GUARDRAILS, TELEMETRY)
    assert indirect.maturity == "Demonstrated"


def test_soft_deleted_objects_disappear(sqlite_db: Database) -> None:
    """A mitigation missing from a later release is inactive and no longer linked."""
    _load(sqlite_db)
    _load(sqlite_db, without="AML.M0020")
    with UnitOfWork(sqlite_db) as uow:
        repo = uow.repo(AtlasRepository)
        assert repo.inactive_point_ids() == [atlas_point_id("AML.M0020")]
        assert "AML.M0020" not in {r.payload["atlas_id"] for r in repo.vector_rows()}
    assert _lookup(sqlite_db, "AML.T0051")["AML.T0051"].mitigations == (TELEMETRY,)


def test_empty_lookup(db: Database) -> None:
    """No ids -> empty result."""
    with UnitOfWork(db) as uow:
        assert uow.repo(AtlasRepository).techniques_by_point_ids([]) == {}


def test_parent_rename_changes_sub_technique_hash(sqlite_db: Database) -> None:
    """Renaming a parent re-hashes its sub-techniques' vector rows, not unrelated ones."""
    _load(sqlite_db)
    with UnitOfWork(sqlite_db) as uow:
        before = {
            r.payload["atlas_id"]: r.content_hash for r in uow.repo(AtlasRepository).vector_rows()
        }
    _load(sqlite_db, rename=("AML.T0051", "Prompt Injection"))
    with UnitOfWork(sqlite_db) as uow:
        after = {
            r.payload["atlas_id"]: r.content_hash for r in uow.repo(AtlasRepository).vector_rows()
        }
    assert after["AML.T0051.000"] != before["AML.T0051.000"]
    assert after["AML.T0052"] == before["AML.T0052"]
