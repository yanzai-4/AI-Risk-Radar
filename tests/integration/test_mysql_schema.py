"""The shared schema must create cleanly on real MySQL, including the FULLTEXT index."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from risk_radar.db.base import Base
from risk_radar.db.session import Database

pytestmark = pytest.mark.integration


def test_schema_creates_every_table_on_mysql(mysql_db: Database) -> None:
    """create_all succeeds (twice) and every table exists."""
    mysql_db.create_schema()
    with mysql_db.engine.connect() as conn:
        tables = {row[0] for row in conn.execute(text("SHOW TABLES"))}
    assert set(Base.metadata.tables) <= tables


def test_incidents_has_fulltext_index(mysql_db: Database) -> None:
    """The FULLTEXT index on (title, description) exists for keyword search."""
    with mysql_db.engine.connect() as conn:
        rows = conn.execute(
            text("SHOW INDEX FROM incidents WHERE Index_type = 'FULLTEXT'")
        ).fetchall()
    assert {row[4] for row in rows} == {"title", "description"}
