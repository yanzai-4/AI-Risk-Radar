"""`load_usage` table source: global vendor usage metrics by IWA and by SOC major group."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.db.models import UsageActivityMetric, UsageOccupationMetric
from risk_radar.external.base import (
    AcquiredFile,
    ExternalLoad,
    PinnedDownloader,
    PinnedFile,
    TableFrame,
    pinned_files,
)
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.anthropic import AnthropicUsageReader
from risk_radar.external.usage.base import VendorUsageReader
from risk_radar.external.usage.codes import concat_typed
from risk_radar.external.usage.google import GoogleUsageReader
from risk_radar.external.usage.microsoft import MicrosoftUsageReader
from risk_radar.external.usage.openai import OpenAIUsageReader
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash
from risk_radar.knowledge.curated import CuratedData

_logger = get_logger(__name__)

#: Bump to force `load_usage` to re-read unchanged inputs after a cleaning-rule change.
CLEANING_VERSION = "1"


def default_usage_readers(
    settings: ExternalSourcesSettings, curated: CuratedData
) -> tuple[VendorUsageReader, ...]:
    """Return the four vendor readers wired to their pinned files and the country aliases."""
    pins = pinned_files(settings)
    geo = curated.geo
    return (
        AnthropicUsageReader(
            pins["aei_v6_claude_ai"],
            pins["aei_v6_1p_api"],
            pins["aei_v5_claude_ai"],
            pins["aei_v4_claude_ai"],
            geo,
        ),
        GoogleUsageReader(pins["google_atlas"], geo),
        MicrosoftUsageReader(
            pins["ms_wwai_iwa"],
            pins["ms_wwai_soc"],
            pins["ms_wwai_applicability"],
            pins["ms_diffusion"],
            geo,
        ),
        OpenAIUsageReader(pins["oai_signals"], pins["oai_jobs"]),
    )


class UsageSource:
    """Acquires every reader's pinned files and merges their backend frames."""

    cleaning_version = CLEANING_VERSION

    def __init__(self, downloader: PinnedDownloader, readers: Sequence[VendorUsageReader]) -> None:
        """Bind the downloader and the vendor readers."""
        self._downloader = downloader
        self._readers = tuple(readers)

    def _pins(self) -> dict[str, PinnedFile]:
        """Return the distinct pinned files of all readers by file id."""
        return {p.file_id: p for r in self._readers for p in r.pins()}

    def _acquire(self) -> dict[str, AcquiredFile]:
        """Acquire every pinned file (reuse verified copies, download otherwise)."""
        return {fid: self._downloader.acquire(pin) for fid, pin in sorted(self._pins().items())}

    def inputs(self) -> Mapping[str, str]:
        """Return file_id -> sha256 of every input."""
        return {fid: got.sha256 for fid, got in self._acquire().items()}

    def load(self) -> ExternalLoad:
        """Read every reader's activity and occupation rows and hash them."""
        acquired = self._acquire()
        inputs = {fid: got.sha256 for fid, got in acquired.items()}
        paths = {fid: got.path for fid, got in acquired.items()}
        quality = DataQualityReport()
        with log_duration(_logger, "usage tables read", readers=len(self._readers)) as out:
            activity = concat_typed(
                (r.activity_frame(paths, quality) for r in self._readers), USAGE_ACTIVITY_METRICS
            )
            occupation = concat_typed(
                (r.occupation_frame(paths, quality) for r in self._readers),
                USAGE_OCCUPATION_METRICS,
            )
            out.update(activity=len(activity), occupation=len(occupation))
        quality.clean_rows[USAGE_ACTIVITY_METRICS.name] = len(activity)
        quality.clean_rows[USAGE_OCCUPATION_METRICS.name] = len(occupation)
        if quality.issues:
            _logger.warning(
                "usage rows repaired or dropped",
                extra=kv(issues=[(i.rule, i.count) for i in quality.issues]),
            )
        return ExternalLoad(
            snapshot_id="usage-" + fingerprint(inputs)[:26],
            tables=(
                TableFrame(
                    UsageActivityMetric,
                    USAGE_ACTIVITY_METRICS,
                    with_content_hash(activity, USAGE_ACTIVITY_METRICS),
                ),
                TableFrame(
                    UsageOccupationMetric,
                    USAGE_OCCUPATION_METRICS,
                    with_content_hash(occupation, USAGE_OCCUPATION_METRICS),
                ),
            ),
            quality=quality,
            inputs=inputs,
        )
