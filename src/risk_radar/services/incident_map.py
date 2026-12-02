"""2D t-SNE map of the active incident embeddings, computed once per data version."""

from __future__ import annotations

import re
from collections.abc import Sequence
from concurrent.futures import Executor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.manifold import TSNE

from risk_radar.cache.service import CacheService
from risk_radar.core.context import with_current_context
from risk_radar.core.errors import OperationTimeoutError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.services.versions import DataVersionProvider
from risk_radar.vector.base import (
    PAYLOAD_RISK_DOMAIN,
    PAYLOAD_TITLE,
    PAYLOAD_YEAR,
    VectorPoint,
    VectorStore,
)

_logger = get_logger(__name__)

MAP_NAMESPACE = "incident_map"
MAP_COLUMNS: tuple[str, ...] = ("id", "x", "y", "domain", "year", "title")
MAP_METHOD = "t-SNE (perplexity 30, cosine, PCA init, seed 7) of the incident embeddings"
TSNE_PERPLEXITY = 30.0
TSNE_SEED = 7
COORD_DECIMALS = 4
_DOMAIN_RE = re.compile(r"^(\d)\.")


@dataclass(frozen=True, slots=True)
class IncidentMap:
    """Map rows `[id, x, y, domain, year, title]` with x/y in 0..1 and domain 0..7."""

    method: str
    columns: tuple[str, ...]
    rows: tuple[tuple[int, float, float, int, int | None, str], ...]
    data_version: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "method": self.method,
            "columns": list(self.columns),
            "rows": [list(row) for row in self.rows],
            "data_version": self.data_version,
        }


def domain_number(label: str | None) -> int:
    """Return the MIT domain number of a label such as '7. AI system safety...' (0 if none)."""
    match = _DOMAIN_RE.match(label or "")
    return int(match.group(1)) if match else 0


def normalize(xy: np.ndarray) -> np.ndarray:
    """Scale every column to 0..1 (a constant column becomes 0.5)."""
    low = xy.min(axis=0)
    span = xy.max(axis=0) - low
    out = np.full_like(xy, 0.5, dtype=np.float64)
    nonzero = span > 0
    out[:, nonzero] = (xy[:, nonzero] - low[nonzero]) / span[nonzero]
    return out


def project(vectors: np.ndarray) -> np.ndarray:
    """Return normalized 2D t-SNE coordinates (fewer than 3 points are centred)."""
    n = len(vectors)
    if n < 3:
        return np.full((n, 2), 0.5)
    tsne = TSNE(
        n_components=2,
        perplexity=min(TSNE_PERPLEXITY, float(n - 1)),
        init="pca",
        metric="cosine",
        random_state=TSNE_SEED,
    )
    return normalize(tsne.fit_transform(vectors))


def build_rows(
    points: Sequence[VectorPoint], xy: np.ndarray
) -> tuple[tuple[int, float, float, int, int | None, str], ...]:
    """Pair each point with its coordinates, MIT domain number, year and title."""
    rows = []
    for point, (x, y) in zip(points, xy, strict=True):
        payload = point.payload
        year = payload.get(PAYLOAD_YEAR)
        rows.append(
            (
                point.point_id,
                round(float(x), COORD_DECIMALS),
                round(float(y), COORD_DECIMALS),
                domain_number(payload.get(PAYLOAD_RISK_DOMAIN)),
                None if year is None else int(year),
                str(payload.get(PAYLOAD_TITLE) or ""),
            )
        )
    return tuple(rows)


class IncidentMapService:
    """Serves the incident map; the projection runs on a worker thread with a wait limit.

    The cache's single-flight load guarantees one computation per data version even when
    many first requests arrive together; a caller that stops waiting leaves the computation
    running so a retry finds the finished map.
    """

    def __init__(
        self,
        store: VectorStore,
        cache: CacheService,
        versions: DataVersionProvider,
        executor: Executor,
        *,
        wait_seconds: float,
    ) -> None:
        """Wire the vector store, cache, data versions and the worker executor."""
        if wait_seconds <= 0:
            raise ValueError("wait_seconds must be > 0")
        self._store = store
        self._cache = cache
        self._versions = versions
        self._executor = executor
        self._wait = wait_seconds

    def get(self) -> IncidentMap:
        """Return the map of the current data version; OperationTimeoutError while it builds."""
        version = self._versions.current()
        cached, found = self._cache.get(MAP_NAMESPACE, {}, version=version)
        if found:
            return cached
        future = self._executor.submit(
            with_current_context(self._cache.get_or_compute),
            MAP_NAMESPACE,
            {},
            lambda: self._compute(version),
            version=version,
        )
        try:
            return future.result(timeout=self._wait)
        except FutureTimeoutError as exc:
            _logger.warning("incident map still building", extra=kv(wait_seconds=self._wait))
            raise OperationTimeoutError(
                "incident map is still being built", details={"wait_seconds": self._wait}
            ) from exc

    def _compute(self, version: str) -> IncidentMap:
        """Scroll the active vectors and project them to 2D."""
        with log_duration(_logger, "incident map build", data_version=version) as out:
            points = self._store.active_points()
            vectors = np.asarray([p.vector for p in points], dtype=np.float32)
            xy = project(vectors) if points else np.empty((0, 2))
            rows = build_rows(points, xy)
            out.update(points=len(rows))
        return IncidentMap(method=MAP_METHOD, columns=MAP_COLUMNS, rows=rows, data_version=version)


__all__ = [
    "MAP_COLUMNS",
    "MAP_NAMESPACE",
    "IncidentMap",
    "IncidentMapService",
    "build_rows",
    "domain_number",
    "normalize",
    "project",
]
