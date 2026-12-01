"""Database error translation must never expose SQL text or bound parameter values."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from risk_radar.core.errors import DatabaseError
from risk_radar.db.session import Database

SECRET = "user-secret-prompt-text"


def _bad_query(db: Database) -> None:
    """Execute a failing statement whose bound parameter contains sensitive text."""
    with db.session() as session:
        session.execute(text("SELECT * FROM no_such_table WHERE x = :v"), {"v": SECRET})


def test_db_error_details_hide_sql_and_parameters(sqlite_db: Database) -> None:
    """DatabaseError details carry only the error type and code."""
    with pytest.raises(DatabaseError) as info:
        _bad_query(sqlite_db)
    rendered = repr(info.value.to_dict())
    assert SECRET not in rendered
    assert "no_such_table" not in rendered
    assert info.value.details["error_type"] == "OperationalError"


def test_engine_hides_parameters_in_exception_text(sqlite_db: Database) -> None:
    """Even the chained SQLAlchemy exception does not render bound values."""
    with pytest.raises(DatabaseError) as info:
        _bad_query(sqlite_db)
    assert SECRET not in str(info.value.__cause__)
