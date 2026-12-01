"""Integration fixtures: isolated test resources on the docker services; skip when unreachable.

Start services with `docker compose --profile test up -d`. Tests never touch application data:
MySQL tests use the `risk_radar_test` database, Neo4j tests use the `neo4j-test` container
(port 7688), Qdrant tests use uniquely named throw-away collections.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import pytest
from dotenv import dotenv_values
from pydantic import SecretStr

from risk_radar.core.config import MySQLSettings, Neo4jSettings, QdrantSettings, Settings
from risk_radar.core.errors import DatabaseError
from risk_radar.db.base import Base
from risk_radar.db.session import Database

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _env(key: str, default: str) -> str:
    """Read a test-only variable from `.env` (falls back to a default)."""
    values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
    return values.get(key) or default


def _reachable(host: str, port: int) -> bool:
    """Return True when a TCP connection to host:port succeeds within one second."""
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


@pytest.fixture(scope="session")
def real_settings() -> Settings:
    """Load application settings from `.env` like the application does."""
    return Settings()


@pytest.fixture(scope="session")
def mysql_test_settings(real_settings: Settings) -> MySQLSettings:
    """Return MySQL settings pointing at the dedicated test database."""
    return real_settings.mysql.model_copy(
        update={"database": _env("RR_MYSQL_TEST_DATABASE", "risk_radar_test")}
    )


@pytest.fixture(scope="session")
def mysql_db(mysql_test_settings: MySQLSettings) -> Iterator[Database]:
    """Return the MySQL test database with a freshly created schema, or skip."""
    db = Database.from_settings(mysql_test_settings)
    try:
        db.ping()
    except DatabaseError as exc:
        pytest.skip(f"MySQL unreachable: {exc}")
    Base.metadata.drop_all(db.engine)
    db.create_schema()
    yield db
    db.dispose()


@pytest.fixture(scope="session")
def neo4j_test_settings(real_settings: Settings) -> Neo4jSettings:
    """Return settings for the throw-away neo4j-test container, or skip if it is down."""
    uri = _env("RR_NEO4J_TEST_URI", "bolt://127.0.0.1:7688")
    parsed = urlparse(uri)
    if not _reachable(parsed.hostname or "127.0.0.1", parsed.port or 7688):
        pytest.skip("neo4j-test unreachable (docker compose --profile test up -d)")
    return real_settings.neo4j.model_copy(
        update={
            "uri": uri,
            "user": "neo4j",
            "password": SecretStr(_env("RR_NEO4J_TEST_PASSWORD", "risk-radar-test")),
        }
    )


@pytest.fixture(scope="session")
def qdrant_test_settings(real_settings: Settings) -> QdrantSettings:
    """Return Qdrant server settings, or skip when the server is down."""
    parsed = urlparse(real_settings.qdrant.url)
    if not _reachable(parsed.hostname or "127.0.0.1", parsed.port or 6333):
        pytest.skip("Qdrant unreachable")
    return real_settings.qdrant
