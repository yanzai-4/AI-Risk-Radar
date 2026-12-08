"""Typed, immutable application settings loaded from environment variables and `.env`."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, SecretStr, field_validator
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


class PinnedFileSettings(BaseModel):
    """URL, local file name, version and expected SHA-256 of one external file (None = snapshot)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    url: str = Field(pattern=r"^https://")
    filename: str = Field(pattern=r"^[A-Za-z0-9._-]+$")
    version: str = Field(min_length=1)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


_GITHUB_RAW = "https://raw.githubusercontent.com"
_AIID_REPO = (
    f"{_GITHUB_RAW}/responsible-ai-collaborative/aiid/a4ab271b87b60f82399727ae188aab334f3c9baf"
)
_FMTI = f"{_GITHUB_RAW}/stanford-crfm/fmti/f4500c5f4763966fddf71c468a148533a1236290"
_MS_WWAI = f"{_GITHUB_RAW}/microsoft/working-with-ai/v1.1"
_MS_DIFFUSION = (
    f"{_GITHUB_RAW}/microsoft/ai-diffusion-report/507c31611c2af77abf44de43036f3ea1d599c248"
)
_HF_AEI = (
    "https://huggingface.co/datasets/Anthropic/EconomicIndex/resolve/"
    "4e5f69fab13a9c3f7d0dcc31a6f893a9818738f6"
)


def _pin(
    source_id: str, url: str, filename: str, version: str, sha256: str | None
) -> PinnedFileSettings:
    """Shorthand constructor for one pinned file."""
    return PinnedFileSettings(
        source_id=source_id, url=url, filename=filename, version=version, sha256=sha256
    )


class ExternalSourcesSettings(BaseSettings):
    """Pinned external files (M8), their search collections and match thresholds."""

    model_config = _settings_config("RR_EXTERNAL_")

    download_timeout_seconds: float = Field(default=300.0, gt=0)
    download_retries: int = Field(default=3, ge=0, le=10)
    onet_collection_prefix: str = "onet"
    atlas_collection_prefix: str = "atlas"
    disclosure_collection_prefix: str = "disclosures"
    #: Match thresholds, calibrated with bge-small: work activities via
    #: tools/calibrate_work_activities.py, disclosures / ATLAS via tools/calibrate_vendor_matches.py
    #: (smallest threshold with no unrelated-text hit, plus 0.01).
    work_activity_top_k: int = Field(default=5, ge=1, le=20)
    work_activity_min_score: float = Field(default=0.65, ge=0.0, le=1.0)
    disclosure_top_k: int = Field(default=5, ge=1, le=20)
    disclosure_min_score: float = Field(default=0.66, ge=0.0, le=1.0)
    atlas_top_k: int = Field(default=5, ge=1, le=20)
    atlas_min_score: float = Field(default=0.65, ge=0.0, le=1.0)

    aiid_oecd: PinnedFileSettings = _pin(
        "aiid_oecd",
        f"{_AIID_REPO}/site/gatsby-site/migrations/data/oecd_relationships_2026_07_30.json",
        "oecd_relationships_2026_07_30.json",
        "2026-07-30",
        "22a37f2b38a02fc4b4cce2908340d744ef6bbc1882d2799847f3f3bc69f26d55",
    )
    mit_tracker: PinnedFileSettings = _pin(
        "mit_tracker",
        "https://airi-echarts-visualizations.vercel.app/api/data/incidents"
        "?src=incidents-arcola&chartType=incident-list",
        "mit_tracker_incident_list.json",
        "snapshot",
        None,
    )
    charlotin: PinnedFileSettings = _pin(
        "charlotin",
        "https://www.damiencharlotin.com/hallucinations/hallucinations/download.csv",
        "charlotin_hallucinations.csv",
        "snapshot",
        None,
    )
    fmti_2025_12: PinnedFileSettings = _pin(
        "fmti",
        f"{_FMTI}/Dec2025/Dec2025_scores.csv",
        "fmti_Dec2025_scores.csv",
        "2025-12",
        "6322c32e100397e9ccf572321d4138ad569e98f2d1517a4af5335973ea3c0094",
    )
    fmti_2025_12_indicators: PinnedFileSettings = _pin(
        "fmti",
        f"{_FMTI}/Dec2025/Dec2025_indicators.csv",
        "fmti_Dec2025_indicators.csv",
        "2025-12",
        "ab3bbdebf09f5d015909145272553bcd41b86a0129c73c4aef4722f325577c08",
    )
    fmti_2024_05: PinnedFileSettings = _pin(
        "fmti",
        f"{_FMTI}/May2024/May2024_scores.csv",
        "fmti_May2024_scores.csv",
        "2024-05",
        "4e8e2d593d350d660608fab14c3702dcc692daed03d192e0c0aac8db6105f237",
    )
    fmti_2023_10: PinnedFileSettings = _pin(
        "fmti",
        f"{_FMTI}/October2023/October2023_scores.csv",
        "fmti_October2023_scores.csv",
        "2023-10",
        "f608abc65433fb4277825cb84c408ac5ec49bf36e4c7dbdd6d8d33eee00daa4f",
    )
    epoch_notable: PinnedFileSettings = _pin(
        "epoch",
        "https://epoch.ai/data/notable_ai_models.csv",
        "epoch_notable_ai_models.csv",
        "snapshot",
        None,
    )
    mitre_atlas: PinnedFileSettings = _pin(
        "mitre_atlas",
        f"{_GITHUB_RAW}/mitre-atlas/atlas-data/v2026.09/dist/v6/ATLAS-2026.09.yaml",
        "ATLAS-2026.09.yaml",
        "2026.09",
        "935efa93e28294432d3e2f537eb94991ef8d1f8c58341cd360ea3321ddb66688",
    )
    natural_earth: PinnedFileSettings = _pin(
        "natural_earth",
        f"{_GITHUB_RAW}/nvkelso/natural-earth-vector/v5.1.1/geojson/ne_50m_admin_0_map_units.geojson",
        "ne_50m_admin_0_map_units.geojson",
        "5.1.1",
        "b8d421aca6e9e08e8cdf09cc26af111cc3e0deba4fe915611d58ade71e8a4db0",
    )
    onet: PinnedFileSettings = _pin(
        "onet",
        "https://www.onetcenter.org/dl_files/database/db_30_2_text.zip",
        "onet_db_30_2_text.zip",
        "30.2",
        "b5479271931796b838f7173dc0f673a9ec961b7833ac87168fd11e92e7453741",
    )
    ms_wwai_iwa: PinnedFileSettings = _pin(
        "ms_working_with_ai",
        f"{_MS_WWAI}/iwa_metrics.csv",
        "ms_wwai_iwa_metrics.csv",
        "v1.1",
        "524f718dba31c987f0d04b55d81fac84f95533a143dfb780e04e63fb831abcf2",
    )
    ms_wwai_soc: PinnedFileSettings = _pin(
        "ms_working_with_ai",
        f"{_MS_WWAI}/soc_metrics.csv",
        "ms_wwai_soc_metrics.csv",
        "v1.1",
        "c452eb71acf0cca7cfd236025a124802d148fed6c31f5e1baa342dd7d1babbfa",
    )
    ms_wwai_applicability: PinnedFileSettings = _pin(
        "ms_working_with_ai",
        f"{_MS_WWAI}/ai_applicability_scores.csv",
        "ms_wwai_ai_applicability_scores.csv",
        "v1.1",
        "204c7e6a5ec704156212f88a6282dba7508c8b90e5df7c0d590088b2b44aa7d2",
    )
    ms_wwai_soc_to_iwas: PinnedFileSettings = _pin(
        "ms_working_with_ai",
        f"{_MS_WWAI}/soc_to_iwas.csv",
        "ms_wwai_soc_to_iwas.csv",
        "v1.1",
        "6b4fb16f36f099bbb4dd3ffb99659bbbf791389ceab4d6b23399c7a263f77246",
    )
    ms_wwai_soc_iwa_weights: PinnedFileSettings = _pin(
        "ms_working_with_ai",
        f"{_MS_WWAI}/soc_iwa_weights.csv",
        "ms_wwai_soc_iwa_weights.csv",
        "v1.1",
        "f6467d16e4af622eca06ce07b3d9b12519998ca9504743e7f08c629592771891",
    )
    ms_diffusion: PinnedFileSettings = _pin(
        "ms_ai_diffusion",
        f"{_MS_DIFFUSION}/data/AI_Diffusion_Q22026_Update.csv",
        "ms_ai_diffusion_q2_2026.csv",
        "2026-Q2",
        "4a076d6aded6d8c9e60ddfff8a28476a72bb94e5293ae8feaa40c6bda06bd92a",
    )
    aei_v6_claude_ai: PinnedFileSettings = _pin(
        "anthropic_aei",
        f"{_HF_AEI}/release_2026_06_26/data/aei_claude_ai_2026-06-26.csv",
        "aei_v6_claude_ai_2026-06-26.csv",
        "2026-06-26",
        "f974b358bce0e5a8417510c61da4342234cd0de9d9d0b62acf4c6dbcf8ec7b68",
    )
    aei_v6_1p_api: PinnedFileSettings = _pin(
        "anthropic_aei",
        f"{_HF_AEI}/release_2026_06_26/data/aei_1p_api_2026-06-26.csv",
        "aei_v6_1p_api_2026-06-26.csv",
        "2026-06-26",
        "62197f003e001945ad130c2f26f5e07f3fda45ff41644df91444b04fd524a19f",
    )
    aei_v5_claude_ai: PinnedFileSettings = _pin(
        "anthropic_aei",
        f"{_HF_AEI}/release_2026_03_24/data/aei_raw_claude_ai_2026-02-05_to_2026-02-12.csv",
        "aei_v5_raw_claude_ai_2026-02-05_to_2026-02-12.csv",
        "2026-03-24",
        "69ebf6f9afc1e3be45caab172a84ae09e78bf41b97e1c310100d81c8a35a7433",
    )
    aei_v4_claude_ai: PinnedFileSettings = _pin(
        "anthropic_aei",
        f"{_HF_AEI}/release_2026_01_15/data/intermediate/"
        "aei_raw_claude_ai_2025-11-13_to_2025-11-20.csv",
        "aei_v4_raw_claude_ai_2025-11-13_to_2025-11-20.csv",
        "2026-01-15",
        "70dc16780061b84d3f34ddf7fe5c978d65c99a5ef58afd78f9315f886a6a5873",
    )
    oai_signals: PinnedFileSettings = _pin(
        "openai_signals",
        "https://cdn.openai.com/signals/data-download-csv.zip",
        "openai_signals_v3_0.zip",
        "v3.0",
        "04ab1a32e509aa75fd150f0d21c4d126305cc84018fc01a02a097088eaff6ef6",
    )
    oai_jobs: PinnedFileSettings = _pin(
        "openai_jobs",
        "https://cdn.openai.com/signals/ai-job-transition-framework-data-download.zip",
        "openai_ai_jobs_transition_2026_04.zip",
        "2026-04",
        "26916d75eb2c819d356fa01b507ce02eee85bfc825dcad71d13b1c8d65ab45c9",
    )
    google_atlas: PinnedFileSettings = _pin(
        "google_atlas",
        "https://ai.google/economy/atlas/embed-report-2026/atlas2026/data/atlas_v1_public_data.zip",
        "google_atlas_v1_public_data.zip",
        "v1.0",
        "e6f53da0c3ecab9fb0ee6084ae8d1927f7987e40a10331338005a1419bc2bf81",
    )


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
    external: ExternalSourcesSettings = Field(default_factory=ExternalSourcesSettings)
    paths: PathSettings = Field(default_factory=PathSettings)
    log: LogSettings = Field(default_factory=LogSettings)
    api: ApiSettings = Field(default_factory=ApiSettings)
    agent: AgentSettings = Field(default_factory=AgentSettings)
    ai_limit: AiLimitSettings = Field(default_factory=AiLimitSettings)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, loaded once from the environment and `.env`."""
    return Settings()
