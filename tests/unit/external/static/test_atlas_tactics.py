"""ATLAS tactic order: sorted by matrix position, names from the tactic table, count check."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from risk_radar.core.errors import DataQualityError
from risk_radar.external.static.atlas_tactics import tactic_order

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures/external/static/mini_atlas.yaml"


@pytest.fixture
def atlas() -> dict:
    """Return the mini ATLAS document."""
    return yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))


def test_tactics_follow_position(atlas: dict) -> None:
    """Tactics come out in matrix order with their names."""
    assert tactic_order(atlas, expected=3) == {
        "tactics": [
            {"id": "AML.TA0002", "name": "Reconnaissance"},
            {"id": "AML.TA0003", "name": "Resource Development"},
            {"id": "AML.TA0001", "name": "Initial Access"},
        ]
    }


def test_wrong_count_raises(atlas: dict) -> None:
    """A tactic count other than expected is a data-quality failure."""
    with pytest.raises(DataQualityError):
        tactic_order(atlas)


def test_unknown_tactic_raises(atlas: dict) -> None:
    """A sequence target missing from the tactic table is a data-quality failure."""
    del atlas["tactics"]["AML.TA0001"]
    with pytest.raises(DataQualityError):
        tactic_order(atlas, expected=3)
