"""Organization slug alias resolution loaded from YAML."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

import yaml

from risk_radar.core.errors import ConfigurationError

DEFAULT_ALIASES_PATH = Path(__file__).with_name("aliases.yaml")


def normalize_slug(raw: str) -> str:
    """Return the stripped, lower-cased form of an organization slug."""
    return raw.strip().lower()


class AliasResolver:
    """Maps raw organization slugs to canonical slugs (single hop, validated)."""

    def __init__(self, aliases: Mapping[str, str]) -> None:
        """Create a resolver; reject chains and self-aliases so resolution is one hop."""
        normalized = {normalize_slug(k): normalize_slug(v) for k, v in aliases.items()}
        bad = sorted(k for k, v in normalized.items() if not k or not v or k == v)
        chains = sorted(k for k, v in normalized.items() if v in normalized)
        if bad or chains:
            raise ConfigurationError(
                "invalid organization aliases", details={"invalid": bad, "chained": chains}
            )
        self._aliases = MappingProxyType(normalized)

    @classmethod
    def from_yaml(cls, path: Path = DEFAULT_ALIASES_PATH) -> AliasResolver:
        """Load aliases from a YAML file with a top-level `aliases` mapping."""
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigurationError("cannot read alias file", details={"path": str(path)}) from exc
        aliases = data.get("aliases") or {}
        if not isinstance(aliases, dict):
            raise ConfigurationError("aliases must be a mapping", details={"path": str(path)})
        return cls({str(k): str(v) for k, v in aliases.items()})

    @property
    def aliases(self) -> Mapping[str, str]:
        """Return the read-only alias mapping."""
        return self._aliases

    def resolve(self, slug: str) -> str:
        """Return the canonical slug of a normalized slug (itself when not aliased)."""
        return self._aliases.get(slug, slug)
