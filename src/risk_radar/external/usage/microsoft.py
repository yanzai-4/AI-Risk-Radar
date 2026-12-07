"""Microsoft Working with AI v1.1 (Copilot IWA and occupation metrics) and AI Diffusion Report."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.external.base import PinnedFile
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.codes import IWA_RE, SOC_MAJOR_GROUPS, soc_major, typed_frame
from risk_radar.external.usage.files import read_table, require_columns, to_number
from risk_radar.ingestion.schema import DataQualityReport
from risk_radar.knowledge.curated import GeoAliases

_logger = get_logger(__name__)

VENDOR = "microsoft"
DATASET = "copilot_conversations"
#: Bing Copilot conversations analysed by Working with AI v1.1 (January to September 2024).
PERIOD_START = date(2024, 1, 1)
PERIOD_END = date(2024, 9, 30)
#: IWA metric column -> stored metric name (all fractions in [0, 1], unit 'share').
IWA_METRICS: dict[str, str] = {
    "share_user": "share_user",
    "completion_user": "completion_user",
    "impact_scope_user": "impact_scope_user",
}
#: SOC metric column -> stored major-group mean metric.
SOC_METRICS: dict[str, str] = {
    "coverage_user": "coverage_user_mean",
    "completion_user": "completion_user_mean",
    "impact_scope_user": "impact_scope_user_mean",
}
APPLICABILITY_METRIC = "ai_applicability_score_mean"
#: Encoding of the diffusion CSV (Mac Roman: 'Türkiye' is byte 0x9F).
DIFFUSION_ENCODING = "mac_roman"
DIFFUSION_SUFFIX = " AI Diffusion"

ACTIVITY_TABLE = USAGE_ACTIVITY_METRICS.name
OCCUPATION_TABLE = USAGE_OCCUPATION_METRICS.name


class MicrosoftUsageReader:
    """Reads Microsoft's Copilot work-activity metrics, occupation scores and diffusion rates."""

    vendor = VENDOR

    def __init__(
        self,
        iwa: PinnedFile,
        soc: PinnedFile,
        applicability: PinnedFile,
        diffusion: PinnedFile,
        geo: GeoAliases,
    ) -> None:
        """Bind the four pinned files and the country alias map."""
        self._iwa = iwa
        self._soc = soc
        self._applicability = applicability
        self._diffusion = diffusion
        self._geo = geo

    def pins(self) -> tuple[PinnedFile, ...]:
        """Return the pinned files."""
        return (self._iwa, self._soc, self._applicability, self._diffusion)

    def _iwa_table(self, path: Path) -> pd.DataFrame:
        """Return (iwa_code, share_user, completion_user, impact_scope_user) as numbers."""
        raw = read_table(path)
        require_columns(raw, ("IWA", *IWA_METRICS), path.name)
        out = pd.DataFrame({"iwa_code": raw["IWA"].str.strip()})
        for column in IWA_METRICS:
            out[column] = to_number(raw[column])
        return out

    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return one row per IWA and metric; empty or invalid cells are skipped and counted."""
        table = self._iwa_table(paths[self._iwa.file_id])
        valid = table["iwa_code"].str.fullmatch(IWA_RE.pattern)
        quality.add(
            ACTIVITY_TABLE,
            "microsoft_unknown_iwa",
            int((~valid).sum()),
            "dropped",
            table.loc[~valid, "iwa_code"].tolist(),
        )
        table = table[valid]
        records: list[dict[str, Any]] = []
        missing = 0
        for column, metric in IWA_METRICS.items():
            values = table[column]
            bad = values.isna() | (values < 0) | (values > 1)
            missing += int(bad.fillna(True).sum())
            for code, value in zip(table["iwa_code"], values, strict=True):
                if pd.isna(value) or not 0 <= value <= 1:
                    continue
                records.append(_activity(code, metric, float(value), self._iwa.version))
        quality.add(ACTIVITY_TABLE, "microsoft_missing_metric_value", missing, "dropped")
        return typed_frame(records, USAGE_ACTIVITY_METRICS)

    def _occupations(self, paths: Mapping[str, Path]) -> pd.DataFrame:
        """Return detailed occupations with major group, title, applicability and SOC metrics."""
        scores = read_table(paths[self._applicability.file_id])
        require_columns(scores, ("SOC Code", "title", "ai_applicability_score"), "applicability")
        metrics = read_table(paths[self._soc.file_id])
        require_columns(metrics, ("SOC Code", *SOC_METRICS), "soc_metrics")
        out = pd.DataFrame(
            {
                "soc_code": scores["SOC Code"].str.strip(),
                "title": scores["title"].str.strip(),
                "score": to_number(scores["ai_applicability_score"]),
            }
        )
        extra = pd.DataFrame({"soc_code": metrics["SOC Code"].str.strip()})
        for column in SOC_METRICS:
            extra[column] = to_number(metrics[column])
        out = out.merge(extra, on="soc_code", how="outer")
        out["soc_major"] = out["soc_code"].map(soc_major)
        return out

    def occupation_frame(
        self, paths: Mapping[str, Path], quality: DataQualityReport
    ) -> pd.DataFrame:
        """Return unweighted major-group means of the applicability score and SOC metrics."""
        table = self._occupations(paths)
        invalid = table["soc_major"].isna()
        quality.add(
            OCCUPATION_TABLE,
            "microsoft_invalid_soc",
            int(invalid.sum()),
            "dropped",
            table.loc[invalid, "soc_code"].tolist(),
        )
        table = table[~invalid]
        columns = {"score": APPLICABILITY_METRIC, **SOC_METRICS}
        means = table.groupby("soc_major")[list(columns)].mean()
        records: list[dict[str, Any]] = []
        for major, row in means.iterrows():
            for column, metric in columns.items():
                value = row[column]
                if pd.isna(value):
                    continue
                records.append(
                    {
                        "vendor": VENDOR,
                        "dataset": DATASET,
                        "release": self._applicability.version,
                        "period_start": PERIOD_START,
                        "period_end": PERIOD_END,
                        "soc_code": str(major),
                        "soc_level": "major",
                        "title": SOC_MAJOR_GROUPS[str(major)],
                        "metric": metric,
                        "value": float(value),
                        "unit": "score" if column == "score" else "share",
                    }
                )
        return typed_frame(records, USAGE_OCCUPATION_METRICS)

    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]:
        """Return IWA metrics, detailed occupation scores and country diffusion rates."""
        occupations = self._occupations(paths)
        occupations = occupations[occupations["soc_major"].notna() & occupations["score"].notna()]
        return {
            "iwa_metrics": self._iwa_table(paths[self._iwa.file_id]),
            "soc_applicability": occupations.loc[
                :, ["soc_code", "soc_major", "title", "score"]
            ].reset_index(drop=True),
            "diffusion": self._diffusion_table(paths[self._diffusion.file_id]),
        }

    def _diffusion_table(self, path: Path) -> pd.DataFrame:
        """Return (iso2, name, period, period_order, pct); unmapped names raise DataQualityError."""
        raw = read_table(path, encoding=DIFFUSION_ENCODING)
        require_columns(raw, ("Economy",), path.name)
        periods = [c for c in raw.columns if c.endswith(DIFFUSION_SUFFIX)]
        if not periods:
            raise DataQualityError(
                "diffusion file has no period columns", details={"file": path.name}
            )
        values = {column: to_number(raw[column]) for column in periods}
        rows: list[dict[str, Any]] = []
        for index, raw_name in raw["Economy"].items():
            name = raw_name.strip()
            if self._geo.ignored(name):
                continue
            iso2 = self._geo.require(name)
            for order, column in enumerate(periods):
                value = values[column].loc[index]
                if pd.isna(value):
                    continue
                rows.append(
                    {
                        "iso2": iso2,
                        "name": name,
                        "period": column.removesuffix(DIFFUSION_SUFFIX),
                        "period_order": order,
                        "pct": float(value),
                    }
                )
        _logger.debug("diffusion rows", extra=kv(rows=len(rows)))
        return pd.DataFrame(rows, columns=["iso2", "name", "period", "period_order", "pct"])


def _activity(code: str, metric: str, value: float, release: str) -> dict[str, Any]:
    """Return one activity metric record of the Copilot dataset."""
    return {
        "vendor": VENDOR,
        "dataset": DATASET,
        "release": release,
        "period_start": PERIOD_START,
        "period_end": PERIOD_END,
        "iwa_code": code,
        "metric": metric,
        "value": value,
        "unit": "share",
    }
