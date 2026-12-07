"""Contract of the cleaned snapshot: frame column specs, quality report, record conversion.

Producers (ingestion cleaners) must emit frames whose columns and dtypes match these specs;
consumers (db bulk sync, graph/vector stages) rely on them without re-validating.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Literal

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.hashing import fingerprint

ColumnKind = Literal["int", "str", "date", "datetime", "bool", "json", "float"]

#: pandas dtype expected for each column kind inside a CleanSnapshot frame.
PANDAS_DTYPES: dict[ColumnKind, str] = {
    "int": "Int64",
    "str": "string",
    "date": "datetime64[s]",
    "datetime": "datetime64[s]",
    "bool": "boolean",
    "json": "object",
    "float": "Float64",
}


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    """Name, kind and nullability of one frame column."""

    name: str
    kind: ColumnKind
    nullable: bool = True


@dataclass(frozen=True, slots=True)
class FrameSpec:
    """Column layout and natural key of one CleanSnapshot frame."""

    name: str
    columns: tuple[ColumnSpec, ...]
    natural_key: tuple[str, ...]
    hashed: bool = True

    @property
    def column_names(self) -> tuple[str, ...]:
        """Return the ordered column names."""
        return tuple(c.name for c in self.columns)

    @property
    def payload_columns(self) -> tuple[str, ...]:
        """Return columns that feed the content hash (everything except content_hash)."""
        return tuple(c.name for c in self.columns if c.name != CONTENT_HASH)

    def validate(self, frame: pd.DataFrame) -> None:
        """Raise DataQualityError if columns are missing/extra, keys are null or duplicated."""
        missing = [c for c in self.column_names if c not in frame.columns]
        extra = [c for c in frame.columns if c not in self.column_names]
        if missing or extra:
            raise DataQualityError(
                f"frame '{self.name}' has wrong columns",
                details={"missing": missing, "extra": extra},
            )
        for spec in self.columns:
            if not spec.nullable and frame[spec.name].isna().any():
                raise DataQualityError(
                    f"frame '{self.name}' column '{spec.name}' contains nulls",
                    details={"column": spec.name},
                )
        if frame.duplicated(subset=list(self.natural_key)).any():
            raise DataQualityError(
                f"frame '{self.name}' has duplicate natural keys",
                details={"natural_key": list(self.natural_key)},
            )


CONTENT_HASH = "content_hash"


def _c(name: str, kind: ColumnKind, nullable: bool = True) -> ColumnSpec:
    """Shorthand constructor for ColumnSpec."""
    return ColumnSpec(name, kind, nullable)


INCIDENTS = FrameSpec(
    name="incidents",
    natural_key=("incident_id",),
    columns=(
        _c("incident_id", "int", False),
        _c("incident_date", "date"),
        _c("year", "int"),
        _c("month", "int"),
        _c("title", "str", False),
        _c("description", "str", False),
        _c("report_count", "int", False),
        _c("canonical_incident_id", "int"),
        _c("mit_risk_domain", "str"),
        _c("mit_risk_subdomain", "str"),
        _c("mit_entity", "str"),
        _c("mit_intent", "str"),
        _c("mit_timing", "str"),
        _c(CONTENT_HASH, "str", False),
    ),
)

ORGANIZATIONS = FrameSpec(
    name="organizations",
    natural_key=("slug",),
    columns=(
        _c("slug", "str", False),
        _c("display_name", "str", False),
        _c("canonical_slug", "str", False),
        _c(CONTENT_HASH, "str", False),
    ),
)

INCIDENT_ENTITIES = FrameSpec(
    name="incident_entities",
    natural_key=("incident_id", "organization_slug", "role"),
    columns=(
        _c("incident_id", "int", False),
        _c("organization_slug", "str", False),
        _c("role", "str", False),
        _c(CONTENT_HASH, "str", False),
    ),
)

REPORTS = FrameSpec(
    name="reports",
    natural_key=("report_number",),
    columns=(
        _c("report_number", "int", False),
        _c("title", "str", False),
        _c("url", "str", False),
        _c("source_domain", "str"),
        _c("date_published", "date"),
        _c("language", "str"),
        _c("authors", "json"),
        _c(CONTENT_HASH, "str", False),
    ),
)

INCIDENT_REPORTS = FrameSpec(
    name="incident_reports",
    natural_key=("incident_id", "report_number"),
    columns=(
        _c("incident_id", "int", False),
        _c("report_number", "int", False),
        _c(CONTENT_HASH, "str", False),
    ),
)

CLASSIFICATIONS = FrameSpec(
    name="classifications",
    natural_key=("namespace", "incident_id"),
    columns=(
        _c("namespace", "str", False),
        _c("incident_id", "int", False),
        _c("published", "bool"),
        _c("attributes", "json", False),
        _c(CONTENT_HASH, "str", False),
    ),
)

DUPLICATES = FrameSpec(
    name="incident_duplicates",
    natural_key=("duplicate_incident_id",),
    columns=(
        _c("duplicate_incident_id", "int", False),
        _c("canonical_incident_id", "int", False),
        _c(CONTENT_HASH, "str", False),
    ),
)

#: Frames in foreign-key-safe load order.
FRAME_SPECS: tuple[FrameSpec, ...] = (
    INCIDENTS,
    ORGANIZATIONS,
    INCIDENT_ENTITIES,
    REPORTS,
    INCIDENT_REPORTS,
    CLASSIFICATIONS,
    DUPLICATES,
)


@dataclass(frozen=True, slots=True)
class DataQualityIssue:
    """A counted data problem found (and usually repaired or dropped) during cleaning."""

    table: str
    rule: str
    count: int
    action: Literal["repaired", "dropped", "kept"]
    examples: tuple[str, ...] = ()


@dataclass
class DataQualityReport:
    """All data-quality issues plus raw/clean row counts for one snapshot."""

    issues: list[DataQualityIssue] = field(default_factory=list)
    raw_rows: dict[str, int] = field(default_factory=dict)
    clean_rows: dict[str, int] = field(default_factory=dict)

    def add(
        self,
        table: str,
        rule: str,
        count: int,
        action: Literal["repaired", "dropped", "kept"],
        examples: Sequence[Any] = (),
    ) -> None:
        """Record an issue when `count` > 0 (at most five examples are kept)."""
        if count > 0:
            sample = tuple(str(e) for e in list(examples)[:5])
            self.issues.append(DataQualityIssue(table, rule, count, action, sample))

    def count(self, table: str, rule: str) -> int:
        """Return the total count recorded for a table/rule pair."""
        return sum(i.count for i in self.issues if i.table == table and i.rule == rule)

    def to_dict(self) -> dict[str, Any]:
        """Serialise the report for logs and ingestion-run statistics."""
        return {
            "raw_rows": dict(self.raw_rows),
            "clean_rows": dict(self.clean_rows),
            "issues": [
                {
                    "table": i.table,
                    "rule": i.rule,
                    "count": i.count,
                    "action": i.action,
                    "examples": list(i.examples),
                }
                for i in self.issues
            ],
        }


@dataclass(frozen=True)
class CleanSnapshot:
    """Validated, cleaned frames of one AIID snapshot, ready for loading."""

    snapshot_id: str
    incidents: pd.DataFrame
    organizations: pd.DataFrame
    incident_entities: pd.DataFrame
    reports: pd.DataFrame
    incident_reports: pd.DataFrame
    classifications: pd.DataFrame
    duplicates: pd.DataFrame
    quality: DataQualityReport

    def frame(self, spec: FrameSpec) -> pd.DataFrame:
        """Return the frame described by `spec`."""
        return {
            INCIDENTS.name: self.incidents,
            ORGANIZATIONS.name: self.organizations,
            INCIDENT_ENTITIES.name: self.incident_entities,
            REPORTS.name: self.reports,
            INCIDENT_REPORTS.name: self.incident_reports,
            CLASSIFICATIONS.name: self.classifications,
            DUPLICATES.name: self.duplicates,
        }[spec.name]

    def validate(self) -> CleanSnapshot:
        """Validate every frame against its spec; return self for chaining."""
        for spec in FRAME_SPECS:
            spec.validate(self.frame(spec))
        return self


def _to_python(value: Any, kind: ColumnKind) -> Any:
    """Convert one pandas cell into a plain Python value (NA/NaT/NaN -> None)."""
    if value is None or value is pd.NaT:
        return None
    if kind != "json" and not isinstance(value, (list, tuple, dict)):
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
    if kind == "float":
        return float(value)
    if kind == "int":
        return int(value)
    if kind == "str":
        return str(value)
    if kind == "bool":
        return bool(value)
    if kind == "date":
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return pd.Timestamp(value).date()
    if kind == "datetime":
        return pd.Timestamp(value).to_pydatetime()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, tuple):
        return list(value)
    return value


def iter_records(frame: pd.DataFrame, spec: FrameSpec) -> Iterator[dict[str, Any]]:
    """Yield each row as a dict of plain Python values typed according to `spec`."""
    kinds = [(c.name, c.kind) for c in spec.columns]
    for row in frame.loc[:, list(spec.column_names)].itertuples(index=False, name=None):
        yield {
            name: _to_python(value, kind) for (name, kind), value in zip(kinds, row, strict=True)
        }


def frame_to_records(frame: pd.DataFrame, spec: FrameSpec) -> list[dict[str, Any]]:
    """Return all rows as plain-Python dicts typed according to `spec`."""
    return list(iter_records(frame, spec))


def content_hash_of(record: Mapping[str, Any], spec: FrameSpec) -> str:
    """Return the content hash of one plain-Python record over the spec's payload columns."""
    return fingerprint({name: record.get(name) for name in spec.payload_columns})


def with_content_hash(frame: pd.DataFrame, spec: FrameSpec) -> pd.DataFrame:
    """Return a copy of `frame` with the content_hash column (re)computed from payload columns."""
    payload_spec = FrameSpec(
        name=spec.name,
        columns=tuple(c for c in spec.columns if c.name != CONTENT_HASH),
        natural_key=spec.natural_key,
    )
    hashes = [content_hash_of(rec, spec) for rec in iter_records(frame, payload_spec)]
    out = frame.copy()
    out[CONTENT_HASH] = pd.array(hashes, dtype="string")
    return out.loc[:, list(spec.column_names)]
