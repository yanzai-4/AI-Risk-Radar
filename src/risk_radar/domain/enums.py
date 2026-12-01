"""Enumerations shared by every layer."""

from __future__ import annotations

from enum import StrEnum


class EntityRole(StrEnum):
    """How an organization or group is involved in an incident."""

    DEPLOYER = "deployer"
    DEVELOPER = "developer"
    HARMED = "harmed"


class TaxonomyNamespace(StrEnum):
    """AIID classification taxonomies that are ingested."""

    MIT = "MIT"
    GMF = "GMF"
    CSET_V1 = "CSETv1"


class RiskLabelSource(StrEnum):
    """Origin of a risk-domain label."""

    HUMAN = "human"
    MODEL = "model"


class AuditAction(StrEnum):
    """Kinds of row changes recorded in the audit log."""

    INSERT = "INSERT"
    UPDATE = "UPDATE"
    SOFT_DELETE = "SOFT_DELETE"
    RESTORE = "RESTORE"


class RunStatus(StrEnum):
    """Lifecycle of one pipeline stage run."""

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


class ChatRole(StrEnum):
    """Author of a chat message."""

    USER = "user"
    ASSISTANT = "assistant"


class AnswerMode(StrEnum):
    """Whether an answer was produced by the LLM or by the offline fallback."""

    LLM = "llm"
    OFFLINE = "offline"


class Granularity(StrEnum):
    """Time bucket size for trend analytics."""

    YEAR = "year"
    MONTH = "month"
