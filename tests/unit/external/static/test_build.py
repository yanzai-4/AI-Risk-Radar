"""Build orchestration: eight deterministic files, inputs per file, check and size budget."""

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
}


def _inputs(frames) -> StaticInputs:
    """Return inputs over the in-memory vendor frames and the packaged registry."""
    curated = CuratedLoader().load()
    cases = pd.DataFrame(
        [(date(2026, 11, 3), ("Lawyer",), ("Fabricated",), "Warning")],
        columns=["decision_date", "parties", "categories", "outcome"],
    )
    return StaticInputs(
        catalog=SourceCatalog(),
        safety_cards=curated.safety_cards,
        safety_cards_sha256=curated.hashes["safety_cards.yaml"],
        gwas=frames.gwas,
        usage={
            "openai": frames.openai,
            "microsoft": frames.microsoft,
            "anthropic": frames.anthropic,
            "google": frames.google,
        },
        legal_cases=cases,
        files=FILES,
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
