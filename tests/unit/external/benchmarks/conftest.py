"""Benchmark test fixtures: fixture paths, an org map, a fake downloader and curated data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from risk_radar.external.base import AcquiredFile, PinnedFile, Provenance, file_sha256
from risk_radar.knowledge.curated import CuratedData, CuratedLoader, OrgMap, OrgMapFile

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "external"

ORG_MAPPINGS = {
    "OpenAI": "openai",
    "Anthropic": "anthropic",
    "Google": "google",
    "Google DeepMind": "google-deepmind",
    "Meta AI": "meta",
    "xAI": "xai",
    "Stability AI": "stability-ai",
    "Stability": "stability-ai",
}

FMTI_FILES = {
    "fmti_2023_10": FIXTURES / "fmti" / "October2023_scores.csv",
    "fmti_2024_05": FIXTURES / "fmti" / "May2024_scores.csv",
    "fmti_2025_12": FIXTURES / "fmti" / "Dec2025_scores.csv",
    "fmti_2025_12_indicators": FIXTURES / "fmti" / "Dec2025_indicators.csv",
}
EPOCH_FILE = FIXTURES / "epoch" / "notable_ai_models.csv"

FLI = {
    "version": 1,
    "editions": [
        {
            "edition": "2026-07",
            "published": "2026-07-07",
            "url": "https://futureoflife.org/ai-safety-index-summer-2026/",
            "grades": [
                {
                    "company": "Anthropic",
                    "organization_key": "Anthropic",
                    "overall_grade": "C+",
                    "overall_score": 2.66,
                    "domains": {"Risk Assessment": "C+", "Existential Safety": "D+"},
                }
            ],
        }
    ],
}


@dataclass
class FakeDownloader:
    """Serves local fixture files as if they had been acquired (no network)."""

    files: dict[str, Path]

    def path_of(self, pinned: PinnedFile) -> Path:
        """Return the fixture path of a pinned file."""
        return self.files[pinned.file_id]

    def acquire(self, pinned: PinnedFile) -> AcquiredFile:
        """Return the fixture file with its real SHA-256."""
        path = self.files[pinned.file_id]
        sha = file_sha256(path)
        provenance = Provenance(
            file_id=pinned.file_id,
            source_id=pinned.source_id,
            url=pinned.url,
            version=pinned.version,
            sha256=sha,
            size_bytes=path.stat().st_size,
            fetched_at="2026-12-07T00:00:00+00:00",
        )
        return AcquiredFile(path, sha, True, provenance)


@pytest.fixture
def org_map() -> OrgMap:
    """Return an org map covering the fixture companies."""
    return OrgMap(OrgMapFile(version=1, mappings=ORG_MAPPINGS))


@pytest.fixture
def fmti_paths() -> dict[str, Path]:
    """Return the FMTI fixture paths keyed by file id."""
    return dict(FMTI_FILES)


@pytest.fixture
def downloader() -> FakeDownloader:
    """Return a downloader serving every benchmark fixture."""
    return FakeDownloader({**FMTI_FILES, "epoch_notable": EPOCH_FILE})


@pytest.fixture
def curated(tmp_path: Path) -> CuratedData:
    """Write a minimal curated tree (one FLI edition, the fixture org map) and load it."""
    root = tmp_path / "knowledge"
    (root / "disclosures").mkdir(parents=True)
    for vendor in ("openai", "anthropic", "google", "microsoft", "meta"):
        (root / "disclosures" / f"{vendor}.yaml").write_text(
            yaml.safe_dump({"version": 1, "vendor": vendor, "entries": []}), encoding="utf-8"
        )
    (root / "safety_cards.yaml").write_text("version: 1\ncards: []\n", encoding="utf-8")
    (root / "fli_index.yaml").write_text(yaml.safe_dump(FLI), encoding="utf-8")
    (root / "org_map.yaml").write_text(
        yaml.safe_dump({"version": 1, "mappings": ORG_MAPPINGS}), encoding="utf-8"
    )
    (root / "geo_aliases.yaml").write_text(
        "version: 1\naliases: {}\nignore: []\n", encoding="utf-8"
    )
    return CuratedLoader(root).load()
