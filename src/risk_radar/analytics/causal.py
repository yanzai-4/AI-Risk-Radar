"""Causal trends: per-period counts of human MIT causal labels of active incidents."""

from __future__ import annotations

from datetime import date

import pandas as pd

from risk_radar.analytics.incident_analytics import TrendResult
from risk_radar.core.errors import DataQualityError, InputValidationError
from risk_radar.domain.enums import Granularity
from risk_radar.domain.external import CAUSAL_DIMENSIONS

#: Input frame: one row per active canonical incident (produced by IncidentExtrasRepository).
#: dtypes: incident_id int64, year Int64, month Int64, entity / intent / timing string (NA = no
#: human label; values canonical, see external.incident_extras.taxonomy).
CAUSAL_FRAME_COLUMNS: tuple[str, ...] = (
    "incident_id",
    "year",
    "month",
    "entity",
    "intent",
    "timing",
)
#: Output columns of `causal_trend`.
CAUSAL_TREND_COLUMNS: tuple[str, ...] = ("period", "value", "incidents")


def check_causal_dimension(dimension: str) -> None:
    """Raise InputValidationError unless `dimension` is one of CAUSAL_DIMENSIONS."""
    if dimension not in CAUSAL_DIMENSIONS:
        raise InputValidationError(
            "unknown causal dimension",
            details={"dimension": dimension, "allowed": list(CAUSAL_DIMENSIONS)},
        )


def _granularity(value: Granularity | str) -> Granularity:
    """Coerce a granularity value or raise InputValidationError."""
    try:
        return Granularity(value)
    except ValueError as exc:
        raise InputValidationError(
            "unknown granularity", details={"granularity": str(value)}
        ) from exc


def _partial_end(years: pd.Series, snapshot_date: date | None) -> date | None:
    """Return the snapshot date when its year lies within the years present."""
    if snapshot_date is None or years.empty:
        return None
    lo, hi = int(years.min()), int(years.max())
    return snapshot_date if lo <= snapshot_date.year <= hi else None


def causal_trend(
    frame: pd.DataFrame,
    dimension: str,
    *,
    granularity: Granularity | str,
    snapshot_date: date | None,
) -> TrendResult:
    """Count incidents per period and causal label value of one dimension (input never mutated)."""
    check_causal_dimension(dimension)
    gran = _granularity(granularity)
    missing = [c for c in CAUSAL_FRAME_COLUMNS if c not in frame.columns]
    if missing:
        raise DataQualityError("causal frame is missing columns", details={"missing": missing})
    df = frame[frame[dimension].notna() & frame["year"].notna()]
    if gran is Granularity.MONTH:
        df = df[df["month"].notna()]
    if df.empty:
        empty = pd.DataFrame({c: pd.Series(dtype="object") for c in CAUSAL_TREND_COLUMNS})
        return TrendResult(frame=empty, partial_period_end=None, total=0)
    period = df["year"].astype("int64").astype(str).str.zfill(4)
    if gran is Granularity.MONTH:
        period = period + "-" + df["month"].astype("int64").astype(str).str.zfill(2)
    out = (
        pd.DataFrame({"period": period.to_numpy(), "value": df[dimension].astype(str).to_numpy()})
        .groupby(["period", "value"], as_index=False)
        .size()
        .rename(columns={"size": "incidents"})
        .sort_values(["period", "value"], ignore_index=True)
    )
    out["incidents"] = out["incidents"].astype("int64")
    return TrendResult(
        frame=out,
        partial_period_end=_partial_end(df["year"].astype("int64"), snapshot_date),
        total=int(out["incidents"].sum()),
    )
