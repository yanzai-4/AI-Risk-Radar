"""Tests for the audit hooks: audit rows per action and the physical-delete guard."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select

from risk_radar.core.context import bind_context
from risk_radar.core.errors import SoftDeleteViolationError
from risk_radar.db.audit import json_safe
from risk_radar.db.models import AuditLog, ChatSession, Incident, IngestionRun, LLMCallLog
from risk_radar.db.session import Database


def _incident(incident_id: int = 1) -> Incident:
    """Build a minimal Incident ORM row."""
    return Incident(
        incident_id=incident_id,
        title="T",
        description="D",
        report_count=0,
        content_hash="h" * 64,
    )


def _audit(db: Database) -> list[AuditLog]:
    """Return all audit rows in id order."""
    with db.session() as s:
        return list(s.execute(select(AuditLog).order_by(AuditLog.id)).scalars())


def test_insert_writes_compact_audit_row(audited_db: Database) -> None:
    """INSERT audit row carries natural key, content hash and context values."""
    ctx = bind_context(actor="alice", request_id="req-1", run_id="run-1")
    with ctx, audited_db.session() as s:
        s.add(_incident())
    [row] = _audit(audited_db)
    assert (row.entity_table, row.entity_key, row.action) == (
        "incidents",
        "incident_id=1",
        "INSERT",
    )
    assert row.changes == {"incident_id": 1, "content_hash": "h" * 64}
    assert (row.actor, row.request_id, row.run_id) == ("alice", "req-1", "run-1")


def test_insert_without_content_hash_has_only_key(audited_db: Database) -> None:
    """Models without content_hash audit just their natural key."""
    with audited_db.session() as s:
        s.add(ChatSession(session_id="s1", title="x"))
    [row] = _audit(audited_db)
    assert row.changes == {"session_id": "s1"}


def test_update_diff_excludes_bookkeeping(audited_db: Database) -> None:
    """UPDATE audit row lists only real column changes as [old, new]."""
    with audited_db.session() as s:
        s.add(_incident())
    with audited_db.session() as s:
        inc = s.execute(select(Incident)).scalar_one()
        inc.title = "New"
        inc.year = 2020
    row = _audit(audited_db)[-1]
    assert row.action == "UPDATE"
    assert row.changes == {"title": ["T", "New"], "year": [None, 2020]}


def test_setting_same_value_writes_no_audit(audited_db: Database) -> None:
    """Assigning an unchanged value produces no audit row."""
    with audited_db.session() as s:
        s.add(_incident())
    with audited_db.session() as s:
        inc = s.execute(select(Incident)).scalar_one()
        inc.title = "T"
    assert len(_audit(audited_db)) == 1


def test_soft_delete_and_restore_actions(audited_db: Database) -> None:
    """is_deleted transitions map to SOFT_DELETE and RESTORE with JSON-safe values."""
    with audited_db.session() as s:
        s.add(_incident())
    with audited_db.session() as s:
        s.execute(select(Incident)).scalar_one().soft_delete()
    with audited_db.session() as s:
        s.execute(select(Incident)).scalar_one().restore()
    rows = _audit(audited_db)
    assert [r.action for r in rows] == ["INSERT", "SOFT_DELETE", "RESTORE"]
    assert rows[1].changes["is_deleted"] == [False, True]
    assert isinstance(rows[1].changes["deleted_at"][1], str)
    assert rows[2].changes["is_deleted"] == [True, False]


def test_hard_delete_of_soft_delete_model_raises(audited_db: Database) -> None:
    """session.delete on a soft-delete model is rejected and rolled back."""
    with audited_db.session() as s:
        s.add(_incident())
    with pytest.raises(SoftDeleteViolationError), audited_db.session() as s:
        s.delete(s.execute(select(Incident)).scalar_one())
    with audited_db.session() as s:
        assert s.execute(select(Incident)).scalar_one().is_deleted is False


def test_hard_delete_of_audit_log_raises(audited_db: Database) -> None:
    """Append-only audit rows cannot be deleted."""
    with audited_db.session() as s:
        s.add(_incident())
    with pytest.raises(SoftDeleteViolationError), audited_db.session() as s:
        s.delete(s.execute(select(AuditLog)).scalars().first())


def test_bulk_delete_statement_rejected(audited_db: Database) -> None:
    """ORM delete() statements on soft-delete and append-only models are rejected."""
    for model in (Incident, LLMCallLog):
        with pytest.raises(SoftDeleteViolationError), audited_db.session() as s:
            s.execute(delete(model))


def test_hard_delete_allowed_for_plain_audited_model(audited_db: Database) -> None:
    """Models without soft delete (ingestion runs) are not blocked by the guard."""
    with audited_db.session() as s:
        s.add(
            IngestionRun(
                run_id="r",
                pipeline_run_id="p",
                stage="s",
                snapshot_id="x",
                input_fingerprint="f",
                status="running",
            )
        )
    with audited_db.session() as s:
        s.delete(s.execute(select(IngestionRun)).scalar_one())


def test_json_safe_converts_nested_values() -> None:
    """json_safe turns dates, tuples, sets and enums into JSON values."""
    from datetime import date
    from decimal import Decimal

    from risk_radar.domain.enums import AuditAction

    value = {"d": date(2020, 1, 2), "t": (1, Decimal("1.5")), "e": AuditAction.INSERT}
    assert json_safe(value) == {"d": "2020-01-02", "t": [1, 1.5], "e": "INSERT"}
    assert json_safe(object.__new__(object)).startswith("<object")
