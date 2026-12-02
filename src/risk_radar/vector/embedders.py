"""Embedder implementations: offline feature hashing, fastembed models and a query cache."""

from __future__ import annotations

import hashlib
import itertools
import math
import re
import threading
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any

from risk_radar.cache.service import CacheService
from risk_radar.core.config import EmbeddingSettings
from risk_radar.core.errors import ConfigurationError, InputValidationError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import RetryPolicy
from risk_radar.vector.base import Embedder

_logger = get_logger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
EMBED_QUERY_NAMESPACE = "embed_query"


class HashingEmbedder:
    """Deterministic signed feature-hashing embedder over word unigrams and bigrams."""

    def __init__(self, dimension: int, model_name: str = "hashing-v1") -> None:
        """Create an embedder producing L2-normalised vectors of `dimension` floats."""
        if dimension < 1:
            raise InputValidationError("dimension must be >= 1", details={"dimension": dimension})
        self._dimension = dimension
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        """Return the embedding model identifier."""
        return self._model_name

    @property
    def dimension(self) -> int:
        """Return the vector dimension."""
        return self._dimension

    @staticmethod
    def _features(text: str) -> list[str]:
        """Return lower-cased unigram and bigram features of `text`."""
        tokens = _TOKEN_RE.findall(text.lower())
        return tokens + [f"{a} {b}" for a, b in itertools.pairwise(tokens)]

    def _embed(self, text: str) -> list[float]:
        """Embed one text by signed hashing and L2 normalisation."""
        vector = [0.0] * self._dimension
        for feature in self._features(text):
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            sign = 1.0 if value & 1 else -1.0
            vector[(value >> 1) % self._dimension] += sign
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0.0:
            return vector
        return [v / norm for v in vector]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed corpus documents."""
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query (identical to document embedding)."""
        return self._embed(text)


class FastEmbedEmbedder:
    """Local ONNX embedding model via fastembed, loaded lazily and thread-safely."""

    def __init__(
        self,
        model_name: str,
        *,
        dimension: int,
        cache_dir: Path,
        batch_size: int,
        retry: RetryPolicy,
    ) -> None:
        """Configure the model; nothing is loaded until the first embedding call."""
        self._model_name = model_name
        self._dimension = dimension
        self._cache_dir = cache_dir
        self._batch_size = batch_size
        self._retry = retry
        self._lock = threading.Lock()
        self._model: Any = None

    @property
    def model_name(self) -> str:
        """Return the embedding model identifier."""
        return self._model_name

    @property
    def dimension(self) -> int:
        """Return the vector dimension."""
        return self._dimension

    def _load(self) -> Any:
        """Create the fastembed model once (may download it) and verify its dimension."""
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            from fastembed import TextEmbedding

            self._cache_dir.mkdir(parents=True, exist_ok=True)

            def create() -> Any:
                """Instantiate the fastembed model, translating failures to retryable errors."""
                try:
                    return TextEmbedding(
                        model_name=self._model_name, cache_dir=str(self._cache_dir)
                    )
                except (OSError, ConnectionError, TimeoutError):
                    raise
                except Exception as exc:
                    raise ConfigurationError(
                        "cannot load embedding model",
                        details={"model_name": self._model_name, "error": str(exc)},
                    ) from exc

            with log_duration(_logger, "load embedding model", model_name=self._model_name):
                try:
                    model = self._retry.call(create, operation="load embedding model")
                except ConfigurationError:
                    raise
                except Exception as exc:
                    raise ConfigurationError(
                        "cannot load embedding model",
                        details={"model_name": self._model_name, "error": str(exc)},
                    ) from exc
            actual = int(model.embedding_size)
            if actual != self._dimension:
                raise ConfigurationError(
                    "embedding dimension mismatch",
                    details={
                        "model_name": self._model_name,
                        "expected": self._dimension,
                        "actual": actual,
                    },
                )
            self._model = model
            return model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed corpus documents, batching by text length and returning vectors in input order.

        The ONNX model pads every batch to its longest text, so mixing short and long texts
        wastes most of the compute; sorting by length first measured ~2x faster on real data.
        """
        if not texts:
            return []
        model = self._load()
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        _logger.debug(
            "embedding documents", extra=kv(count=len(texts), batch_size=self._batch_size)
        )
        vectors = model.passage_embed([texts[i] for i in order], batch_size=self._batch_size)
        result: list[list[float]] = [[] for _ in texts]
        for index, vec in zip(order, vectors, strict=True):
            result[index] = [float(x) for x in vec]
        return result

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query with the model's query-specific embedding API."""
        model = self._load()
        vec = next(iter(model.query_embed(text)))
        return [float(x) for x in vec]


class CachedEmbedder:
    """Embedder decorator caching query embeddings in the shared CacheService."""

    def __init__(self, inner: Embedder, cache: CacheService, *, ttl: timedelta) -> None:
        """Wrap `inner`; query vectors are cached for `ttl`."""
        self._inner = inner
        self._cache = cache
        self._ttl = ttl

    @property
    def model_name(self) -> str:
        """Return the wrapped model identifier."""
        return self._inner.model_name

    @property
    def dimension(self) -> int:
        """Return the wrapped vector dimension."""
        return self._inner.dimension

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed documents without caching."""
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        """Return the cached query vector or compute it once (single-flight)."""
        vector = self._cache.get_or_compute(
            EMBED_QUERY_NAMESPACE,
            {"model": self._inner.model_name, "text": text},
            lambda: self._inner.embed_query(text),
            ttl=self._ttl,
        )
        return list(vector)


def build_embedder(
    settings: EmbeddingSettings,
    cache: CacheService | None,
    *,
    retry: RetryPolicy | None = None,
    query_ttl: timedelta = timedelta(hours=1),
) -> Embedder:
    """Build the configured embedder, wrapped in a query cache when `cache` is given."""
    inner: Embedder
    if settings.backend == "hashing":
        inner = HashingEmbedder(settings.dimension)
    else:
        inner = FastEmbedEmbedder(
            settings.model_name,
            dimension=settings.dimension,
            cache_dir=settings.cache_dir,
            batch_size=settings.batch_size,
            retry=retry or RetryPolicy(),
        )
    if cache is None:
        return inner
    return CachedEmbedder(inner, cache, ttl=query_ttl)
