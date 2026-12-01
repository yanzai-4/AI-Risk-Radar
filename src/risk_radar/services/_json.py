"""JSON conversion of service result objects (dataclasses, pydantic models, dates, enums)."""

from __future__ import annotations

import json
from typing import Any

from risk_radar.core.hashing import stable_json


def to_jsonable(value: Any) -> Any:
    """Return a JSON-compatible copy of a value built from dataclasses, models and primitives."""
    return json.loads(stable_json(value))
