"""Shared pytest fixtures: isolated settings (no `.env`, no real keys) and a SQLite database."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from risk_radar.core.config import (
    AgentSettings,
    ApiSettings,
    CacheSettings,
    EmbeddingSettings,
    LogSettings,
    MySQLSettings,
    Neo4jSettings,
    OpenAISettings,
    PathSettings,
    QdrantSettings,
    Settings,
    SnapshotSettings,
)
from risk_radar.db.session import Database

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def make_settings(tmp_path: Path) -> Settings:
    """Build settings that ignore `.env` and the shell environment's secrets."""
    no_env = {"_env_file": None}
    return Settings(
        _env_file=None,
        env="test",
        mysql=MySQLSettings(**no_env, url="sqlite://"),
        qdrant=QdrantSettings(**no_env, location=":memory:"),
        neo4j=Neo4jSettings(**no_env),
        openai=OpenAISettings(**no_env, api_key=None),
        embedding=EmbeddingSettings(**no_env, backend="hashing", dimension=64),
        cache=CacheSettings(**no_env, capacity=1000),
        snapshot=SnapshotSettings(**no_env),
        paths=PathSettings(
            **no_env,
            data_dir=tmp_path / "data",
            artifacts_dir=tmp_path / "artifacts",
            logs_dir=tmp_path / "logs",
        ),
        log=LogSettings(**no_env, to_files=False),
        api=ApiSettings(**no_env),
        agent=AgentSettings(**no_env),
    )


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Return isolated test settings rooted in a temporary directory."""
    return make_settings(tmp_path)


@pytest.fixture
def sqlite_db() -> Iterator[Database]:
    """Return an in-memory SQLite database with the full schema created."""
    db = Database.sqlite()
    db.create_schema()
    yield db
    db.dispose()
