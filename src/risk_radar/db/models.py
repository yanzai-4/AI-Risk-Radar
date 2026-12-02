"""MySQL schema: every table, natural key, foreign key and index (shared contract)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from risk_radar.core.clock import utc_now
from risk_radar.db.base import AuditMixin, Base, IngestedMixin, SoftDeleteMixin
from risk_radar.db.types import BigIntPK, JsonDoc, LongText, SlugString, UTCDateTime

# --------------------------------------------------------------------------- lineage


class Snapshot(AuditMixin, Base):
    """A downloaded AIID snapshot archive and its verification data."""

    __tablename__ = "snapshots"
    __natural_key__ = ("snapshot_id",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    archive_url: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    extracted_files: Mapped[list[str] | None] = mapped_column(JsonDoc, nullable=True)


class IngestionRun(AuditMixin, Base):
    """One execution of one pipeline stage; drives idempotent skipping and traceability."""

    __tablename__ = "ingestion_runs"
    __natural_key__ = ("run_id",)
    __table_args__ = (
        Index("ix_ingestion_runs_stage_status_finished", "stage", "status", "finished_at"),
        Index("ix_ingestion_runs_stage_fingerprint", "stage", "input_fingerprint", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    pipeline_run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot_id: Mapped[str] = mapped_column(String(32), nullable=False)
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    stats: Mapped[dict[str, Any] | None] = mapped_column(JsonDoc, nullable=True)
    error: Mapped[dict[str, Any] | None] = mapped_column(JsonDoc, nullable=True)


class AuditLog(Base):
    """Append-only change history of every audited row (never updated or deleted)."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_entity", "entity_table", "entity_key", "id"),
        Index("ix_audit_log_run", "run_id"),
        Index("ix_audit_log_request", "request_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    entity_table: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_key: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    changes: Mapped[dict[str, Any]] = mapped_column(JsonDoc, nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


# --------------------------------------------------------------------------- AIID data


class Incident(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One AIID incident; MIT labels are denormalised here for filter-without-join speed."""

    __tablename__ = "incidents"
    __natural_key__ = ("incident_id",)
    __table_args__ = (
        Index("ix_incidents_active_year", "is_deleted", "year"),
        Index("ix_incidents_active_date", "is_deleted", "incident_date"),
        Index("ix_incidents_mit_domain", "mit_risk_domain"),
        Index("ix_incidents_canonical", "canonical_incident_id"),
        Index("ft_incidents_text", "title", "description", mysql_prefix="FULLTEXT"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    incident_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    month: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    title: Mapped[str] = mapped_column(String(1024), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    report_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    canonical_incident_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mit_risk_domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mit_risk_subdomain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mit_entity: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mit_intent: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mit_timing: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Organization(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """A deployer, developer or harmed party, identified by its AIID slug."""

    __tablename__ = "organizations"
    __natural_key__ = ("slug",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(SlugString, unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    canonical_slug: Mapped[str] = mapped_column(SlugString, nullable=False, index=True)


class IncidentEntity(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """Link between an incident and an organization in a given role."""

    __tablename__ = "incident_entities"
    __natural_key__ = ("incident_id", "organization_slug", "role")
    __table_args__ = (
        UniqueConstraint("incident_id", "organization_slug", "role"),
        Index("ix_incident_entities_org_role_incident", "organization_slug", "role", "incident_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.incident_id"), nullable=False
    )
    organization_slug: Mapped[str] = mapped_column(
        SlugString, ForeignKey("organizations.slug"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)


class Report(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """Metadata of a news report; article text is deliberately not stored (copyright)."""

    __tablename__ = "reports"
    __natural_key__ = ("report_number",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    report_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(1024), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    date_published: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    authors: Mapped[list[str] | None] = mapped_column(JsonDoc, nullable=True)


class IncidentReport(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """Link between an incident and one of its reports."""

    __tablename__ = "incident_reports"
    __natural_key__ = ("incident_id", "report_number")
    __table_args__ = (UniqueConstraint("incident_id", "report_number"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.incident_id"), nullable=False
    )
    report_number: Mapped[int] = mapped_column(
        Integer, ForeignKey("reports.report_number"), nullable=False, index=True
    )


class IncidentDuplicate(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """Resolved duplicate mapping (chains already collapsed to the final canonical id)."""

    __tablename__ = "incident_duplicates"
    __natural_key__ = ("duplicate_incident_id",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    duplicate_incident_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    canonical_incident_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)


class Classification(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """Raw taxonomy attributes (MIT / GMF / CSETv1) of one incident as a JSON document."""

    __tablename__ = "classifications"
    __natural_key__ = ("namespace", "incident_id")
    __table_args__ = (UniqueConstraint("namespace", "incident_id"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    namespace: Mapped[str] = mapped_column(String(32), nullable=False)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.incident_id"), nullable=False, index=True
    )
    published: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    attributes: Mapped[dict[str, Any]] = mapped_column(JsonDoc, nullable=False)


# --------------------------------------------------------------------------- mitigations


class Mitigation(AuditMixin, SoftDeleteMixin, IngestedMixin, Base):
    """One mitigation from the MIT AI Risk Mitigation Repository (CC BY 4.0), with its source.

    `risk_domain` uses the canonical MIT_RISK_DOMAINS labels so it joins with incident labels;
    `point_id` is the stable Qdrant point id (see `risk_radar.mitigations.schema`).
    """

    __tablename__ = "mitigations"
    __natural_key__ = ("mitigation_id",)
    __table_args__ = (
        Index("ix_mitigations_active_domain_actor", "is_deleted", "risk_domain", "actor"),
        Index("ft_mitigations_text", "name", "definition", mysql_prefix="FULLTEXT"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    mitigation_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    point_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(1024), nullable=False)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    additional_information: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    risk_subdomain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mitigation_domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    mitigation_function: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lifecycle_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nist_function: Mapped[str | None] = mapped_column(String(64), nullable=True)
    risk_classified_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)


# --------------------------------------------------------------------------- ML


class MLModel(AuditMixin, SoftDeleteMixin, Base):
    """A trained risk-domain classifier: metrics, artifact location, activation flag."""

    __tablename__ = "ml_models"
    __natural_key__ = ("model_version",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    model_version: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    labels: Mapped[list[str]] = mapped_column(JsonDoc, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JsonDoc, nullable=False)
    training_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False)
    library_versions: Mapped[dict[str, str]] = mapped_column(JsonDoc, nullable=False)
    trained_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)


class RiskPredictionRow(AuditMixin, SoftDeleteMixin, Base):
    """Model-predicted risk domain for an incident, kept separate from human labels."""

    __tablename__ = "risk_predictions"
    __natural_key__ = ("incident_id", "model_version")
    __table_args__ = (UniqueConstraint("incident_id", "model_version"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    incident_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("incidents.incident_id"), nullable=False
    )
    model_version: Mapped[str] = mapped_column(
        String(32), ForeignKey("ml_models.model_version"), nullable=False
    )
    predicted_domain: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(nullable=False)
    probabilities: Mapped[dict[str, float]] = mapped_column(JsonDoc, nullable=False)


# --------------------------------------------------------------------------- LLM


class LLMCacheEntry(AuditMixin, SoftDeleteMixin, Base):
    """Second-level (persistent) cache of validated LLM structured outputs."""

    __tablename__ = "llm_cache"
    __natural_key__ = ("cache_key",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    schema_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    response_json: Mapped[str] = mapped_column(LongText, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_hit_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class LLMCallLog(Base):
    """Append-only record of every LLM call attempt (success or failure)."""

    __tablename__ = "llm_call_log"
    __table_args__ = (
        Index("ix_llm_call_log_purpose_created", "purpose", "created_at"),
        Index("ix_llm_call_log_request", "request_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    call_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    cache_key: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[dict[str, Any] | None] = mapped_column(JsonDoc, nullable=True)
    request_messages: Mapped[list[dict[str, Any]]] = mapped_column(JsonDoc, nullable=False)
    response_text: Mapped[str | None] = mapped_column(LongText, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


# --------------------------------------------------------------------------- app records


class RiskAssessment(AuditMixin, SoftDeleteMixin, Base):
    """A stored risk assessment: input, parameters, full result and the versions used."""

    __tablename__ = "risk_assessments"
    __natural_key__ = ("assessment_id",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    assessment_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JsonDoc, nullable=False)
    result: Mapped[dict[str, Any]] = mapped_column(JsonDoc, nullable=False)
    data_version: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)


class ChatSession(AuditMixin, SoftDeleteMixin, Base):
    """A chat conversation."""

    __tablename__ = "chat_sessions"
    __natural_key__ = ("session_id",)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    assessment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class ChatMessage(AuditMixin, SoftDeleteMixin, Base):
    """One chat message with the plan, evidence and citations behind assistant answers."""

    __tablename__ = "chat_messages"
    __natural_key__ = ("message_id",)
    __table_args__ = (Index("ix_chat_messages_session_created", "session_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chat_sessions.session_id"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    citations: Mapped[list[int]] = mapped_column(JsonDoc, nullable=False, default=list)
    plan: Mapped[dict[str, Any] | None] = mapped_column(JsonDoc, nullable=True)
    evidence: Mapped[list[dict[str, Any]] | None] = mapped_column(JsonDoc, nullable=True)
    llm_call_ids: Mapped[list[str]] = mapped_column(JsonDoc, nullable=False, default=list)


#: Tables whose rows originate from the AIID snapshot, in foreign-key-safe load order.
SNAPSHOT_TABLES = (
    Incident,
    Organization,
    IncidentEntity,
    Report,
    IncidentReport,
    Classification,
    IncidentDuplicate,
)
