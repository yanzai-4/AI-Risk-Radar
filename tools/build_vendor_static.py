"""Build the static labs JSON files (frontend/public/data/labs) from the pinned vendor data.

Usage:
  .venv/Scripts/python.exe tools/build_vendor_static.py          # write the files
  .venv/Scripts/python.exe tools/build_vendor_static.py --check  # exit 1 when files are stale
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import yaml

from risk_radar.container import Container
from risk_radar.core.config import Settings
from risk_radar.external.base import pinned_files
from risk_radar.external.legal.charlotin import read_cases
from risk_radar.external.onet.reference import read_gwas
from risk_radar.external.static.atlas_tactics import tactic_order
from risk_radar.external.static.build import (
    DEFAULT_OUT,
    StaticInputs,
    build_files,
    check_files,
    write_files,
)
from risk_radar.external.static.world_dots import rasterize
from risk_radar.external.usage.source import default_usage_readers

ROOT = Path(__file__).resolve().parents[1]


def collect(container: Container, settings: Settings) -> StaticInputs:
    """Acquire every pinned input and read it with the shared readers."""
    curated = container.curated
    readers = default_usage_readers(settings.external, curated)
    pins = pinned_files(settings.external)
    wanted = {p.file_id: p for r in readers for p in r.pins()}
    wanted["onet"] = pins["onet"]
    wanted["charlotin"] = pins["charlotin"]
    wanted["natural_earth"] = pins["natural_earth"]
    wanted["mitre_atlas"] = pins["mitre_atlas"]
    acquired = {
        fid: container.external_downloader.acquire(pin) for fid, pin in sorted(wanted.items())
    }
    paths = {fid: got.path for fid, got in acquired.items()}
    cases, _quality = read_cases(paths["charlotin"])
    started = time.perf_counter()
    world_dots = rasterize(json.loads(paths["natural_earth"].read_text(encoding="utf-8")))
    print(f"rasterised world dots in {time.perf_counter() - started:.2f}s")
    atlas = yaml.safe_load(paths["mitre_atlas"].read_text(encoding="utf-8"))
    return StaticInputs(
        catalog=container.source_catalog,
        curated=curated,
        gwas=read_gwas(paths["onet"]),
        usage={r.vendor: r.display_frames(paths) for r in readers},
        legal_cases=cases,
        files={
            fid: (wanted[fid].source_id, got.sha256, wanted[fid].version)
            for fid, got in acquired.items()
        },
        world_dots=world_dots,
        atlas_tactics=tactic_order(atlas),
    )


def main(argv: list[str] | None = None) -> int:
    """Build the files; with --check only compare them to the committed copies."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare only; exit 1 when stale")
    parser.add_argument("--out", type=Path, default=ROOT / DEFAULT_OUT, help="output directory")
    args = parser.parse_args(argv)
    settings = Settings()
    container = Container(settings)
    try:
        files = build_files(collect(container, settings))
    finally:
        container.close()
    if args.check:
        stale = check_files(files, args.out)
        for name in stale:
            print(f"stale: {name}")
        print("labs files are up to date" if not stale else f"{len(stale)} file(s) need a rebuild")
        return 1 if stale else 0
    write_files(files, args.out)
    print(f"wrote {len(files)} files ({sum(len(b) for b in files.values())} bytes) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
