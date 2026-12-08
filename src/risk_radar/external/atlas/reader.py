"""Reads the MITRE ATLAS v6 YAML into atlas_objects / atlas_relations frames (`load_atlas`)."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import yaml

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import AtlasObject, AtlasRelation
from risk_radar.external.base import ExternalLoad, PinnedDownloader, PinnedFile, TableFrame
from risk_radar.external.schema import ATLAS_OBJECTS, ATLAS_RELATIONS, atlas_point_id
from risk_radar.ingestion.schema import DataQualityReport, with_content_hash

_logger = get_logger(__name__)

OBJECTS = ATLAS_OBJECTS.name
RELATIONS = ATLAS_RELATIONS.name
CLEANING_VERSION = "1"
#: Top-level YAML section -> object kind.
SECTIONS: dict[str, str] = {
    "tactics": "tactic",
    "techniques": "technique",
    "mitigations": "mitigation",
    "case-studies": "case_study",
}
#: Kept relation types with the (source kind, target kind) they must connect.
KEPT_RELATIONS: dict[str, tuple[str, str]] = {
    "achieves": ("technique", "tactic"),
    "mitigates": ("mitigation", "technique"),
    "specializes": ("technique", "technique"),
    "employs": ("case_study", "technique"),
}
#: Relation types deliberately not stored (matrix column order, source is not an object).
SKIPPED_RELATIONS = frozenset({"sequences"})
#: Quality rules recorded for deliberate skips (not logged as repairs).
SKIPPED_RULES = frozenset({"relation_type_skipped"})
#: Kinds embedded into the ATLAS vector collection.
VECTOR_KINDS: tuple[str, ...] = ("technique", "mitigation")
VECTOR_TEXT_MAX = 1200
ID_MAX = 32
NAME_MAX = 512
SUPPORTED_FORMAT = "6."
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


@dataclass(frozen=True)
class AtlasFrames:
    """Cleaned ATLAS objects and relations (without content_hash) plus the release version."""

    objects: pd.DataFrame
    relations: pd.DataFrame
    version: str


def plain_text(text: str) -> str:
    """Collapse Markdown links to their label and all whitespace runs to single spaces."""
    return " ".join(_LINK.sub(r"\1", text).split())


def vector_text(name: str, description: str) -> str:
    """Return the text embedded for an object: name plus plain description, capped in length."""
    return f"{name}. {plain_text(description)}"[:VECTOR_TEXT_MAX].rstrip()


def load_atlas_yaml(path: Path) -> dict[str, Any]:
    """Parse the YAML file and check the v6 layout."""
    try:
        doc = yaml.load(path.read_text(encoding="utf-8"), Loader=_LOADER)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise DataQualityError("ATLAS file unreadable", details={"path": str(path)}) from exc
    if not isinstance(doc, dict):
        raise DataQualityError("ATLAS file is not a mapping", details={"path": str(path)})
    fmt = str(doc.get("format-version", ""))
    if not fmt.startswith(SUPPORTED_FORMAT):
        raise DataQualityError("unsupported ATLAS format", details={"format_version": fmt})
    for section in (*SECTIONS, "relationships"):
        if not isinstance(doc.get(section), dict):
            raise DataQualityError(
                "ATLAS section missing or malformed", details={"section": section}
            )
    return doc


def _strings(value: Any) -> list[str]:
    """Return the non-blank strings of a list value (anything else -> [])."""
    if not isinstance(value, list):
        return []
    return [s for s in (str(v).strip() for v in value) if s]


Action = Literal["repaired", "dropped", "kept"]


def _report(
    quality: DataQualityReport, table: str, rule: str, examples: list[str], action: Action
) -> None:
    """Record one quality rule with its examples."""
    quality.add(table, rule, len(examples), action, examples)


def _objects(doc: Mapping[str, Any], quality: DataQualityReport) -> list[dict[str, Any]]:
    """Return one record per valid object of the four sections."""
    issues: dict[str, list[str]] = {
        "malformed_object": [],
        "id_mismatch": [],
        "missing_text": [],
        "too_long": [],
        "duplicate_id": [],
    }
    seen: set[str] = set()
    records: list[dict[str, Any]] = []
    for section, kind in SECTIONS.items():
        for key, obj in doc[section].items():
            atlas_id = str(key).strip()
            if not isinstance(obj, dict):
                issues["malformed_object"].append(atlas_id)
                continue
            if obj.get("id") is not None and str(obj["id"]).strip() != atlas_id:
                issues["id_mismatch"].append(f"{atlas_id} != {obj['id']}")
            name = " ".join(str(obj.get("name") or "").split())
            description = str(obj.get("description") or "").strip()
            if not name or not description:
                issues["missing_text"].append(atlas_id)
                continue
            if len(atlas_id) > ID_MAX or len(name) > NAME_MAX:
                issues["too_long"].append(atlas_id[:64])
                continue
            if atlas_id in seen:
                issues["duplicate_id"].append(atlas_id)
                continue
            seen.add(atlas_id)
            maturity = obj.get("maturity") if kind == "technique" else None
            records.append(
                {
                    "atlas_id": atlas_id,
                    "kind": kind,
                    "name": name,
                    "description": description,
                    "platforms": _strings(obj.get("platforms")) if kind == "technique" else [],
                    "categories": _strings(obj.get("categories")) if kind == "mitigation" else [],
                    "maturity": (str(maturity).strip() or None) if maturity is not None else None,
                    "point_id": atlas_point_id(atlas_id),
                }
            )
    actions: dict[str, Action] = {"id_mismatch": "repaired"}
    for rule, examples in issues.items():
        _report(quality, OBJECTS, rule, examples, actions.get(rule, "dropped"))
    return records


def _relation_items(value: Any) -> Iterable[Mapping[str, Any]]:
    """Yield the mapping items of a relation list (other shapes yield nothing)."""
    if isinstance(value, list):
        yield from (item for item in value if isinstance(item, dict))


def _relations(
    doc: Mapping[str, Any], kinds: Mapping[str, str], quality: DataQualityReport
) -> list[dict[str, str]]:
    """Return one record per kept, valid, distinct relation."""
    issues: dict[str, list[str]] = {
        "relation_type_skipped": [],
        "unknown_relation_type": [],
        "dangling_relation": [],
        "duplicate_relation": [],
    }
    seen: set[tuple[str, str, str]] = set()
    records: list[dict[str, str]] = []
    for source_key, by_type in doc["relationships"].items():
        if not isinstance(by_type, dict):
            issues["unknown_relation_type"].append(str(source_key))
            continue
        for relation, items in by_type.items():
            entries = list(_relation_items(items))
            if relation in SKIPPED_RELATIONS:
                issues["relation_type_skipped"].extend(f"{source_key} {relation}" for _ in entries)
                continue
            if relation not in KEPT_RELATIONS:
                issues["unknown_relation_type"].extend(f"{source_key} {relation}" for _ in entries)
                continue
            source_kind, target_kind = KEPT_RELATIONS[relation]
            for item in entries:
                source = str(item.get("source") or source_key).strip()
                target = str(item.get("target") or "").strip()
                triple = (source, relation, target)
                if kinds.get(source) != source_kind or kinds.get(target) != target_kind:
                    issues["dangling_relation"].append(" ".join(triple))
                    continue
                if triple in seen:
                    issues["duplicate_relation"].append(" ".join(triple))
                    continue
                seen.add(triple)
                records.append({"source_id": source, "relation": relation, "target_id": target})
    for rule, examples in issues.items():
        _report(quality, RELATIONS, rule, examples, "dropped")
    return records


def read_atlas(path: Path, quality: DataQualityReport) -> AtlasFrames:
    """Read the ATLAS v6 file into typed object and relation frames (quality counted)."""
    doc = load_atlas_yaml(path)
    objects = _objects(doc, quality)
    relations = _relations(doc, {o["atlas_id"]: o["kind"] for o in objects}, quality)
    object_frame = pd.DataFrame(
        {
            "atlas_id": pd.array([o["atlas_id"] for o in objects], dtype="string"),
            "kind": pd.array([o["kind"] for o in objects], dtype="string"),
            "name": pd.array([o["name"] for o in objects], dtype="string"),
            "description": pd.array([o["description"] for o in objects], dtype="string"),
            "platforms": pd.Series([o["platforms"] for o in objects], dtype="object"),
            "categories": pd.Series([o["categories"] for o in objects], dtype="object"),
            "maturity": pd.array([o["maturity"] for o in objects], dtype="string"),
            "point_id": pd.array([o["point_id"] for o in objects], dtype="Int64"),
        }
    )
    relation_frame = pd.DataFrame(
        {
            column: pd.array([r[column] for r in relations], dtype="string")
            for column in ("source_id", "relation", "target_id")
        }
    )
    collection = doc.get("collection")
    version = str(collection.get("version") or "") if isinstance(collection, dict) else ""
    quality.clean_rows[OBJECTS] = len(object_frame)
    quality.clean_rows[RELATIONS] = len(relation_frame)
    _logger.info(
        "atlas read",
        extra=kv(version=version, objects=len(object_frame), relations=len(relation_frame)),
    )
    return AtlasFrames(object_frame, relation_frame, version)


class AtlasSource:
    """ExternalTableSource for atlas_objects and atlas_relations from the pinned ATLAS YAML."""

    def __init__(self, downloader: PinnedDownloader, pinned: PinnedFile) -> None:
        """Bind the downloader and the pinned ATLAS release file."""
        self._downloader = downloader
        self._pinned = pinned

    @property
    def cleaning_version(self) -> str:
        """Return the version of the cleaning rules (bump to force a reload)."""
        return CLEANING_VERSION

    def inputs(self) -> dict[str, str]:
        """Acquire the release file and return its hash."""
        return {self._pinned.file_id: self._downloader.acquire(self._pinned).sha256}

    def load(self) -> ExternalLoad:
        """Read the release into both frames; a version different from the pin is reported."""
        got = self._downloader.acquire(self._pinned)
        quality = DataQualityReport()
        frames = read_atlas(got.path, quality)
        if frames.version and frames.version != self._pinned.version:
            quality.add(
                OBJECTS,
                "version_mismatch",
                1,
                "kept",
                [f"{frames.version} != {self._pinned.version}"],
            )
            _logger.warning(
                "atlas release version differs from pin",
                extra=kv(file=frames.version, pinned=self._pinned.version),
            )
        logged = [i for i in quality.issues if i.rule not in SKIPPED_RULES]
        if logged:
            _logger.warning(
                "atlas rows repaired or dropped",
                extra=kv(issues=[(i.table, i.rule, i.count, i.action) for i in logged]),
            )
        return ExternalLoad(
            snapshot_id=f"atlas-{self._pinned.version}"[:32],
            tables=(
                TableFrame(
                    AtlasObject, ATLAS_OBJECTS, with_content_hash(frames.objects, ATLAS_OBJECTS)
                ),
                TableFrame(
                    AtlasRelation,
                    ATLAS_RELATIONS,
                    with_content_hash(frames.relations, ATLAS_RELATIONS),
                ),
            ),
            quality=quality,
            inputs={self._pinned.file_id: got.sha256},
        )
