"""Parses AIID taxonomy values (MIT causal labels, published GMF and CSETv1 attributes) into DTOs.

Callers pass attributes of *published* classifications only; these functions never filter.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from risk_radar.domain.external import CausalLabels, CsetLabels, GmfLabels

ENTITY_VALUES: tuple[str, ...] = ("AI", "Human", "Other")
INTENT_VALUES: tuple[str, ...] = ("Intentional", "Unintentional", "Other")
TIMING_VALUES: tuple[str, ...] = ("Pre-deployment", "Post-deployment", "Other")
#: Allowed values per causal dimension (keys = `domain.external.CAUSAL_DIMENSIONS`).
CAUSAL_VALUES: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {"entity": ENTITY_VALUES, "intent": INTENT_VALUES, "timing": TIMING_VALUES}
)

#: GmfLabels field -> GMF attribute (CSV column) name.
GMF_COLUMNS: tuple[tuple[str, str], ...] = (
    ("known_goals", "Known AI Goal"),
    ("potential_goals", "Potential AI Goal"),
    ("known_technologies", "Known AI Technology"),
    ("potential_technologies", "Potential AI Technology"),
    ("known_failures", "Known AI Technical Failure"),
    ("potential_failures", "Potential AI Technical Failure"),
)
#: CsetLabels scalar field -> CSETv1 attribute (CSV column) name.
CSET_COLUMNS: tuple[tuple[str, str], ...] = (
    ("harm_domain", "Harm Domain"),
    ("tangible_harm", "Tangible Harm"),
    ("ai_harm_level", "AI Harm Level"),
    ("ai_system", "AI System"),
    ("clear_link_to_technology", "Clear link to technology"),
    ("impact_on_critical_services", "Impact on Critical Services"),
    ("rights_violation", "Rights Violation"),
    ("involving_minor", "Involving Minor"),
    ("detrimental_content", "Detrimental Content"),
    ("protected_characteristic", "Protected Characteristic"),
)
CSET_DISTRIBUTION_COLUMN = "Harm Distribution Basis"
#: Taxonomy options that contain commas themselves (kept whole when splitting a cell).
COMPOUND_LABELS: tuple[str, ...] = (
    "nation of origin, citizenship, immigrant status",
    "familial status (e.g., having or not having children) or pregnancy",
)


def canonical_causal(value: str | None, allowed: tuple[str, ...]) -> str | None:
    """Return the allowed value equal to `value` ignoring case and surrounding spaces, else None."""
    if value is None:
        return None
    key = value.strip().casefold()
    for option in allowed:
        if option.casefold() == key:
            return option
    return None


def causal_labels(
    entity: str | None, intent: str | None, timing: str | None
) -> CausalLabels | None:
    """Return canonical human MIT causal labels, or None when no dimension has a known value."""
    labels = CausalLabels(
        entity=canonical_causal(entity, ENTITY_VALUES),
        intent=canonical_causal(intent, INTENT_VALUES),
        timing=canonical_causal(timing, TIMING_VALUES),
    )
    if labels.entity is None and labels.intent is None and labels.timing is None:
        return None
    return labels


def _split_text(text: str) -> list[str]:
    """Split on commas while keeping every COMPOUND_LABELS entry whole."""
    for index, label in enumerate(COMPOUND_LABELS):
        text = text.replace(label, f"\x00{index}\x00")
    parts = text.split(",")
    for index, label in enumerate(COMPOUND_LABELS):
        parts = [part.replace(f"\x00{index}\x00", label) for part in parts]
    return parts


def split_labels(value: Any) -> tuple[str, ...]:
    """Split a comma-separated (or JSON list) taxonomy cell into distinct labels, in order."""
    if isinstance(value, list | tuple):
        parts = [str(item) for item in value]
    elif isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except ValueError:
                parsed = None
            if isinstance(parsed, list):
                return split_labels(parsed)
        parts = _split_text(text)
    else:
        return ()
    out: list[str] = []
    for part in parts:
        label = part.strip()
        if label and label not in out:
            out.append(label)
    return tuple(out)


def _text(value: Any) -> str | None:
    """Return a stripped non-empty string (non-strings via str()), else None."""
    if value is None:
        return None
    text = (value if isinstance(value, str) else str(value)).strip()
    return text or None


def gmf_labels(attributes: Mapping[str, Any]) -> GmfLabels | None:
    """Return the GMF labels of one published classification, or None when it has none."""
    values = {field: split_labels(attributes.get(column)) for field, column in GMF_COLUMNS}
    if not any(values.values()):
        return None
    return GmfLabels(**values)


def cset_labels(attributes: Mapping[str, Any]) -> CsetLabels | None:
    """Return the CSETv1 harm labels of one published classification, or None when it has none."""
    values = {field: _text(attributes.get(column)) for field, column in CSET_COLUMNS}
    basis = split_labels(attributes.get(CSET_DISTRIBUTION_COLUMN))
    if not basis and all(v is None for v in values.values()):
        return None
    return CsetLabels(**values, harm_distribution_basis=basis)
