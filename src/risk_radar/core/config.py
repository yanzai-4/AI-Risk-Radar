"""Typed, immutable application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = ".env"


def _settings_config(prefix: str) -> SettingsConfigDict:
    """Build the shared settings config for one environment-variable prefix."""
    return SettingsConfigDict(
        env_prefix=prefix,
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        validate_by_name=True,
        validate_by_alias=True,
    )


class MySQLSettings(BaseSettings):
    """Connection, pool and timeout settings for the MySQL system of record."""

    model_config = _settings_config("RR_MYSQL_")

    host: str = "127.0.0.1"
    port: int = Field(default=3316, ge=1, le=65535)
    database: str = "risk_radar"
    user: str = "risk_radar"
    password: SecretStr = SecretStr("")
    url: str | None = None
    pool_size: int = Field(default=10, ge=1)
    max_overflow: int = Field(default=30, ge=0)
    pool_recycle_seconds: int = Field(default=1800, ge=60)
    pool_timeout_seconds: int = Field(default=10, ge=1)
    connect_timeout_seconds: int = Field(default=5, ge=1)
    read_timeout_seconds: int = Field(default=30, ge=1)
    write_timeout_seconds: int = Field(default=30, ge=1)
    echo_sql: bool = False


class QdrantSettings(BaseSettings):
    """Connection settings for the Qdrant vector store."""

    model_config = _settings_config("RR_QDRANT_")

    url: str = "http://127.0.0.1:6333"
    location: str | None = None
    api_key: SecretStr | None = None
    timeout_seconds: int = Field(default=10, ge=1)
    collection_prefix: str = "incidents"
    upsert_batch_size: int = Field(default=256, ge=1, le=4096)


class Neo4jSettings(BaseSettings):
    """Connection and batching settings for the Neo4j knowledge graph."""

    model_config = _settings_config("RR_NEO4J_")

    uri: str = "bolt://127.0.0.1:7687"
    user: str = "neo4j"
    password: SecretStr = SecretStr("")
    database: str = "neo4j"
    connection_timeout_seconds: float = Field(default=5.0, gt=0)
    transaction_timeout_seconds: float = Field(default=15.0, gt=0)
    max_transaction_retry_seconds: float = Field(default=15.0, gt=0)
    batch_size: int = Field(default=1000, ge=1, le=10000)


class OpenAISettings(BaseSettings):
    """Fixed LLM configuration; the API key is read from `OPENAI_API_KEY` only."""

    model_config = _settings_config("RR_OPENAI_")

    api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("OPENAI_API_KEY", "api_key")
    )
    model: str = "gpt-6.2-sol"
    reasoning_effort: Literal["minimal", "low", "medium", "high"] = "low"
    timeout_seconds: float = Field(default=60.0, gt=0)
    transport_retries: int = Field(default=3, ge=0, le=10)
    format_retries: int = Field(default=3, ge=0, le=10)
    max_concurrency: int = Field(default=4, ge=1, le=64)
    breaker_failure_threshold: int = Field(default=5, ge=1)
    breaker_reset_seconds: float = Field(default=30.0, gt=0)
    max_output_tokens: int = Field(default=2000, ge=64)
    prompt_version: str = "v1"

    @field_validator("api_key")
    @classmethod
    def _blank_key_is_none(cls, value: SecretStr | None) -> SecretStr | None:
        """Treat an empty or whitespace key as "not configured"."""
        if value is None or not value.get_secret_value().strip():
            return None
        return value

    @property
    def enabled(self) -> bool:
        """Return True when an API key is configured."""
        return self.api_key is not None


class EmbeddingSettings(BaseSettings):
    """Local embedding model configuration."""

    model_config = _settings_config("RR_EMBEDDING_")

    backend: Literal["fastembed", "hashing"] = "fastembed"
    model_name: str = "BAAI/bge-small-en-v1.5"
    dimension: int = Field(default=384, ge=8)
    batch_size: int = Field(default=64, ge=1, le=1024)
    #: Documents handed to the embedder per indexing call; larger chunks let length-sorted
    #: batching group similar lengths (the model still runs in `batch_size` mini-batches).
    index_chunk_size: int = Field(default=1024, ge=1, le=10_000)
    cache_dir: Path = Path("data/models/fastembed")


class CacheSettings(BaseSettings):
    """In-process cache sizing and time-to-live defaults."""

    model_config = _settings_config("RR_CACHE_")

    capacity: int = Field(default=20_000, ge=1)
    default_ttl_seconds: int = Field(default=600, ge=1)
    llm_ttl_seconds: int = Field(default=86_400, ge=1)
    analytics_ttl_seconds: int = Field(default=900, ge=1)
    lock_timeout_seconds: float = Field(default=120.0, gt=0)


class SnapshotSettings(BaseSettings):
    """Which AIID snapshot to ingest and how to download it."""

    model_config = _settings_config("RR_SNAPSHOT_")

    id: str = Field(default="20261123100712", pattern=r"^\d{14}$")
    page_url: str = "https://incidentdatabase.ai/research/snapshots/"
    archive_base_url: str = "https://pub-72b2b2fc36ec423189843747af98f80e.r2.dev"
    download_timeout_seconds: float = Field(default=120.0, gt=0)
    download_retries: int = Field(default=3, ge=0, le=10)


class MitigationSettings(BaseSettings):
    """Pinned MIT AI Risk Mitigation Repository workbook (CC BY 4.0) and its search collection."""

    model_config = _settings_config("RR_MITIGATION_")

    workbook_url: str = (
        "https://cdn.prod.website-files.com/669550d38372f33552d2516e/"
        "6aed9fb2b598172f682e004d_AI-Risk-Mitigation-Repository.xlsx"
    )
    data_version: str = "2026-10-08"
    sha256: str = Field(
        default="6185b0edb0d60451040728d825241f4825a4fbc0e46fd7853e46dc72bfbb170f",
        pattern=r"^[0-9a-f]{64}$",
    )
    download_timeout_seconds: float = Field(default=60.0, gt=0)
    download_retries: int = Field(default=3, ge=0, le=10)
    collection_prefix: str = "mitigations"
    per_domain: int = Field(default=5, ge=1, le=20)


class PathSettings(BaseSettings):
    """Filesystem locations for data, model artifacts and logs."""

    model_config = _settings_config("RR_PATH_")

    data_dir: Path = Path("data")
    artifacts_dir: Path = Path("artifacts")
    logs_dir: Path = Path("logs")

    @property
    def raw_dir(self) -> Path:
        """Return the directory holding downloaded snapshot archives and CSVs."""
        return self.data_dir / "raw"

    @property
    def models_dir(self) -> Path:
        """Return the directory holding trained model artifacts."""
        return self.artifacts_dir / "models"


class LogSettings(BaseSettings):
    """Logging levels, file rotation and output format."""

    model_config = _settings_config("RR_LOG_")

    level: str = "INFO"
    file_level: str = "DEBUG"
    to_files: bool = True
    max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    backup_count: int = Field(default=5, ge=1)

    @field_validator("level", "file_level")
    @classmethod
    def _valid_level(cls, value: str) -> str:
        """Normalise and validate a logging level name."""
        upper = value.upper()
        if upper not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"invalid log level: {value!r}")
        return upper


class ApiSettings(BaseSettings):
    """HTTP server binding and request limits."""

    model_config = _settings_config("RR_API_")

    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    max_page_size: int = Field(default=100, ge=1)
    max_k: int = Field(default=50, ge=1)
    max_text_chars: int = Field(default=4000, ge=100)
    cors_origins: tuple[str, ...] = (
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
    )
    #: Optional regex for extra allowed origins (e.g. Amplify branch domains), matched in full.
    cors_origin_regex: str | None = None
    #: Host-header allow-list (TrustedHostMiddleware); empty disables the check.
    allowed_hosts: tuple[str, ...] = ()


class AiLimitSettings(BaseSettings):
    """Public-traffic limits on LLM use; over a limit requests fall back to the offline path."""

    model_config = _settings_config("RR_AI_LIMIT_")

    assessments_per_hour: int = Field(default=10, ge=0)
    chat_messages_per_hour: int = Field(default=30, ge=0)
    llm_calls_per_day: int = Field(default=500, ge=0)
    window_seconds: int = Field(default=3600, ge=1)


class AgentSettings(BaseSettings):
    """Chat agent execution limits."""

    model_config = _settings_config("RR_AGENT_")

    tool_timeout_seconds: float = Field(default=15.0, gt=0)
    max_actions: int = Field(default=3, ge=1, le=10)
    history_turns: int = Field(default=6, ge=0, le=50)
    max_workers: int = Field(default=8, ge=1, le=64)


class Settings(BaseSettings):
    """Root settings object grouping every subsystem's configuration."""

    model_config = _settings_config("RR_")

    env: Literal["dev", "test", "prod"] = "dev"
    mysql: MySQLSettings = Field(default_factory=MySQLSettings)
    qdrant: QdrantSettings = Field(default_factory=QdrantSettings)
    neo4j: Neo4jSettings = Field(default_factory=Neo4jSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    snapshot: SnapshotSettings = Field(default_factory=SnapshotSettings)
    mitigation: MitigationSettings = Field(default_factory=MitigationSettings)
    paths: PathSettings = Field(default_factory=PathSettings)
    log: LogSettings = Field(default_factory=LogSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
    agent: AgentSettings = Field(default_factory=AgentSettings)
    ai_limit: AiLimitSettings = Field(default_factory=AiLimitSettings)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, loaded once from the environment and `.env`."""
    return Settings()
