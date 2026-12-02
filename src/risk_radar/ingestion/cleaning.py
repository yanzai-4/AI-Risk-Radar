"""Pandas cleaners turning raw AIID frames into CleanSnapshot frames, counting every repair."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

from risk_radar.domain.enums import EntityRole, TaxonomyNamespace
from risk_radar.domain.risk import normalize_risk_domain
from risk_radar.ingestion.aliases import AliasResolver, normalize_slug
from risk_radar.ingestion.schema import (
    CLASSIFICATIONS,
    DUPLICATES,
    INCIDENT_ENTITIES,
    INCIDENT_REPORTS,
    INCIDENTS,
    ORGANIZATIONS,
    REPORTS,
    DataQualityReport,
)

ENTITY_COLUMNS: dict[EntityRole, str] = {
    EntityRole.DEPLOYER: "Alleged deployer of AI system",
    EntityRole.DEVELOPER: "Alleged developer of AI system",
    EntityRole.HARMED: "Alleged harmed or nearly harmed parties",
}
MIT_FIELDS: dict[str, str] = {
    "Risk Subdomain": "mit_risk_subdomain",
    "Entity": "mit_entity",
    "Intent": "mit_intent",
    "Timing": "mit_timing",
}
CLASSIFICATION_KEY_COLUMNS = ("Namespace", "Incident ID", "Published")
_INT_RE = re.compile(r"-?\d+")
_SLUG_TOKEN_RE = re.compile(r"^[\s\"'\[\]]+|[\s\"'\[\]]+$")


def _strip(series: pd.Series) -> pd.Series:
    """Strip strings and turn blanks into NA, keeping the `string` dtype."""
    out = series.astype("string").str.strip()
    return out.mask(out == "")


def _to_int(series: pd.Series) -> pd.Series:
    """Parse integer strings into Int64; anything non-integral becomes NA."""
    text = _strip(series)
    valid = text.str.fullmatch(r"-?\d+").fillna(False).astype(bool)
    return pd.to_numeric(text.where(valid), errors="coerce").astype("Int64")


def _clean_cell(value: Any) -> Any:
    """Return a stripped string (blank -> None) or None for NA; other values unchanged."""
    if value is None or value is pd.NA:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    return value


def _sorted(frame: pd.DataFrame, keys: Iterable[str]) -> pd.DataFrame:
    """Sort a frame by keys and reset its index (deterministic output)."""
    return frame.sort_values(list(keys), kind="mergesort").reset_index(drop=True)


@dataclass(frozen=True, slots=True)
class ParsedList:
    """Outcome of parsing one JSON-list cell."""

    items: list[str] | None
    repaired: bool


def parse_json_list(raw: Any) -> ParsedList:
    """Parse a JSON list cell; fall back to bracket/comma splitting; None items = unparseable."""
    text = _clean_cell(raw)
    if text is None:
        return ParsedList([], False)
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        value = None
    else:
        if isinstance(value, list):
            return ParsedList([str(v) for v in value if v is not None], False)
        return ParsedList(None, False)
    if not text.startswith("[") and not text.endswith("]") and '"' not in text:
        return ParsedList(None, False)
    tokens = [_SLUG_TOKEN_RE.sub("", t) for t in text.strip("[]").split(",")]
    tokens = [t for t in tokens if t]
    return ParsedList(tokens, True) if tokens else ParsedList(None, False)


class DuplicateResolver:
    """Resolves duplicate-incident chains to their final canonical incident id."""

    def clean(self, raw: pd.DataFrame, quality: DataQualityReport) -> pd.DataFrame:
        """Return the DUPLICATES frame (without content hash) from raw duplicates.csv rows."""
        table = DUPLICATES.name
        dup = _to_int(raw["duplicate_incident_number"])
        true = _to_int(raw["true_incident_number"])
        valid = dup.notna() & true.notna()
        quality.add(table, "invalid_id", int((~valid).sum()), "dropped", raw.index[~valid])
        mapping: dict[int, int] = {}
        for d, t in zip(dup[valid], true[valid], strict=True):
            mapping[int(d)] = int(t)
        repeated = int(valid.sum()) - len(mapping)
        quality.add(table, "duplicate_key", repeated, "dropped")
        resolved: dict[int, int] = {}
        cyclic: list[int] = []
        chained: list[int] = []
        for start in sorted(mapping):
            seen = [start]
            node = mapping[start]
            while node in mapping and node not in seen:
                seen.append(node)
                node = mapping[node]
            if node in seen:
                cyclic.append(start)
                continue
            if len(seen) > 1:
                chained.append(start)
            resolved[start] = node
        quality.add(table, "duplicate_cycle", len(cyclic), "dropped", cyclic)
        quality.add(table, "duplicate_chain", len(chained), "repaired", chained)
        ids = sorted(resolved)
        return pd.DataFrame(
            {
                "duplicate_incident_id": pd.array(ids, dtype="Int64"),
                "canonical_incident_id": pd.array([resolved[i] for i in ids], dtype="Int64"),
            }
        )


class IncidentCleaner:
    """Cleans incidents.csv and joins the MIT risk columns."""

    def clean(
        self,
        raw: pd.DataFrame,
        mit: pd.DataFrame,
        duplicates: pd.DataFrame,
        quality: DataQualityReport,
    ) -> pd.DataFrame:
        """Return incidents (report_count is filled later) plus the raw list columns."""
        table = INCIDENTS.name
        frame = raw.copy()
        frame["incident_id"] = _to_int(frame["incident_id"])
        bad_id = frame["incident_id"].isna()
        quality.add(table, "invalid_id", int(bad_id.sum()), "dropped", raw.index[bad_id])
        frame = frame[~bad_id]
        dup_key = frame["incident_id"].duplicated(keep="last")
        quality.add(
            table, "duplicate_key", int(dup_key.sum()), "dropped", frame["incident_id"][dup_key]
        )
        frame = frame[~dup_key]
        frame["title"] = _strip(frame["title"])
        no_title = frame["title"].isna()
        quality.add(
            table, "missing_title", int(no_title.sum()), "dropped", frame["incident_id"][no_title]
        )
        frame = frame[~no_title].copy()
        frame["description"] = _strip(frame["description"])
        no_desc = frame["description"].isna()
        quality.add(
            table,
            "missing_description",
            int(no_desc.sum()),
            "repaired",
            frame["incident_id"][no_desc],
        )
        frame["description"] = frame["description"].fillna("")

        raw_date = _strip(frame["date"])
        parsed = pd.to_datetime(raw_date, format="%Y-%m-%d", errors="coerce")
        bad_date = parsed.isna()
        quality.add(
            table, "invalid_date", int(bad_date.sum()), "kept", frame["incident_id"][bad_date]
        )
        frame["incident_date"] = parsed.astype("datetime64[s]")
        frame["year"] = parsed.dt.year.astype("Int64")
        frame["month"] = parsed.dt.month.astype("Int64")

        canon = dict(
            zip(
                duplicates["duplicate_incident_id"].astype(int),
                duplicates["canonical_incident_id"].astype(int),
                strict=True,
            )
        )
        frame["canonical_incident_id"] = frame["incident_id"].map(canon).astype("Int64")
        still = frame["canonical_incident_id"].notna()
        quality.add(
            table,
            "duplicate_still_listed",
            int(still.sum()),
            "kept",
            frame["incident_id"][still],
        )
        frame = self._join_mit(frame, mit, quality)
        return frame.reset_index(drop=True)

    @staticmethod
    def _join_mit(
        frame: pd.DataFrame, mit: pd.DataFrame, quality: DataQualityReport
    ) -> pd.DataFrame:
        """Left-join the published MIT classification of each incident."""
        table = INCIDENTS.name
        labels = mit.copy()
        labels["incident_id"] = _to_int(labels["Incident ID"])
        labels = labels[labels["incident_id"].notna()]
        published = _strip(labels["Published"]).str.lower()
        unpublished = published != "true"
        quality.add(
            table,
            "unpublished_mit_not_joined",
            int(unpublished.sum()),
            "kept",
            labels["incident_id"][unpublished],
        )
        labels = labels[~unpublished].drop_duplicates("incident_id", keep="last")
        raw_domain = _strip(labels["Risk Domain"])
        domain = raw_domain.map(
            lambda v: None if v is pd.NA else normalize_risk_domain(v), na_action=None
        ).astype("string")
        unknown = raw_domain.notna() & domain.isna()
        quality.add(
            table,
            "unknown_risk_domain",
            int(unknown.sum()),
            "repaired",
            raw_domain[unknown],
        )
        out = pd.DataFrame({"incident_id": labels["incident_id"], "mit_risk_domain": domain})
        for source, target in MIT_FIELDS.items():
            out[target] = _strip(labels[source])
        return frame.merge(out, on="incident_id", how="left", validate="one_to_one")


class EntityCleaner:
    """Builds organizations and incident_entities from the three JSON-list columns."""

    def __init__(self, aliases: AliasResolver) -> None:
        """Create the cleaner with the organization alias resolver."""
        self._aliases = aliases

    def clean(
        self,
        incidents: pd.DataFrame,
        quality: DataQualityReport,
        names: Mapping[str, str] | None = None,
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Return (organizations, incident_entities); `names` maps slugs to original names."""
        names = names or {}
        table = INCIDENT_ENTITIES.name
        ids: list[int] = []
        slugs: list[str] = []
        roles: list[str] = []
        repaired: list[str] = []
        dropped: list[str] = []
        empty = 0
        for role, column in ENTITY_COLUMNS.items():
            for incident_id, cell in zip(incidents["incident_id"], incidents[column], strict=True):
                parsed = parse_json_list(cell)
                if parsed.items is None:
                    dropped.append(f"{incident_id}:{role.value}")
                    continue
                if parsed.repaired:
                    repaired.append(f"{incident_id}:{role.value}")
                for item in parsed.items:
                    slug = normalize_slug(item)
                    if not slug:
                        empty += 1
                        continue
                    ids.append(int(incident_id))
                    slugs.append(slug)
                    roles.append(role.value)
        quality.add(table, "malformed_entity_list", len(repaired), "repaired", repaired)
        quality.add(table, "unparseable_entity_list", len(dropped), "dropped", dropped)
        quality.add(table, "empty_slug", empty, "dropped")

        raw_slugs = sorted(set(slugs))
        canonical = [self._aliases.resolve(s) for s in raw_slugs]
        aliased = [s for s, c in zip(raw_slugs, canonical, strict=True) if s != c]
        quality.add(ORGANIZATIONS.name, "alias_applied", len(aliased), "repaired", aliased)
        all_slugs = sorted(set(raw_slugs) | set(canonical))
        organizations = pd.DataFrame(
            {
                "slug": pd.array(all_slugs, dtype="string"),
                "display_name": pd.array(
                    [display_name(s, names) for s in all_slugs], dtype="string"
                ),
                "canonical_slug": pd.array(
                    [self._aliases.resolve(s) for s in all_slugs], dtype="string"
                ),
            }
        )
        links = pd.DataFrame(
            {
                "incident_id": pd.array(ids, dtype="Int64"),
                "organization_slug": pd.array(
                    [self._aliases.resolve(s) for s in slugs], dtype="string"
                ),
                "role": pd.array(roles, dtype="string"),
            }
        )
        dup = links.duplicated(keep="first")
        quality.add(table, "duplicate_key", int(dup.sum()), "dropped")
        links = _sorted(links[~dup], ("incident_id", "organization_slug", "role"))
        return _sorted(organizations, ("slug",)), links


def display_name(slug: str, names: Mapping[str, str] | None = None) -> str:
    """Return the original AIID name of `slug`, else title-cased words of the slug."""
    if names and (known := names.get(slug)):
        return known
    words = " ".join(part for part in slug.replace("_", "-").split("-") if part)
    return words.title() or slug


def _host(url: str | None) -> str | None:
    """Return the lower-cased host of a URL without a leading 'www.', or None."""
    if not url:
        return None
    try:
        host = urlsplit(url if "://" in url else f"http://{url}").hostname
    except ValueError:
        return None
    if not host:
        return None
    host = host.lower()
    return host[4:] if host.startswith("www.") else host


def parse_authors(raw: Any) -> list[str] | None:
    """Parse an authors cell (JSON list or comma-separated names) into a list, or None."""
    text = _clean_cell(raw)
    if text is None:
        return None
    names: list[str]
    if text.startswith("["):
        parsed = parse_json_list(text)
        names = parsed.items or []
    else:
        names = text.split(",")
    cleaned = [n.strip() for n in names if n and n.strip()]
    return cleaned or None


class ReportCleaner:
    """Cleans reports.csv into the REPORTS frame."""

    def clean(self, raw: pd.DataFrame, quality: DataQualityReport) -> pd.DataFrame:
        """Return reports without content hashes."""
        table = REPORTS.name
        frame = raw.copy()
        frame["report_number"] = _to_int(frame["report_number"])
        bad = frame["report_number"].isna()
        quality.add(table, "missing_report_number", int(bad.sum()), "dropped", raw.index[bad])
        frame = frame[~bad]
        frame["url"] = _strip(frame["url"])
        no_url = frame["url"].isna()
        quality.add(
            table, "missing_url", int(no_url.sum()), "dropped", frame["report_number"][no_url]
        )
        frame = frame[~no_url]
        dup = frame["report_number"].duplicated(keep="last")
        quality.add(table, "duplicate_key", int(dup.sum()), "dropped", frame["report_number"][dup])
        frame = frame[~dup].copy()

        frame["title"] = _strip(frame["title"])
        no_title = frame["title"].isna()
        quality.add(
            table,
            "title_from_url",
            int(no_title.sum()),
            "repaired",
            frame["report_number"][no_title],
        )
        frame["title"] = frame["title"].fillna(frame["url"])

        given = _strip(frame["source_domain"]).str.lower()
        given = given.where(~given.str.startswith("www.").fillna(False), given.str[4:])
        derived = frame["url"].map(_host, na_action="ignore").astype("string")
        need = given.isna()
        quality.add(
            table,
            "derived_source_domain",
            int((need & derived.notna()).sum()),
            "repaired",
            frame["report_number"][need & derived.notna()],
        )
        frame["source_domain"] = given.fillna(derived)

        frame["date_published"] = self._dates(frame, quality)
        frame["language"] = _strip(frame["language"]).str.lower()
        frame["authors"] = [parse_authors(v) for v in frame["authors"]]
        out = frame.loc[:, list(REPORTS.payload_columns)]
        return _sorted(out, ("report_number",))

    @staticmethod
    def _dates(frame: pd.DataFrame, quality: DataQualityReport) -> pd.Series:
        """Derive publication dates from epoch seconds, falling back to the ISO column."""
        epoch = pd.to_numeric(_strip(frame["epoch_date_published"]), errors="coerce")
        from_epoch = pd.to_datetime(epoch, unit="s", errors="coerce")
        iso = pd.to_datetime(
            _strip(frame["date_published"]), errors="coerce", utc=True, format="ISO8601"
        ).dt.tz_localize(None)
        fallback = from_epoch.isna() & iso.notna()
        quality.add(
            REPORTS.name,
            "date_from_iso_fallback",
            int(fallback.sum()),
            "repaired",
            frame["report_number"][fallback],
        )
        combined = from_epoch.where(from_epoch.notna(), iso).dt.normalize()
        bad = combined.isna()
        quality.add(
            REPORTS.name, "invalid_date", int(bad.sum()), "kept", frame["report_number"][bad]
        )
        return combined.astype("datetime64[s]")


class IncidentReportLinker:
    """Builds incident_reports from each incident's report-number list."""

    def clean(
        self, incidents: pd.DataFrame, reports: pd.DataFrame, quality: DataQualityReport
    ) -> pd.DataFrame:
        """Return valid incident/report links, dropping malformed and orphan entries."""
        table = INCIDENT_REPORTS.name
        ids: list[int] = []
        numbers: list[int] = []
        repaired: list[int] = []
        for incident_id, cell in zip(incidents["incident_id"], incidents["reports"], strict=True):
            text = _clean_cell(cell)
            if text is None:
                continue
            try:
                value = json.loads(text)
                items = [int(v) for v in value] if isinstance(value, list) else None
            except (json.JSONDecodeError, TypeError, ValueError):
                items = None
            if items is None:
                items = [int(m) for m in _INT_RE.findall(text)]
                repaired.append(int(incident_id))
            ids.extend([int(incident_id)] * len(items))
            numbers.extend(items)
        quality.add(table, "malformed_report_list", len(repaired), "repaired", repaired)
        links = pd.DataFrame(
            {
                "incident_id": pd.array(ids, dtype="Int64"),
                "report_number": pd.array(numbers, dtype="Int64"),
            }
        )
        dup = links.duplicated()
        quality.add(table, "duplicate_key", int(dup.sum()), "dropped")
        links = links[~dup]
        orphan = ~links["report_number"].isin(reports["report_number"])
        quality.add(
            table,
            "orphan_link",
            int(orphan.sum()),
            "dropped",
            (
                f"{i}->{r}"
                for i, r in zip(
                    links["incident_id"][orphan], links["report_number"][orphan], strict=True
                )
            ),
        )
        return _sorted(links[~orphan], ("incident_id", "report_number"))


class ClassificationCleaner:
    """Turns MIT/GMF/CSETv1 taxonomy rows into the CLASSIFICATIONS frame."""

    def clean(
        self,
        raw: Mapping[TaxonomyNamespace, pd.DataFrame],
        incident_ids: pd.Series,
        quality: DataQualityReport,
    ) -> pd.DataFrame:
        """Return classifications for known incidents, one row per (namespace, incident)."""
        table = CLASSIFICATIONS.name
        parts: list[pd.DataFrame] = []
        for namespace, frame in raw.items():
            iid = _to_int(frame["Incident ID"])
            bad = iid.isna()
            quality.add(table, "invalid_id", int(bad.sum()), "dropped", frame.index[bad])
            published = (
                _strip(frame["Published"])
                .str.lower()
                .map({"true": True, "false": False})
                .astype("boolean")
            )
            attr_cols = [c for c in frame.columns if c not in CLASSIFICATION_KEY_COLUMNS]
            records = frame[attr_cols].astype(object).to_dict("records")
            attributes = [{k: _clean_cell(v) for k, v in rec.items()} for rec in records]
            part = pd.DataFrame(
                {
                    "namespace": pd.array([namespace.value] * len(frame), dtype="string"),
                    "incident_id": iid.to_numpy(),
                    "published": published.to_numpy(),
                    "attributes": pd.Series(attributes, dtype=object, index=frame.index),
                }
            )[~bad.to_numpy()]
            parts.append(part)
        if parts:
            out = pd.concat(parts, ignore_index=True)
        else:
            out = pd.DataFrame(columns=list(CLASSIFICATIONS.payload_columns))
        out["incident_id"] = out["incident_id"].astype("Int64")
        out["published"] = out["published"].astype("boolean")
        out["namespace"] = out["namespace"].astype("string")
        orphan = ~out["incident_id"].isin(incident_ids)
        quality.add(
            table,
            "orphan_classification",
            int(orphan.sum()),
            "dropped",
            (
                f"{n}:{i}"
                for n, i in zip(out["namespace"][orphan], out["incident_id"][orphan], strict=True)
            ),
        )
        out = out[~orphan]
        dup = out.duplicated(["namespace", "incident_id"], keep="last")
        quality.add(
            table,
            "duplicate_key",
            int(dup.sum()),
            "dropped",
            (
                f"{n}:{i}"
                for n, i in zip(out["namespace"][dup], out["incident_id"][dup], strict=True)
            ),
        )
        return _sorted(out[~dup], ("namespace", "incident_id"))
