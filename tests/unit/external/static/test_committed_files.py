"""Committed labs files match the registry and curated data: catalog bytes, ids, size, set."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from risk_radar.external.static.build import (
    DEFAULT_OUT,
    FILE_SOURCES,
    SIZE_BUDGET_BYTES,
    build_catalog_files,
)
from risk_radar.knowledge.curated import CuratedLoader
from risk_radar.knowledge.sources import SourceCatalog

LABS = Path(__file__).resolve().parents[4] / DEFAULT_OUT


def test_committed_files_match_the_registry() -> None:
    """Every file cites registered sources and the current registry hash (rebuild after editing)."""
    catalog = SourceCatalog()
    ids = {s.id for s in catalog.all()}
    names = sorted(p.name for p in LABS.glob("*.json"))
    assert names == sorted(f"{n}.json" for n in FILE_SOURCES)
    for name in names:
        doc = json.loads((LABS / name).read_text(encoding="utf-8"))
        assert doc["schema_version"] == 1
        assert doc["registry_sha256"] == catalog.registry_sha256, (
            f"{name}: run tools/build_vendor_static.py"
        )
        assert set(doc["source_ids"]) <= ids, name
    sources = json.loads((LABS / "sources.json").read_text(encoding="utf-8"))["data"]["sources"]
    assert [s["id"] for s in sources] == [s.id for s in catalog.all()]


def test_size_budget() -> None:
    """The committed files stay within 1.5 MB."""
    assert sum(p.stat().st_size for p in LABS.glob("*.json")) <= SIZE_BUDGET_BYTES


def _stale_catalog_files(labs: Path) -> list[str]:
    """Return catalog files in `labs` that differ from a rebuild of the curated YAML."""
    files = build_catalog_files(SourceCatalog(), CuratedLoader().load())
    return [name for name, data in sorted(files.items()) if (labs / name).read_bytes() != data]


def test_committed_catalog_files_match_the_curated_yaml() -> None:
    """sources.json and safety-cards.json equal a rebuild from the current YAML."""
    assert _stale_catalog_files(LABS) == [], "run tools/build_vendor_static.py"


def test_catalog_check_detects_an_edited_copy(tmp_path: Path) -> None:
    """A one-character change in a copied catalog file is reported as stale."""
    for name in ("sources.json", "safety-cards.json"):
        shutil.copyfile(LABS / name, tmp_path / name)
    text = (tmp_path / "safety-cards.json").read_text(encoding="utf-8")
    (tmp_path / "safety-cards.json").write_text(text.replace("e", "E", 1), encoding="utf-8")
    assert _stale_catalog_files(tmp_path) == ["safety-cards.json"]


def _owner(lon: float, lat: float) -> str | None:
    """Return the country owning the committed dot-map cell under (lon, lat), if any."""
    dots = json.loads((LABS / "world-dots.json").read_text(encoding="utf-8"))["data"]
    grid = dots["grid"]
    col = int((lon - grid["lon0"]) // grid["step"])
    row = int((grid["lat0"] - lat) // grid["step"])
    cell = row * grid["cols"] + col
    return next((code for code, cells in dots["countries"].items() if cell in cells), None)


def test_committed_world_dots_place_known_landmarks() -> None:
    """Berlin is DE, Sydney is AU, the mid-Atlantic is sea; SG and GI are on the map."""
    assert _owner(13.4, 52.5) == "DE"
    assert _owner(151.2, -33.9) == "AU"
    assert _owner(-30.0, 30.0) is None
    dots = json.loads((LABS / "world-dots.json").read_text(encoding="utf-8"))["data"]
    for code in ("SG", "GI"):
        assert code in dots["countries"] or code in dots["points"], code
