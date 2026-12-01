"""Contract for MIT AI Risk Mitigation Repository data: frame spec, point ids, actors, domain codes.

Producers (the mitigation reader) emit a frame matching `MITIGATIONS`; consumers (bulk sync,
vector indexing, services) rely on it. Owned by the main thread.
"""

from __future__ import annotations

from risk_radar.core.hashing import sha256_hex
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.ingestion.schema import CONTENT_HASH, ColumnSpec, FrameSpec

#: Workbook sheet names and the attribution required by CC BY 4.0.
MITIGATIONS_SHEET = "Mitigations"
DOCUMENTS_SHEET = "Documents"
ATTRIBUTION = (
    "Mitigations from the MIT AI Risk Mitigation Repository (Saeri, Zhao, Slattery et al.), "
    "https://airisk.mit.edu/ai-risk-mitigations, licensed CC BY 4.0."
)

#: Workbook "AI Risk Domain code" -> canonical MIT_RISK_DOMAINS label ('X' = not coded -> None).
RISK_DOMAIN_BY_CODE: dict[str, str] = {label.split(".", 1)[0]: label for label in MIT_RISK_DOMAINS}

#: Implementing actors most relevant to people deploying an AI system (the product's users).
DEPLOYER_ACTORS: tuple[str, ...] = ("Deployer", "Developer", "Other (Multiple Actors)")


def _c(name: str, kind: str, nullable: bool = True) -> ColumnSpec:
    """Shorthand constructor for ColumnSpec."""
    return ColumnSpec(name, kind, nullable)  # type: ignore[arg-type]


MITIGATIONS = FrameSpec(
    name="mitigations",
    natural_key=("mitigation_id",),
    columns=(
        _c("mitigation_id", "str", False),
        _c("point_id", "int", False),
        _c("name", "str", False),
        _c("definition", "str", False),
        _c("additional_information", "str"),
        _c("risk_domain", "str"),
        _c("risk_subdomain", "str"),
        _c("mitigation_domain", "str"),
        _c("mitigation_function", "str"),
        _c("actor", "str"),
        _c("lifecycle_stage", "str"),
        _c("nist_function", "str"),
        _c("risk_classified_by", "str"),
        _c("source_id", "str", False),
        _c("source_reference", "str"),
        _c("source_url", "str"),
        _c(CONTENT_HASH, "str", False),
    ),
)


def mitigation_point_id(mitigation_id: str) -> int:
    """Return a stable positive 63-bit integer id for a mitigation (Qdrant point id)."""
    if not mitigation_id or not mitigation_id.strip():
        raise ValueError("mitigation_id must be non-empty")
    return int(sha256_hex(mitigation_id.strip())[:15], 16)
