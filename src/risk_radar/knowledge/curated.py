"""Curated, versioned M8 data shipped with the package: vendor disclosures, safety cards, FLI
grades, organization and country name maps. Loaded and validated once, thread-safe."""

from __future__ import annotations

import hashlib
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from risk_radar.core.errors import ConfigurationError, DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.external import AI_ROLES, DISCLOSURE_KINDS, DISCLOSURE_SETTINGS, VENDORS
from risk_radar.domain.risk import normalize_risk_subdomain

_logger = get_logger(__name__)

DEFAULT_ROOT = Path(__file__).parent
_ID = r"^(openai|anthropic|google|microsoft|meta)-\d{4}-[a-z0-9-]+$"
_HTTPS = r"^https://\S+$"


class _Frozen(BaseModel):
    """Base model: immutable, unknown keys rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class DisclosureEntry(_Frozen):
    """One curated vendor disclosure."""

    disclosure_id: str = Field(pattern=_ID, max_length=96)
    kind: str
    title: str = Field(min_length=1, max_length=512)
    summary: str = Field(min_length=1, max_length=400)
    category_vendor: str | None = Field(default=None, max_length=128)
    mit_subdomain: str
    ai_role: str
    setting: str | None = None
    actor_origin: str | None = Field(default=None, max_length=128)
    incident_date: date | None = None
    discovered_date: date | None = None
    published_date: date
    report_title: str = Field(min_length=1, max_length=512)
    report_url: str = Field(pattern=_HTTPS, max_length=1024)
    case_url: str | None = Field(default=None, pattern=_HTTPS, max_length=1024)
    page_ref: str = Field(min_length=1, max_length=128)
    models: tuple[str, ...] = ()

    @field_validator("mit_subdomain")
    @classmethod
    def _subdomain(cls, value: str) -> str:
        """Store the canonical MIT subdomain label."""
        label = normalize_risk_subdomain(value)
        if label is None:
            raise ValueError(f"unknown MIT subdomain: {value!r}")
        return label

    @field_validator("summary")
    @classmethod
    def _two_sentences(cls, value: str) -> str:
        """Allow at most two sentences: '.?!' followed by whitespace and a capital, or the end."""
        if len(re.findall(r"[.?!][\"')\]]?(?=\s+[A-Z\"'(]|\s*$)", value)) > 2:
            raise ValueError("summary must be at most two sentences")
        return value

    @model_validator(mode="after")
    def _rules(self) -> DisclosureEntry:
        """Check enums, setting/kind pairing, date order and the id year."""
        if self.kind not in DISCLOSURE_KINDS:
            raise ValueError(f"kind must be one of {DISCLOSURE_KINDS}")
        if self.ai_role not in AI_ROLES:
            raise ValueError(f"ai_role must be one of {AI_ROLES}")
        if self.kind == "self_incident" and self.ai_role != "agent":
            raise ValueError("self_incident entries have ai_role 'agent'")
        if self.kind == "threat_case" and self.ai_role == "agent":
            raise ValueError("threat_case entries have ai_role misused, target or both")
        if self.kind == "self_incident":
            if self.setting not in DISCLOSURE_SETTINGS:
                raise ValueError(f"self_incident needs setting in {DISCLOSURE_SETTINGS}")
        elif self.setting is not None:
            raise ValueError("only self_incident entries have a setting")
        dates = [d for d in (self.incident_date, self.discovered_date, self.published_date) if d]
        if dates != sorted(dates):
            raise ValueError("dates must satisfy incident <= discovered <= published")
        if int(self.disclosure_id.split("-")[1]) != self.published_date.year:
            raise ValueError("disclosure_id year must equal the published year")
        return self


class DisclosureFile(_Frozen):
    """All curated disclosures of one vendor."""

    version: int = Field(ge=1)
    vendor: str
    entries: tuple[DisclosureEntry, ...] = ()

    @model_validator(mode="after")
    def _vendor(self) -> DisclosureFile:
        """Check the vendor key, id prefixes, OpenAI case URLs and unique ids."""
        if self.vendor not in VENDORS:
            raise ValueError(f"vendor must be one of {VENDORS}")
        ids = [e.disclosure_id for e in self.entries]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate disclosure_id")
        for entry in self.entries:
            if not entry.disclosure_id.startswith(f"{self.vendor}-"):
                raise ValueError(f"{entry.disclosure_id} does not start with {self.vendor}-")
            if self.vendor == "openai" and entry.case_url is None:
                raise ValueError(f"{entry.disclosure_id}: OpenAI entries need case_url")
        return self


class SafetyCardEntry(_Frozen):
    """One model safety document (system card, model card, framework report)."""

    vendor: str
    model: str = Field(min_length=1, max_length=255)
    card_type: str = Field(pattern=r"^(system_card|model_card|framework_report|addendum)$")
    published_date: date
    url: str = Field(pattern=_HTTPS)
    framework: str | None = None
    levels: tuple[str, ...] = ()
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("vendor")
    @classmethod
    def _vendor(cls, value: str) -> str:
        """Allow only the five vendors."""
        if value not in VENDORS:
            raise ValueError(f"vendor must be one of {VENDORS}")
        return value


class SafetyCardFile(_Frozen):
    """The safety documentation catalog."""

    version: int = Field(ge=1)
    cards: tuple[SafetyCardEntry, ...] = ()


class FliGrade(_Frozen):
    """One company's grades in one FLI AI Safety Index edition."""

    company: str
    organization_key: str
    overall_grade: str = Field(pattern=r"^[A-F][+-]?$")
    overall_score: float = Field(ge=0.0, le=4.3)
    domains: Mapping[str, str] = Field(default_factory=dict)


class FliEdition(_Frozen):
    """One FLI AI Safety Index edition."""

    edition: str
    published: date
    url: str = Field(pattern=_HTTPS)
    grades: tuple[FliGrade, ...] = Field(min_length=1)


class FliIndexFile(_Frozen):
    """All curated FLI editions."""

    version: int = Field(ge=1)
    editions: tuple[FliEdition, ...] = ()


class OrgMapFile(_Frozen):
    """External organization names -> canonical AIID slugs, plus families of related slugs."""

    version: int = Field(ge=1)
    mappings: Mapping[str, str] = Field(default_factory=dict)
    #: Related organizations whose external ratings and models are shown on each other's pages.
    families: tuple[tuple[str, ...], ...] = ()

    @field_validator("families")
    @classmethod
    def _disjoint(cls, value: tuple[tuple[str, ...], ...]) -> tuple[tuple[str, ...], ...]:
        """Require at least two members per family and each slug in one family only."""
        seen: set[str] = set()
        for family in value:
            if len(set(family)) < 2:
                raise ValueError(f"an organization family needs two slugs: {family}")
            overlap = seen & set(family)
            if overlap:
                raise ValueError(f"slugs in more than one family: {sorted(overlap)}")
            seen |= set(family)
        return value


class GeoAliasFile(_Frozen):
    """Country names and ISO alpha-3 codes -> ISO alpha-2, plus aggregate rows to ignore."""

    version: int = Field(ge=1)
    aliases: Mapping[str, str] = Field(default_factory=dict)
    ignore: tuple[str, ...] = ()

    @field_validator("aliases")
    @classmethod
    def _alpha2(cls, value: Mapping[str, str]) -> Mapping[str, str]:
        """Require upper-case two-letter targets."""
        bad = [k for k, v in value.items() if len(v) != 2 or not v.isupper()]
        if bad:
            raise ValueError(f"aliases must map to ISO alpha-2 codes: {bad[:5]}")
        return value


def _key(name: str) -> str:
    """Return the case-insensitive lookup key of a name."""
    return " ".join(name.split()).casefold()


class OrgMap:
    """Resolves external organization names to AIID slugs."""

    def __init__(self, file: OrgMapFile) -> None:
        """Index the mappings case-insensitively and each slug's family."""
        self._map = {_key(k): v for k, v in file.mappings.items()}
        self._family = {_key(slug): family for family in file.families for slug in family}

    def resolve(self, name: str) -> str | None:
        """Return the AIID slug of an external name, or None when not mapped."""
        return self._map.get(_key(name))

    def family(self, slug: str) -> tuple[str, ...]:
        """Return the slug followed by the other slugs of its family; (slug,) when it has none."""
        own = slug.strip().lower()
        members = self._family.get(_key(slug), (own,))
        return (own, *(m for m in members if m != own))


class GeoAliases:
    """Resolves country names / alpha-3 codes to alpha-2 and fails loudly on unknown names."""

    def __init__(self, file: GeoAliasFile) -> None:
        """Index the aliases and the ignore list case-insensitively."""
        self._map = {_key(k): v for k, v in file.aliases.items()}
        self._ignore = {_key(x) for x in file.ignore}

    def resolve(self, name: str) -> str | None:
        """Return the alpha-2 code (alpha-2 input is returned as is), else None."""
        text = name.strip()
        if len(text) == 2 and text.isupper():
            return text
        return self._map.get(_key(text))

    def ignored(self, name: str) -> bool:
        """Return True for aggregate rows that are deliberately skipped."""
        return _key(name) in self._ignore

    def require(self, name: str) -> str:
        """Return the alpha-2 code or raise DataQualityError (callers skip ignored names first)."""
        code = self.resolve(name)
        if code is None:
            raise DataQualityError("unmapped country name", details={"name": name})
        return code


@dataclass(frozen=True)
class CuratedData:
    """All curated M8 data plus the content hash of every file."""

    disclosures: Mapping[str, DisclosureFile]
    safety_cards: SafetyCardFile
    fli: FliIndexFile
    org_map: OrgMap
    geo: GeoAliases
    hashes: Mapping[str, str]


class CuratedLoader:
    """Reads and validates the curated files once (thread-safe)."""

    def __init__(self, root: Path | None = None) -> None:
        """Bind to a directory; defaults to the packaged knowledge directory."""
        self._root = Path(root) if root is not None else DEFAULT_ROOT
        self._lock = threading.Lock()
        self._data: CuratedData | None = None

    def load(self) -> CuratedData:
        """Return the validated data, reading the files on first use."""
        data = self._data
        if data is not None:
            return data
        with self._lock:
            if self._data is None:
                self._data = self._read()
            return self._data

    def _read(self) -> CuratedData:
        """Parse and validate every curated file."""
        hashes: dict[str, str] = {}
        disclosures = {
            vendor: self._parse(f"disclosures/{vendor}.yaml", DisclosureFile, hashes)
            for vendor in VENDORS
        }
        ids = [e.disclosure_id for f in disclosures.values() for e in f.entries]
        if len(ids) != len(set(ids)):
            raise ConfigurationError("duplicate disclosure_id across vendor files")
        data = CuratedData(
            disclosures=disclosures,
            safety_cards=self._parse("safety_cards.yaml", SafetyCardFile, hashes),
            fli=self._parse("fli_index.yaml", FliIndexFile, hashes),
            org_map=OrgMap(self._parse("org_map.yaml", OrgMapFile, hashes)),
            geo=GeoAliases(self._parse("geo_aliases.yaml", GeoAliasFile, hashes)),
            hashes=hashes,
        )
        _logger.info("curated data loaded", extra=kv(root=str(self._root), disclosures=len(ids)))
        return data

    def _parse[M: BaseModel](self, relative: str, model: type[M], hashes: dict[str, str]) -> M:
        """Read one YAML file, record its hash and validate it."""
        path = self._root / relative
        try:
            raw_bytes = path.read_bytes()
            raw: Any = yaml.safe_load(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ConfigurationError(
                "curated file unreadable", details={"path": str(path)}
            ) from exc
        hashes[relative] = hashlib.sha256(raw_bytes).hexdigest()
        try:
            return model.model_validate(raw)
        except ValidationError as exc:
            raise ConfigurationError(
                "curated file invalid",
                details={
                    "path": str(path),
                    "errors": exc.errors(include_url=False, include_context=False),
                },
            ) from exc
