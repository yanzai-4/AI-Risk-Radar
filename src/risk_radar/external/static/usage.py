"""Aggregations of the vendor display frames into the `data` part of the usage labs files."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from datetime import date
from typing import Any

import pandas as pd

from risk_radar.core.logging import get_logger, kv
from risk_radar.external.usage import microsoft as ms
from risk_radar.external.usage import openai as oai
from risk_radar.external.usage.codes import SOC_MAJOR_GROUPS, gwa_of, quarter_end

_logger = get_logger(__name__)

Frames = Mapping[str, pd.DataFrame]
#: Number of rows in the "top" occupation lists.
TOP_N = 20


def _iso(value: Any) -> str:
    """Return an ISO date string of a date or timestamp."""
    return value.isoformat() if isinstance(value, date) else pd.Timestamp(value).date().isoformat()


def _shares(values: Mapping[str, float]) -> dict[str, float]:
    """Return positive values divided by their sum (so they sum to 1), keyed as given."""
    positive = {k: float(v) for k, v in values.items() if pd.notna(v) and v > 0}
    total = sum(positive.values())
    return {k: v / total for k, v in sorted(positive.items())} if total > 0 else {}


def _by_gwa(codes: pd.Series, values: pd.Series, known: set[str]) -> dict[str, float]:
    """Sum IWA values per GWA; IWAs of unknown GWAs are dropped with a WARNING."""
    totals: dict[str, float] = defaultdict(float)
    unknown = 0
    for code, value in zip(codes, values, strict=True):
        gwa = gwa_of(code)
        if gwa not in known:
            unknown += 1
            continue
        if pd.notna(value):
            totals[gwa] += float(value)
    if unknown:
        _logger.warning("iwa rows with unknown gwa dropped", extra=kv(rows=unknown))
    return dict(totals)


def activities_data(
    gwas: pd.DataFrame,
    openai: Frames,
    microsoft: Frames,
    anthropic: Frames,
    *,
    openai_release: str,
    microsoft_release: str,
) -> dict[str, Any]:
    """Return GWA usage shares per vendor series (each series' values sum to 1)."""
    known = set(gwas["code"])
    series: list[dict[str, Any]] = []
    iwa = openai["iwa_share_us"]
    for start, block in iwa.groupby("quarter_start", sort=True):
        series.append(
            {
                "vendor": "openai",
                "dataset": oai.IWA_DATASET,
                "release": openai_release,
                "period_start": _iso(start),
                "period_end": _iso(quarter_end(start)),
                "values": _shares(_by_gwa(block["iwa_code"], block["share"], known)),
            }
        )
    metrics = microsoft["iwa_metrics"]
    series.append(
        {
            "vendor": "microsoft",
            "dataset": ms.DATASET,
            "release": microsoft_release,
            "period_start": _iso(ms.PERIOD_START),
            "period_end": _iso(ms.PERIOD_END),
            "values": _shares(_by_gwa(metrics["iwa_code"], metrics["share_user"], known)),
        }
    )
    pct = anthropic["gwa_pct"]
    pct = pct[pct["gwa_code"].isin(known)]
    for (dataset, release, start, end), block in pct.groupby(
        ["dataset", "release", "period_start", "period_end"], sort=True
    ):
        series.append(
            {
                "vendor": "anthropic",
                "dataset": dataset,
                "release": release,
                "period_start": _iso(start),
                "period_end": _iso(end),
                "values": _shares(dict(zip(block["gwa_code"], block["pct"], strict=True))),
            }
        )
    series = [s for s in series if s["values"]]
    series.sort(key=lambda s: (s["vendor"], s["dataset"], s["period_start"]))
    return {
        "gwa": [{"code": c, "title": t} for c, t in zip(gwas["code"], gwas["title"], strict=True)],
        "series": series,
    }


def automation_data(
    gwas: pd.DataFrame, anthropic: Frames, openai: Frames, google: Frames, microsoft: Frames
) -> dict[str, Any]:
    """Return automation / augmentation shares, ask-do-express, full automation and GWA quality."""
    head = anthropic["headline"]
    head = head[head["automation_pct"].notna() & head["augmentation_pct"].notna()]
    anthropic_rows = [
        {
            "release": r.release,
            "source": r.dataset,
            "period_start": _iso(r.period_start),
            "period_end": _iso(r.period_end),
            "automation_pct": r.automation_pct,
            "augmentation_pct": r.augmentation_pct,
        }
        for r in head.sort_values(["period_start", "dataset"]).itertuples(index=False)
    ]
    ade = [
        {
            "month": r.month,
            "work_related": bool(r.work_related),
            "asking": r.asking,
            "doing": r.doing,
            "expressing": r.expressing,
        }
        for r in openai["ask_do_express_month"].itertuples(index=False)
    ]
    major = google["occupations_major"].dropna(subset=["full_automation_pct"])
    google_rows = [
        {
            "soc_major": r.soc_code,
            "title": SOC_MAJOR_GROUPS[r.soc_code],
            "full_automation_pct": r.full_automation_pct,
            "non_routine_cognitive_pct": r.non_routine_cognitive_pct,
        }
        for r in major.sort_values("soc_code").itertuples(index=False)
    ]
    return {
        "anthropic": anthropic_rows,
        "openai_ask_do_express": ade,
        "google_full_automation": google_rows,
        "microsoft_gwa": _microsoft_gwa(microsoft["iwa_metrics"], set(gwas["code"])),
    }


def _microsoft_gwa(metrics: pd.DataFrame, known: set[str]) -> list[dict[str, Any]]:
    """Return share_user-weighted means of completion and impact scope per GWA."""
    frame = metrics.assign(gwa=metrics["iwa_code"].map(gwa_of))
    frame = frame[frame["gwa"].isin(known) & (frame["share_user"] > 0)]
    rows: list[dict[str, Any]] = []
    for gwa, block in frame.groupby("gwa", sort=True):
        row: dict[str, Any] = {"gwa_code": gwa}
        for column in ("completion_user", "impact_scope_user"):
            usable = block[block[column].notna()]
            weight = float(usable["share_user"].sum())
            row[column] = (
                float((usable[column] * usable["share_user"]).sum()) / weight
                if weight > 0
                else None
            )
        if row["completion_user"] is not None and row["impact_scope_user"] is not None:
            rows.append(row)
    return rows


def work_share_data(openai: Frames, anthropic: Frames, google: Frames) -> dict[str, Any]:
    """Return work shares over time (OpenAI monthly, Anthropic per release) and Google's median."""
    head = anthropic["headline"]
    head = head[(head["dataset"] == "claude_ai") & head["work_pct"].notna()]
    work = google["geography"]["work_share_pct"].dropna()
    return {
        "openai": [
            {"month": r.month, "work_share": r.work_share}
            for r in openai["work_share_month"].itertuples(index=False)
        ],
        "anthropic": [
            {
                "release": r.release,
                "period_start": _iso(r.period_start),
                "period_end": _iso(r.period_end),
                "work_pct": r.work_pct,
                "personal_pct": r.personal_pct,
                "coursework_pct": r.coursework_pct,
            }
            for r in head.sort_values("period_start").itertuples(index=False)
        ],
        "google": {
            "countries_reporting": len(work),
            "median_work_share_pct": float(work.median()) if len(work) else None,
        },
    }


def _newest(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return only the rows of the newest value of `column` (empty frame stays empty)."""
    if frame.empty:
        return frame
    return frame[frame[column] == frame[column].max()]


def geography_data(
    microsoft: Frames, google: Frames, anthropic: Frames, openai: Frames
) -> dict[str, Any]:
    """Return one row per country (alpha-2) joining the four vendors' country data."""
    diffusion = microsoft["diffusion"]
    periods = diffusion.drop_duplicates("period").sort_values("period_order")["period"].tolist()
    ms_values: dict[str, dict[str, float]] = defaultdict(dict)
    names: dict[str, str] = {}
    for r in diffusion.itertuples(index=False):
        ms_values[r.iso2][r.period] = r.pct
        names.setdefault(r.iso2, r.name)
    google_rows: dict[str, dict[str, Any]] = {}
    for r in google["geography"].itertuples(index=False):
        names[r.iso2] = r.name
        google_rows[r.iso2] = {
            "work_share_pct": r.work_share_pct,
            "intensity_quintile": r.intensity_quintile,
            "top_languages": r.top_languages,
            "top_occupations": r.top_occupations,
        }
    index = _newest(anthropic["country_index"], "period_start")
    latest_index = {r.iso2: r.index for r in index.itertuples(index=False)}
    ranks = openai["country_rank"].sort_values("quarter")
    latest_rank = {
        r.iso2: {"quarter": r.quarter, "rank": r.rank} for r in ranks.itertuples(index=False)
    }
    codes = sorted(set(ms_values) | set(google_rows) | set(latest_index) | set(latest_rank))
    countries = [
        {
            "iso2": code,
            "name": names.get(code, code),
            "ms_diffusion": ms_values.get(code),
            "google": google_rows.get(code),
            "anthropic_usage_index": latest_index.get(code),
            "openai_rank": latest_rank.get(code),
        }
        for code in codes
    ]
    return {"countries": countries, "ms_periods": periods}


def occupations_data(
    google: Frames, anthropic: Frames, microsoft: Frames, openai: Frames
) -> dict[str, Any]:
    """Return SOC major groups side by side plus Google broad, Microsoft and OpenAI top lists."""
    google_major = {
        r.soc_code: r.non_negligible_pct
        for r in google["occupations_major"].itertuples(index=False)
    }
    soc = anthropic["soc_major_pct"]
    soc = _newest(soc[soc["dataset"] == "claude_ai"], "period_start")
    anthropic_pct = {r.soc_major: r.pct for r in soc.itertuples(index=False)}
    scores = microsoft["soc_applicability"]
    ms_mean = scores.groupby("soc_major")["score"].mean().to_dict()
    jobs = openai["archetypes"]
    by_major: dict[str, dict[str, int]] = defaultdict(dict)
    for (major, archetype), employment in (
        jobs.groupby(["soc_major", "archetype"])["employment"].sum().items()
    ):
        by_major[major][archetype] = int(employment)
    majors = []
    for code, title in SOC_MAJOR_GROUPS.items():
        row = {
            "code": code,
            "title": title,
            "google_non_negligible_pct": google_major.get(code),
            "anthropic_pct": anthropic_pct.get(code),
            "ms_applicability": ms_mean.get(code),
            "openai_archetype_employment": by_major.get(code, {}),
        }
        if any(v not in (None, {}) for k, v in row.items() if k not in ("code", "title")):
            majors.append(row)
    broad = google["occupations_broad"].dropna(subset=["share_pct"])
    broad = broad.sort_values(["share_pct", "soc_code"], ascending=[False, True]).head(TOP_N)
    top = scores.sort_values(["score", "soc_code"], ascending=[False, True]).head(TOP_N)
    totals = jobs.groupby("archetype")["employment"].sum().sort_values(ascending=False)
    total = int(totals.sum())
    return {
        "soc_major": majors,
        "google_broad_top": [
            {"soc_code": r.soc_code, "soc_major": r.soc_major, "share_pct": r.share_pct}
            for r in broad.itertuples(index=False)
        ],
        "ms_top": [
            {"soc_code": r.soc_code, "title": r.title, "score": r.score}
            for r in top.itertuples(index=False)
        ],
        "openai_archetypes": [
            {"archetype": a, "employment": int(e), "share": int(e) / total if total else 0.0}
            for a, e in totals.items()
        ],
    }
