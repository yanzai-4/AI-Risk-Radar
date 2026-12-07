"""Usage reader fixtures: real-format sample files packed like the pinned downloads."""

from __future__ import annotations

import hashlib
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from risk_radar.external.base import AcquiredFile, PinnedFile, Provenance
from risk_radar.knowledge.curated import CuratedLoader, GeoAliases

FIX = Path(__file__).resolve().parents[3] / "fixtures" / "external"

#: Microsoft AI Diffusion sample (written Mac Roman encoded, like the real file).
MS_DIFFUSION_TEXT = (
    "Economy,H1 2025 AI Diffusion,H2 2025 AI Diffusion,Q1 2026 AI Diffusion,Q2 2026 AI Diffusion\n"
    "United Arab Emirates,59.40%,64.00%,70.10%,73.3%\n"
    "Singapore,58.60%,60.90%,63.40%,64.3%\n"
    "Türkiye,13.40%,14.60%,17.40%,18.9%\n"
    "Congo (DRC),7.00%,7.80%,8.70%,9.1%\n"
    "World,30.00%,32.00%,34.00%,35.0%\n"
)


def pin(file_id: str, version: str = "v") -> PinnedFile:
    """Return a pinned file description for tests."""
    return PinnedFile(
        file_id=file_id,
        source_id=file_id,
        url="https://example.test/" + file_id,
        filename=file_id,
        version=version,
        sha256=None,
    )


@pytest.fixture
def make_pin() -> Callable[..., PinnedFile]:
    """Return the `pin` builder."""
    return pin


def _zip(target: Path, folder: Path, prefix: str) -> Path:
    """Zip every file of `folder` under `prefix` (plus a macOS metadata entry to ignore)."""
    with zipfile.ZipFile(target, "w") as archive:
        for path in sorted(folder.iterdir()):
            archive.write(path, prefix + path.name)
        archive.writestr("__MACOSX/" + prefix + "._junk.csv", "junk")
    return target


@pytest.fixture
def usage_paths(tmp_path: Path) -> dict[str, Path]:
    """Return file_id -> local path for every usage fixture (zips built on the fly)."""
    diffusion = tmp_path / "ms_ai_diffusion.csv"
    diffusion.write_bytes(MS_DIFFUSION_TEXT.replace("\n", "\r\n").encode("mac_roman"))
    return {
        "oai_signals": _zip(
            tmp_path / "signals.zip", FIX / "openai" / "public_release_csv", "public_release_csv/"
        ),
        "oai_jobs": _zip(
            tmp_path / "jobs.zip",
            FIX / "openai" / "ai-job-transition-framework-data-download",
            "ai-job-transition-framework-data-download/",
        ),
        "google_atlas": _zip(tmp_path / "atlas.zip", FIX / "google", ""),
        "ms_wwai_iwa": FIX / "microsoft" / "ms_wwai_iwa_metrics.csv",
        "ms_wwai_soc": FIX / "microsoft" / "ms_wwai_soc_metrics.csv",
        "ms_wwai_applicability": FIX / "microsoft" / "ms_wwai_ai_applicability_scores.csv",
        "ms_diffusion": diffusion,
        "aei_v6_claude_ai": FIX / "anthropic" / "aei_v6_claude_ai.csv",
        "aei_v6_1p_api": FIX / "anthropic" / "aei_v6_1p_api.csv",
        "aei_v5_claude_ai": FIX / "anthropic" / "aei_v5_raw.csv",
        "aei_v4_claude_ai": FIX / "anthropic" / "aei_v4_raw.csv",
    }


@pytest.fixture(scope="session")
def geo() -> GeoAliases:
    """Return the packaged country alias map."""
    return CuratedLoader().load().geo


@dataclass
class FakeDownloader:
    """Maps file ids to local files and records acquisitions (no network)."""

    files: dict[str, Path]
    calls: list[str] = field(default_factory=list)

    def acquire(self, pinned: PinnedFile) -> AcquiredFile:
        """Return the mapped local file with its real hash."""
        self.calls.append(pinned.file_id)
        path = self.files[pinned.file_id]
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        prov = Provenance(pinned.file_id, pinned.source_id, pinned.url, pinned.version, sha, 1, "t")
        return AcquiredFile(path, sha, True, prov)


@pytest.fixture
def make_downloader() -> type[FakeDownloader]:
    """Return the fake downloader class."""
    return FakeDownloader
