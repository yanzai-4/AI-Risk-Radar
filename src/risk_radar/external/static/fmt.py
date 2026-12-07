"""Deterministic JSON for the static labs files: envelope, 4-significant-digit floats."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

#: Version of the envelope layout (bump when the frontend must reject older files).
SCHEMA_VERSION = 1
#: Significant digits kept for every float.
SIGNIFICANT_DIGITS = 4


def round_sig(value: float) -> float:
    """Round a float to 4 significant digits (0.0 stays 0.0)."""
    if value == 0:
        return 0.0
    return float(f"{value:.{SIGNIFICANT_DIGITS}g}")


def clean(value: Any) -> Any:
    """Return a JSON-ready copy: rounded floats, ISO dates, plain ints/bools, NA -> None."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, bool | np.bool_):
        return bool(value)
    if isinstance(value, int | np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        number = float(value)
        return None if math.isnan(number) else round_sig(number)
    if isinstance(value, datetime | pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, Iterable):
        return [clean(v) for v in value]
    raise TypeError(f"cannot serialise {type(value).__name__}")


def envelope(
    *,
    registry_sha256: str,
    source_ids: Iterable[str],
    inputs: Mapping[str, str],
    data: Mapping[str, Any],
) -> dict[str, Any]:
    """Return the common envelope of every labs file."""
    return {
        "schema_version": SCHEMA_VERSION,
        "registry_sha256": registry_sha256,
        "source_ids": sorted(set(source_ids)),
        "inputs": dict(sorted(inputs.items())),
        "data": data,
    }


def dumps(document: Mapping[str, Any]) -> bytes:
    """Serialise compactly with sorted keys and a trailing newline (no NaN, UTF-8)."""
    text = json.dumps(
        clean(document), sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    )
    return (text + "\n").encode("utf-8")
