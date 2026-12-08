"""Registry of every data source, taxonomy and method the product cites (`sources.yaml`)."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from risk_radar.core.errors import ConfigurationError, NotFoundError
from risk_radar.core.logging import get_logger, kv

_logger = get_logger(__name__)

DEFAULT_SOURCES_PATH = Path(__file__).with_name("sources.yaml")

Category = Literal[
    "incidents",
    "taxonomy",
    "mitigations",
    "incident_extras",
    "benchmarks",
    "security",
    "legal",
    "usage",
    "disclosures",
    "reference",
    "methods",
]


class SourceEntry(BaseModel):
    """One cited source: what it is, its licence, how to cite it and what it is used for."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    category: Category
    name: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    version: str = Field(min_length=1)
    retrieved: date
    license: str = Field(min_length=1)
    license_url: str | None = Field(default=None, pattern=r"^https://")
    url: str = Field(pattern=r"^https://")
    citation: str = Field(min_length=1)
    bibtex: str | None = None
    attribution: str = Field(min_length=1)
    used_for: tuple[str, ...] = Field(min_length=1)


class SourceRegistry(BaseModel):
    """The whole registry document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = Field(ge=1)
    sources: tuple[SourceEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> SourceRegistry:
        """Reject duplicate ids."""
        ids = [s.id for s in self.sources]
        dups = sorted({i for i in ids if ids.count(i) > 1})
        if dups:
            raise ValueError(f"duplicate source ids: {dups}")
        return self


class SourceCatalog:
    """Loads the registry once (thread-safe) and serves entries and attribution lines."""

    def __init__(self, path: Path | None = None) -> None:
        """Bind to a registry file; defaults to the packaged `sources.yaml`."""
        self._path = Path(path) if path is not None else DEFAULT_SOURCES_PATH
        self._lock = threading.Lock()
        self._loaded: tuple[dict[str, SourceEntry], str] | None = None

    def _load(self) -> tuple[dict[str, SourceEntry], str]:
        """Return entries by id and the file hash, reading the file on first use."""
        loaded = self._loaded
        if loaded is not None:
            return loaded
        with self._lock:
            if self._loaded is None:
                self._loaded = self._read()
            return self._loaded

    def _read(self) -> tuple[dict[str, SourceEntry], str]:
        """Parse and validate the registry."""
        try:
            raw_bytes = self._path.read_bytes()
            raw: Any = yaml.safe_load(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ConfigurationError(
                "source registry unreadable", details={"path": str(self._path)}
            ) from exc
        try:
            registry = SourceRegistry.model_validate(raw)
        except ValidationError as exc:
            raise ConfigurationError(
                "source registry invalid",
                details={
                    "path": str(self._path),
                    "errors": exc.errors(include_url=False, include_context=False),
                },
            ) from exc
        _logger.info("source registry loaded", extra=kv(sources=len(registry.sources)))
        return {s.id: s for s in registry.sources}, hashlib.sha256(raw_bytes).hexdigest()

    def all(self) -> tuple[SourceEntry, ...]:
        """Return every entry in file order."""
        return tuple(self._load()[0].values())

    def get(self, source_id: str) -> SourceEntry:
        """Return one entry or raise NotFoundError."""
        entry = self._load()[0].get(source_id)
        if entry is None:
            raise NotFoundError("unknown source", details={"source_id": source_id})
        return entry

    def attribution(self, source_ids: Iterable[str]) -> tuple[str, ...]:
        """Return the attribution lines of `source_ids` in order (an unknown id is a bug)."""
        entries = self._load()[0]
        wanted = list(dict.fromkeys(source_ids))
        unknown = [i for i in wanted if i not in entries]
        if unknown:
            raise ConfigurationError("unknown source ids", details={"source_ids": unknown})
        return tuple(entries[i].attribution for i in wanted)

    @property
    def registry_sha256(self) -> str:
        """Return the sha256 of the registry file bytes."""
        return self._load()[1]
