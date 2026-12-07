"""ATLAS test fixtures: the mini YAML, its parsed document and a fake downloader."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from risk_radar.external.atlas.reader import AtlasSource
from risk_radar.external.base import AcquiredFile, PinnedFile, Provenance, file_sha256

MINI = Path(__file__).resolve().parents[3] / "fixtures" / "external" / "atlas" / "atlas_mini.yaml"
PIN = PinnedFile(
    file_id="mitre_atlas",
    source_id="mitre_atlas",
    url="https://raw.githubusercontent.com/mitre-atlas/atlas-data/v2026.09/dist/v6/ATLAS-2026.09.yaml",
    filename="ATLAS-2026.09.yaml",
    version="2026.09",
    sha256=None,
)


@dataclass
class FakeDownloader:
    """Serves one local file for every pin (no network)."""

    path: Path

    def path_of(self, pinned: PinnedFile) -> Path:
        """Return the served path."""
        return self.path

    def acquire(self, pinned: PinnedFile) -> AcquiredFile:
        """Return the served file with its real SHA-256."""
        sha = file_sha256(self.path)
        provenance = Provenance(
            pinned.file_id,
            pinned.source_id,
            pinned.url,
            pinned.version,
            sha,
            self.path.stat().st_size,
            "2026-12-07T00:00:00+00:00",
        )
        return AcquiredFile(self.path, sha, True, provenance)


@pytest.fixture
def mini_doc() -> dict[str, Any]:
    """Return the parsed mini YAML (tests mutate a fresh copy)."""
    return yaml.safe_load(MINI.read_text(encoding="utf-8"))


@pytest.fixture
def write_doc(tmp_path: Path):
    """Return a function that writes a document to a temp YAML file and returns its path."""

    def write(doc: Any) -> Path:
        """Dump `doc` to a fresh YAML file."""
        path = tmp_path / "atlas.yaml"
        path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
        return path

    return write


@pytest.fixture
def make_source() -> Callable[..., AtlasSource]:
    """Return a factory building an AtlasSource over a file and a pin version."""

    def make(path: Path = MINI, version: str = "2026.09") -> AtlasSource:
        """Build the source (fake downloader, pin with the given version)."""
        return AtlasSource(FakeDownloader(path), replace(PIN, version=version))  # type: ignore[arg-type]

    return make
