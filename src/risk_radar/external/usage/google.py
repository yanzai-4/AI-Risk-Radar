"""Google AI & Economy ATLAS v1.0: SOC occupation metrics (global) and country table."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.external.base import PinnedFile
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.codes import SOC_MAJOR_GROUPS, SOC_RE, typed_frame
from risk_radar.external.usage.files import read_zip_table, require_columns, to_number
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.knowledge.curated import GeoAliases

VENDOR = "google"
DATASET = "gemini_work"
#: Gemini interactions sampled in April 2026 (README of the v1.0 archive).
PERIOD_START = date(2026, 4, 1)
PERIOD_END = date(2026, 4, 30)
OCCUPATIONS_FILE = "atlas_v1_work_occupations.csv"
GEOGRAPHY_FILE = "atlas_v1_geography_intensity.csv"
OCCUPATION_COLUMNS = (
    "geographic_region",
    "soc_code",
    "percentage_of_total",
    "non_negligible_ai_use",
    "intensive_ai_use",
    "saturation_tier",
    "full_automation_pct",
    "non_routine_cognitive_pct",
)
#: Major-group column -> stored metric (all percentages).
MAJOR_METRICS: dict[str, str] = {
    "non_negligible_ai_use": "non_negligible_ai_use_pct",
    "intensive_ai_use": "intensive_ai_use_pct",
    "full_automation_pct": "full_automation_pct",
    "non_routine_cognitive_pct": "non_routine_cognitive_pct",
}
GEOGRAPHY_COLUMNS = (
    "geo_id",
    "geo_level",
    "geo_name",
    "work_share_pct",
    "intensity_quintile",
    *(f"top_language_{i}{s}" for i in (1, 2, 3) for s in ("", "_pct")),
    *(f"top_occupation_{i}{s}" for i in (1, 2, 3) for s in ("", "_pct")),
)

OCCUPATION_TABLE = USAGE_OCCUPATION_METRICS.name


class GoogleUsageReader:
    """Reads the ATLAS v1.0 archive (occupation metrics and the country table)."""

    vendor = VENDOR

    def __init__(self, pinned: PinnedFile, geo: GeoAliases) -> None:
        """Bind the pinned archive and the country alias map."""
        self._pinned = pinned
        self._geo = geo

    def pins(self) -> tuple[PinnedFile, ...]:
        """Return the pinned archive."""
        return (self._pinned,)

    def _occupations(self, path: Path) -> pd.DataFrame:
        """Return GLOBAL occupation rows with level ('major' / 'broad') and numeric columns."""
        raw = read_zip_table(path, OCCUPATIONS_FILE)
        require_columns(raw, OCCUPATION_COLUMNS, OCCUPATIONS_FILE)
        rows = raw[raw["geographic_region"].str.strip() == "GLOBAL"]
        out = pd.DataFrame({"soc_code": rows["soc_code"].str.strip()})
        for column in OCCUPATION_COLUMNS[2:]:
            out[column] = to_number(rows[column])
        valid = out["soc_code"].str.fullmatch(SOC_RE.pattern)
        out["level"] = "broad"
        out.loc[out["soc_code"].str.endswith("-0000"), "level"] = "major"
        out["soc_major"] = out["soc_code"].str.slice(0, 2) + "-0000"
        out["valid"] = valid & out["soc_major"].isin(list(SOC_MAJOR_GROUPS))
        return out

    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return no rows: ATLAS publishes no IWA-level metrics."""
        return typed_frame((), USAGE_ACTIVITY_METRICS)

    def occupation_frame(
        self, paths: Mapping[str, Path], quality: DataQualityReport
    ) -> pd.DataFrame:
        """Return GLOBAL SOC major-group metrics (broad rows stay in the static files only)."""
        table = self._occupations(paths[self._pinned.file_id])
        quality.add(
            OCCUPATION_TABLE,
            "google_invalid_soc",
            int((~table["valid"]).sum()),
            "dropped",
            table.loc[~table["valid"], "soc_code"].tolist(),
        )
        majors = table[table["valid"] & (table["level"] == "major")]
        records: list[dict[str, Any]] = []
        for r in majors.itertuples(index=False):
            for column, metric in MAJOR_METRICS.items():
                value = getattr(r, column)
                if pd.isna(value):
                    continue
                records.append(
                    {
                        "vendor": VENDOR,
                        "dataset": DATASET,
                        "release": self._pinned.version,
                        "period_start": PERIOD_START,
                        "period_end": PERIOD_END,
                        "soc_code": r.soc_code,
                        "soc_level": "major",
                        "title": SOC_MAJOR_GROUPS[r.soc_code],
                        "metric": metric,
                        "value": float(value),
                        "unit": "pct",
                    }
                )
        return typed_frame(records, USAGE_OCCUPATION_METRICS)

    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]:
        """Return major and broad occupation tables and the country table."""
        path = paths[self._pinned.file_id]
        table = self._occupations(path)
        table = table[table["valid"]]
        major = table[table["level"] == "major"].rename(
            columns={"non_negligible_ai_use": "non_negligible_pct"}
        )
        broad = table[table["level"] == "broad"].rename(
            columns={
                "percentage_of_total": "share_pct",
                "non_negligible_ai_use": "non_negligible_pct",
            }
        )
        return {
            "occupations_major": major.loc[
                :,
                [
                    "soc_code",
                    "non_negligible_pct",
                    "full_automation_pct",
                    "non_routine_cognitive_pct",
                ],
            ].reset_index(drop=True),
            "occupations_broad": broad.loc[
                :, ["soc_code", "soc_major", "share_pct", "non_negligible_pct", "saturation_tier"]
            ].reset_index(drop=True),
            "geography": self._geography(path),
        }

    def _geography(self, path: Path) -> pd.DataFrame:
        """Return country rows: iso2, name, work share, quintile and top-3 lists ([name, pct])."""
        raw = read_zip_table(path, GEOGRAPHY_FILE)
        require_columns(raw, GEOGRAPHY_COLUMNS, GEOGRAPHY_FILE)
        rows = raw[raw["geo_level"].str.strip() == "country"]
        out: list[dict[str, Any]] = []
        for _, r in rows.iterrows():
            code = r["geo_id"].strip()
            if self._geo.ignored(code):
                continue
            quintile = to_number(pd.Series([r["intensity_quintile"]])).iloc[0]
            work = to_number(pd.Series([r["work_share_pct"]])).iloc[0]
            out.append(
                {
                    "iso2": self._geo.require(code),
                    "name": r["geo_name"].strip(),
                    "work_share_pct": None if pd.isna(work) else float(work),
                    "intensity_quintile": None if pd.isna(quintile) else int(quintile),
                    "top_languages": _top(r, "top_language"),
                    "top_occupations": _top(r, "top_occupation"),
                }
            )
        return pd.DataFrame(
            out,
            columns=[
                "iso2",
                "name",
                "work_share_pct",
                "intensity_quintile",
                "top_languages",
                "top_occupations",
            ],
        )


def _top(row: pd.Series, prefix: str) -> list[list[Any]]:
    """Return up to three [name, pct] pairs of a row (suppressed entries are skipped)."""
    pairs: list[list[Any]] = []
    for i in (1, 2, 3):
        name = str(row[f"{prefix}_{i}"]).strip()
        pct = to_number(pd.Series([row[f"{prefix}_{i}_pct"]])).iloc[0]
        if name and not pd.isna(pct):
            pairs.append([name, float(pct)])
    return pairs
