"""Tests for organization, audit, run, snapshot, prediction, assessment and chat repositories."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from risk_radar.core.context import bind_context
from risk_radar.core.errors import (
    ConfigurationError,
    ConflictError,
    InputValidationError,
    NotFoundError,
)
from risk_radar.db.models import AuditLog, ChatMessage, Snapshot
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import AuditAction, ChatRole, RunStatus
from risk_radar.domain.models import OrganizationRef


def test_organization_search_and_get(seeded_db: Database) -> None:
    """Prefix search returns canonical orgs by incident count; aliases resolve."""
    with UnitOfWork(seeded_db) as uow:
        orgs = uow.organizations
        assert orgs.search("f") == []  # facebook is an alias, not canonical
        assert orgs.search("ME") == [OrganizationRef("meta", "Meta")]
        assert [o.slug for o in orgs.search("o")] == ["openai"]
        assert orgs.get("facebook") == OrganizationRef("meta", "Meta")
        with pytest.raises(NotFoundError):
            orgs.get("nope")
        with pytest.raises(InputValidationError):
            orgs.search(" ")


def test_organization_search_orders_by_incident_count(seeded_db: Database, record_factory) -> None:  # type: ignore[no-untyped-def]
    """Organizations with more incidents come first."""
    from risk_radar.db.bulk import BulkSynchronizer
    from risk_radar.db.models import Organization
    from risk_radar.ingestion.schema import ORGANIZATIONS

    with seeded_db.session() as s:
        current = [
            {c: getattr(o, c) for c in ("slug", "display_name", "canonical_slug", "content_hash")}
            for o in s.execute(select(Organization)).scalars()
        ]
    extra = record_factory(ORGANIZATIONS, slug="gmeta", display_name="Mega", canonical_slug="gmeta")
    BulkSynchronizer(seeded_db).sync(Organization, [*current, extra], snapshot_id="s")
    with UnitOfWork(seeded_db) as uow:
        assert [o.slug for o in uow.organizations.search("g")] == ["google", "gmeta"]
        assert [o.slug for o in uow.organizations.search("me")] == ["meta", "gmeta"]


def test_organization_incident_ids_and_roles(seeded_db: Database) -> None:
    """Incident links merge aliases, skip duplicates and filter by role."""
    with UnitOfWork(seeded_db) as uow:
        orgs = uow.organizations
        assert orgs.incident_ids("meta") == [3, 1]
        assert orgs.incident_ids("facebook", role="deployer") == [3, 1]
        assert orgs.incident_ids("openai", role="developer") == [2, 1]
        assert orgs.role_counts("openai") == {"deployer": 1, "developer": 2}
        with pytest.raises(InputValidationError):
            orgs.incident_ids("meta", role="ceo")


def test_audit_history_and_for_run(audited_db: Database) -> None:
    """History is newest first and limited; for_run filters by run id."""
    with bind_context(run_id="r1"), UnitOfWork(audited_db) as uow:
        uow.chat.create_session("s1", "t")
    with UnitOfWork(audited_db) as uow:
        uow.chat.soft_delete_session("s1")
    with UnitOfWork(audited_db) as uow:
        hist = uow.audit.history("chat_sessions", "session_id=s1")
        assert [h.action for h in hist] == [AuditAction.SOFT_DELETE, AuditAction.INSERT]
        assert len(uow.audit.history("chat_sessions", "session_id=s1", limit=1)) == 1
        assert [h.entity_table for h in uow.audit.for_run("r1")] == ["chat_sessions"]
        assert uow.audit.history("chat_sessions", "session_id=zz") == []


def test_ingestion_runs_lifecycle(sqlite_db: Database) -> None:
    """Runs start RUNNING, finish once, and drive skip lookups and data_version."""
    with UnitOfWork(sqlite_db) as uow:
        assert uow.runs.data_version() == "empty"
        r1 = uow.runs.start(
            pipeline_run_id="p", stage="load_relational", snapshot_id="s1", input_fingerprint="f1"
        )
        r2 = uow.runs.start(
            pipeline_run_id="p", stage="load_relational", snapshot_id="s2", input_fingerprint="f2"
        )
        uow.runs.succeed(r1, {"rows": 3})
        uow.runs.fail(r2, {"code": "X"})
        with pytest.raises(ConflictError):
            uow.runs.succeed(r1, {})
        with pytest.raises(NotFoundError):
            uow.runs.fail("missing", {})
    with UnitOfWork(sqlite_db) as uow:
        assert uow.runs.last_success("load_relational", "f1") is None  # f2 ran after it
        assert uow.runs.last_success("load_relational", "f2") is None
        assert uow.runs.latest_success("load_relational").stats == {"rows": 3}
        assert uow.runs.latest_success("other") is None
        assert uow.runs.data_version() == f"s1:{r1}"
        r3 = uow.runs.start(
            pipeline_run_id="p", stage="load_relational", snapshot_id="s3", input_fingerprint="f3"
        )
        uow.runs.succeed(r3, {})
        assert uow.runs.data_version() == f"s3:{r3}"
        assert uow.runs.latest_success("load_relational").status == RunStatus.SUCCEEDED.value


def test_snapshot_record_is_idempotent(audited_db: Database) -> None:
    """Recording the same snapshot twice keeps one row and writes no extra audit."""
    kw = {
        "snapshot_id": "s1",
        "archive_url": "u",
        "sha256": "a" * 64,
        "size_bytes": 10,
        "status": "downloaded",
        "extracted_files": ["a.csv"],
    }
    for _ in range(2):
        with UnitOfWork(audited_db) as uow:
            uow.snapshots.record(**kw)
    with UnitOfWork(audited_db) as uow:
        uow.snapshots.record(**{**kw, "status": "extracted"})
    with audited_db.session() as s:
        row = s.execute(select(Snapshot)).scalar_one()
        assert (row.status, row.version) == ("extracted", 2)
        assert s.execute(select(func.count()).select_from(AuditLog)).scalar_one() == 2


def test_prediction_upsert_many(seeded_db: Database) -> None:
    """Upsert inserts, updates changed rows only, and is idempotent."""
    rows = [
        {
            "incident_id": 3,
            "model_version": "m-active",
            "predicted_domain": "3. Misinformation",
            "confidence": 0.7,
            "probabilities": {"3. Misinformation": 0.7},
        },
        {
            "incident_id": 2,
            "model_version": "m-active",
            "predicted_domain": "3. Misinformation",
            "confidence": 0.85,
            "probabilities": {"3. Misinformation": 0.85},
        },
    ]
    with UnitOfWork(seeded_db) as uow:
        assert uow.predictions.upsert_many(rows) == 2  # 3 new, 2 changed confidence
    with UnitOfWork(seeded_db) as uow:
        assert uow.predictions.upsert_many(rows) == 0
        preds = uow.predictions.for_model("m-active")
        assert set(preds) == {1, 2, 3}
        assert preds[3].confidence == 0.7
        assert uow.predictions.for_model("unknown") == {}
        with pytest.raises(InputValidationError):
            uow.predictions.upsert_many([{"incident_id": 1}])


def test_assessments(sqlite_db: Database) -> None:
    """Saved assessments can be fetched, reused by input and are idempotent by id."""
    kw = {
        "input_hash": "h",
        "input_text": "a chatbot",
        "parameters": {"k": 5},
        "result": {"ok": True},
        "data_version": "s1:r1",
        "model_version": "m1",
        "mode": "llm",
    }
    with UnitOfWork(sqlite_db) as uow:
        uow.assessments.save(assessment_id="a1", **kw)
        uow.assessments.save(assessment_id="a1", **kw)
        uow.assessments.save(assessment_id="a2", **{**kw, "model_version": None})
        with pytest.raises(ConflictError):
            uow.assessments.save(assessment_id="a1", **{**kw, "input_hash": "other"})
    with UnitOfWork(sqlite_db) as uow:
        assert uow.assessments.get("a1").result == {"ok": True}
        with pytest.raises(NotFoundError):
            uow.assessments.get("zz")
        assert uow.assessments.latest_by_input("h", "s1:r1", "m1").assessment_id == "a1"
        assert uow.assessments.latest_by_input("h", "s1:r1", None).assessment_id == "a2"
        assert uow.assessments.latest_by_input("h", "s2:r1", "m1") is None


def test_chat_messages_and_soft_delete(audited_db: Database) -> None:
    """Messages come back chronologically; soft delete hides session and messages."""
    with UnitOfWork(audited_db) as uow:
        uow.chat.create_session("s1", "title")
        assert uow.chat.create_session("s1", "other").title == "title"
        for i in range(3):
            uow.chat.add_message(
                session_id="s1",
                role=ChatRole.USER if i % 2 == 0 else "assistant",
                content=f"m{i}",
                mode="llm" if i == 1 else None,
                citations=[1],
                plan={"steps": ("a",)},
                evidence=[{"id": 1}],
                llm_call_ids=["c1"],
            )
        assert [m.content for m in uow.chat.recent_messages("s1", limit=2)] == ["m1", "m2"]
        with pytest.raises(NotFoundError):
            uow.chat.add_message(session_id="nope", role="user", content="x")
        with pytest.raises(InputValidationError):
            uow.chat.add_message(session_id="s1", role="robot", content="x")
    with UnitOfWork(audited_db) as uow:
        uow.chat.soft_delete_session("s1")
    with UnitOfWork(audited_db) as uow:
        with pytest.raises(NotFoundError):
            uow.chat.require_session("s1")
        with pytest.raises(NotFoundError):
            uow.chat.recent_messages("s1")
        with pytest.raises(NotFoundError):
            uow.chat.create_session("s1", "again")
    with audited_db.session() as s:
        assert all(m.is_deleted for m in s.execute(select(ChatMessage)).scalars())


def test_unit_of_work_commit_rollback_and_reuse(sqlite_db: Database) -> None:
    """UoW commits on success, rolls back on error and caches repositories."""
    with UnitOfWork(sqlite_db) as uow:
        assert uow.chat is uow.chat
        uow.chat.create_session("ok", None)

    def failing() -> None:
        """Create a session, then fail inside the unit of work."""
        with UnitOfWork(sqlite_db) as uow:
            uow.chat.create_session("bad", None)
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        failing()
    with UnitOfWork(sqlite_db) as uow:
        assert uow.chat.require_session("ok").session_id == "ok"
        with pytest.raises(NotFoundError):
            uow.chat.require_session("bad")
    idle = UnitOfWork(sqlite_db)
    with pytest.raises(ConfigurationError):
        _ = idle.incidents
    for name in ("organizations", "audit", "runs", "snapshots", "predictions", "assessments"):
        with UnitOfWork(sqlite_db) as uow:
            assert getattr(uow, name) is getattr(uow, name)


def _run(uow: UnitOfWork, fingerprint: str, *, ok: bool = True) -> str:
    """Start and finish one load_relational run with a fingerprint."""
    run_id = uow.runs.start(
        pipeline_run_id="p",
        stage="load_relational",
        snapshot_id=fingerprint,
        input_fingerprint=fingerprint,
    )
    if ok:
        uow.runs.succeed(run_id, {})
    else:
        uow.runs.fail(run_id, {"code": "X"})
    return run_id


@pytest.mark.parametrize(
    ("history", "expected_index"),
    [
        ([("A", True), ("B", True)], None),  # rollback A -> B -> A must reload A
        ([("A", True), ("B", False)], None),  # failed partial B leaves mixed data
        ([("B", True), ("A", True)], 1),  # A is the latest success -> skip
    ],
)
def test_last_success_only_matches_latest_run(sqlite_db: Database, history, expected_index) -> None:  # type: ignore[no-untyped-def]
    """last_success returns a run only if the stage's most recent run succeeded with A."""
    with UnitOfWork(sqlite_db) as uow:
        ids = [_run(uow, fp, ok=ok) for fp, ok in history]
        found = uow.runs.last_success("load_relational", "A")
    assert (found.run_id if found else None) == (
        None if expected_index is None else ids[expected_index]
    )


def test_bulk_sync_error_details_hide_sql(audited_db: Database, make_incident) -> None:  # type: ignore[no-untyped-def]
    """Database failures expose only error type and code, never SQL or parameters."""
    from risk_radar.core.errors import DatabaseError
    from risk_radar.db.bulk import BulkSynchronizer
    from risk_radar.db.models import IncidentEntity
    from risk_radar.ingestion.schema import INCIDENT_ENTITIES, content_hash_of

    record = {"incident_id": 404, "organization_slug": "secret-slug", "role": "deployer"}
    record["content_hash"] = content_hash_of(record, INCIDENT_ENTITIES)
    with pytest.raises(DatabaseError) as info:
        BulkSynchronizer(audited_db).sync(IncidentEntity, [record], snapshot_id="s")
    details = info.value.details
    assert set(details) == {"table", "error_type", "code"}
    assert details["error_type"] == "IntegrityError"
    assert "secret-slug" not in repr(details)
    assert "INSERT" not in repr(details)


def _succeeded(uow: UnitOfWork, stage: str, fingerprint_value: str) -> str:
    """Start and succeed one run of `stage` on a real-length snapshot id; return its run id."""
    run_id = uow.runs.start(
        pipeline_run_id="p",
        stage=stage,
        snapshot_id="20261123100712",
        input_fingerprint=fingerprint_value,
    )
    uow.runs.succeed(run_id, {})
    return run_id


def test_cache_version_follows_external_loads(sqlite_db: Database) -> None:
    """External data-stage runs change the cache version but never the relational data version."""
    with UnitOfWork(sqlite_db) as uow:
        _succeeded(uow, "load_relational", "f1")
    with UnitOfWork(sqlite_db) as uow:
        base = uow.runs.data_version()
        assert uow.runs.cache_version() == base
        _succeeded(uow, "load_disclosures", "f2")
    with UnitOfWork(sqlite_db) as uow:
        first = uow.runs.cache_version()
        assert uow.runs.data_version() == base
        assert first.startswith(base + "+")
        assert len(first) == len(base) + 9
        assert len(first) <= 64  # stored in 64-wide data_version columns (risk_assessments)
        _succeeded(uow, "load_disclosures", "f3")
    with UnitOfWork(sqlite_db) as uow:
        assert uow.runs.cache_version() not in (base, first)
        assert uow.runs.data_version() == base
