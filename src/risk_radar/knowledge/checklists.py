"""Pre-deployment mitigation checklists per MIT risk domain, loaded from `checklists.yaml`."""

from __future__ import annotations

import threading
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from risk_radar.core.errors import ConfigurationError, InputValidationError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.risk import MIT_RISK_DOMAINS

_logger = get_logger(__name__)

DEFAULT_CHECKLIST_PATH = Path(__file__).with_name("checklists.yaml")


class ChecklistItem(BaseModel):
    """One concrete mitigation step."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    detail: str = Field(min_length=1)


class ChecklistSection(BaseModel):
    """Mitigation steps for one MIT risk domain."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    domain: str
    summary: str = Field(min_length=1)
    items: tuple[ChecklistItem, ...] = Field(min_length=1)

    @field_validator("domain")
    @classmethod
    def _known_domain(cls, value: str) -> str:
        """Reject domain labels that are not canonical MIT labels."""
        if value not in MIT_RISK_DOMAINS:
            raise ValueError(f"unknown risk domain {value!r}")
        return value

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return self.model_dump(mode="json")


class ChecklistFile(BaseModel):
    """The whole checklist document."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = Field(ge=1)
    sections: tuple[ChecklistSection, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> ChecklistFile:
        """Reject duplicate domains and duplicate item ids."""
        domains = [s.domain for s in self.sections]
        dup_domains = sorted({d for d in domains if domains.count(d) > 1})
        if dup_domains:
            raise ValueError(f"duplicate domains: {dup_domains}")
        ids = [item.id for s in self.sections for item in s.items]
        dup_ids = sorted({i for i in ids if ids.count(i) > 1})
        if dup_ids:
            raise ValueError(f"duplicate item ids: {dup_ids}")
        return self


class ChecklistProvider:
    """Loads and validates the checklist file once (thread-safe) and serves sections by domain."""

    def __init__(self, path: Path | None = None) -> None:
        """Bind to a checklist file; defaults to the packaged `checklists.yaml`."""
        self._path = Path(path) if path is not None else DEFAULT_CHECKLIST_PATH
        self._lock = threading.Lock()
        self._sections: dict[str, ChecklistSection] | None = None

    def _load(self) -> dict[str, ChecklistSection]:
        """Return the sections keyed by domain, loading the file on first use."""
        sections = self._sections
        if sections is not None:
            return sections
        with self._lock:
            if self._sections is None:
                self._sections = self._read()
            return self._sections

    def _read(self) -> dict[str, ChecklistSection]:
        """Parse and validate the YAML file."""
        try:
            raw = yaml.safe_load(self._path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigurationError(
                "checklist file unreadable", details={"path": str(self._path)}
            ) from exc
        try:
            document = ChecklistFile.model_validate(raw)
        except ValidationError as exc:
            raise ConfigurationError(
                "checklist file invalid",
                details={
                    "path": str(self._path),
                    "errors": exc.errors(include_url=False, include_context=False),
                },
            ) from exc
        _logger.info(
            "checklists loaded",
            extra=kv(path=str(self._path), sections=len(document.sections)),
        )
        return {s.domain: s for s in document.sections}

    def all(self) -> list[ChecklistSection]:
        """Return every section in file order."""
        return list(self._load().values())

    def for_domains(self, domains: Iterable[str]) -> list[ChecklistSection]:
        """Return the sections of `domains` in the requested order (duplicates collapsed)."""
        sections = self._load()
        wanted = list(dict.fromkeys(domains))
        unknown = [d for d in wanted if d not in MIT_RISK_DOMAINS]
        if unknown:
            raise InputValidationError("unknown risk domain", details={"risk_domains": unknown})
        return [sections[d] for d in wanted if d in sections]
