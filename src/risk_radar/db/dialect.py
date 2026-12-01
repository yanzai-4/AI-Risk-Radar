"""Dialect-specific SQL: upserts, advisory locks and full-text conditions (MySQL / SQLite)."""

from __future__ import annotations

import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

from sqlalchemy import ColumnElement, Table, and_, func, or_, text
from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.sql.dml import Insert

from risk_radar.core.errors import (
    ConfigurationError,
    DatabaseError,
    IngestionLockedError,
    InputValidationError,
)
from risk_radar.core.hashing import sha256_hex
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.session import Database, db_error_details

_logger = get_logger(__name__)

SUPPORTED_DIALECTS = ("mysql", "sqlite")

#: MySQL limits user-level lock names to 64 characters.
_MYSQL_LOCK_NAME_MAX = 64


def _require_dialect(dialect: str) -> None:
    """Raise ConfigurationError for dialects other than MySQL and SQLite."""
    if dialect not in SUPPORTED_DIALECTS:
        raise ConfigurationError(
            "unsupported database dialect",
            details={"dialect": dialect, "supported": SUPPORTED_DIALECTS},
        )


def upsert_statement(
    table: Table,
    rows: Sequence[Mapping[str, Any]],
    *,
    key_columns: Sequence[str],
    update_columns: Sequence[str],
    dialect: str,
) -> Insert:
    """Build a multi-row INSERT that updates `update_columns` when `key_columns` collide."""
    _require_dialect(dialect)
    if not rows:
        raise InputValidationError("upsert needs at least one row", details={"table": table.name})
    if not key_columns:
        raise InputValidationError("upsert needs key columns", details={"table": table.name})
    if dialect == "mysql":
        stmt = mysql.insert(table).values(list(rows))
        targets = list(update_columns) or [key_columns[0]]
        return stmt.on_duplicate_key_update({col: stmt.inserted[col] for col in targets})
    stmt = sqlite.insert(table).values(list(rows))
    if not update_columns:
        return stmt.on_conflict_do_nothing(index_elements=list(key_columns))
    return stmt.on_conflict_do_update(
        index_elements=list(key_columns),
        set_={col: stmt.excluded[col] for col in update_columns},
    )


def _escape_like(term: str) -> str:
    """Escape LIKE wildcards (and the escape character) in a search term."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def fulltext_condition(
    columns: Sequence[ColumnElement[Any]], query: str, *, dialect: str
) -> ColumnElement[bool]:
    """Return a full-text match: MySQL MATCH ... AGAINST, SQLite all-terms LIKE fallback."""
    _require_dialect(dialect)
    if not columns:
        raise InputValidationError("full-text search needs at least one column")
    terms = query.split()
    if not terms:
        raise InputValidationError("search query must not be blank")
    if dialect == "mysql":
        return mysql.match(*columns, against=query.strip()).in_natural_language_mode()
    return and_(
        *(
            or_(
                *(
                    func.lower(col).like(f"%{_escape_like(term.lower())}%", escape="\\")
                    for col in columns
                )
            )
            for term in terms
        )
    )


class AdvisoryLocks:
    """Named cross-process locks: MySQL GET_LOCK, or per-instance thread locks on SQLite."""

    def __init__(self, db: Database) -> None:
        """Bind to a database; SQLite locks live in this instance only."""
        _require_dialect(db.dialect_name)
        self._db = db
        self._guard = threading.Lock()
        self._local_locks: dict[str, threading.Lock] = {}

    @contextmanager
    def hold(self, name: str, *, timeout_seconds: float) -> Iterator[None]:
        """Hold the named lock for the block; raise IngestionLockedError when it is taken."""
        if timeout_seconds < 0:
            raise InputValidationError("timeout must be >= 0", details={"timeout": timeout_seconds})
        if self._db.dialect_name == "mysql":
            with self._hold_mysql(name, timeout_seconds):
                yield
        else:
            with self._hold_local(name, timeout_seconds):
                yield

    def _local_lock(self, name: str) -> threading.Lock:
        """Return (creating once) the thread lock for a name."""
        with self._guard:
            lock = self._local_locks.get(name)
            if lock is None:
                lock = self._local_locks[name] = threading.Lock()
            return lock

    @contextmanager
    def _hold_local(self, name: str, timeout_seconds: float) -> Iterator[None]:
        """Acquire an in-process named lock with a timeout."""
        lock = self._local_lock(name)
        acquired = (
            lock.acquire(timeout=timeout_seconds) if timeout_seconds > 0 else lock.acquire(False)
        )
        if not acquired:
            raise IngestionLockedError(
                "lock is held by another worker", details={"lock": name, "timeout": timeout_seconds}
            )
        _logger.debug("advisory lock acquired", extra=kv(lock=name, backend="thread"))
        try:
            yield
        finally:
            lock.release()

    @staticmethod
    def _mysql_name(name: str) -> str:
        """Return a MySQL-safe lock name (hashed when longer than 64 characters)."""
        return (
            name if len(name) <= _MYSQL_LOCK_NAME_MAX else sha256_hex(name)[:_MYSQL_LOCK_NAME_MAX]
        )

    @contextmanager
    def _hold_mysql(self, name: str, timeout_seconds: float) -> Iterator[None]:
        """Acquire GET_LOCK on a dedicated connection held for the whole block."""
        lock_name = self._mysql_name(name)
        try:
            conn = self._db.engine.connect()
        except SQLAlchemyError as exc:
            raise DatabaseError(
                "cannot open lock connection", details=db_error_details(exc)
            ) from exc
        try:
            try:
                got = conn.execute(
                    text("SELECT GET_LOCK(:name, :timeout)"),
                    {"name": lock_name, "timeout": timeout_seconds},
                ).scalar()
            except SQLAlchemyError as exc:
                raise DatabaseError("GET_LOCK failed", details=db_error_details(exc)) from exc
            if got != 1:
                raise IngestionLockedError(
                    "lock is held by another process",
                    details={"lock": name, "timeout": timeout_seconds},
                )
            _logger.debug("advisory lock acquired", extra=kv(lock=name, backend="mysql"))
            try:
                yield
            finally:
                try:
                    conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})
                except SQLAlchemyError:
                    _logger.warning(
                        "RELEASE_LOCK failed; lock is freed when the connection closes",
                        exc_info=True,
                        extra=kv(lock=name),
                    )
                    conn.invalidate()
        finally:
            conn.close()
