"""JSON helpers shared by the incident-extras readers (parse, shape checks, scalar coercion)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from risk_radar.core.errors import DataQualityError
from risk_radar.core.hashing import fingerprint

#: ExternalLoad input key holding the hash of the active AIID incident ids used for filtering.
ACTIVE_INCIDENTS_INPUT = "aiid_active_incidents"


def active_incidents_hash(ids: Iterable[int]) -> str:
    """Return the fingerprint of an active-incident id set (order-independent)."""
    return fingerprint(sorted(ids))


def load_json(path: Path, what: str) -> Any:
    """Parse a UTF-8 JSON file or raise DataQualityError naming `what`."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DataQualityError(
            f"{what} is not readable JSON", details={"path": str(path), "error": str(exc)}
        ) from exc


def require_objects(value: Any, what: str) -> list[Mapping[str, Any]]:
    """Return `value` as a non-empty list of JSON objects or raise DataQualityError."""
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
        raise DataQualityError(
            f"{what} must be a non-empty JSON list of objects",
            details={"type": type(value).__name__},
        )
    return value


def require_fields(
    records: Iterable[Mapping[str, Any]], fields: tuple[str, ...], what: str
) -> None:
    """Raise DataQualityError when a required field appears in no record (a missing column)."""
    present: set[str] = set()
    for record in records:
        present.update(record)
    missing = [f for f in fields if f not in present]
    if missing:
        raise DataQualityError(f"{what} is missing fields", details={"missing": missing})


def as_int(value: Any) -> int | None:
    """Return a positive int from a JSON int or a digit string, else None (bools rejected)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
        return number if number > 0 else None
    return None


def as_text(value: Any) -> str | None:
    """Return a stripped non-empty string, else None (non-strings are None)."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None
