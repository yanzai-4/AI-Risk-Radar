"""Reads Epoch AI's notable-models CSV into ai_models rows (one row per model)."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.external.schema import AI_MODELS
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.knowledge.curated import OrgMap

_logger = get_logger(__name__)

TABLE = AI_MODELS.name
COL_MODEL = "Model"
COL_ORGANIZATION = "Organization"
COL_DATE = "Publication date"
COL_DOMAIN = "Domain"
COL_PARAMETERS = "Parameters"
COL_COMPUTE = "Training compute (FLOP)"
COL_NOTABILITY = "Notability criteria"
COL_FRONTIER = "Frontier model"
REQUIRED_COLUMNS: tuple[str, ...] = (
    COL_MODEL,
    COL_ORGANIZATION,
    COL_DATE,
    COL_DOMAIN,
    COL_PARAMETERS,
    COL_COMPUTE,
    COL_NOTABILITY,
    COL_FRONTIER,
)
#: Column lengths of the ai_models table.
NAME_MAX = 512
KEY_MAX = 255
ORGANIZATION_MAX = 512
DOMAIN_MAX = 255
NOTABILITY_MAX = 512
#: Action recorded for each quality rule.
ACTIONS: dict[str, Literal["repaired", "dropped", "kept"]] = {
    "missing_model_name": "dropped",
    "model_name_too_long": "dropped",
    "duplicate_model_key": "dropped",
    "organization_truncated": "repaired",
    "multi_organization": "kept",
    "invalid_publication_date": "repaired",
    "invalid_number": "repaired",
    "invalid_frontier": "repaired",
    "text_truncated": "repaired",
}
_TRUE = "true"
_FALSE = frozenset({"", "false"})
_READ_ERRORS = (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError)


def model_key(name: str) -> str:
    """Return the natural key of a model name (whitespace collapsed, case-folded)."""
    return " ".join(name.split()).casefold()


def organization_slug(raw: str, org_map: OrgMap) -> str | None:
    """Return the slug of the first listed organization that maps (Epoch lists co-developers)."""
    for part in raw.split(","):
        name = part.strip()
        if name:
            slug = org_map.resolve(name)
            if slug is not None:
                return slug
    return None


def _read(path: Path) -> pd.DataFrame:
    """Read the required columns as strings, failing on missing columns."""
    try:
        header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
        missing = [c for c in REQUIRED_COLUMNS if c not in header.columns]
        if missing:
            raise DataQualityError(
                "Epoch file is missing columns", details={"path": str(path), "missing": missing}
            )
        frame = pd.read_csv(
            path,
            dtype=str,
            usecols=list(REQUIRED_COLUMNS),
            encoding="utf-8-sig",
            keep_default_na=False,
        )
    except _READ_ERRORS as exc:
        raise DataQualityError("Epoch file unreadable", details={"path": str(path)}) from exc
    return frame.loc[:, list(REQUIRED_COLUMNS)]


def _date(text: str) -> date | None:
    """Parse YYYY-MM-DD, returning None for blanks and invalid dates."""
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def _positive(text: str) -> float | None:
    """Parse a finite positive number, returning None otherwise."""
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) and value > 0 else None


def _clip(text: str, limit: int, name: str, issues: dict[str, list[str]]) -> str | None:
    """Return the text cut to `limit` characters (counted) or None when blank."""
    if not text:
        return None
    if len(text) > limit:
        issues["text_truncated"].append(name)
        return text[:limit]
    return text


def _record(
    values: dict[str, str], org_map: OrgMap, issues: dict[str, list[str]]
) -> dict[str, Any]:
    """Convert one cleaned row into an ai_models record, counting repairs."""
    name = " ".join(values[COL_MODEL].split())
    organization = values[COL_ORGANIZATION] or None
    slug = organization_slug(organization, org_map) if organization else None
    if organization and "," in organization:
        issues["multi_organization"].append(name)
    if organization and len(organization) > ORGANIZATION_MAX:
        issues["organization_truncated"].append(name)
        organization = organization[:ORGANIZATION_MAX]
    published = _date(values[COL_DATE])
    if values[COL_DATE] and published is None:
        issues["invalid_publication_date"].append(f"{name}: {values[COL_DATE]}")
    numbers: dict[str, float | None] = {}
    for column in (COL_COMPUTE, COL_PARAMETERS):
        numbers[column] = _positive(values[column])
        if values[column] and numbers[column] is None:
            issues["invalid_number"].append(f"{name}: {column}={values[column]}")
    flag = values[COL_FRONTIER].casefold()
    if flag != _TRUE and flag not in _FALSE:
        issues["invalid_frontier"].append(f"{name}: {values[COL_FRONTIER]}")
    return {
        "model_key": model_key(name),
        "name": name,
        "organization_raw": organization,
        "organization_slug": slug,
        "publication_date": published,
        "domain": _clip(values[COL_DOMAIN], DOMAIN_MAX, name, issues),
        "training_compute_flop": numbers[COL_COMPUTE],
        "parameters": numbers[COL_PARAMETERS],
        "frontier": flag == _TRUE,
        "notability": _clip(values[COL_NOTABILITY], NOTABILITY_MAX, name, issues),
    }


def _frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Return the typed AI_MODELS payload frame."""

    def column(name: str) -> list[Any]:
        """Return one column of the records."""
        return [r[name] for r in records]

    return pd.DataFrame(
        {
            "model_key": pd.array(column("model_key"), dtype="string"),
            "name": pd.array(column("name"), dtype="string"),
            "organization_raw": pd.array(column("organization_raw"), dtype="string"),
            "organization_slug": pd.array(column("organization_slug"), dtype="string"),
            "publication_date": pd.to_datetime(column("publication_date")).astype("datetime64[s]"),
            "domain": pd.array(column("domain"), dtype="string"),
            "training_compute_flop": pd.array(column("training_compute_flop"), dtype="Float64"),
            "parameters": pd.array(column("parameters"), dtype="Float64"),
            "frontier": pd.array(column("frontier"), dtype="boolean"),
            "notability": pd.array(column("notability"), dtype="string"),
        }
    )


def read_epoch(path: Path, org_map: OrgMap, quality: DataQualityReport) -> pd.DataFrame:
    """Return AI_MODELS rows without content_hash; repairs and drops are counted in `quality`."""
    raw = _read(path)
    quality.raw_rows[TABLE] = len(raw)
    issues: dict[str, list[str]] = defaultdict(list)
    seen: set[str] = set()
    records: list[dict[str, Any]] = []
    for index, row in enumerate(raw.itertuples(index=False, name=None)):
        values = {c: str(v).strip() for c, v in zip(REQUIRED_COLUMNS, row, strict=True)}
        name = " ".join(values[COL_MODEL].split())
        if not name:
            issues["missing_model_name"].append(f"row {index}")
            continue
        key = model_key(name)
        if len(name) > NAME_MAX or len(key) > KEY_MAX:
            issues["model_name_too_long"].append(name[:80])
            continue
        if key in seen:
            issues["duplicate_model_key"].append(name)
            continue
        seen.add(key)
        records.append(_record(values, org_map, issues))
    for rule, examples in issues.items():
        quality.add(TABLE, rule, len(examples), ACTIONS[rule], examples)
    frame = _frame(records)
    quality.clean_rows[TABLE] = len(frame)
    _logger.info("epoch models read", extra=kv(rows=len(frame), raw=len(raw)))
    return frame
