"""Loads FMTI and FLI ratings plus Epoch AI model statistics (the `load_benchmarks` stage)."""

from __future__ import annotations

from pathlib import Path

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import AiModel, OrgRatingRow
from risk_radar.external.base import (
    AcquiredFile,
    ExternalLoad,
    PinnedDownloader,
    TableFrame,
    pinned_files,
)
from risk_radar.external.benchmarks.epoch import read_epoch
from risk_radar.external.benchmarks.fmti import read_fmti
from risk_radar.external.benchmarks.ratings import fli_records, ratings_frame
from risk_radar.external.schema import AI_MODELS, ORG_RATINGS
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash
from risk_radar.knowledge.curated import CuratedData

_logger = get_logger(__name__)

CLEANING_VERSION = "1"
FMTI_FILES: tuple[str, ...] = (
    "fmti_2023_10",
    "fmti_2024_05",
    "fmti_2025_12",
    "fmti_2025_12_indicators",
)
EPOCH_FILE = "epoch_notable"
#: Curated files whose content changes the stage fingerprint.
CURATED_FILES: tuple[str, ...] = ("fli_index.yaml", "org_map.yaml")
SNAPSHOT_PREFIX = "benchmarks-"


class BenchmarkSource:
    """ExternalTableSource for org_ratings (FMTI, FLI) and ai_models (Epoch AI)."""

    def __init__(
        self, downloader: PinnedDownloader, settings: ExternalSourcesSettings, curated: CuratedData
    ) -> None:
        """Bind the downloader, the pinned FMTI / Epoch files and the curated data."""
        pins = pinned_files(settings)
        self._pins = tuple(pins[file_id] for file_id in (*FMTI_FILES, EPOCH_FILE))
        self._downloader = downloader
        self._curated = curated

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        return CLEANING_VERSION

    def _acquire(self) -> dict[str, AcquiredFile]:
        """Acquire every pinned file, keyed by file id."""
        return {pin.file_id: self._downloader.acquire(pin) for pin in self._pins}

    def _inputs(self, acquired: dict[str, AcquiredFile]) -> dict[str, str]:
        """Return file hashes plus the hashes of the curated files that feed the frames."""
        inputs = {file_id: got.sha256 for file_id, got in acquired.items()}
        inputs.update({f"curated/{name}": self._curated.hashes[name] for name in CURATED_FILES})
        return inputs

    def inputs(self) -> dict[str, str]:
        """Acquire every input and return file_id -> sha256."""
        return self._inputs(self._acquire())

    def load(self) -> ExternalLoad:
        """Read FMTI, FLI and Epoch into the org_ratings and ai_models frames."""
        acquired = self._acquire()
        inputs = self._inputs(acquired)
        paths: dict[str, Path] = {file_id: got.path for file_id, got in acquired.items()}
        quality = DataQualityReport()
        org_map = self._curated.org_map
        ratings = ratings_frame(
            [*read_fmti(paths, org_map, quality), *fli_records(self._curated.fli, org_map)]
        )
        models = with_content_hash(read_epoch(paths[EPOCH_FILE], org_map, quality), AI_MODELS)
        quality.clean_rows[ORG_RATINGS.name] = len(ratings)
        quality.clean_rows[AI_MODELS.name] = len(models)
        if quality.issues:
            _logger.warning(
                "benchmark rows repaired or dropped",
                extra=kv(issues=[(i.table, i.rule, i.count, i.action) for i in quality.issues]),
            )
        snapshot_id = SNAPSHOT_PREFIX + fingerprint(inputs)[:16]
        _logger.info(
            "benchmarks loaded",
            extra=kv(snapshot=snapshot_id, ratings=len(ratings), models=len(models)),
        )
        return ExternalLoad(
            snapshot_id=snapshot_id,
            tables=(
                TableFrame(OrgRatingRow, ORG_RATINGS, ratings),
                TableFrame(AiModel, AI_MODELS, models),
            ),
            quality=quality,
            inputs=inputs,
        )
