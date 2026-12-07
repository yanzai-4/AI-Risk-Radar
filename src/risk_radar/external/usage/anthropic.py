"""Anthropic Economic Index: v6 global IWA / SOC metrics and v4-v6 headline shares."""

from __future__ import annotations

import threading
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.external.base import PinnedFile
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.codes import (
    GWA_RE,
    IWA_RE,
    SOC_MAJOR_GROUPS,
    parse_date,
    soc_major,
    typed_frame,
)
from risk_radar.external.usage.files import iter_chunks, to_number
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.knowledge.curated import GeoAliases

_logger = get_logger(__name__)

VENDOR = "anthropic"
#: Columns of the v6 release files (data_documentation.md of release_2026_06_26).
V6_COLUMNS = (
    "date_start",
    "date_end",
    "geo_id",
    "geo_level",
    "category_name",
    "hierarchy_level",
    "metric_id",
    "value",
    "node_external_id",
)
#: Columns of the v4 / v5 raw files.
RAW_COLUMNS = (
    "geo_id",
    "date_start",
    "date_end",
    "facet",
    "level",
    "variable",
    "cluster_name",
    "value",
)
#: v6 metric id -> (stored metric, unit) for IWA and SOC rows.
BACKEND_METRICS: dict[str, tuple[str, str]] = {
    "pct": ("pct", "pct"),
    "collaboration_bucket_automation_pct": ("automation_pct", "pct"),
    "collaboration_bucket_augmentation_pct": ("augmentation_pct", "pct"),
    "ai_autonomy_mean": ("ai_autonomy_mean", "score"),
}
#: v6 overall metrics -> headline column.
HEADLINE_METRICS: dict[str, str] = {
    "collaboration_bucket_automation_pct": "automation_pct",
    "collaboration_bucket_augmentation_pct": "augmentation_pct",
    "use_case_work_pct": "work_pct",
    "use_case_personal_pct": "personal_pct",
    "use_case_coursework_pct": "coursework_pct",
}
INDEX_METRIC = "usage_per_capita_index"
KEPT_METRICS = frozenset({*BACKEND_METRICS, *HEADLINE_METRICS, INDEX_METRIC})
#: Collaboration patterns of the raw files that make up each bucket (AEI definitions).
AUTOMATION_PATTERNS = ("directive", "feedback loop")
AUGMENTATION_PATTERNS = ("learning", "task iteration", "validation")
USE_CASES = {"work": "work_pct", "personal": "personal_pct", "coursework": "coursework_pct"}
HEADLINE_COLUMNS = (
    "release",
    "dataset",
    "period_start",
    "period_end",
    "automation_pct",
    "augmentation_pct",
    "work_pct",
    "personal_pct",
    "coursework_pct",
)

ACTIVITY_TABLE = USAGE_ACTIVITY_METRICS.name
OCCUPATION_TABLE = USAGE_OCCUPATION_METRICS.name


class AnthropicUsageReader:
    """Reads the Anthropic Economic Index release files (one pass per large file, cached)."""

    vendor = VENDOR

    def __init__(
        self,
        v6_claude_ai: PinnedFile,
        v6_1p_api: PinnedFile,
        v5_claude_ai: PinnedFile,
        v4_claude_ai: PinnedFile,
        geo: GeoAliases,
    ) -> None:
        """Bind the pinned v6 files (claude_ai, 1p_api), v5 / v4 raw files and country aliases."""
        self._v6 = {"claude_ai": v6_claude_ai, "1p_api": v6_1p_api}
        self._raw = (v5_claude_ai, v4_claude_ai)
        self._geo = geo
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, int, int], pd.DataFrame] = {}

    def pins(self) -> tuple[PinnedFile, ...]:
        """Return the four pinned files."""
        return (*self._v6.values(), *self._raw)

    def _scan_v6(self, path: Path) -> pd.DataFrame:
        """Return the kept rows of one v6 file: global IWA/GWA/SOC/overall rows, country indexes."""
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached
            parts: list[pd.DataFrame] = []
            with log_duration(_logger, "aei v6 scan", file=path.name) as out:
                for chunk in iter_chunks(path, V6_COLUMNS):
                    level = chunk["hierarchy_level"].str.strip()
                    category = chunk["category_name"].str.strip()
                    geo_level = chunk["geo_level"].str.strip()
                    metric = chunk["metric_id"].str.strip()
                    is_global = geo_level == "global"
                    wanted = is_global & (
                        ((category == "onet") & level.isin(["2", "3"]))
                        | ((category == "soc_occupation") & (level == "1"))
                        | (category == "overall")
                    )
                    country_index = (
                        (geo_level == "country")
                        & (category == "overall")
                        & (metric == INDEX_METRIC)
                    )
                    keep = (wanted & metric.isin(list(KEPT_METRICS))) | country_index
                    if keep.any():
                        parts.append(chunk[keep])
                frame = (
                    pd.concat(parts, ignore_index=True)
                    if parts
                    else pd.DataFrame(columns=list(V6_COLUMNS), dtype="string")
                )
                frame = frame.apply(lambda s: s.str.strip())
                frame["value_num"] = to_number(frame["value"])
                frame["start"] = frame["date_start"].map(parse_date)
                end = frame["date_end"].map(parse_date)
                frame["end"] = end.map(lambda d: None if d is None else d - timedelta(days=1))
                out["rows"] = len(frame)
            self._cache[key] = frame
            return frame

    def _metric_rows(
        self, paths: Mapping[str, Path], category: str, level: str
    ) -> list[tuple[str, PinnedFile, pd.DataFrame]]:
        """Return (dataset, pin, global rows of one level with backend metrics) per file."""
        out = []
        for dataset, pin in self._v6.items():
            frame = self._scan_v6(paths[pin.file_id])
            rows = frame[
                (frame["geo_level"] == "global")
                & (frame["category_name"] == category)
                & (frame["hierarchy_level"] == level)
                & frame["metric_id"].isin(list(BACKEND_METRICS))
            ]
            out.append((dataset, pin, rows))
        return out

    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return global IWA rows (O*NET hierarchy level 2) for both v6 sources and both months."""
        records: list[dict[str, Any]] = []
        for dataset, pin, rows in self._metric_rows(paths, "onet", "2"):
            valid = rows["node_external_id"].str.fullmatch(IWA_RE.pattern)
            usable = valid & rows["value_num"].notna() & rows["start"].notna() & rows["end"].notna()
            quality.add(
                ACTIVITY_TABLE,
                "anthropic_unknown_iwa",
                int((~valid).sum()),
                "dropped",
                rows.loc[~valid, "node_external_id"].tolist(),
            )
            quality.add(
                ACTIVITY_TABLE, "anthropic_invalid_value", int((valid & ~usable).sum()), "dropped"
            )
            for r in rows[usable].itertuples(index=False):
                metric, unit = BACKEND_METRICS[r.metric_id]
                records.append(
                    {
                        "vendor": VENDOR,
                        "dataset": dataset,
                        "release": pin.version,
                        "period_start": r.start,
                        "period_end": r.end,
                        "iwa_code": r.node_external_id,
                        "metric": metric,
                        "value": float(r.value_num),
                        "unit": unit,
                    }
                )
        return typed_frame(records, USAGE_ACTIVITY_METRICS)

    def occupation_frame(
        self, paths: Mapping[str, Path], quality: DataQualityReport
    ) -> pd.DataFrame:
        """Return global SOC major-group rows (soc_occupation hierarchy level 1)."""
        records: list[dict[str, Any]] = []
        for dataset, pin, rows in self._metric_rows(paths, "soc_occupation", "1"):
            major = rows["node_external_id"].map(soc_major)
            usable = (
                major.notna()
                & rows["value_num"].notna()
                & rows["start"].notna()
                & rows["end"].notna()
            )
            quality.add(
                OCCUPATION_TABLE,
                "anthropic_invalid_soc_row",
                int((~usable).sum()),
                "dropped",
                rows.loc[~usable, "node_external_id"].tolist(),
            )
            for r, code in zip(rows[usable].itertuples(index=False), major[usable], strict=True):
                metric, unit = BACKEND_METRICS[r.metric_id]
                records.append(
                    {
                        "vendor": VENDOR,
                        "dataset": dataset,
                        "release": pin.version,
                        "period_start": r.start,
                        "period_end": r.end,
                        "soc_code": code,
                        "soc_level": "major",
                        "title": SOC_MAJOR_GROUPS[code],
                        "metric": metric,
                        "value": float(r.value_num),
                        "unit": unit,
                    }
                )
        return typed_frame(records, USAGE_OCCUPATION_METRICS)

    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]:
        """Return GWA shares, SOC major shares, headline shares (v4-v6) and country indexes."""
        gwa: list[dict[str, Any]] = []
        soc: list[dict[str, Any]] = []
        headline: list[dict[str, Any]] = []
        countries: list[dict[str, Any]] = []
        for dataset, pin in self._v6.items():
            frame = self._scan_v6(paths[pin.file_id])
            g = frame[frame["geo_level"] == "global"]
            pct = g[(g["metric_id"] == "pct") & g["value_num"].notna()]
            for r in pct[
                (pct["category_name"] == "onet")
                & (pct["hierarchy_level"] == "3")
                & pct["node_external_id"].str.fullmatch(GWA_RE.pattern)
            ].itertuples(index=False):
                gwa.append(
                    {
                        "dataset": dataset,
                        "release": pin.version,
                        "period_start": r.start,
                        "period_end": r.end,
                        "gwa_code": r.node_external_id,
                        "pct": float(r.value_num),
                    }
                )
            for r in pct[
                (pct["category_name"] == "soc_occupation") & (pct["hierarchy_level"] == "1")
            ].itertuples(index=False):
                code = soc_major(r.node_external_id)
                if code is not None:
                    soc.append(
                        {
                            "dataset": dataset,
                            "period_start": r.start,
                            "soc_major": code,
                            "pct": float(r.value_num),
                        }
                    )
            overall = g[
                (g["category_name"] == "overall") & g["metric_id"].isin(list(HEADLINE_METRICS))
            ]
            for (start, end), block in overall.groupby(["start", "end"]):
                row: dict[str, Any] = {
                    "release": pin.version,
                    "dataset": dataset,
                    "period_start": start,
                    "period_end": end,
                }
                for r in block.itertuples(index=False):
                    if pd.notna(r.value_num):
                        row[HEADLINE_METRICS[r.metric_id]] = float(r.value_num)
                headline.append(row)
            if dataset == "claude_ai":
                index = frame[
                    (frame["geo_level"] == "country")
                    & (frame["metric_id"] == INDEX_METRIC)
                    & frame["value_num"].notna()
                ]
                for r in index.itertuples(index=False):
                    if self._geo.ignored(r.geo_id):
                        continue
                    countries.append(
                        {
                            "iso2": self._geo.require(r.geo_id),
                            "period_start": r.start,
                            "index": float(r.value_num),
                        }
                    )
        headline.extend(self._raw_headline(paths[pin.file_id], pin) for pin in self._raw)
        return {
            "gwa_pct": pd.DataFrame(
                gwa,
                columns=["dataset", "release", "period_start", "period_end", "gwa_code", "pct"],
            ),
            "soc_major_pct": pd.DataFrame(
                soc, columns=["dataset", "period_start", "soc_major", "pct"]
            ),
            "headline": pd.DataFrame(headline, columns=list(HEADLINE_COLUMNS)),
            "country_index": pd.DataFrame(countries, columns=["iso2", "period_start", "index"]),
        }

    def _raw_headline(self, path: Path, pin: PinnedFile) -> dict[str, Any]:
        """Return automation / augmentation and use-case shares of a v4 / v5 raw file (GLOBAL)."""
        parts: list[pd.DataFrame] = []
        with log_duration(_logger, "aei raw scan", file=path.name):
            for chunk in iter_chunks(path, RAW_COLUMNS):
                keep = (
                    (chunk["geo_id"].str.strip() == "GLOBAL")
                    & chunk["facet"].str.strip().isin(["collaboration", "use_case"])
                    & (chunk["level"].str.strip() == "0")
                    & chunk["variable"].str.strip().isin(["collaboration_pct", "use_case_pct"])
                )
                if keep.any():
                    parts.append(chunk[keep].apply(lambda s: s.str.strip()))
        rows = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=RAW_COLUMNS)
        pct = dict(
            zip(
                zip(rows["facet"], rows["cluster_name"], strict=True),
                to_number(rows["value"]),
                strict=True,
            )
        )
        start = parse_date(rows["date_start"].iloc[0]) if len(rows) else None
        end = parse_date(rows["date_end"].iloc[0]) if len(rows) else None
        automation = _bucket(pct, AUTOMATION_PATTERNS)
        augmentation = _bucket(pct, AUGMENTATION_PATTERNS)
        total = (
            automation + augmentation
            if automation is not None and augmentation is not None
            else None
        )
        # v6 defines the buckets as shares of automation + augmentation ('none' excluded)
        out: dict[str, Any] = {
            "release": pin.version,
            "dataset": "claude_ai",
            "period_start": start,
            "period_end": end,
            "automation_pct": automation / total * 100 if total else None,
            "augmentation_pct": augmentation / total * 100 if total else None,
        }
        for cluster, column in USE_CASES.items():
            value = pct.get(("use_case", cluster))
            out[column] = None if value is None or pd.isna(value) else float(value)
        if out["automation_pct"] is None or start is None:
            _logger.warning(
                "aei raw file lacks global collaboration rows", extra=kv(file=path.name)
            )
        return out


def _bucket(pct: Mapping[tuple[str, str], Any], patterns: tuple[str, ...]) -> float | None:
    """Return the summed share of collaboration patterns, or None when any pattern is missing."""
    values = [pct.get(("collaboration", p)) for p in patterns]
    if any(v is None or pd.isna(v) for v in values):
        return None
    return float(sum(values))


__all__ = ["AnthropicUsageReader"]
