"""DisclosureSource: frame contents, inputs, unmapped vendors and idempotent synchronisation."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import VendorDisclosure
from risk_radar.db.session import Database
from risk_radar.domain.external import VENDORS
from risk_radar.external.base import ExternalTableSource
from risk_radar.external.disclosures.source import CURATED_FILES, DisclosureSource
from risk_radar.external.schema import VENDOR_DISCLOSURES, disclosure_point_id
from risk_radar.ingestion.schema import frame_to_records
from risk_radar.knowledge.curated import CuratedData, CuratedLoader

CURATED = Path(__file__).resolve().parents[3] / "fixtures" / "external" / "disclosures" / "curated"
MISUSE = "4. Malicious Actors & Misuse"
SAFETY = "7. AI system safety, failures, and limitations"


@pytest.fixture
def curated() -> CuratedData:
    """Load the fixture tree."""
    return CuratedLoader(CURATED).load()


def _copy(tmp_path: Path) -> Path:
    """Copy the fixture tree so a test can edit it."""
    return Path(shutil.copytree(CURATED, tmp_path / "curated"))


def _sync(db: Database, curated: CuratedData) -> list[int]:
    """Load and sync once; return [writes, updated]."""
    load = DisclosureSource(curated, curated.org_map).load()
    (table,) = load.tables
    stats = BulkSynchronizer(db).sync(
        VendorDisclosure, frame_to_records(table.frame, table.spec), snapshot_id=load.snapshot_id
    )
    return [stats.writes, stats.updated]


def test_load_returns_one_valid_frame(curated: CuratedData) -> None:
    """Every curated entry becomes one typed row with derived point id, domain and slug."""
    source: ExternalTableSource = DisclosureSource(curated, curated.org_map)
    load = source.load()
    (table,) = load.tables
    assert table.model is VendorDisclosure
    assert table.spec is VENDOR_DISCLOSURES
    VENDOR_DISCLOSURES.validate(table.frame)
    rows = {r["disclosure_id"]: r for r in frame_to_records(table.frame, VENDOR_DISCLOSURES)}
    assert len(rows) == 9
    fish = rows["openai-2026-fish-food"]
    assert fish["point_id"] == disclosure_point_id("openai-2026-fish-food")
    assert fish["mit_subdomain"] == "4.1. Disinformation, surveillance, and influence at scale"
    assert fish["mit_risk_domain"] == MISUSE
    assert fish["organization_slug"] == "openai"
    assert fish["published_date"] == date(2026, 2, 1)
    assert fish["models"] == ["ChatGPT", "Sora"]
    assert fish["setting"] is None
    assert fish["incident_date"] is None
    token = rows["openai-2026-github-token-public-repo"]
    assert token["setting"] == "internal_deployment"
    assert token["ai_role"] == "agent"
    assert token["incident_date"] == date(2026, 5, 27)
    assert token["mit_risk_domain"] == SAFETY
    assert token["models"] == []
    assert rows["anthropic-2026-mythos-5-pypi-package"]["organization_slug"] == "anthropic"


def test_inputs_are_the_vendor_files_and_the_org_map(curated: CuratedData) -> None:
    """Inputs are the six curated hashes; the snapshot id is short and derived from them."""
    source = DisclosureSource(curated, curated.org_map)
    inputs = source.inputs()
    assert list(CURATED_FILES) == [*(f"disclosures/{v}.yaml" for v in VENDORS), "org_map.yaml"]
    assert inputs == {f"curated/{name}": curated.hashes[name] for name in CURATED_FILES}
    load = source.load()
    assert dict(load.inputs) == inputs
    assert load.snapshot_id.startswith("disclosures-")
    assert len(load.snapshot_id) == 28
    assert source.cleaning_version == "1"


def test_unmapped_vendor_is_kept_and_counted(curated: CuratedData) -> None:
    """A vendor missing from the org map keeps its rows with a null slug and is reported."""
    load = DisclosureSource(curated, curated.org_map).load()
    rows = frame_to_records(load.tables[0].frame, VENDOR_DISCLOSURES)
    meta = [r for r in rows if r["vendor"] == "meta"]
    assert len(meta) == 1
    assert meta[0]["organization_slug"] is None
    assert load.quality.count("vendor_disclosures", "vendor_unmapped") == 1
    assert load.quality.raw_rows == {"vendor_disclosures": 9}
    assert load.quality.clean_rows == {"vendor_disclosures": 9}


def test_empty_files_give_an_empty_valid_frame(tmp_path: Path, sqlite_db: Database) -> None:
    """With no entries at all the frame is empty, valid and writes nothing."""
    root = _copy(tmp_path)
    for vendor in VENDORS:
        (root / "disclosures" / f"{vendor}.yaml").write_text(
            yaml.safe_dump({"version": 1, "vendor": vendor, "entries": []}), encoding="utf-8"
        )
    curated = CuratedLoader(root).load()
    load = DisclosureSource(curated, curated.org_map).load()
    assert len(load.tables[0].frame) == 0
    VENDOR_DISCLOSURES.validate(load.tables[0].frame)
    assert _sync(sqlite_db, curated) == [0, 0]


def test_second_sync_writes_nothing(curated: CuratedData, sqlite_db: Database) -> None:
    """Loading the same curated data twice writes every row once and nothing the second time."""
    assert _sync(sqlite_db, curated)[0] == 9
    assert _sync(sqlite_db, curated) == [0, 0]


def test_edited_entry_updates_only_that_row(tmp_path: Path, sqlite_db: Database) -> None:
    """Editing one summary changes that file's input hash and updates exactly one row."""
    original = CuratedLoader(CURATED).load()
    _sync(sqlite_db, original)
    root = _copy(tmp_path)
    path = root / "disclosures" / "openai.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["entries"][0]["summary"] = "Rybar-linked accounts used ChatGPT as a content farm."
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    edited = CuratedLoader(root).load()
    before = DisclosureSource(original, original.org_map).inputs()
    after = DisclosureSource(edited, edited.org_map).inputs()
    assert {k for k in before if before[k] != after[k]} == {"curated/disclosures/openai.yaml"}
    assert _sync(sqlite_db, edited) == [1, 1]
