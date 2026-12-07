"""OnetSource: activity hierarchy, occupation weights, quality counts, idempotent loads."""

from __future__ import annotations

import hashlib
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.errors import DataQualityError
from risk_radar.external.base import AcquiredFile, PinnedFile, Provenance
from risk_radar.external.onet.reference import (
    OnetSource,
    read_activities,
    read_gwas,
    read_occupation_activities,
)
from risk_radar.external.schema import OCCUPATION_ACTIVITIES, ONET_ACTIVITIES, onet_point_id
from risk_radar.ingestion.schema import DataQualityReport

FIX = Path(__file__).resolve().parents[3] / "fixtures" / "external" / "onet"


def build_zip(target: Path) -> Path:
    """Zip the three O*NET fixture files under db_30_2_text/ like the real archive."""
    with zipfile.ZipFile(target, "w") as archive:
        for path in sorted((FIX / "db_30_2_text").iterdir()):
            archive.write(path, f"db_30_2_text/{path.name}")
    return target


@dataclass
class FakeDownloader:
    """Maps file ids to local files and counts acquisitions (no network)."""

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
def onet_zip(tmp_path: Path) -> Path:
    """Return the fixture archive."""
    return build_zip(tmp_path / "onet.zip")


def test_activities_hierarchy_and_quality(onet_zip: Path) -> None:
    """3 GWAs, 3 IWAs and 5 DWAs survive; orphans are dropped and counted."""
    quality = DataQualityReport()
    frame = read_activities(onet_zip, quality)
    ONET_ACTIVITIES.validate(frame.assign(content_hash="x"))
    assert frame["level"].value_counts().to_dict() == {"DWA": 5, "GWA": 3, "IWA": 3}
    rows = frame.set_index("code")
    assert pd_isna(rows.loc["4.A.1.a.1", "parent_code"])
    assert rows.loc["4.A.1.a.1.I04", "parent_code"] == "4.A.1.a.1"
    assert rows.loc["4.A.4.a.8.I03.D02", "parent_code"] == "4.A.4.a.8.I03"
    assert rows.loc["4.A.3.b.1", "title"] == "Working with Computers"
    assert int(rows.loc["4.A.1.a.1.I04", "point_id"]) == onet_point_id("4.A.1.a.1.I04")
    assert quality.count("onet_activities", "iwa_unknown_parent") == 1
    assert quality.count("onet_activities", "dwa_unknown_parent") == 1
    assert quality.clean_rows["onet_activities"] == 11
    assert read_gwas(onet_zip)["code"].tolist() == ["4.A.1.a.1", "4.A.3.b.1", "4.A.4.a.8"]


def pd_isna(value: object) -> bool:
    """Return True for pandas missing values."""
    import pandas as pd

    return bool(pd.isna(value))


def test_occupation_weights_are_normalised() -> None:
    """Weights sum to 1 per occupation; zero, unknown and invalid pairs are dropped."""
    quality = DataQualityReport()
    frame = read_occupation_activities(
        FIX / "ms_wwai_soc_to_iwas.csv",
        FIX / "ms_wwai_soc_iwa_weights.csv",
        {"4.A.1.a.1.I04", "4.A.3.b.1.I01", "4.A.4.a.8.I03"},
        quality,
    )
    OCCUPATION_ACTIVITIES.validate(frame.assign(content_hash="x"))
    got = {(r.soc_code, r.iwa_code): round(r.weight, 6) for r in frame.itertuples()}
    assert got == {
        ("15-1211", "4.A.3.b.1.I01"): 0.793704,
        ("15-1211", "4.A.1.a.1.I04"): 0.206296,
        ("43-4051", "4.A.4.a.8.I03"): 1.0,
    }
    assert quality.count("occupation_activities", "invalid_soc") == 1
    assert quality.count("occupation_activities", "unknown_iwa") == 1
    assert quality.count("occupation_activities", "zero_weight") == 1


def test_missing_column_raises(tmp_path: Path) -> None:
    """A weight table without 'SOC Code' is rejected."""
    bad = tmp_path / "w.csv"
    bad.write_text("Code,4.A.1.a.1.I04\n15-1211,1\n", encoding="utf-8")
    with pytest.raises(DataQualityError):
        read_occupation_activities(FIX / "ms_wwai_soc_to_iwas.csv", bad, set(), DataQualityReport())


def test_source_load_is_deterministic(onet_zip: Path) -> None:
    """Inputs are the three hashes; two loads yield identical frames and snapshot ids."""
    downloader = FakeDownloader(
        {
            "onet": onet_zip,
            "ms_wwai_soc_to_iwas": FIX / "ms_wwai_soc_to_iwas.csv",
            "ms_wwai_soc_iwa_weights": FIX / "ms_wwai_soc_iwa_weights.csv",
        }
    )
    source = OnetSource(downloader, ExternalSourcesSettings(_env_file=None))
    assert source.cleaning_version == "1"
    assert set(source.inputs()) == {"onet", "ms_wwai_soc_to_iwas", "ms_wwai_soc_iwa_weights"}
    first, second = source.load(), source.load()
    assert first.snapshot_id == second.snapshot_id
    assert len(first.snapshot_id) <= 32
    for a, b in zip(first.tables, second.tables, strict=True):
        a.spec.validate(a.frame)
        assert a.frame["content_hash"].tolist() == b.frame["content_hash"].tolist()
    assert [t.spec.name for t in first.tables] == ["onet_activities", "occupation_activities"]
