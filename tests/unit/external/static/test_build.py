"""Build orchestration: ten deterministic files, inputs per file, check, budget, coverage."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.external.static import build
from risk_radar.external.static.build import StaticInputs, build_files, check_files, write_files
from risk_radar.knowledge.curated import CuratedLoader
from risk_radar.knowledge.sources import SourceCatalog

FILES = {
    "oai_signals": ("openai_signals", "a" * 64, "v3.0"),
    "oai_jobs": ("openai_jobs", "b" * 64, "2026-04"),
    "ms_wwai_iwa": ("ms_working_with_ai", "c" * 64, "v1.1"),
    "google_atlas": ("google_atlas", "d" * 64, "v1.0"),
    "onet": ("onet", "e" * 64, "30.2"),
    "charlotin": ("charlotin", "f" * 64, "snapshot"),
    "natural_earth": ("natural_earth", "1" * 64, "5.1.1"),
    "mitre_atlas": ("mitre_atlas", "2" * 64, "2026.09"),
}
DOTS = {
    "grid": {"step": 1.5, "lon0": -180, "lat0": 90, "cols": 240, "rows": 100},
    "countries": {"US": [4000]},
    "unassigned": [],
    "points": {"AD": [1.5, 42.5], "MT": [14.4, 35.9]},
}
TACTICS = {"tactics": [{"id": "AML.TA0002", "name": "Reconnaissance"}]}


def _inputs(frames, world_dots: dict | None = None) -> StaticInputs:
    """Return inputs over the in-memory vendor frames and the packaged registry."""
    curated = CuratedLoader().load()
    cases = pd.DataFrame(
        [(date(2026, 11, 3), ("Lawyer",), ("Fabricated",), "Warning")],
        columns=["decision_date", "parties", "categories", "outcome"],
    )
    return StaticInputs(
        catalog=SourceCatalog(),
        curated=curated,
        gwas=frames.gwas,
        usage={
            "openai": frames.openai,
            "microsoft": frames.microsoft,
            "anthropic": frames.anthropic,
            "google": frames.google,
        },
        legal_cases=cases,
        files=FILES,
        world_dots=DOTS if world_dots is None else world_dots,
        atlas_tactics=TACTICS,
    )


def test_build_is_deterministic_with_envelopes(frames) -> None:
    """Two builds give identical bytes; every file carries the registry hash and its inputs."""
    first, second = build_files(_inputs(frames)), build_files(_inputs(frames))
    assert first == second
    assert sorted(first) == sorted(f"{n}.json" for n in build.FILE_SOURCES)
    catalog = SourceCatalog()
    for data in first.values():
        doc = json.loads(data)
        assert doc["schema_version"] == 1
        assert doc["registry_sha256"] == catalog.registry_sha256
        assert set(doc["source_ids"]) <= {s.id for s in catalog.all()}
    activities = json.loads(first["usage-activities.json"])
    assert activities["inputs"] == {
        "oai_signals": "a" * 64,
        "ms_wwai_iwa": "c" * 64,
        "onet": "e" * 64,
    }
    assert json.loads(first["sources.json"])["inputs"] == {
        "knowledge/sources.yaml": catalog.registry_sha256
    }


def test_check_reports_stale_missing_and_stray(frames, tmp_path: Path) -> None:
    """--check finds changed, missing and unexpected files; a fresh write is clean."""
    files = build_files(_inputs(frames))
    assert check_files(files, tmp_path) == sorted(files)
    write_files(files, tmp_path)
    assert check_files(files, tmp_path) == []
    (tmp_path / "sources.json").write_bytes(b"{}\n")
    (tmp_path / "old.json").write_bytes(b"{}\n")
    assert check_files(files, tmp_path) == ["sources.json", "old.json"]


def test_size_budget(frames, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exceeding the budget fails the build."""
    monkeypatch.setattr(build, "SIZE_BUDGET_BYTES", 100)
    with pytest.raises(DataQualityError):
        build_files(_inputs(frames))


def test_atlas_tactics_carry_the_pinned_release(frames) -> None:
    """atlas-tactics.json takes its release from the pinned file version."""
    doc = json.loads(build_files(_inputs(frames))["atlas-tactics.json"])
    assert doc["data"] == {"release": "2026.09", **TACTICS}
    assert doc["inputs"] == {"mitre_atlas": "2" * 64}


def test_uncovered_geography_country_fails(frames) -> None:
    """A usage-geography country missing from the dot map stops the build."""
    with pytest.raises(DataQualityError):
        build_files(_inputs(frames, {**DOTS, "countries": {}, "points": {}}))
