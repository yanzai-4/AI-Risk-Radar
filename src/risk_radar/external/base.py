"""Contract for external sources: pinned files, provenance, table loads and vector rows."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import httpx
import pandas as pd

from risk_radar.core.clock import utc_now
from risk_radar.core.config import ExternalSourcesSettings, PinnedFileSettings
from risk_radar.core.errors import DataQualityError, ExternalServiceError, NotFoundError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import RetryPolicy
from risk_radar.db.base import Base
from risk_radar.ingestion.schema import DataQualityReport, FrameSpec

_logger = get_logger(__name__)

USER_AGENT = "risk-radar/ingestion (+https://github.com/yanzai-4/cs5130-ai-risk-radar)"
#: Suffix of the JSON provenance record written next to every acquired file.
PROVENANCE_SUFFIX = ".provenance.json"
_CHUNK = 1 << 20


def file_sha256(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class PinnedFile:
    """One remote file: ids, URL, local name, version and expected SHA-256 (None = snapshot)."""

    file_id: str
    source_id: str
    url: str
    filename: str
    version: str
    sha256: str | None = None


@dataclass(frozen=True, slots=True)
class Provenance:
    """Where and when a local file was fetched (stored next to it as JSON)."""

    file_id: str
    source_id: str
    url: str
    version: str
    sha256: str
    size_bytes: int
    fetched_at: str


@dataclass(frozen=True, slots=True)
class AcquiredFile:
    """A local, verified copy of a pinned file and its provenance."""

    path: Path
    sha256: str
    reused: bool
    provenance: Provenance


def _read_provenance(record: Path) -> Provenance | None:
    """Return the recorded provenance, or None when missing or unreadable."""
    try:
        return Provenance(**json.loads(record.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError):
        _logger.warning("unreadable provenance record ignored", extra=kv(path=str(record)))
        return None


class PinnedDownloader:
    """Fetches external files once, verifies them and records their provenance."""

    def __init__(
        self,
        http: httpx.Client,
        retry: RetryPolicy,
        raw_dir: Path,
        *,
        timeout_seconds: float,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        """Wire the HTTP client, retry policy, target directory, request timeout and clock."""
        self._http = http
        self._retry = retry
        self._raw_dir = raw_dir
        self._timeout = timeout_seconds
        self._now = now
        self._lock = threading.Lock()
        self._hashes: dict[Path, tuple[int, int, str]] = {}

    def path_of(self, pinned: PinnedFile) -> Path:
        """Return the local path of a pinned file."""
        return self._raw_dir / pinned.filename

    def acquire(self, pinned: PinnedFile) -> AcquiredFile:
        """Return the verified local copy, downloading only when no good copy exists."""
        path = self.path_of(pinned)
        record = path.with_name(path.name + PROVENANCE_SUFFIX)
        if path.exists():
            actual = self._sha(path)
            known = _read_provenance(record)
            if pinned.sha256 is None:
                if known is not None and known.sha256 != actual:
                    raise DataQualityError(
                        "snapshot file changed after it was recorded",
                        details={"path": str(path), "recorded": known.sha256, "actual": actual},
                    )
                provenance = known or self._record(record, pinned, actual, path)
                _logger.info("reusing external snapshot", extra=kv(file=pinned.file_id))
                return AcquiredFile(path, actual, True, provenance)
            if actual == pinned.sha256:
                fresh = known is not None and known.sha256 == actual
                provenance = known if fresh else self._record(record, pinned, actual, path)
                _logger.info("reusing verified external file", extra=kv(file=pinned.file_id))
                return AcquiredFile(path, actual, True, provenance)
            _logger.warning(
                "external file hash mismatch, downloading again",
                extra=kv(file=pinned.file_id, expected=pinned.sha256, actual=actual),
            )
        actual = self._download(pinned, path)
        return AcquiredFile(path, actual, False, self._record(record, pinned, actual, path))

    def _sha(self, path: Path) -> str:
        """Return the file's SHA-256, cached per (mtime, size) for the life of this object."""
        stat = path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            cached = self._hashes.get(path)
        if cached is not None and cached[:2] == key:
            return cached[2]
        digest = file_sha256(path)
        with self._lock:
            self._hashes[path] = (*key, digest)
        return digest

    def _record(self, record: Path, pinned: PinnedFile, sha: str, path: Path) -> Provenance:
        """Write the provenance record atomically and return it."""
        provenance = Provenance(
            file_id=pinned.file_id,
            source_id=pinned.source_id,
            url=pinned.url,
            version=pinned.version,
            sha256=sha,
            size_bytes=path.stat().st_size,
            fetched_at=self._now().isoformat(),
        )
        tmp = record.with_name(record.name + ".part")
        tmp.write_text(json.dumps(asdict(provenance), indent=2, sort_keys=True), encoding="utf-8")
        os.replace(tmp, record)
        return provenance

    def _download(self, pinned: PinnedFile, path: Path) -> str:
        """Download into a .part file, verify the pin and rename atomically; return the hash."""
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        with log_duration(_logger, "external file download", file=pinned.file_id) as result:
            try:
                actual = self._retry.call(
                    lambda: self._attempt(pinned.url, part),
                    operation=f"external.download.{pinned.file_id}",
                    logger=_logger,
                )
                if pinned.sha256 is not None and actual != pinned.sha256:
                    raise DataQualityError(
                        "downloaded external file has an unexpected sha256",
                        details={"url": pinned.url, "expected": pinned.sha256, "actual": actual},
                    )
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            os.replace(part, path)
            result.update(sha256=actual, size_bytes=path.stat().st_size)
        with self._lock:
            self._hashes.pop(path, None)
        return actual

    def _attempt(self, url: str, part: Path) -> str:
        """Stream one download attempt into `part` and return its SHA-256."""
        try:
            with self._http.stream(
                "GET",
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=self._timeout,
                follow_redirects=True,
            ) as response:
                _check_status(response, url)
                digest = hashlib.sha256()
                with part.open("wb") as out:
                    for chunk in response.iter_bytes(_CHUNK):
                        out.write(chunk)
                        digest.update(chunk)
                return digest.hexdigest()
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                "external file download failed", details={"url": url, "error": str(exc)}
            ) from exc


def _check_status(response: httpx.Response, url: str) -> None:
    """Raise the domain error matching a non-200 HTTP status."""
    status = response.status_code
    if status == 200:
        return
    details = {"url": url, "status": status}
    if status == 404:
        raise NotFoundError("external file not found", details=details)
    if status >= 500 or status == 429:
        raise ExternalServiceError(f"server error {status}", details=details)
    raise ExternalServiceError(f"client error {status}", details=details, retryable=False)


def pinned_files(settings: ExternalSourcesSettings) -> dict[str, PinnedFile]:
    """Return every pinned file of the external settings, keyed by file id (the field name)."""
    out: dict[str, PinnedFile] = {}
    for name in type(settings).model_fields:
        value = getattr(settings, name)
        if isinstance(value, PinnedFileSettings):
            out[name] = PinnedFile(
                file_id=name,
                source_id=value.source_id,
                url=value.url,
                filename=value.filename,
                version=value.version,
                sha256=value.sha256,
            )
    return out


@dataclass(frozen=True)
class TableFrame:
    """One cleaned frame bound to its target table and frame spec."""

    model: type[Base]
    spec: FrameSpec
    frame: pd.DataFrame


@dataclass(frozen=True)
class ExternalLoad:
    """Everything one external source writes in one stage run."""

    snapshot_id: str
    tables: tuple[TableFrame, ...]
    quality: DataQualityReport
    inputs: Mapping[str, str]


class ExternalTableSource(Protocol):
    """Acquires pinned inputs and turns them into cleaned table frames."""

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        ...

    def inputs(self) -> Mapping[str, str]:
        """Acquire every input and return file_id -> sha256."""
        ...

    def load(self) -> ExternalLoad:
        """Read, clean and return the frames to synchronise."""
        ...


@dataclass(frozen=True, slots=True)
class VectorRow:
    """One row to embed: point id, content hash, text to embed and payload."""

    point_id: int
    content_hash: str
    text: str
    payload: Mapping[str, Any]


class VectorRowSource(Protocol):
    """Reads the rows of one table that should be in one vector collection."""

    @property
    def load_stage(self) -> str:
        """Return the name of the stage that loads the table (its run id drives the fingerprint)."""
        ...

    def vector_rows(self) -> list[VectorRow]:
        """Return every active row."""
        ...

    def inactive_point_ids(self) -> list[int]:
        """Return point ids of soft-deleted rows."""
        ...
