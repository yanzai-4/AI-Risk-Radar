"""Acquires the pinned MIT AI Risk Mitigation Repository workbook (reuse or verified download)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

from risk_radar.core.config import MitigationSettings
from risk_radar.core.resilience import RetryPolicy
from risk_radar.external.base import PinnedDownloader, PinnedFile

#: File name of the workbook inside the raw directory.
WORKBOOK_NAME = "AI-Risk-Mitigation-Repository.xlsx"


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
        self._pinned = PinnedFile(
            file_id="mit_mitigations",
            source_id="mit_mitigations",
            url=settings.workbook_url,
            filename=WORKBOOK_NAME,
            version=settings.data_version,
            sha256=settings.sha256,
        )
        self._downloader = PinnedDownloader(
            http, retry, raw_dir, timeout_seconds=settings.download_timeout_seconds
        )

    @property
    def data_version(self) -> str:
        """Return the pinned repository data version."""
        return self._settings.data_version

    def acquire(self) -> AcquiredWorkbook:
        """Return the verified workbook, downloading only when no good local copy exists."""
        got = self._downloader.acquire(self._pinned)
        return AcquiredWorkbook(got.path, got.sha256, reused=got.reused)
