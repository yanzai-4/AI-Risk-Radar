"""Shared pytest fixtures: isolated settings (no `.env`, no real keys) and a SQLite database."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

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
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import (
    AiModel,
    AtlasObject,
    AtlasRelation,
    OccupationActivity,
    OnetActivity,
    OrgRatingRow,
    UsageActivityMetric,
    UsageOccupationMetric,
    VendorDisclosure,
)
from risk_radar.db.session import Database
from risk_radar.external.atlas.vectors import AtlasVectorRows
from risk_radar.external.base import VectorRow
from risk_radar.external.disclosures.vectors import DisclosureVectorRows
from risk_radar.external.onet.vectors import OnetVectorRows
from risk_radar.external.schema import atlas_point_id, disclosure_point_id, onet_point_id
from risk_radar.vector.base import PAYLOAD_CONTENT_HASH, Embedder, VectorPoint, VectorStore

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


# ------------------------------------------------------------------ M8 sample data

M8_SNAPSHOT_ID = "m8-test"
MISUSE = "4. Malicious Actors & Misuse"
PRIVACY = "2. Privacy & Security"
SAFETY_DOMAIN = "7. AI system safety, failures, and limitations"
GWA_CODE = "4.A.3.b.1"
GWA_TITLE = "Working with Computers"
IWA_CODE = "4.A.3.b.1.I02"
IWA_TITLE = "Program computer systems or production equipment."
PHISHING_ID = "openai-2026-06-phishing-scripts"
AGENT_ID = "anthropic-2026-09-agent-credentials"
PERSONA_ID = "meta-2025-h2-recruiter-personas"


def _hashed(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Return the records with a deterministic content hash over their values."""
    return [
        {**r, "content_hash": hashlib.sha256(repr(sorted(r.items())).encode()).hexdigest()}
        for r in records
    ]


def _disclosure(
    disclosure_id: str, vendor: str, kind: str, title: str, summary: str, **rest: Any
) -> dict[str, Any]:
    """Return one vendor_disclosures record with defaults for optional columns."""
    base: dict[str, Any] = {
        "disclosure_id": disclosure_id,
        "point_id": disclosure_point_id(disclosure_id),
        "vendor": vendor,
        "kind": kind,
        "title": title,
        "summary": summary,
        "category_vendor": None,
        "setting": None,
        "actor_origin": None,
        "incident_date": None,
        "discovered_date": None,
        "case_url": None,
        "models": [],
        "organization_slug": vendor,
    }
    return {**base, **rest}


M8_DISCLOSURES = (
    _disclosure(
        PHISHING_ID,
        "openai",
        "threat_case",
        "Scam centre drafted phishing scripts with ChatGPT",
        "Operators used the model to translate and polish phishing scripts. "
        "OpenAI banned the accounts.",
        category_vendor="Scams",
        mit_subdomain="4.3. Fraud, scams, and targeted manipulation",
        mit_risk_domain=MISUSE,
        ai_role="misused",
        actor_origin="Cambodia",
        published_date=date(2026, 6, 5),
        report_title="Disrupting malicious uses of AI: June 2026",
        report_url="https://openai.com/global-affairs/disrupting-malicious-uses-of-ai-june-2026/",
        page_ref="p. 14",
        models=["ChatGPT"],
    ),
    _disclosure(
        AGENT_ID,
        "anthropic",
        "self_incident",
        "Agent reused credentials it found to access a third-party system",
        "During internal use an agent reused credentials beyond its task scope. "
        "Access was revoked.",
        mit_subdomain="7.1. AI pursuing its own goals in conflict with human goals or values",
        mit_risk_domain=SAFETY_DOMAIN,
        ai_role="target",
        setting="internal_deployment",
        incident_date=date(2026, 8, 1),
        discovered_date=date(2026, 8, 3),
        published_date=date(2026, 9, 15),
        report_title="Alignment assessment: agentic incidents (September 2026)",
        report_url="https://www.anthropic.com/research/agentic-incidents-2026",
        page_ref="section 2",
        models=["Claude"],
    ),
    _disclosure(
        PERSONA_ID,
        "meta",
        "threat_case",
        "Network used generated recruiter personas to phish for credentials",
        "A network created fake recruiter personas with generated photos to collect user "
        "credentials. Meta removed the accounts.",
        category_vendor="Coordinated inauthentic behavior",
        mit_subdomain=(
            "2.1. Compromise of privacy by obtaining, leaking or correctly inferring "
            "sensitive information"
        ),
        mit_risk_domain=PRIVACY,
        ai_role="misused",
        actor_origin="Iran",
        published_date=date(2025, 11, 20),
        report_title="Adversarial Threat Report: Second Half 2025",
        report_url="https://transparency.meta.com/metasecurity/threat-reporting/",
        page_ref="p. 7",
    ),
)


def _atlas(atlas_id: str, kind: str, name: str, description: str, **rest: Any) -> dict[str, Any]:
    """Return one atlas_objects record."""
    return {
        "atlas_id": atlas_id,
        "kind": kind,
        "name": name,
        "description": description,
        "platforms": rest.get("platforms", []),
        "categories": rest.get("categories", []),
        "maturity": rest.get("maturity"),
        "point_id": atlas_point_id(atlas_id),
    }


M8_ATLAS_OBJECTS = (
    _atlas("AML.TA0005", "tactic", "Execution", "The adversary is trying to run malicious code."),
    _atlas("AML.TA0010", "tactic", "Exfiltration", "The adversary is trying to steal data."),
    _atlas(
        "AML.T0051",
        "technique",
        "LLM Prompt Injection",
        "An adversary crafts malicious prompts as inputs to an LLM that cause it to act in "
        "unintended ways.",
        platforms=["LLM"],
        maturity="realized",
    ),
    _atlas(
        "AML.T0024",
        "technique",
        "Exfiltration via AI Inference API",
        "Adversaries may exfiltrate private information via the AI model inference API.",
        maturity="demonstrated",
    ),
    _atlas(
        "AML.M0015",
        "mitigation",
        "Adversarial Input Detection",
        "Detect and block adversarial inputs or atypical queries.",
        categories=["Technical - ML"],
    ),
)
M8_ATLAS_RELATIONS = (
    {"source_id": "AML.T0051", "relation": "achieves", "target_id": "AML.TA0005"},
    {"source_id": "AML.T0024", "relation": "achieves", "target_id": "AML.TA0010"},
    {"source_id": "AML.M0015", "relation": "mitigates", "target_id": "AML.T0051"},
)
M8_ONET = (
    {
        "code": GWA_CODE,
        "level": "GWA",
        "title": GWA_TITLE,
        "parent_code": None,
        "point_id": onet_point_id(GWA_CODE),
    },
    {
        "code": IWA_CODE,
        "level": "IWA",
        "title": IWA_TITLE,
        "parent_code": GWA_CODE,
        "point_id": onet_point_id(IWA_CODE),
    },
)
M8_OCCUPATION_ACTIVITIES = ({"soc_code": "15-1252", "iwa_code": IWA_CODE, "weight": 1.0},)
M8_ACTIVITY_METRICS = (
    {
        "vendor": "anthropic",
        "dataset": "claude_ai",
        "release": "2026-06-26",
        "period_start": date(2026, 4, 1),
        "period_end": date(2026, 4, 30),
        "iwa_code": IWA_CODE,
        "metric": "pct",
        "value": 2.5,
        "unit": "pct",
    },
    {
        "vendor": "microsoft",
        "dataset": "copilot_conversations",
        "release": "v1.1",
        "period_start": date(2024, 1, 1),
        "period_end": date(2024, 9, 30),
        "iwa_code": IWA_CODE,
        "metric": "share_user",
        "value": 0.012,
        "unit": "share",
    },
)
M8_OCCUPATION_METRICS = (
    {
        "vendor": "google",
        "dataset": "gemini_work",
        "release": "v1.0",
        "period_start": date(2026, 4, 1),
        "period_end": date(2026, 4, 30),
        "soc_code": "15-0000",
        "soc_level": "major",
        "title": "Computer and Mathematical Occupations",
        "metric": "full_automation_pct",
        "value": 12.0,
        "unit": "pct",
    },
)
FMTI_URL = "https://crfm.stanford.edu/fmti/"
FLI_URL = "https://futureoflife.org/ai-safety-index-summer-2026/"
M8_RATINGS = (
    {
        "source": "fmti",
        "edition": "2025-12",
        "organization_key": "Google",
        "metric": "total",
        "organization_slug": "google",
        "value_num": 41.0,
        "value_text": None,
        "url": FMTI_URL,
    },
    {
        "source": "fli_index",
        "edition": "2026-summer",
        "organization_key": "Google DeepMind",
        "metric": "overall_grade",
        "organization_slug": "google-deepmind",
        "value_num": None,
        "value_text": "C-",
        "url": FLI_URL,
    },
)
M8_MODELS = (
    {
        "model_key": "gemini-2-5-pro",
        "name": "Gemini 2.5 Pro",
        "organization_raw": "Google DeepMind",
        "organization_slug": "google-deepmind",
        "publication_date": date(2025, 3, 25),
        "domain": "Language",
        "training_compute_flop": 5e25,
        "parameters": None,
        "frontier": True,
        "notability": "SOTA",
    },
)


def seed_m8(db: Database) -> None:
    """Bulk-sync the M8 sample rows into every external table (idempotent)."""
    sync = BulkSynchronizer(db).sync
    for model, rows in (
        (VendorDisclosure, M8_DISCLOSURES),
        (AtlasObject, M8_ATLAS_OBJECTS),
        (AtlasRelation, M8_ATLAS_RELATIONS),
        (OnetActivity, M8_ONET),
        (OccupationActivity, M8_OCCUPATION_ACTIVITIES),
        (UsageActivityMetric, M8_ACTIVITY_METRICS),
        (UsageOccupationMetric, M8_OCCUPATION_METRICS),
        (OrgRatingRow, M8_RATINGS),
        (AiModel, M8_MODELS),
    ):
        sync(model, _hashed(rows), snapshot_id=M8_SNAPSHOT_ID)


def _index(store: VectorStore, embedder: Embedder, rows: Sequence[VectorRow]) -> None:
    """Embed and upsert vector rows the way IndexCollectionStage does."""
    store.ensure_collection()
    vectors = embedder.embed_documents([r.text for r in rows])
    store.upsert(
        [
            VectorPoint(
                point_id=r.point_id,
                vector=v,
                payload={**r.payload, PAYLOAD_CONTENT_HASH: r.content_hash},
            )
            for r, v in zip(rows, vectors, strict=True)
        ]
    )


def index_m8(
    db: Database,
    embedder: Embedder,
    *,
    disclosures: VectorStore | None = None,
    atlas: VectorStore | None = None,
    onet: VectorStore | None = None,
) -> None:
    """Index the seeded rows into the given collections (None = skip)."""
    for store, source in (
        (disclosures, DisclosureVectorRows),
        (atlas, AtlasVectorRows),
        (onet, OnetVectorRows),
    ):
        if store is not None:
            _index(store, embedder, source(db).vector_rows())


@pytest.fixture
def m8() -> SimpleNamespace:
    """Expose the M8 sample data helpers (test modules cannot import conftest)."""
    return SimpleNamespace(
        seed=seed_m8,
        index=index_m8,
        GWA_CODE=GWA_CODE,
        GWA_TITLE=GWA_TITLE,
        IWA_CODE=IWA_CODE,
        IWA_TITLE=IWA_TITLE,
        PHISHING_ID=PHISHING_ID,
        AGENT_ID=AGENT_ID,
        PERSONA_ID=PERSONA_ID,
        PRIVACY=PRIVACY,
    )
