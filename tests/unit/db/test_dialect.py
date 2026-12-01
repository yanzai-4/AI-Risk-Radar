"""Tests for dialect helpers: SQLite upsert, LIKE full-text fallback, advisory locks."""

from __future__ import annotations

import threading

import pytest
from sqlalchemy import select

from risk_radar.core.errors import ConfigurationError, IngestionLockedError, InputValidationError
from risk_radar.db.dialect import AdvisoryLocks, fulltext_condition, upsert_statement
from risk_radar.db.models import Incident, Snapshot
from risk_radar.db.session import Database


def _snap(snapshot_id: str, status: str) -> dict[str, object]:
    """Build a snapshot row mapping."""
    return {
        "snapshot_id": snapshot_id,
        "archive_url": "u",
        "status": status,
        "created_by": "t",
        "updated_by": "t",
    }


def test_upsert_inserts_then_updates_on_sqlite(sqlite_db: Database) -> None:
    """Rows colliding on the key update only the listed columns."""
    table = Snapshot.__table__
    kw = {"key_columns": ["snapshot_id"], "update_columns": ["status"], "dialect": "sqlite"}
    with sqlite_db.engine.begin() as conn:
        conn.execute(upsert_statement(table, [_snap("a", "new"), _snap("b", "new")], **kw))
        conn.execute(upsert_statement(table, [_snap("a", "done")], **kw))
        rows = dict(conn.execute(select(table.c.snapshot_id, table.c.status)).all())
    assert rows == {"a": "done", "b": "new"}


def test_upsert_without_update_columns_ignores_conflicts(sqlite_db: Database) -> None:
    """With no update columns an existing row is left untouched."""
    table = Snapshot.__table__
    kw = {"key_columns": ["snapshot_id"], "update_columns": [], "dialect": "sqlite"}
    with sqlite_db.engine.begin() as conn:
        conn.execute(upsert_statement(table, [_snap("a", "new")], **kw))
        conn.execute(upsert_statement(table, [_snap("a", "other")], **kw))
        assert conn.execute(select(table.c.status)).scalar_one() == "new"


def test_upsert_mysql_compiles_on_duplicate_key() -> None:
    """MySQL statements use ON DUPLICATE KEY UPDATE."""
    from sqlalchemy.dialects import mysql

    stmt = upsert_statement(
        Snapshot.__table__,
        [_snap("a", "x")],
        key_columns=["snapshot_id"],
        update_columns=["status"],
        dialect="mysql",
    )
    assert "ON DUPLICATE KEY UPDATE" in str(stmt.compile(dialect=mysql.dialect()))


@pytest.mark.parametrize(
    ("rows", "keys", "dialect", "error"),
    [
        ([{"snapshot_id": "a"}], ["snapshot_id"], "postgresql", ConfigurationError),
        ([], ["snapshot_id"], "sqlite", InputValidationError),
        ([{"snapshot_id": "a"}], [], "sqlite", InputValidationError),
    ],
)
def test_upsert_invalid_inputs(rows, keys, dialect, error) -> None:  # type: ignore[no-untyped-def]
    """Unsupported dialects, empty rows and missing keys are rejected."""
    with pytest.raises(error):
        upsert_statement(
            Snapshot.__table__, rows, key_columns=keys, update_columns=[], dialect=dialect
        )


def _insert_titles(db: Database, titles: list[str]) -> None:
    """Insert incidents with the given titles."""
    with db.session() as s:
        for i, title in enumerate(titles, start=1):
            s.add(
                Incident(
                    incident_id=i,
                    title=title,
                    description="desc",
                    report_count=0,
                    content_hash="h",
                )
            )


def _match(db: Database, query: str) -> list[int]:
    """Return incident ids matching a full-text query on SQLite."""
    cond = fulltext_condition([Incident.title, Incident.description], query, dialect="sqlite")
    with db.session() as s:
        stmt = select(Incident.incident_id).where(cond).order_by(Incident.incident_id)
        return list(s.execute(stmt).scalars())


def test_fulltext_like_requires_all_terms_case_insensitive(sqlite_db: Database) -> None:
    """Every term must match in some column, case-insensitively."""
    _insert_titles(sqlite_db, ["Face Recognition bias", "face swap", "Robot"])
    assert _match(sqlite_db, "FACE bias") == [1]
    assert _match(sqlite_db, "face") == [1, 2]
    assert _match(sqlite_db, "DESC robot") == [3]


def test_fulltext_like_escapes_wildcards(sqlite_db: Database) -> None:
    """% and _ are matched literally."""
    _insert_titles(sqlite_db, ["100% fake", "1000 fakes", "fake_news", "fakeXnews"])
    assert _match(sqlite_db, "100%") == [1]
    assert _match(sqlite_db, "fake_news") == [3]


def test_fulltext_invalid_inputs() -> None:
    """Blank queries, no columns and unknown dialects are rejected."""
    with pytest.raises(InputValidationError):
        fulltext_condition([Incident.title], "   ", dialect="sqlite")
    with pytest.raises(InputValidationError):
        fulltext_condition([], "x", dialect="sqlite")
    with pytest.raises(ConfigurationError):
        fulltext_condition([Incident.title], "x", dialect="oracle")


def test_fulltext_mysql_uses_match_against() -> None:
    """MySQL conditions compile to MATCH ... AGAINST in natural language mode."""
    from sqlalchemy.dialects import mysql

    cond = fulltext_condition([Incident.title, Incident.description], "bias", dialect="mysql")
    sql = str(cond.compile(dialect=mysql.dialect()))
    assert "MATCH" in sql
    assert "NATURAL LANGUAGE MODE" in sql


def test_sqlite_lock_contention_between_threads(sqlite_db: Database) -> None:
    """A second thread cannot take a held lock and gets IngestionLockedError."""
    locks = AdvisoryLocks(sqlite_db)
    held, release = threading.Event(), threading.Event()
    errors: list[BaseException] = []

    def holder() -> None:
        """Hold the lock until told to release it."""
        with locks.hold("ingest", timeout_seconds=1):
            held.set()
            release.wait(5)

    def contender() -> None:
        """Try to take the lock with a short timeout."""
        try:
            with locks.hold("ingest", timeout_seconds=0.05):
                pass
        except IngestionLockedError as exc:
            errors.append(exc)

    t1 = threading.Thread(target=holder)
    t1.start()
    assert held.wait(5)
    t2 = threading.Thread(target=contender)
    t2.start()
    t2.join(5)
    release.set()
    t1.join(5)
    assert len(errors) == 1
    with locks.hold("ingest", timeout_seconds=0):
        pass


def test_sqlite_locks_are_per_name_and_per_instance(sqlite_db: Database) -> None:
    """Different names and different instances do not contend."""
    a, b = AdvisoryLocks(sqlite_db), AdvisoryLocks(sqlite_db)
    with (
        a.hold("x", timeout_seconds=0),
        a.hold("y", timeout_seconds=0),
        b.hold("x", timeout_seconds=0),
    ):
        pass


def test_lock_negative_timeout_rejected(sqlite_db: Database) -> None:
    """Negative timeouts are invalid."""
    with (
        pytest.raises(InputValidationError),
        AdvisoryLocks(sqlite_db).hold("x", timeout_seconds=-1),
    ):
        pass
