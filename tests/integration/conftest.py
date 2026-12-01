"""Integration fixtures: real services from `.env`; tests skip when a service is unreachable."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from risk_radar.core.config import Settings
from risk_radar.core.errors import DatabaseError
from risk_radar.db.session import Database


@pytest.fixture(scope="session")
def real_settings() -> Settings:
    """Load settings from `.env` like the application does."""
    return Settings()


@pytest.fixture(scope="session")
def mysql_db(real_settings: Settings) -> Iterator[Database]:
    """Return the docker MySQL database with the schema ensured, or skip."""
    db = Database.from_settings(real_settings.mysql)
    try:
        db.ping()
    except DatabaseError as exc:
        pytest.skip(f"MySQL unreachable: {exc}")
    db.create_schema()
    yield db
    db.dispose()
