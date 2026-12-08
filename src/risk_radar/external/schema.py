"""Contract for M8 external tables: frame specs, the model/spec registry and stable point ids.

Producers (external readers) emit frames matching these specs; `ExternalTableStage` validates and
syncs them. Owned by the main thread.
"""

from __future__ import annotations

from risk_radar.core.hashing import sha256_hex
from risk_radar.db.base import Base
from risk_radar.db.models import (
    AiModel,
    AtlasObject,
    AtlasRelation,
    IncidentLinkRow,
    IncidentRatingRow,
    OccupationActivity,
    OnetActivity,
    OrgRatingRow,
    UsageActivityMetric,
    UsageOccupationMetric,
    VendorDisclosure,
)
from risk_radar.ingestion.schema import CONTENT_HASH, ColumnKind, ColumnSpec, FrameSpec


def _c(name: str, kind: ColumnKind, nullable: bool = True) -> ColumnSpec:
    """Shorthand constructor for ColumnSpec."""
    return ColumnSpec(name, kind, nullable)


_HASH = _c(CONTENT_HASH, "str", False)

INCIDENT_LINKS = FrameSpec(
    name="incident_links",
    natural_key=("incident_id", "source", "url"),
    columns=(
        _c("incident_id", "int", False),
        _c("source", "str", False),
        _c("url", "str", False),
        _c("external_id", "str"),
        _HASH,
    ),
)
INCIDENT_RATINGS = FrameSpec(
    name="incident_ratings",
    natural_key=("incident_id", "source"),
    columns=(
        _c("incident_id", "int", False),
        _c("source", "str", False),
        _c("highest_severity", "int"),
        _c("llm_subdomain", "str"),
        _c("ai_system", "str"),
        _c("snapshot_date", "date"),
        _HASH,
    ),
)
ONET_ACTIVITIES = FrameSpec(
    name="onet_activities",
    natural_key=("code",),
    columns=(
        _c("code", "str", False),
        _c("level", "str", False),
        _c("title", "str", False),
        _c("parent_code", "str"),
        _c("point_id", "int", False),
        _HASH,
    ),
)
OCCUPATION_ACTIVITIES = FrameSpec(
    name="occupation_activities",
    natural_key=("soc_code", "iwa_code"),
    columns=(
        _c("soc_code", "str", False),
        _c("iwa_code", "str", False),
        _c("weight", "float", False),
        _HASH,
    ),
)
USAGE_ACTIVITY_METRICS = FrameSpec(
    name="usage_activity_metrics",
    natural_key=("vendor", "dataset", "release", "period_start", "iwa_code", "metric"),
    columns=(
        _c("vendor", "str", False),
        _c("dataset", "str", False),
        _c("release", "str", False),
        _c("period_start", "date", False),
        _c("period_end", "date", False),
        _c("iwa_code", "str", False),
        _c("metric", "str", False),
        _c("value", "float", False),
        _c("unit", "str", False),
        _HASH,
    ),
)
USAGE_OCCUPATION_METRICS = FrameSpec(
    name="usage_occupation_metrics",
    natural_key=("vendor", "dataset", "release", "period_start", "soc_code", "metric"),
    columns=(
        _c("vendor", "str", False),
        _c("dataset", "str", False),
        _c("release", "str", False),
        _c("period_start", "date", False),
        _c("period_end", "date", False),
        _c("soc_code", "str", False),
        _c("soc_level", "str", False),
        _c("title", "str"),
        _c("metric", "str", False),
        _c("value", "float", False),
        _c("unit", "str", False),
        _HASH,
    ),
)
ORG_RATINGS = FrameSpec(
    name="org_ratings",
    natural_key=("source", "edition", "organization_key", "metric"),
    columns=(
        _c("source", "str", False),
        _c("edition", "str", False),
        _c("organization_key", "str", False),
        _c("metric", "str", False),
        _c("organization_slug", "str"),
        _c("value_num", "float"),
        _c("value_text", "str"),
        _c("url", "str"),
        _HASH,
    ),
)
AI_MODELS = FrameSpec(
    name="ai_models",
    natural_key=("model_key",),
    columns=(
        _c("model_key", "str", False),
        _c("name", "str", False),
        _c("organization_raw", "str"),
        _c("organization_slug", "str"),
        _c("publication_date", "date"),
        _c("domain", "str"),
        _c("training_compute_flop", "float"),
        _c("parameters", "float"),
        _c("frontier", "bool", False),
        _c("notability", "str"),
        _HASH,
    ),
)
ATLAS_OBJECTS = FrameSpec(
    name="atlas_objects",
    natural_key=("atlas_id",),
    columns=(
        _c("atlas_id", "str", False),
        _c("kind", "str", False),
        _c("name", "str", False),
        _c("description", "str", False),
        _c("platforms", "json", False),
        _c("categories", "json", False),
        _c("maturity", "str"),
        _c("point_id", "int", False),
        _HASH,
    ),
)
ATLAS_RELATIONS = FrameSpec(
    name="atlas_relations",
    natural_key=("source_id", "relation", "target_id"),
    columns=(
        _c("source_id", "str", False),
        _c("relation", "str", False),
        _c("target_id", "str", False),
        _HASH,
    ),
)
VENDOR_DISCLOSURES = FrameSpec(
    name="vendor_disclosures",
    natural_key=("disclosure_id",),
    columns=(
        _c("disclosure_id", "str", False),
        _c("point_id", "int", False),
        _c("vendor", "str", False),
        _c("kind", "str", False),
        _c("title", "str", False),
        _c("summary", "str", False),
        _c("category_vendor", "str"),
        _c("mit_subdomain", "str", False),
        _c("mit_risk_domain", "str", False),
        _c("ai_role", "str", False),
        _c("setting", "str"),
        _c("actor_origin", "str"),
        _c("incident_date", "date"),
        _c("discovered_date", "date"),
        _c("published_date", "date", False),
        _c("report_title", "str", False),
        _c("report_url", "str", False),
        _c("case_url", "str"),
        _c("page_ref", "str", False),
        _c("models", "json", False),
        _c("organization_slug", "str"),
        _HASH,
    ),
)

#: Every external table with its frame spec (used by stages, tests and README tables).
EXTERNAL_TABLES: tuple[tuple[type[Base], FrameSpec], ...] = (
    (IncidentLinkRow, INCIDENT_LINKS),
    (IncidentRatingRow, INCIDENT_RATINGS),
    (OnetActivity, ONET_ACTIVITIES),
    (OccupationActivity, OCCUPATION_ACTIVITIES),
    (UsageActivityMetric, USAGE_ACTIVITY_METRICS),
    (UsageOccupationMetric, USAGE_OCCUPATION_METRICS),
    (OrgRatingRow, ORG_RATINGS),
    (AiModel, AI_MODELS),
    (AtlasObject, ATLAS_OBJECTS),
    (AtlasRelation, ATLAS_RELATIONS),
    (VendorDisclosure, VENDOR_DISCLOSURES),
)


def stable_point_id(namespace: str, key: str) -> int:
    """Return a stable positive 60-bit id for `key` within `namespace` (Qdrant point id)."""
    if not key or not key.strip():
        raise ValueError("key must be non-empty")
    return int(sha256_hex(f"{namespace}:{key.strip()}")[:15], 16)


def disclosure_point_id(disclosure_id: str) -> int:
    """Return the point id of a vendor disclosure."""
    return stable_point_id("disclosure", disclosure_id)


def onet_point_id(code: str) -> int:
    """Return the point id of an O*NET activity."""
    return stable_point_id("onet", code)


def atlas_point_id(atlas_id: str) -> int:
    """Return the point id of a MITRE ATLAS object."""
    return stable_point_id("atlas", atlas_id)
