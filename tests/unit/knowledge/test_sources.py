"""Source registry: packaged file validity, coverage of pinned files, attribution lookup."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from risk_radar.core.config import ExternalSourcesSettings
from risk_radar.core.errors import ConfigurationError, NotFoundError
from risk_radar.external.base import pinned_files
from risk_radar.knowledge.sources import DEFAULT_SOURCES_PATH, SourceCatalog


def test_registry_covers_every_pinned_source() -> None:
    """Every pinned file's source id and the core sources are registered."""
    catalog = SourceCatalog()
    ids = {s.id for s in catalog.all()}
    pinned = {p.source_id for p in pinned_files(ExternalSourcesSettings(_env_file=None)).values()}
    assert pinned <= ids
    assert {"aiid", "mit_risk_repository", "mit_mitigations", "gmf", "cset_harm"} <= ids
    assert {
        f"disclosures_{v}" for v in ("openai", "anthropic", "google", "microsoft", "meta")
    } <= ids


def test_attribution_keeps_order_and_collapses_duplicates() -> None:
    """Attribution lines follow the requested order without duplicates."""
    catalog = SourceCatalog()
    lines = catalog.attribution(["onet", "aiid", "onet"])
    assert lines == (catalog.get("onet").attribution, catalog.get("aiid").attribution)


def test_unknown_ids() -> None:
    """Unknown ids raise NotFoundError on get and ConfigurationError on attribution."""
    catalog = SourceCatalog()
    with pytest.raises(NotFoundError):
        catalog.get("nope")
    with pytest.raises(ConfigurationError):
        catalog.attribution(["nope"])


def test_registry_hash_is_file_hash() -> None:
    """The registry hash is the sha256 of the YAML bytes."""
    expected = hashlib.sha256(DEFAULT_SOURCES_PATH.read_bytes()).hexdigest()
    assert SourceCatalog().registry_sha256 == expected


def test_duplicate_ids_rejected(tmp_path: Path) -> None:
    """A registry with a repeated id is invalid."""
    data = yaml.safe_load(DEFAULT_SOURCES_PATH.read_text(encoding="utf-8"))
    data["sources"].append(data["sources"][0])
    path = tmp_path / "sources.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigurationError):
        SourceCatalog(path).all()
