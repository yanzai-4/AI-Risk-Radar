"""Qdrant-backed VectorStore with payload indexes and soft-delete semantics."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import TypeVar

import httpx
from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from risk_radar.core.config import QdrantSettings
from risk_radar.core.errors import ConfigurationError, RiskRadarError, VectorStoreError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import RetryPolicy
from risk_radar.domain.models import SearchFilters
from risk_radar.vector.base import (
    PAYLOAD_CONTENT_HASH,
    PAYLOAD_DEPLOYERS,
    PAYLOAD_IS_DELETED,
    PAYLOAD_RISK_DOMAIN,
    PAYLOAD_YEAR,
    VectorHit,
    VectorPoint,
)

T = TypeVar("T")

_logger = get_logger(__name__)

_UNSAFE_RE = re.compile(r"[^A-Za-z0-9_-]+")
_READ_BATCH = 1000
_DELETED_PAYLOAD = {PAYLOAD_IS_DELETED: True, PAYLOAD_CONTENT_HASH: ""}

PAYLOAD_INDEXES: dict[str, models.PayloadSchemaType] = {
    PAYLOAD_YEAR: models.PayloadSchemaType.INTEGER,
    PAYLOAD_RISK_DOMAIN: models.PayloadSchemaType.KEYWORD,
    PAYLOAD_DEPLOYERS: models.PayloadSchemaType.KEYWORD,
    PAYLOAD_IS_DELETED: models.PayloadSchemaType.BOOL,
}


def collection_name_for(prefix: str, model_name: str, dimension: int) -> str:
    """Return a collection name unique per model and dimension, restricted to [A-Za-z0-9_-]."""
    model = model_name.rsplit("/", 1)[-1]
    parts = [_UNSAFE_RE.sub("_", part).strip("_") for part in (prefix, model, str(dimension))]
    return "__".join(parts)


def build_qdrant_client(settings: QdrantSettings) -> QdrantClient:
    """Create a Qdrant client: local `location` when set, otherwise the HTTP server."""
    if settings.location:
        return QdrantClient(location=settings.location)
    api_key = settings.api_key.get_secret_value() if settings.api_key else None
    return QdrantClient(url=settings.url, api_key=api_key, timeout=settings.timeout_seconds)


def _translate(exc: Exception, operation: str, collection: str) -> RiskRadarError:
    """Map a qdrant/httpx exception to a VectorStoreError with retryability."""
    details: dict[str, object] = {"operation": operation, "collection": collection}
    retryable = True
    if isinstance(exc, UnexpectedResponse):
        details["status_code"] = exc.status_code
        retryable = exc.status_code is None or exc.status_code >= 500
    elif isinstance(exc, httpx.HTTPStatusError):
        details["status_code"] = exc.response.status_code
        retryable = exc.response.status_code >= 500
    elif isinstance(exc, (ResponseHandlingException, httpx.TransportError, OSError)):
        retryable = True
    else:
        retryable = False
    details["error"] = str(exc)
    return VectorStoreError(f"qdrant {operation} failed", details=details, retryable=retryable)


class QdrantVectorStore:
    """VectorStore over one Qdrant collection keyed by incident id."""

    def __init__(
        self,
        client: QdrantClient,
        *,
        collection_name: str,
        dimension: int,
        retry: RetryPolicy,
        upsert_batch_size: int = 256,
    ) -> None:
        """Bind to `collection_name`; call `ensure_collection` before writing."""
        self._client = client
        self._collection = collection_name
        self._dimension = dimension
        self._retry = retry
        self._batch = upsert_batch_size

    @property
    def collection_name(self) -> str:
        """Return the backing collection name."""
        return self._collection

    def _call(self, operation: str, fn: Callable[[], T]) -> T:
        """Run a client call with retries, translating third-party errors."""

        def attempt() -> T:
            """Execute one attempt and translate its failure."""
            try:
                return fn()
            except RiskRadarError:
                raise
            except Exception as exc:
                raise _translate(exc, operation, self._collection) from exc

        return self._retry.call(attempt, operation=f"qdrant {operation}", logger=_logger)

    def ensure_collection(self) -> None:
        """Create the collection and payload indexes if missing (idempotent)."""
        exists = self._call(
            "collection_exists", lambda: self._client.collection_exists(self._collection)
        )
        if exists:
            info = self._call(
                "get_collection", lambda: self._client.get_collection(self._collection)
            )
            vectors = info.config.params.vectors
            size = vectors.size if isinstance(vectors, models.VectorParams) else None
            if size != self._dimension:
                raise ConfigurationError(
                    "qdrant collection has a different vector size",
                    details={
                        "collection": self._collection,
                        "expected": self._dimension,
                        "actual": size,
                    },
                )
        else:
            self._call(
                "create_collection",
                lambda: self._client.create_collection(
                    self._collection,
                    vectors_config=models.VectorParams(
                        size=self._dimension, distance=models.Distance.COSINE
                    ),
                ),
            )
            _logger.info(
                "qdrant collection created",
                extra=kv(collection=self._collection, dimension=self._dimension),
            )
            info = self._call(
                "get_collection", lambda: self._client.get_collection(self._collection)
            )
        existing = set((info.payload_schema or {}).keys())
        for field_name, schema in PAYLOAD_INDEXES.items():
            if field_name in existing:
                continue
            self._call(
                "create_payload_index",
                lambda f=field_name, s=schema: self._client.create_payload_index(
                    self._collection, field_name=f, field_schema=s, wait=True
                ),
            )

    def upsert(self, points: Sequence[VectorPoint]) -> int:
        """Insert or replace points in batches; `is_deleted` is always reset to False."""
        written = 0
        with log_duration(_logger, "qdrant upsert", collection=self._collection) as result:
            for start in range(0, len(points), self._batch):
                chunk = points[start : start + self._batch]
                structs = [
                    models.PointStruct(
                        id=p.point_id,
                        vector=[float(x) for x in p.vector],
                        payload={**p.payload, PAYLOAD_IS_DELETED: False},
                    )
                    for p in chunk
                ]
                self._call(
                    "upsert",
                    lambda s=structs: self._client.upsert(self._collection, points=s, wait=True),
                )
                written += len(structs)
                _logger.debug("qdrant batch upserted", extra=kv(size=len(structs)))
            result["points"] = written
        return written

    def content_hashes(self, point_ids: Sequence[int]) -> dict[int, str]:
        """Return stored content hashes for the given ids (missing ids are omitted)."""
        hashes: dict[int, str] = {}
        ids = list(dict.fromkeys(point_ids))
        for start in range(0, len(ids), _READ_BATCH):
            chunk = ids[start : start + _READ_BATCH]
            records = self._call(
                "retrieve",
                lambda c=chunk: self._client.retrieve(
                    self._collection,
                    ids=c,
                    with_payload=[PAYLOAD_CONTENT_HASH],
                    with_vectors=False,
                ),
            )
            for record in records:
                value = (record.payload or {}).get(PAYLOAD_CONTENT_HASH)
                if value is not None:
                    hashes[int(record.id)] = str(value)
        return hashes

    def mark_deleted(self, point_ids: Sequence[int]) -> int:
        """Soft-delete points (`is_deleted=True`, blank content hash so a restore re-upserts)."""
        ids = list(dict.fromkeys(point_ids))
        for start in range(0, len(ids), self._batch):
            chunk = ids[start : start + self._batch]
            self._call(
                "set_payload",
                lambda c=chunk: self._client.set_payload(
                    self._collection, payload=_DELETED_PAYLOAD, points=c, wait=True
                ),
            )
        if ids:
            _logger.info(
                "qdrant points soft-deleted", extra=kv(collection=self._collection, count=len(ids))
            )
        return len(ids)

    @staticmethod
    def build_filter(filters: SearchFilters | None) -> models.Filter:
        """Translate SearchFilters into a Qdrant filter that always hides deleted points."""
        must: list[models.Condition] = []
        must_not: list[models.Condition] = [
            models.FieldCondition(key=PAYLOAD_IS_DELETED, match=models.MatchValue(value=True))
        ]
        if filters is not None:
            if filters.year_from is not None or filters.year_to is not None:
                must.append(
                    models.FieldCondition(
                        key=PAYLOAD_YEAR,
                        range=models.Range(gte=filters.year_from, lte=filters.year_to),
                    )
                )
            if filters.risk_domains:
                must.append(
                    models.FieldCondition(
                        key=PAYLOAD_RISK_DOMAIN,
                        match=models.MatchAny(any=list(filters.risk_domains)),
                    )
                )
            if filters.exclude_incident_ids:
                must_not.append(models.HasIdCondition(has_id=list(filters.exclude_incident_ids)))
        return models.Filter(must=must or None, must_not=must_not)

    def search(
        self, vector: Sequence[float], *, limit: int, filters: SearchFilters | None = None
    ) -> list[VectorHit]:
        """Return the `limit` most similar non-deleted points matching `filters`."""
        if limit <= 0:
            return []
        query_filter = self.build_filter(filters)
        response = self._call(
            "query_points",
            lambda: self._client.query_points(
                self._collection,
                query=[float(x) for x in vector],
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            ),
        )
        hits = [
            VectorHit(point_id=int(p.id), score=float(p.score), payload=dict(p.payload or {}))
            for p in response.points
        ]
        _logger.debug("qdrant search", extra=kv(limit=limit, hits=len(hits)))
        return hits

    def count(self, *, include_deleted: bool = False) -> int:
        """Return the number of points, optionally including soft-deleted ones."""
        count_filter = None if include_deleted else self.build_filter(None)
        result = self._call(
            "count",
            lambda: self._client.count(self._collection, count_filter=count_filter, exact=True),
        )
        return int(result.count)

    def active_points(self, *, batch_size: int = 512) -> list[VectorPoint]:
        """Return every non-deleted point with its vector and payload, ordered by id."""
        if batch_size <= 0:
            raise ValueError("batch_size must be > 0")
        scroll_filter = self.build_filter(None)
        points: list[VectorPoint] = []
        offset: models.ExtendedPointId | None = None
        with log_duration(_logger, "qdrant scroll vectors", collection=self._collection) as out:
            while True:
                records, offset = self._call(
                    "scroll",
                    lambda o=offset: self._client.scroll(
                        self._collection,
                        scroll_filter=scroll_filter,
                        limit=batch_size,
                        offset=o,
                        with_payload=True,
                        with_vectors=True,
                    ),
                )
                points.extend(
                    VectorPoint(
                        point_id=int(r.id),
                        vector=list(r.vector or ()),  # type: ignore[arg-type]
                        payload=dict(r.payload or {}),
                    )
                    for r in records
                )
                if offset is None:
                    break
            out.update(points=len(points))
        points.sort(key=lambda p: p.point_id)
        return points

    def health(self) -> None:
        """Raise VectorStoreError if the store is unreachable."""
        self._call("get_collections", self._client.get_collections)
