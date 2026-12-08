"""Contract for vendor usage readers: pinned inputs, backend subsets and display frames."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

import pandas as pd

from risk_radar.external.base import PinnedFile
from risk_radar.ingestion.schema import DataQualityReport


class VendorUsageReader(Protocol):
    """Reads one vendor's usage files into backend frames and static-display frames."""

    @property
    def vendor(self) -> str:
        """Return the vendor key (one of `domain.external.VENDORS`)."""
        ...

    def pins(self) -> tuple[PinnedFile, ...]:
        """Return the pinned files this reader needs."""
        ...

    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return global IWA-level rows matching `USAGE_ACTIVITY_METRICS` (without content_hash)."""
        ...

    def occupation_frame(
        self, paths: Mapping[str, Path], quality: DataQualityReport
    ) -> pd.DataFrame:
        """Return global SOC-level rows matching `USAGE_OCCUPATION_METRICS` (no content_hash)."""
        ...

    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]:
        """Return named tidy frames for the static builder."""
        ...
