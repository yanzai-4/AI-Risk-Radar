"""External source settings: every pin is well formed and file names are unique."""

from __future__ import annotations

import re

from risk_radar.core.config import ExternalSourcesSettings, Settings
from risk_radar.external.base import pinned_files

SNAPSHOT_FILES = {"mit_tracker", "charlotin", "epoch_notable"}


def test_pins_are_well_formed_and_unique() -> None:
    """Every pinned file has an https URL, a unique file name and a hex hash or snapshot mode."""
    pinned = pinned_files(ExternalSourcesSettings(_env_file=None))
    assert len(pinned) == 23
    assert len({p.filename for p in pinned.values()}) == len(pinned)
    for file_id, pin in pinned.items():
        assert pin.file_id == file_id
        assert pin.url.startswith("https://")
        if file_id in SNAPSHOT_FILES:
            assert pin.sha256 is None
        else:
            assert pin.sha256 is not None
            assert re.fullmatch(r"[0-9a-f]{64}", pin.sha256)


def test_root_settings_expose_external() -> None:
    """The root settings carry the external block with its collection prefixes."""
    external = Settings(_env_file=None).external
    assert (external.onet_collection_prefix, external.atlas_collection_prefix) == ("onet", "atlas")
    assert external.disclosure_collection_prefix == "disclosures"
