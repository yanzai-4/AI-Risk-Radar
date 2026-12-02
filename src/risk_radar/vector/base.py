"""Embedding and vector-store abstractions (shared contract)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from risk_radar.domain.models import SearchFilters

# Payload keys stored with every incident point.
PAYLOAD_INCIDENT_ID = "incident_id"
PAYLOAD_TITLE = "title"
PAYLOAD_YEAR = "year"
PAYLOAD_INCIDENT_DATE = "incident_date"
PAYLOAD_RISK_DOMAIN = "mit_risk_domain"
PAYLOAD_DEPLOYERS = "deployers"
PAYLOAD_CONTENT_HASH = "content_hash"
PAYLOAD_SNAPSHOT_ID = "snapshot_id"
PAYLOAD_IS_DELETED = "is_deleted"


class Embedder(Protocol):
    """Turns text into fixed-size dense vectors."""

    @property
    def model_name(self) -> str:
        """Return the embedding model identifier."""
        ...

    @property
    def dimension(self) -> int:
        """Return the vector dimension."""
        ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed corpus documents (batched)."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query (may use a query-specific prompt)."""
        ...


@dataclass(frozen=True, slots=True)
class VectorPoint:
    """A vector plus payload to upsert; `point_id` is the incident id."""

    point_id: int
    vector: Sequence[float]
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class VectorHit:
    """A search result: point id, similarity score and payload."""

    point_id: int
    score: float
    payload: Mapping[str, Any]


class VectorStore(Protocol):
    """Similarity index over incident embeddings with soft-delete semantics."""

    @property
    def collection_name(self) -> str:
        """Return the backing collection name."""
        ...

    def ensure_collection(self) -> None:
        """Create the collection and payload indexes if missing (idempotent)."""
        ...

    def upsert(self, points: Sequence[VectorPoint]) -> int:
        """Insert or replace points by id; return how many were written."""
        ...

    def content_hashes(self, point_ids: Sequence[int]) -> dict[int, str]:
        """Return stored content hashes for the given ids (missing ids are omitted)."""
        ...

    def mark_deleted(self, point_ids: Sequence[int]) -> int:
        """Soft-delete points by setting `is_deleted` in their payload; return count."""
        ...

    def search(
        self, vector: Sequence[float], *, limit: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        """Return the `limit` most similar non-deleted points matching `filters`."""
        ...

    def count(self, *, include_deleted: bool = False) -> int:
        """Return the number of points."""
        ...

    def active_points(self, *, batch_size: int = 512) -> list[VectorPoint]:
        """Return every non-deleted point with its vector and payload, ordered by id."""
        ...

    def health(self) -> None:
        """Raise VectorStoreError if the store is unreachable."""
        ...
