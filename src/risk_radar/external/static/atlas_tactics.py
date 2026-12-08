"""ATLAS tactic order for the labs matrix strip, read from the pinned ATLAS YAML."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from risk_radar.core.errors import DataQualityError

#: Number of tactics in the pinned ATLAS release.
EXPECTED_TACTICS = 16


def tactic_order(atlas_yaml: Mapping[str, Any], *, expected: int = EXPECTED_TACTICS) -> dict:
    """Return {"tactics": [{id, name}]} in ATLAS-matrix position order; raise on a bad count."""
    try:
        sequences = atlas_yaml["relationships"]["ATLAS-matrix"]["sequences"]
        table = atlas_yaml["tactics"]
        ordered = sorted(sequences, key=lambda s: s["position"])
        tactics = [{"id": s["target"], "name": table[s["target"]]["name"]} for s in ordered]
    except (KeyError, TypeError) as exc:
        raise DataQualityError(
            "ATLAS YAML lacks the matrix tactic order", details={"missing": str(exc)}
        ) from exc
    if len(tactics) != expected:
        raise DataQualityError(
            "unexpected ATLAS tactic count",
            details={"count": len(tactics), "expected": expected},
        )
    return {"tactics": tactics}
