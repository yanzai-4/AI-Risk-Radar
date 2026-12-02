"""Engine construction, transactional sessions and schema creation."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy import URL, Engine, create_engine, event, inspect, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateColumn

from risk_radar.core.config import MySQLSettings
from risk_radar.core.errors import ConflictError, DatabaseError, RiskRadarError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.base import Base

_logger = get_logger(__name__)

SessionHook = Callable[[sessionmaker[Session]], None]


def mysql_url(settings: MySQLSettings) -> URL | str:
    """Build the SQLAlchemy URL from settings (an explicit `url` override wins)."""
    if settings.url:
        return settings.url
    return URL.create(
        "mysql+pymysql",
        username=settings.user,
        password=settings.password.get_secret_value(),
        host=settings.host,
        port=settings.port,
        database=settings.database,
        query={"charset": "utf8mb4"},
    )


def _enable_sqlite_foreign_keys(engine: Engine) -> None:
    """Turn on SQLite foreign-key enforcement for every new connection."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
        """Execute PRAGMA foreign_keys=ON on connect."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def db_error_details(exc: BaseException) -> dict[str, object]:
    """Return safe error details: exception type and driver error code, never SQL or values."""
    orig = getattr(exc, "orig", None) or exc
    args = getattr(orig, "args", ())
    code = args[0] if args and isinstance(args[0], int) else None
    return {"error_type": type(orig).__name__, "code": code}


class Database:
    """Owns the engine and session factory; hands out one session per unit of work."""

    def __init__(self, engine: Engine, *, session_hooks: tuple[SessionHook, ...] = ()) -> None:
        """Wrap an engine; `session_hooks` may register ORM event listeners (e.g. auditing)."""
        self._engine = engine
        self._session_factory = sessionmaker(bind=engine, expire_on_commit=False)
        for hook in session_hooks:
            hook(self._session_factory)

    @classmethod
    def from_settings(
        cls, settings: MySQLSettings, *, session_hooks: tuple[SessionHook, ...] = ()
    ) -> Database:
        """Create a pooled MySQL (or overridden) database with timeouts and pre-ping."""
        url = mysql_url(settings)
        if str(url).startswith("sqlite"):
            return cls.sqlite(str(url), session_hooks=session_hooks)
        engine = create_engine(
            url,
            pool_size=settings.pool_size,
            max_overflow=settings.max_overflow,
            pool_recycle=settings.pool_recycle_seconds,
            pool_timeout=settings.pool_timeout_seconds,
            pool_pre_ping=True,
            echo=settings.echo_sql,
            hide_parameters=True,
            connect_args={
                "connect_timeout": settings.connect_timeout_seconds,
                "read_timeout": settings.read_timeout_seconds,
                "write_timeout": settings.write_timeout_seconds,
            },
        )
        return cls(engine, session_hooks=session_hooks)

    @classmethod
    def sqlite(
        cls, url: str = "sqlite://", *, session_hooks: tuple[SessionHook, ...] = ()
    ) -> Database:
        """Create a SQLite database (in-memory by default) shared safely across threads."""
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool if url in ("sqlite://", "sqlite:///:memory:") else None,
            hide_parameters=True,
        )
        _enable_sqlite_foreign_keys(engine)
        return cls(engine, session_hooks=session_hooks)

    @property
    def engine(self) -> Engine:
        """Return the underlying SQLAlchemy engine."""
        return self._engine

    @property
    def dialect_name(self) -> str:
        """Return the dialect name ('mysql' or 'sqlite')."""
        return self._engine.dialect.name

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Yield a session that commits on success and rolls back on any exception."""
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except StaleDataError as exc:
            session.rollback()
            raise ConflictError(
                "row was modified concurrently; reload and retry",
                details={"error_type": type(exc).__name__},
            ) from exc
        except RiskRadarError:
            session.rollback()
            raise
        except OperationalError as exc:
            session.rollback()
            _logger.warning("database operation failed", extra=kv(**db_error_details(exc)))
            raise DatabaseError("database operation failed", details=db_error_details(exc)) from exc
        except SQLAlchemyError as exc:
            session.rollback()
            raise DatabaseError(
                "database error", details=db_error_details(exc), retryable=False
            ) from exc
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    def create_schema(self) -> None:
        """Create missing tables/indexes and add missing nullable columns (idempotent)."""
        try:
            Base.metadata.create_all(self._engine, checkfirst=True)
            added = self._add_missing_columns()
        except SQLAlchemyError as exc:
            raise DatabaseError("schema creation failed", details=db_error_details(exc)) from exc
        _logger.info(
            "database schema ensured",
            extra=kv(
                dialect=self.dialect_name, tables=len(Base.metadata.tables), columns_added=added
            ),
        )

    def _add_missing_columns(self) -> list[str]:
        """Add nullable model columns that existing tables lack (additive upgrades only)."""
        added: list[str] = []
        with self._engine.begin() as conn:
            inspector = inspect(conn)
            for table in Base.metadata.sorted_tables:
                present = {c["name"] for c in inspector.get_columns(table.name)}
                for column in table.columns:
                    if column.name in present or not column.nullable:
                        continue
                    ddl = CreateColumn(column).compile(dialect=conn.dialect)
                    conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {ddl}"))
                    added.append(f"{table.name}.{column.name}")
                    _logger.warning(
                        "schema upgraded: column added",
                        extra=kv(table=table.name, column=column.name),
                    )
        return added

    def ping(self) -> None:
        """Run `SELECT 1`; raise DatabaseError when the database is unreachable."""
        try:
            with self._engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise DatabaseError("database unreachable", details=db_error_details(exc)) from exc

    def dispose(self) -> None:
        """Close every pooled connection."""
        self._engine.dispose()
