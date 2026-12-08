"""OpenAI Signals v3.0 and AI Jobs Transition Framework: US IWA shares and display tables."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

from risk_radar.core.logging import get_logger, kv
from risk_radar.external.base import PinnedFile
from risk_radar.external.schema import USAGE_ACTIVITY_METRICS, USAGE_OCCUPATION_METRICS
from risk_radar.external.usage.codes import (
    IWA_RE,
    parse_date,
    quarter_end,
    soc_major,
    typed_frame,
)
from risk_radar.external.usage.files import read_zip_table, require_columns, to_number
from risk_radar.ingestion.schema import DataQualityReport

_logger = get_logger(__name__)

VENDOR = "openai"
#: Dataset key of the backend subset: work-related messages by IWA in the United States.
IWA_DATASET = "signals_iwa_us"
#: Country whose IWA shares are stored (the release has no global IWA table).
IWA_COUNTRY = "US"
IWA_METRIC = "share_of_work_messages"
OTHER_IWA = "Other IWA"

IWA_FILE = "share_of_work_related_messages_by_onet_iwa_country_quarter.csv"
WORK_FILE = "share_of_messages_by_work_related_month.csv"
ADE_FILE = "share_of_messages_by_work_related_ask_do_express_month.csv"
RANK_FILE = "share_of_messages_by_country_quarter_rank.csv"
JOBS_FILE = "occupation-archetype-spreadsheet.csv"

IWA_COLUMNS = ("quarter", "country", "iwa_cleaned", "share_of_messages")
WORK_COLUMNS = ("month", "work_related", "share_of_messages")
ADE_COLUMNS = ("month", "work_related", "ask_do_express", "share_of_messages")
RANK_COLUMNS = ("quarter", "country", "rank")
JOBS_COLUMNS = ("occupation_code", "archetype", "estimated_2024_employment")
ADE_LABELS = ("asking", "doing", "expressing")

TABLE = USAGE_ACTIVITY_METRICS.name


class OpenAIUsageReader:
    """Reads OpenAI Signals (ChatGPT consumer messages) and the AI jobs archetype table."""

    vendor = VENDOR

    def __init__(self, signals: PinnedFile, jobs: PinnedFile) -> None:
        """Bind the pinned Signals CSV zip and the jobs framework zip."""
        self._signals = signals
        self._jobs = jobs

    def pins(self) -> tuple[PinnedFile, ...]:
        """Return the two pinned archives."""
        return (self._signals, self._jobs)

    def _iwa_rows(self, path: Path, quality: DataQualityReport | None) -> pd.DataFrame:
        """Return clean US rows (quarter_start, iwa_code, share) without the 'Other IWA' bucket."""
        raw = read_zip_table(path, IWA_FILE)
        require_columns(raw, IWA_COLUMNS, IWA_FILE)
        us = raw[raw["country"].str.strip() == IWA_COUNTRY]
        code = us["iwa_cleaned"].str.strip()
        other = code == OTHER_IWA
        valid = code.str.fullmatch(IWA_RE.pattern)
        share = to_number(us["share_of_messages"])
        start = us["quarter"].map(parse_date)
        bad_share = valid & ~other & (share.isna() | (share < 0) | (share > 1)).fillna(True)
        calendar = start.map(lambda d: d is not None and d.day == 1 and d.month in (1, 4, 7, 10))
        bad_quarter = valid & ~other & ~bad_share & ~calendar.astype(bool)
        if quality is not None:
            quality.add(TABLE, "openai_other_iwa_bucket", int(other.sum()), "dropped")
            unknown = ~valid & ~other
            quality.add(
                TABLE, "openai_unknown_iwa", int(unknown.sum()), "dropped", code[unknown].tolist()
            )
            quality.add(TABLE, "openai_invalid_share", int(bad_share.sum()), "dropped")
            quality.add(TABLE, "openai_invalid_quarter", int(bad_quarter.sum()), "dropped")
        keep = valid & ~other & ~bad_share & ~bad_quarter
        return pd.DataFrame(
            {
                "quarter_start": start[keep].tolist(),
                "iwa_code": code[keep].tolist(),
                "share": share[keep].astype(float).tolist(),
            }
        )

    def activity_frame(self, paths: Mapping[str, Path], quality: DataQualityReport) -> pd.DataFrame:
        """Return US IWA shares of work-related messages, one row per quarter and IWA."""
        rows = self._iwa_rows(paths[self._signals.file_id], quality)
        records: list[dict[str, Any]] = [
            {
                "vendor": VENDOR,
                "dataset": IWA_DATASET,
                "release": self._signals.version,
                "period_start": r.quarter_start,
                "period_end": quarter_end(r.quarter_start),
                "iwa_code": r.iwa_code,
                "metric": IWA_METRIC,
                "value": r.share,
                "unit": "share",
            }
            for r in rows.itertuples(index=False)
        ]
        _logger.debug("openai activity rows", extra=kv(rows=len(records)))
        return typed_frame(records, USAGE_ACTIVITY_METRICS)

    def occupation_frame(
        self, paths: Mapping[str, Path], quality: DataQualityReport
    ) -> pd.DataFrame:
        """Return no rows: OpenAI publishes no SOC-level usage metrics."""
        return typed_frame((), USAGE_OCCUPATION_METRICS)

    def display_frames(self, paths: Mapping[str, Path]) -> Mapping[str, pd.DataFrame]:
        """Return the tidy tables the static builder needs."""
        signals = paths[self._signals.file_id]
        return {
            "iwa_share_us": self._iwa_rows(signals, None),
            "work_share_month": _work_share(signals),
            "ask_do_express_month": _ask_do_express(signals),
            "country_rank": _country_rank(signals),
            "archetypes": _archetypes(paths[self._jobs.file_id]),
        }


def _month(series: pd.Series) -> pd.Series:
    """Return 'YYYY-MM' labels of 'YYYY-MM-01' strings."""
    return series.str.strip().str.slice(0, 7)


def _work_share(path: Path) -> pd.DataFrame:
    """Return (month, work_share) from the work-related monthly table."""
    raw = read_zip_table(path, WORK_FILE)
    require_columns(raw, WORK_COLUMNS, WORK_FILE)
    work = raw[raw["work_related"].str.strip() == "1"]
    share = to_number(work["share_of_messages"])
    out = pd.DataFrame({"month": _month(work["month"]), "work_share": share})
    return out.dropna().sort_values("month", ignore_index=True)


def _ask_do_express(path: Path) -> pd.DataFrame:
    """Return (month, work_related, asking, doing, expressing) shares."""
    raw = read_zip_table(path, ADE_FILE)
    require_columns(raw, ADE_COLUMNS, ADE_FILE)
    frame = pd.DataFrame(
        {
            "month": _month(raw["month"]),
            "work_related": raw["work_related"].str.strip() == "1",
            "label": raw["ask_do_express"].str.strip(),
            "share": to_number(raw["share_of_messages"]),
        }
    )
    frame = frame[frame["label"].isin(ADE_LABELS)]
    wide = frame.pivot_table(
        index=["month", "work_related"], columns="label", values="share", aggfunc="first"
    ).reset_index()
    wide = wide.dropna(subset=list(ADE_LABELS))
    wide.columns.name = None
    return wide.loc[:, ["month", "work_related", *ADE_LABELS]].sort_values(
        ["month", "work_related"], ignore_index=True
    )


def _country_rank(path: Path) -> pd.DataFrame:
    """Return (quarter, iso2, rank) of per-capita usage ranks."""
    raw = read_zip_table(path, RANK_FILE)
    require_columns(raw, RANK_COLUMNS, RANK_FILE)
    rank = pd.to_numeric(raw["rank"].str.strip(), errors="coerce")
    out = pd.DataFrame(
        {"quarter": raw["quarter"].str.strip(), "iso2": raw["country"].str.strip(), "rank": rank}
    ).dropna()
    out = out[out["iso2"].str.fullmatch(r"[A-Z]{2}")]
    out["rank"] = out["rank"].astype(int)
    return out.sort_values(["quarter", "rank"], ignore_index=True)


def _archetypes(path: Path) -> pd.DataFrame:
    """Return (soc_code, soc_major, archetype, employment) of the 923 detailed occupations."""
    raw = read_zip_table(path, JOBS_FILE)
    require_columns(raw, JOBS_COLUMNS, JOBS_FILE)
    employment = to_number(raw["estimated_2024_employment"])
    major = raw["occupation_code"].map(soc_major)
    out = pd.DataFrame(
        {
            "soc_code": raw["occupation_code"].str.strip().str.slice(0, 7),
            "soc_major": major,
            "archetype": raw["archetype"].str.strip(),
            "employment": employment,
        }
    )
    bad = out["soc_major"].isna() | out["employment"].isna() | (out["archetype"] == "")
    if bad.any():
        _logger.warning(
            "openai archetype rows dropped", extra=kv(rows=int(bad.sum()), file=JOBS_FILE)
        )
    out = out[~bad].copy()
    out["employment"] = out["employment"].astype("int64")
    return out.reset_index(drop=True)
