"""Portable column types (MySQL in production, SQLite in unit tests)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Integer, String, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

#: BIGINT primary key that still auto-increments on SQLite (which needs INTEGER PRIMARY KEY).
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")

#: Unbounded text: LONGTEXT on MySQL (TEXT caps at 64 KB), TEXT elsewhere.
LongText = Text().with_variant(mysql.LONGTEXT(), "mysql")

#: Case- and accent-sensitive key string. MySQL's default utf8mb4_0900_ai_ci treats 'nestlé' and
#: 'nestle' as equal in unique indexes, while Python compares exactly; binary collation keeps
#: database uniqueness identical to the bulk-sync planner's notion of equality.
SlugString = String(255).with_variant(mysql.VARCHAR(255, collation="utf8mb4_bin"), "mysql")

#: JSON document column (native JSON on MySQL, TEXT-backed JSON on SQLite).
JsonDoc = JSON().with_variant(mysql.JSON(), "mysql")


class UTCDateTime(TypeDecorator[datetime]):
    """Store datetimes as naive UTC (microsecond precision); always return aware UTC."""

    impl = DateTime
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> Any:
        """Use DATETIME(6) on MySQL for microsecond precision."""
        if dialect.name == "mysql":
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(DateTime(timezone=False))

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Convert aware datetimes to naive UTC; naive input is assumed to already be UTC."""
        if value is None:
            return None
        if value.tzinfo is not None:
            value = value.astimezone(UTC).replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """Attach UTC tzinfo to values read from the database."""
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
