"""Reads the three Foundation Model Transparency Index editions into org_ratings records.

Each edition has its own layout: October 2023 carries Domain/Subdomain columns, a per-indicator
Total column and a Total row (and a UTF-8 BOM); May 2024 has only Indicator x company plus a Total
row; December 2025 has Indicator x company with domains in a separate indicators file.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.external.benchmarks.ratings import rating_record
from risk_radar.external.schema import ORG_RATINGS
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.knowledge.curated import OrgMap

_logger = get_logger(__name__)

TABLE = ORG_RATINGS.name
SOURCE = "fmti"
URL = "https://crfm.stanford.edu/fmti/"
DOMAINS: tuple[str, ...] = ("Upstream", "Model", "Downstream")
INDICATOR = "Indicator"
DOMAIN = "Domain"
SUBDOMAIN = "Subdomain"
#: Columns of the October 2023 file that are not companies.
OCT2023_META: tuple[str, ...] = (DOMAIN, SUBDOMAIN, INDICATOR, "Total")
#: May 2024 indicator keys renamed relative to October 2023 (both sides normalised).
MAY2024_ALIASES: dict[str, str] = {
    "release decision-making": "release decision-making protocol",
    "license": "model asset license",
}
#: Company headers renamed between editions, mapped to one stable organization_key (read-only).
COMPANY_ALIASES: Mapping[str, str] = MappingProxyType({"Stability": "Stability AI"})
#: Edition labels keyed by pinned file id.
EDITIONS: dict[str, str] = {
    "fmti_2023_10": "2023-10",
    "fmti_2024_05": "2024-05",
    "fmti_2025_12": "2025-12",
}
_KEY = "_key"
_DOMAIN = "_domain"
_TOTAL = "total"
_READ_ERRORS = (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError)


@dataclass(frozen=True)
class FmtiEdition:
    """Long-format points of one edition: Indicator, _key, _domain, company, points."""

    edition: str
    points: pd.DataFrame


def indicator_key(name: str) -> str:
    """Return the comparison key of an indicator name (whitespace collapsed, case-folded)."""
    return " ".join(str(name).split()).casefold()


def _read_csv(path: Path) -> pd.DataFrame:
    """Read one FMTI CSV as strings with stripped headers (a UTF-8 BOM is tolerated)."""
    try:
        frame = pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    except _READ_ERRORS as exc:
        raise DataQualityError("FMTI file unreadable", details={"path": str(path)}) from exc
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame


def _require(frame: pd.DataFrame, columns: Sequence[str], path: Path) -> None:
    """Raise DataQualityError when required columns are missing."""
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise DataQualityError(
            "FMTI file is missing columns", details={"path": str(path), "missing": missing}
        )


def _companies(frame: pd.DataFrame, meta: Sequence[str], path: Path) -> list[str]:
    """Return the company columns (everything that is not a metadata column)."""
    companies = [c for c in frame.columns if c and c not in meta and not c.startswith("Unnamed:")]
    if not companies:
        raise DataQualityError("FMTI file has no company columns", details={"path": str(path)})
    return companies


def _number(text: str) -> float | None:
    """Parse a number, returning None for blanks and garbage."""
    try:
        return float(text)
    except ValueError:
        return None


def _indicator_rows(
    frame: pd.DataFrame, edition: str, quality: DataQualityReport
) -> tuple[pd.DataFrame, pd.Series | None]:
    """Strip names, split off the Total row and drop blank or duplicate indicators."""
    names = frame[INDICATOR].str.strip()
    keys = names.map(indicator_key)
    is_total = keys == _TOTAL
    total = frame.loc[is_total].iloc[0] if bool(is_total.any()) else None
    body = frame.loc[~is_total].copy()
    body[INDICATOR] = names[~is_total]
    body[_KEY] = keys[~is_total]
    blank = body[INDICATOR] == ""
    quality.add(TABLE, "fmti_unnamed_indicator", int(blank.sum()), "dropped", [edition])
    body = body.loc[~blank]
    dup = body[_KEY].duplicated()
    quality.add(
        TABLE,
        "fmti_duplicate_indicator",
        int(dup.sum()),
        "dropped",
        [f"{edition}:{n}" for n in body.loc[dup, INDICATOR]],
    )
    return body.loc[~dup].reset_index(drop=True), total


def _domains(raw: pd.Series, edition: str, quality: DataQualityReport) -> list[str | None]:
    """Return the domain of each row; values outside the three domains become None (counted)."""
    cleaned = raw.str.strip()
    known = cleaned.isin(DOMAINS)
    quality.add(
        TABLE,
        "fmti_unknown_domain",
        int((~known).sum()),
        "kept",
        [f"{edition}:{v}" for v in cleaned[~known]],
    )
    return [v if ok else None for v, ok in zip(cleaned, known, strict=True)]


def _lookup(
    body: pd.DataFrame,
    mapping: Mapping[str, str],
    edition: str,
    quality: DataQualityReport,
    aliases: Mapping[str, str] | None = None,
) -> list[str | None]:
    """Return the mapped domain of each indicator; unmatched indicators are counted."""
    renames = aliases or {}
    found = [mapping.get(renames.get(k, k)) for k in body[_KEY]]
    missing = [n for n, d in zip(body[INDICATOR], found, strict=True) if d is None]
    quality.add(
        TABLE,
        "fmti_indicator_without_domain",
        len(missing),
        "kept",
        [f"{edition}:{n}" for n in missing],
    )
    return found


def _finish(
    edition: str,
    body: pd.DataFrame,
    companies: Sequence[str],
    total: pd.Series | None,
    quality: DataQualityReport,
) -> FmtiEdition:
    """Melt company columns, repair invalid cells to 0 and check the file's Total row."""
    long = body.melt(
        id_vars=[INDICATOR, _KEY, _DOMAIN],
        value_vars=list(companies),
        var_name="company",
        value_name="raw",
    )
    values = pd.to_numeric(long["raw"].str.strip(), errors="coerce")
    bad = ~values.isin([0, 1])
    quality.add(
        TABLE,
        "fmti_invalid_score",
        int(bad.sum()),
        "repaired",
        [
            f"{edition}:{c}:{i}"
            for c, i in zip(long.loc[bad, "company"], long.loc[bad, INDICATOR], strict=True)
        ],
    )
    long["points"] = values.where(~bad, 0).astype("int64")
    if total is not None:
        sums = long.groupby("company")["points"].sum()
        wrong = [c for c in companies if _number(str(total[c]).strip()) != float(sums[c])]
        quality.add(
            TABLE, "fmti_total_row_mismatch", len(wrong), "kept", [f"{edition}:{c}" for c in wrong]
        )
    points = long.loc[:, [INDICATOR, _KEY, _DOMAIN, "company", "points"]]
    return FmtiEdition(edition, points)


def read_oct2023(path: Path, quality: DataQualityReport) -> FmtiEdition:
    """Read the October 2023 edition (Domain column, Total column and Total row)."""
    frame = _read_csv(path)
    _require(frame, (DOMAIN, SUBDOMAIN, INDICATOR), path)
    companies = _companies(frame, OCT2023_META, path)
    body, total = _indicator_rows(frame, "2023-10", quality)
    body[_DOMAIN] = _domains(body[DOMAIN], "2023-10", quality)
    return _finish("2023-10", body, companies, total, quality)


def read_dec2025(
    scores_path: Path, indicators_path: Path, quality: DataQualityReport
) -> FmtiEdition:
    """Read the December 2025 edition, taking domains from its indicators file."""
    indicators = _read_csv(indicators_path)
    _require(indicators, (DOMAIN, INDICATOR), indicators_path)
    listed, _ = _indicator_rows(indicators, "2025-12-indicators", quality)
    domains = _domains(listed[DOMAIN], "2025-12", quality)
    mapping = {k: d for k, d in zip(listed[_KEY], domains, strict=True) if d is not None}
    frame = _read_csv(scores_path)
    _require(frame, (INDICATOR,), scores_path)
    companies = _companies(frame, (INDICATOR,), scores_path)
    body, total = _indicator_rows(frame, "2025-12", quality)
    body[_DOMAIN] = _lookup(body, mapping, "2025-12", quality)
    return _finish("2025-12", body, companies, total, quality)


def read_may2024(path: Path, domains: Mapping[str, str], quality: DataQualityReport) -> FmtiEdition:
    """Read the May 2024 edition; domains come from the other editions' indicator lists."""
    frame = _read_csv(path)
    _require(frame, (INDICATOR,), path)
    companies = _companies(frame, (INDICATOR,), path)
    body, total = _indicator_rows(frame, "2024-05", quality)
    body[_DOMAIN] = _lookup(body, domains, "2024-05", quality, MAY2024_ALIASES)
    return _finish("2024-05", body, companies, total, quality)


def domains_of(edition: FmtiEdition) -> dict[str, str]:
    """Return indicator key -> domain for the indicators of an edition that have a domain."""
    known = edition.points.dropna(subset=[_DOMAIN]).drop_duplicates(subset=[_KEY])
    return dict(zip(known[_KEY], known[_DOMAIN], strict=True))


def rating_records(editions: Sequence[FmtiEdition], org_map: OrgMap) -> list[dict[str, Any]]:
    """Return total and per-domain records for every company of every edition."""
    records: list[dict[str, Any]] = []
    for edition in editions:
        points = edition.points
        for company in sorted(points["company"].unique()):
            mine = points.loc[points["company"] == company]
            key = COMPANY_ALIASES.get(company, company)
            slug = org_map.resolve(key)
            records.append(
                rating_record(
                    SOURCE,
                    edition.edition,
                    key,
                    "total",
                    slug,
                    value_num=float(mine["points"].sum()),
                    url=URL,
                )
            )
            for domain in DOMAINS:
                part = mine.loc[mine[_DOMAIN] == domain, "points"]
                if len(part):
                    records.append(
                        rating_record(
                            SOURCE,
                            edition.edition,
                            key,
                            f"domain:{domain}",
                            slug,
                            value_num=float(part.sum()),
                            url=URL,
                        )
                    )
    return records


def read_fmti(
    paths: Mapping[str, Path], org_map: OrgMap, quality: DataQualityReport
) -> list[dict[str, Any]]:
    """Read all three editions and return their org_ratings records (without content_hash)."""
    october = read_oct2023(paths["fmti_2023_10"], quality)
    december = read_dec2025(paths["fmti_2025_12"], paths["fmti_2025_12_indicators"], quality)
    may = read_may2024(
        paths["fmti_2024_05"], {**domains_of(december), **domains_of(october)}, quality
    )
    records = rating_records((october, may, december), org_map)
    _logger.info("fmti read", extra=kv(records=len(records)))
    return records
