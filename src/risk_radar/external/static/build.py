"""Builds the ten labs JSON files from collected inputs; compares or writes them."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.external.static import usage
from risk_radar.external.static.catalog import safety_cards_data, sources_data
from risk_radar.external.static.fmt import dumps, envelope
from risk_radar.external.static.legal import legal_data
from risk_radar.external.static.world_dots import check_coverage
from risk_radar.knowledge.curated import CuratedData
from risk_radar.knowledge.sources import SourceCatalog

_logger = get_logger(__name__)

#: Total size budget of the labs files (design §5.2).
SIZE_BUDGET_BYTES = 1_500_000
#: Default output directory, relative to the repository root.
DEFAULT_OUT = Path("frontend/public/data/labs")

#: File name (without .json) -> registry source ids it draws on.
FILE_SOURCES: dict[str, tuple[str, ...]] = {
    "sources": (),
    "usage-activities": ("onet", "openai_signals", "ms_working_with_ai", "anthropic_aei"),
    "usage-automation": ("anthropic_aei", "openai_signals", "google_atlas"),
    "usage-work-share": ("openai_signals", "anthropic_aei", "google_atlas"),
    "usage-geography": ("ms_ai_diffusion", "google_atlas", "anthropic_aei", "openai_signals"),
    "usage-occupations": ("google_atlas", "anthropic_aei", "ms_working_with_ai", "openai_jobs"),
    "legal-ai-cases": ("charlotin",),
    "safety-cards": ("safety_cards",),
    "world-dots": ("natural_earth",),
    "atlas-tactics": ("mitre_atlas",),
}


@dataclass(frozen=True)
class StaticInputs:
    """Everything the builder needs, already read and cleaned by the readers."""

    catalog: SourceCatalog
    curated: CuratedData
    gwas: pd.DataFrame
    usage: Mapping[str, Mapping[str, pd.DataFrame]]
    legal_cases: pd.DataFrame
    #: file_id -> (source_id, sha256, version) of every pinned file read.
    files: Mapping[str, tuple[str, str, str]]
    #: Rasterised dot map (world_dots.rasterize output).
    world_dots: Mapping[str, Any]
    #: Ordered ATLAS tactics (atlas_tactics.tactic_order output).
    atlas_tactics: Mapping[str, Any]


def _inputs(name: str, inputs: StaticInputs) -> dict[str, str]:
    """Return file_id -> sha256 of the pinned files behind one usage or legal output."""
    wanted = set(FILE_SOURCES[name])
    return {fid: sha for fid, (source, sha, _) in inputs.files.items() if source in wanted}


def _document(catalog: SourceCatalog, name: str, inputs: Mapping[str, str], data: Any) -> bytes:
    """Return the serialised envelope of one labs file."""
    return dumps(
        envelope(
            registry_sha256=catalog.registry_sha256,
            source_ids=FILE_SOURCES[name],
            inputs=inputs,
            data=data,
        )
    )


def build_catalog_files(catalog: SourceCatalog, curated: CuratedData) -> dict[str, bytes]:
    """Return sources.json and safety-cards.json, built from the curated YAML alone."""
    return {
        "sources.json": _document(
            catalog,
            "sources",
            {"knowledge/sources.yaml": catalog.registry_sha256},
            sources_data(catalog),
        ),
        "safety-cards.json": _document(
            catalog,
            "safety-cards",
            {"knowledge/safety_cards.yaml": curated.hashes["safety_cards.yaml"]},
            safety_cards_data(curated.safety_cards),
        ),
    }


def _version(inputs: StaticInputs, file_id: str) -> str:
    """Return the pinned version of one file id."""
    return inputs.files[file_id][2]


def build_files(inputs: StaticInputs) -> dict[str, bytes]:
    """Return `<name>.json` -> bytes for all ten files; raise if over budget or uncovered."""
    u = inputs.usage
    builders: dict[str, Callable[[], Mapping[str, Any]]] = {
        "usage-activities": lambda: usage.activities_data(
            inputs.gwas,
            u["openai"],
            u["microsoft"],
            u["anthropic"],
            openai_release=_version(inputs, "oai_signals"),
            microsoft_release=_version(inputs, "ms_wwai_iwa"),
        ),
        "usage-automation": lambda: usage.automation_data(u["anthropic"], u["openai"], u["google"]),
        "usage-work-share": lambda: usage.work_share_data(u["openai"], u["anthropic"], u["google"]),
        "usage-geography": lambda: usage.geography_data(
            u["microsoft"], u["google"], u["anthropic"], u["openai"]
        ),
        "usage-occupations": lambda: usage.occupations_data(
            u["google"], u["anthropic"], u["microsoft"], u["openai"]
        ),
        "legal-ai-cases": lambda: legal_data(inputs.legal_cases),
        "world-dots": lambda: inputs.world_dots,
        "atlas-tactics": lambda: {
            "release": _version(inputs, "mitre_atlas"),
            **inputs.atlas_tactics,
        },
    }
    files = build_catalog_files(inputs.catalog, inputs.curated)
    for name, build in builders.items():
        data = build()
        if name == "usage-geography":
            check_coverage(inputs.world_dots, (c["iso2"] for c in data["countries"]))
        files[f"{name}.json"] = _document(inputs.catalog, name, _inputs(name, inputs), data)
    total = sum(len(b) for b in files.values())
    _logger.info(
        "labs files built", extra=kv(bytes=total, sizes={k: len(v) for k, v in files.items()})
    )
    if total > SIZE_BUDGET_BYTES:
        raise DataQualityError(
            "labs files exceed the size budget",
            details={"bytes": total, "budget": SIZE_BUDGET_BYTES},
        )
    return files


def check_files(files: Mapping[str, bytes], out_dir: Path) -> list[str]:
    """Return names whose committed copy is missing or different, plus stray .json files."""
    stale = [name for name, data in sorted(files.items()) if _read(out_dir / name) != data]
    stray = (
        sorted(p.name for p in out_dir.glob("*.json") if p.name not in files)
        if out_dir.is_dir()
        else []
    )
    return stale + stray


def write_files(files: Mapping[str, bytes], out_dir: Path) -> None:
    """Write every file (bytes as built) into `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (out_dir / name).write_bytes(data)


def _read(path: Path) -> bytes | None:
    """Return a file's bytes, or None when it does not exist."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
