"""Committed labs files agree with the registry: hash, source ids, size budget, file set."""

from __future__ import annotations

import json
from pathlib import Path

from risk_radar.external.static.build import DEFAULT_OUT, FILE_SOURCES, SIZE_BUDGET_BYTES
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
