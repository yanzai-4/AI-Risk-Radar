"""Source registry and safety documentation catalog as labs data."""

from __future__ import annotations

from typing import Any

from risk_radar.knowledge.curated import SafetyCardFile
from risk_radar.knowledge.sources import SourceCatalog


def sources_data(catalog: SourceCatalog) -> dict[str, Any]:
    """Return every registry entry in file order."""
    return {"sources": [entry.model_dump(mode="json") for entry in catalog.all()]}


def safety_cards_data(cards: SafetyCardFile) -> dict[str, Any]:
    """Return safety documents by vendor, newest first, then model name."""
    ordered = sorted(cards.cards, key=lambda c: (c.vendor, -c.published_date.toordinal(), c.model))
    return {"cards": [card.model_dump(mode="json") for card in ordered]}
