"""Acquires the pinned MIT AI Risk Mitigation Repository workbook (reuse or verified download)."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import httpx

from risk_radar.core.config import MitigationSettings
from risk_radar.core.errors import DataQualityError, ExternalServiceError, NotFoundError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import RetryPolicy

_logger = get_logger(__name__)

#: File name of the workbook inside the raw directory.
WORKBOOK_NAME = "AI-Risk-Mitigation-Repository.xlsx"
USER_AGENT = "risk-radar/ingestion (+https://airisk.mit.edu)"
_CHUNK = 1 << 20


def file_sha256(path: Path) -> str:
    """Return the hex SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class AcquiredWorkbook:
    """A local, hash-verified copy of the mitigation workbook."""

    path: Path
    sha256: str
    reused: bool


class MitigationWorkbookSource:
    """Returns the pinned workbook: reuses a verified local file or downloads and verifies it."""

    def __init__(
        self, settings: MitigationSettings, http: httpx.Client, retry: RetryPolicy, raw_dir: Path
    ) -> None:
        """Wire the pinned settings, an injected HTTP client, the retry policy and target dir."""
        self._settings = settings
        self._http = http
        self._retry = retry
        self._path = raw_dir / WORKBOOK_NAME

    @property
    def data_version(self) -> str:
        """Return the pinned repository data version."""
        return self._settings.data_version

    def acquire(self) -> AcquiredWorkbook:
        """Return the verified workbook, downloading only when no good local copy exists."""
        expected = self._settings.sha256
        if self._path.exists():
            actual = file_sha256(self._path)
            if actual == expected:
                _logger.info("reusing verified mitigation workbook", extra=kv(path=str(self._path)))
                return AcquiredWorkbook(self._path, actual, reused=True)
            _logger.warning(
                "mitigation workbook hash mismatch, downloading again",
                extra=kv(path=str(self._path), expected=expected, actual=actual),
            )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        part = self._path.with_name(self._path.name + ".part")
        url = self._settings.workbook_url
        with log_duration(_logger, "mitigation workbook download", url=url) as result:
            try:
                actual = self._retry.call(
                    lambda: self._attempt(url, part),
                    operation="mitigations.download",
                    logger=_logger,
                )
                if actual != expected:
                    raise DataQualityError(
                        "downloaded mitigation workbook has an unexpected sha256",
                        details={"url": url, "expected": expected, "actual": actual},
                    )
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            os.replace(part, self._path)
            result.update(sha256=actual, size_bytes=self._path.stat().st_size)
        return AcquiredWorkbook(self._path, actual, reused=False)

    def _attempt(self, url: str, part: Path) -> str:
        """Stream one download attempt into `part` and return its SHA-256."""
        try:
            with self._http.stream(
                "GET",
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=self._settings.download_timeout_seconds,
                follow_redirects=True,
            ) as response:
                self._check_status(response, url)
                digest = hashlib.sha256()
                with part.open("wb") as out:
                    for chunk in response.iter_bytes(_CHUNK):
                        out.write(chunk)
                        digest.update(chunk)
                return digest.hexdigest()
        except httpx.HTTPError as exc:
            raise ExternalServiceError(
                "mitigation workbook download failed", details={"url": url, "error": str(exc)}
            ) from exc

    @staticmethod
    def _check_status(response: httpx.Response, url: str) -> None:
        """Raise the domain error matching a non-200 HTTP status."""
        status = response.status_code
        if status == 200:
            return
        details = {"url": url, "status": status}
        if status == 404:
            raise NotFoundError("mitigation workbook not found", details=details)
        if status >= 500 or status == 429:
            raise ExternalServiceError(f"server error {status}", details=details)
        raise ExternalServiceError(f"client error {status}", details=details, retryable=False)
