"""Snapshot acquisition: locate, download (resumable, verified) and extract AIID archives."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import httpx

from risk_radar.core.config import SnapshotSettings
from risk_radar.core.errors import (
    DataQualityError,
    ExternalServiceError,
    InputValidationError,
    NotFoundError,
)
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import RetryPolicy

_logger = get_logger(__name__)

REQUIRED_CSVS: tuple[str, ...] = (
    "incidents.csv",
    "reports.csv",
    "classifications_MIT.csv",
    "classifications_GMF.csv",
    "classifications_CSETv1.csv",
    "duplicates.csv",
)
OPTIONAL_MEMBERS: tuple[str, ...] = ("entities.bson",)

MANIFEST_NAME = ".extract-manifest.json"
SNAPSHOT_ID_RE = re.compile(r"^\d{14}$")
ARCHIVE_LINK_RE = re.compile(r"https?://[^\"'\s<>]+/backup-(\d{14})\.tar\.bz2")
USER_AGENT = "risk-radar/ingestion (+https://incidentdatabase.ai)"
_HASH_CHUNK = 1 << 20


def archive_name(snapshot_id: str) -> str:
    """Return the archive file name of a snapshot id."""
    return f"backup-{snapshot_id}.tar.bz2"


def _sha256_file(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class SnapshotRef:
    """Identifier and download URL of one AIID snapshot archive."""

    snapshot_id: str
    archive_url: str


@dataclass(frozen=True, slots=True)
class DownloadedArchive:
    """A verified archive on disk."""

    path: Path
    sha256: str
    size_bytes: int
    reused: bool


@dataclass(frozen=True, slots=True)
class AcquiredSnapshot:
    """A downloaded archive plus the extracted required CSV files."""

    snapshot_id: str
    archive_path: Path
    sha256: str
    size_bytes: int
    csv_paths: dict[str, Path] = field(default_factory=dict)
    archive_url: str = ""


def _translate_status(response: httpx.Response, operation: str) -> None:
    """Raise the domain error matching a non-success HTTP status."""
    status = response.status_code
    details = {"operation": operation, "url": str(response.request.url), "status": status}
    if status == 404:
        raise NotFoundError(f"{operation}: resource not found", details=details)
    if status >= 500 or status == 429:
        raise ExternalServiceError(f"{operation}: server error {status}", details=details)
    if status >= 400:
        raise ExternalServiceError(
            f"{operation}: client error {status}", details=details, retryable=False
        )


class SnapshotCatalog:
    """Resolves snapshot ids to archive URLs and discovers the snapshots listed online."""

    def __init__(self, settings: SnapshotSettings, http: httpx.Client, retry: RetryPolicy) -> None:
        """Create a catalog over the configured snapshot page and archive base URL."""
        self._settings = settings
        self._http = http
        self._retry = retry

    def ref(self, snapshot_id: str) -> SnapshotRef:
        """Build the reference of a known snapshot id without touching the network."""
        if not SNAPSHOT_ID_RE.fullmatch(snapshot_id or ""):
            raise InputValidationError(
                "snapshot id must be 14 digits (YYYYMMDDHHMMSS)",
                details={"snapshot_id": snapshot_id},
            )
        base = self._settings.archive_base_url.rstrip("/")
        return SnapshotRef(snapshot_id, f"{base}/{archive_name(snapshot_id)}")

    def list_available(self) -> list[SnapshotRef]:
        """Fetch the snapshot page and return every listed archive, newest first."""
        html = self._retry.call(self._fetch_page, operation="snapshot.list", logger=_logger)
        refs = parse_snapshot_links(html)
        _logger.info("found %d snapshot(s) on page", len(refs), extra=kv(count=len(refs)))
        return refs

    def latest(self) -> SnapshotRef:
        """Return the newest snapshot listed on the page."""
        refs = self.list_available()
        if not refs:
            raise NotFoundError(
                "no snapshot links found on page", details={"url": self._settings.page_url}
            )
        return refs[0]

    def _fetch_page(self) -> str:
        """GET the snapshot page once, translating transport and HTTP errors."""
        url = self._settings.page_url
        try:
            response = self._http.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=self._settings.download_timeout_seconds,
                follow_redirects=True,
            )
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                "snapshot page request failed", details={"url": url, "error": str(exc)}
            ) from exc
        if response.status_code != 200:
            _translate_status(response, "snapshot.list")
        return response.text


def parse_snapshot_links(html: str) -> list[SnapshotRef]:
    """Extract unique archive links from HTML, newest snapshot first."""
    found: dict[str, str] = {}
    for match in ARCHIVE_LINK_RE.finditer(html):
        found.setdefault(match.group(1), match.group(0))
    return [SnapshotRef(sid, found[sid]) for sid in sorted(found, reverse=True)]


class SnapshotDownloader:
    """Streams an archive to disk with resume, size and SHA-256 verification and reuse."""

    def __init__(
        self,
        http: httpx.Client,
        retry: RetryPolicy,
        *,
        timeout_seconds: float,
        chunk_bytes: int = 1 << 20,
    ) -> None:
        """Create a downloader using an injected HTTP client and retry policy."""
        self._http = http
        self._retry = retry
        self._timeout = timeout_seconds
        self._chunk = chunk_bytes

    def download(self, ref: SnapshotRef, dest_dir: Path) -> DownloadedArchive:
        """Return a verified local copy of the archive, downloading only when needed."""
        dest_dir.mkdir(parents=True, exist_ok=True)
        final = dest_dir / archive_name(ref.snapshot_id)
        sidecar = final.with_name(final.name + ".sha256")
        reused = self._reuse(final, sidecar)
        if reused is not None:
            return reused
        with log_duration(_logger, "snapshot.download", snapshot_id=ref.snapshot_id) as result:
            part = final.with_name(final.name + ".part")
            sha = self._retry.call(
                lambda: self._attempt(ref.archive_url, part),
                operation="snapshot.download",
                logger=_logger,
            )
            os.replace(part, final)
            sidecar.write_text(sha, encoding="ascii")
            size = final.stat().st_size
            result.update(size_bytes=size, sha256=sha)
        return DownloadedArchive(final, sha, size, reused=False)

    def _reuse(self, final: Path, sidecar: Path) -> DownloadedArchive | None:
        """Return the existing archive when its hash is known-good or adoptable, else None."""
        if not final.exists():
            return None
        actual = _sha256_file(final)
        size = final.stat().st_size
        if sidecar.exists():
            expected = sidecar.read_text(encoding="ascii").strip()
            if expected == actual:
                _logger.info("reusing verified archive", extra=kv(path=str(final), size=size))
                return DownloadedArchive(final, actual, size, reused=True)
            _logger.warning(
                "archive hash mismatch, downloading again",
                extra=kv(path=str(final), expected=expected, actual=actual),
            )
            final.unlink()
            sidecar.unlink()
            return None
        sidecar.write_text(actual, encoding="ascii")
        _logger.warning("adopted existing archive", extra=kv(path=str(final), sha256=actual))
        return DownloadedArchive(final, actual, size, reused=True)

    def _attempt(self, url: str, part: Path) -> str:
        """Run one (possibly resumed) download attempt into `part`; return its SHA-256."""
        offset = part.stat().st_size if part.exists() else 0
        headers = {"User-Agent": USER_AGENT}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            with self._http.stream(
                "GET", url, headers=headers, timeout=self._timeout, follow_redirects=True
            ) as response:
                return self._consume(response, part, offset)
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                "archive download failed", details={"url": url, "error": str(exc)}
            ) from exc

    def _consume(self, response: httpx.Response, part: Path, offset: int) -> str:
        """Write the response body to `part` (append on 206) and verify its length."""
        status = response.status_code
        if status == 416 and offset:
            _logger.warning("range not satisfiable, restarting download", extra=kv(offset=offset))
            part.unlink()
            raise ExternalServiceError("range not satisfiable; restarting", details={})
        if status not in (200, 206):
            _translate_status(response, "snapshot.download")
        digest = hashlib.sha256()
        if status == 206:
            _logger.info("resuming download", extra=kv(offset=offset))
            with part.open("rb") as fh:
                while chunk := fh.read(_HASH_CHUNK):
                    digest.update(chunk)
            mode = "ab"
        else:
            if offset:
                _logger.warning("server ignored Range, restarting", extra=kv(offset=offset))
            offset = 0
            mode = "wb"
        length = response.headers.get("Content-Length")
        written = 0
        with part.open(mode) as out:
            for chunk in response.iter_bytes(self._chunk):
                out.write(chunk)
                digest.update(chunk)
                written += len(chunk)
        if length is not None and int(length) != written:
            raise ExternalServiceError(
                "archive download truncated",
                details={"expected_bytes": int(length), "received_bytes": written},
            )
        _logger.debug("download chunk complete", extra=kv(bytes=written, offset=offset))
        return digest.hexdigest()


class SnapshotExtractor:
    """Extracts selected members from a bz2 tar by basename, idempotently."""

    def extract(
        self,
        archive_path: Path,
        out_dir: Path,
        members: Iterable[str] = REQUIRED_CSVS,
        *,
        optional: Iterable[str] = (),
        archive_sha256: str | None = None,
    ) -> dict[str, Path]:
        """Extract the wanted members into `out_dir`; raise DataQualityError if any is missing.

        `optional` members are extracted when present and silently absent otherwise.
        """
        wanted = set(members)
        extra = set(optional) - wanted
        out_dir.mkdir(parents=True, exist_ok=True)
        if archive_sha256 is not None:
            cached = self._manifest_hit(out_dir, wanted, extra, archive_sha256)
            if cached is not None:
                return cached
        found: dict[str, Path] = {}
        accepted = wanted | extra
        with log_duration(_logger, "snapshot.extract", archive=str(archive_path)) as result:
            try:
                with tarfile.open(archive_path, "r|bz2") as tar:
                    for member in tar:
                        name = PurePosixPath(member.name.replace("\\", "/")).name
                        if not member.isfile() or name not in accepted or name in found:
                            continue
                        found[name] = self._write_member(tar, member, out_dir / name)
            except (tarfile.TarError, OSError, EOFError) as exc:
                raise DataQualityError(
                    "archive cannot be read", details={"archive": str(archive_path)}
                ) from exc
            missing = sorted(wanted - found.keys())
            if missing:
                raise DataQualityError(
                    "archive is missing required members", details={"missing": missing}
                )
            absent = sorted(extra - found.keys())
            if absent:
                _logger.warning("optional archive members absent", extra=kv(absent=absent))
            result.update(members=len(found))
        if archive_sha256 is not None:
            self._write_manifest(out_dir, archive_sha256, found, absent)
        return found

    @staticmethod
    def _manifest_hit(
        out_dir: Path, wanted: set[str], optional: set[str], sha256: str
    ) -> dict[str, Path] | None:
        """Return the extracted paths when the manifest proves they are current, else None."""
        manifest = out_dir / MANIFEST_NAME
        if not manifest.exists():
            return None
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            recorded = {str(k): int(v) for k, v in data["members"].items()}
            recorded_sha = str(data["archive_sha256"])
            absent = {str(name) for name in data.get("absent", ())}
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            _logger.warning(
                "corrupt extraction manifest, extracting again",
                extra=kv(manifest=str(manifest), error=str(exc)),
            )
            return None
        present = sorted(wanted | (optional - absent))
        stale = [
            name
            for name in present
            if name not in recorded
            or not (out_dir / name).is_file()
            or (out_dir / name).stat().st_size != recorded[name]
        ]
        if recorded_sha != sha256 or stale:
            _logger.warning(
                "extraction manifest mismatch, extracting again",
                extra=kv(manifest=str(manifest), sha_match=recorded_sha == sha256, stale=stale),
            )
            return None
        _logger.debug("extraction manifest hit", extra=kv(manifest=str(manifest)))
        return {name: out_dir / name for name in present}

    @staticmethod
    def _write_manifest(
        out_dir: Path, sha256: str, found: dict[str, Path], absent: Iterable[str] = ()
    ) -> None:
        """Atomically record the archive hash, extracted member sizes and absent optionals."""
        payload = {
            "archive_sha256": sha256,
            "members": {name: path.stat().st_size for name, path in sorted(found.items())},
            "absent": sorted(absent),
        }
        target = out_dir / MANIFEST_NAME
        tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _write_member(tar: tarfile.TarFile, member: tarfile.TarInfo, target: Path) -> Path:
        """Write one member atomically unless an identical-size file already exists."""
        if target.exists() and target.stat().st_size == member.size:
            _logger.debug("member already extracted", extra=kv(target=str(target)))
            return target
        source = tar.extractfile(member)
        if source is None:
            raise DataQualityError("archive member unreadable", details={"member": member.name})
        tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            with source, tmp.open("wb") as out:
                shutil.copyfileobj(source, out, _HASH_CHUNK)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        return target


class SnapshotSource:
    """Facade: resolve, download and extract one snapshot into the raw data directory."""

    def __init__(
        self,
        catalog: SnapshotCatalog,
        downloader: SnapshotDownloader,
        extractor: SnapshotExtractor,
        raw_dir: Path,
    ) -> None:
        """Wire the collaborators and the raw data directory."""
        self._catalog = catalog
        self._downloader = downloader
        self._extractor = extractor
        self._raw_dir = raw_dir

    def acquire(self, snapshot_id: str) -> AcquiredSnapshot:
        """Download (or reuse) and extract the snapshot's required CSVs."""
        ref = self._catalog.ref(snapshot_id)
        archive = self._downloader.download(ref, self._raw_dir)
        paths = self._extractor.extract(
            archive.path,
            self._raw_dir / snapshot_id,
            optional=OPTIONAL_MEMBERS,
            archive_sha256=archive.sha256,
        )
        return AcquiredSnapshot(
            snapshot_id, archive.path, archive.sha256, archive.size_bytes, paths, ref.archive_url
        )
