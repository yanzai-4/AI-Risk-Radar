"""Domain error hierarchy; adapters translate third-party exceptions into these types."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, ClassVar


class ErrorCode(StrEnum):
    """Stable machine-readable error codes exposed by the API."""

    VALIDATION = "validation_error"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    INGESTION_LOCKED = "ingestion_locked"
    SOFT_DELETE_VIOLATION = "soft_delete_violation"
    CONFIGURATION = "configuration_error"
    DATA_QUALITY = "data_quality_error"
    EXTERNAL_SERVICE = "external_service_error"
    LLM_UNAVAILABLE = "llm_unavailable"
    VECTOR_STORE = "vector_store_error"
    GRAPH_STORE = "graph_store_error"
    DATABASE = "database_error"
    CIRCUIT_OPEN = "circuit_open"
    TIMEOUT = "timeout"
    LLM_FORMAT = "llm_format_error"
    LLM_REFUSAL = "llm_refusal"
    INTERNAL = "internal_error"


class RiskRadarError(Exception):
    """Base class for every error raised intentionally by this application."""

    code: ClassVar[ErrorCode] = ErrorCode.INTERNAL
    http_status: ClassVar[int] = 500
    default_retryable: ClassVar[bool] = False

    def __init__(
        self,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
        retryable: bool | None = None,
    ) -> None:
        """Create an error with a human-readable message and structured details."""
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = dict(details or {})
        self.retryable = self.default_retryable if retryable is None else retryable

    def to_dict(self) -> dict[str, Any]:
        """Serialise the error for API responses and structured logs."""
        return {"code": self.code.value, "message": self.message, "details": self.details}

    def __repr__(self) -> str:
        """Return a debug representation including the error code."""
        return f"{type(self).__name__}(code={self.code.value!r}, message={self.message!r})"


class InputValidationError(RiskRadarError):
    """Caller supplied invalid input (bad parameters, empty text, reversed ranges)."""

    code = ErrorCode.VALIDATION
    http_status = 400


class NotFoundError(RiskRadarError):
    """Requested entity does not exist or is soft-deleted."""

    code = ErrorCode.NOT_FOUND
    http_status = 404


class ConflictError(RiskRadarError):
    """Concurrent modification or uniqueness conflict (e.g. optimistic-lock failure)."""

    code = ErrorCode.CONFLICT
    http_status = 409


class IngestionLockedError(ConflictError):
    """Another ingestion run currently holds the ingestion lock."""

    code = ErrorCode.INGESTION_LOCKED


class SoftDeleteViolationError(RiskRadarError):
    """Code attempted a physical delete of a soft-deletable row."""

    code = ErrorCode.SOFT_DELETE_VIOLATION
    http_status = 500


class ConfigurationError(RiskRadarError):
    """Settings are missing or invalid; the component cannot operate."""

    code = ErrorCode.CONFIGURATION
    http_status = 500


class DataQualityError(RiskRadarError):
    """Input data violates a hard schema rule and cannot be ingested."""

    code = ErrorCode.DATA_QUALITY
    http_status = 422


class ExternalServiceError(RiskRadarError):
    """A dependency (LLM, database, vector or graph store) is failing or unreachable."""

    code = ErrorCode.EXTERNAL_SERVICE
    http_status = 502
    default_retryable = True


class LLMUnavailableError(ExternalServiceError):
    """The LLM cannot be used (no key, auth failure, outage, or rate limit)."""

    code = ErrorCode.LLM_UNAVAILABLE
    http_status = 503


class VectorStoreError(ExternalServiceError):
    """Qdrant operation failed."""

    code = ErrorCode.VECTOR_STORE


class GraphStoreError(ExternalServiceError):
    """Neo4j operation failed."""

    code = ErrorCode.GRAPH_STORE


class DatabaseError(ExternalServiceError):
    """MySQL operation failed for an infrastructure reason."""

    code = ErrorCode.DATABASE
    http_status = 503


class CircuitOpenError(ExternalServiceError):
    """A circuit breaker is open; the call was rejected without being attempted."""

    code = ErrorCode.CIRCUIT_OPEN
    http_status = 503
    default_retryable = False


class OperationTimeoutError(RiskRadarError):
    """An operation exceeded its deadline."""

    code = ErrorCode.TIMEOUT
    http_status = 504
    default_retryable = True


class LLMOutputError(RiskRadarError):
    """The LLM answered, but the answer is unusable."""

    code = ErrorCode.LLM_FORMAT
    http_status = 502


class LLMFormatError(LLMOutputError):
    """The LLM output failed schema or business validation after all format retries."""

    code = ErrorCode.LLM_FORMAT


class LLMRefusalError(LLMOutputError):
    """The LLM explicitly refused to answer."""

    code = ErrorCode.LLM_REFUSAL
    http_status = 422
