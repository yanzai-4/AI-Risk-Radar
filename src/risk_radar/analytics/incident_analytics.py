"""Incident analytics on pandas frames: trends, organizations, risk distribution, coverage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

from risk_radar.analytics.schema import ANALYTICS_ENTITY_COLUMNS, ANALYTICS_INCIDENT_COLUMNS
from risk_radar.core.errors import DataQualityError, InputValidationError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.enums import EntityRole, Granularity, RiskLabelSource
from risk_radar.domain.models import MAX_YEAR, MIN_YEAR
from risk_radar.domain.risk import MIT_RISK_DOMAINS

_logger = get_logger(__name__)

UNLABELED = "Unlabeled"
NO_SOURCE = "none"
TREND_COLUMNS = ("period", "risk_domain", "label_source", "count")
TOP_ORG_COLUMNS = ("organization_slug", "display_name", "incidents")
DISTRIBUTION_COLUMNS = ("label", "label_source", "count", "share")
COVERAGE_COLUMNS = (
    "year",
    "total",
    "human_labeled",
    "model_labeled",
    "unlabeled",
    "human_coverage",
)
TIMELINE_COLUMNS = ("incident_id", "incident_date", "year", "risk_domain", "label_source", "role")


@dataclass(frozen=True, slots=True)
class TrendResult:
    """Incident counts per period and risk domain, plus partial-period information."""

    frame: pd.DataFrame
    partial_period_end: date | None
    total: int


def _empty(columns: tuple[str, ...]) -> pd.DataFrame:
    """Return an empty frame with the given columns."""
    return pd.DataFrame({c: pd.Series(dtype="object") for c in columns})


def _check_columns(frame: pd.DataFrame, required: tuple[str, ...], name: str) -> None:
    """Raise DataQualityError when a required column is missing."""
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise DataQualityError(f"{name} frame is missing columns", details={"missing": missing})


def _check_years(year_from: int | None, year_to: int | None) -> None:
    """Raise InputValidationError for out-of-range or reversed year bounds."""
    for name, year in (("year_from", year_from), ("year_to", year_to)):
        if year is not None and not MIN_YEAR <= year <= MAX_YEAR:
            raise InputValidationError(f"{name} out of range", details={name: year})
    if year_from is not None and year_to is not None and year_from > year_to:
        raise InputValidationError(
            "year_from must be <= year_to", details={"year_from": year_from, "year_to": year_to}
        )


def _check_domains(domains: tuple[str, ...]) -> None:
    """Raise InputValidationError for unknown MIT risk domains."""
    unknown = [d for d in domains if d not in MIT_RISK_DOMAINS]
    if unknown:
        raise InputValidationError("unknown risk domain", details={"risk_domains": unknown})


def _role(role: EntityRole | str | None) -> EntityRole | None:
    """Coerce a role value or raise InputValidationError."""
    if role is None:
        return None
    try:
        return EntityRole(role)
    except ValueError as exc:
        raise InputValidationError("unknown role", details={"role": str(role)}) from exc


def _granularity(value: Granularity | str) -> Granularity:
    """Coerce a granularity value or raise InputValidationError."""
    try:
        return Granularity(value)
    except ValueError as exc:
        raise InputValidationError(
            "unknown granularity", details={"granularity": str(value)}
        ) from exc


class IncidentAnalytics:
    """Read-only analytics over an incidents frame and an incident-organization frame."""

    def __init__(
        self,
        incidents: pd.DataFrame,
        entities: pd.DataFrame,
        *,
        snapshot_date: date | None,
    ) -> None:
        """Validate the input frames; they are never mutated."""
        _check_columns(incidents, ANALYTICS_INCIDENT_COLUMNS, "incidents")
        _check_columns(entities, ANALYTICS_ENTITY_COLUMNS, "entities")
        self._incidents = incidents
        self._entities = entities
        self._snapshot_date = snapshot_date
        _logger.debug(
            "analytics initialised",
            extra=kv(incidents=len(incidents), entities=len(entities)),
        )

    def trend(
        self,
        *,
        granularity: Granularity | str,
        year_from: int | None = None,
        year_to: int | None = None,
        risk_domains: tuple[str, ...] = (),
        include_predicted: bool = False,
    ) -> TrendResult:
        """Count incidents per period, risk domain and label source."""
        gran = _granularity(granularity)
        _check_years(year_from, year_to)
        _check_domains(tuple(risk_domains))
        df = self._labelled(include_predicted)
        df = df[df["year"].notna()]
        if gran is Granularity.MONTH:
            df = df[df["month"].notna()]
        df = self._year_filter(df, year_from, year_to)
        if risk_domains:
            df = df[df["risk_domain"].isin(list(risk_domains))]
        if df.empty:
            frame = _empty(TREND_COLUMNS)
        else:
            years = df["year"].astype("int64").astype(str).str.zfill(4)
            if gran is Granularity.MONTH:
                months = df["month"].astype("int64").astype(str).str.zfill(2)
                period = years + "-" + months
            else:
                period = years
            frame = (
                df.assign(period=period.to_numpy())
                .groupby(["period", "risk_domain", "label_source"], as_index=False)
                .size()
                .rename(columns={"size": "count"})
                .sort_values(["period", "risk_domain", "label_source"], ignore_index=True)
            )
            frame["count"] = frame["count"].astype("int64")
        partial = self._partial_end(df, year_from, year_to)
        return TrendResult(frame=frame, partial_period_end=partial, total=int(frame["count"].sum()))

    def top_organizations(
        self,
        *,
        role: EntityRole | str | None = None,
        n: int = 10,
        year_from: int | None = None,
        year_to: int | None = None,
        risk_domain: str | None = None,
    ) -> pd.DataFrame:
        """Return the organizations with the most distinct incidents."""
        if not 1 <= n <= 100:
            raise InputValidationError("n must be within 1..100", details={"n": n})
        role_value = _role(role)
        _check_years(year_from, year_to)
        if risk_domain is not None:
            _check_domains((risk_domain,))
        incidents = self._year_filter(self._incidents, year_from, year_to)
        if risk_domain is not None:
            incidents = incidents[incidents["mit_risk_domain"] == risk_domain]
        ents = self._entities
        if role_value is not None:
            ents = ents[ents["role"] == role_value.value]
        ents = ents[ents["incident_id"].isin(incidents["incident_id"])]
        if ents.empty:
            return _empty(TOP_ORG_COLUMNS)
        names = (
            ents.sort_values(["organization_slug", "display_name"])
            .drop_duplicates("organization_slug")
            .set_index("organization_slug")["display_name"]
        )
        counts = ents.groupby("organization_slug")["incident_id"].nunique()
        out = pd.DataFrame(
            {
                "organization_slug": counts.index.astype(str),
                "display_name": names.reindex(counts.index).to_numpy(),
                "incidents": counts.to_numpy().astype("int64"),
            }
        )
        out = out.sort_values(
            ["incidents", "organization_slug"], ascending=[False, True], ignore_index=True
        )
        return out.head(n).reset_index(drop=True)

    def risk_distribution(
        self,
        *,
        level: Literal["domain", "subdomain"] = "domain",
        year_from: int | None = None,
        year_to: int | None = None,
        include_predicted: bool = False,
    ) -> pd.DataFrame:
        """Return label counts and shares over labelled incidents."""
        if level not in ("domain", "subdomain"):
            raise InputValidationError(
                "level must be 'domain' or 'subdomain'", details={"level": level}
            )
        _check_years(year_from, year_to)
        if level == "domain":
            df = self._year_filter(self._labelled(include_predicted), year_from, year_to)
            df = df[df["label_source"] != NO_SOURCE]
            labels = df["risk_domain"]
            sources = df["label_source"]
        else:
            df = self._year_filter(self._incidents, year_from, year_to)
            df = df[df["mit_risk_subdomain"].notna()]
            labels = df["mit_risk_subdomain"]
            sources = pd.Series(RiskLabelSource.HUMAN.value, index=df.index)
        if df.empty:
            return _empty(DISTRIBUTION_COLUMNS)
        out = (
            pd.DataFrame({"label": labels.astype(str), "label_source": sources.astype(str)})
            .groupby(["label", "label_source"], as_index=False)
            .size()
            .rename(columns={"size": "count"})
        )
        out["count"] = out["count"].astype("int64")
        out["share"] = out["count"] / float(len(df))
        return out.sort_values(
            ["count", "label", "label_source"], ascending=[False, True, True], ignore_index=True
        )

    def label_coverage(self) -> pd.DataFrame:
        """Return per-year totals of human-labelled, model-labelled and unlabelled incidents."""
        df = self._incidents[self._incidents["year"].notna()]
        if df.empty:
            return _empty(COVERAGE_COLUMNS)
        human = df["mit_risk_domain"].notna()
        model = ~human & df["predicted_domain"].notna()
        flags = pd.DataFrame(
            {
                "year": df["year"].astype("int64").to_numpy(),
                "total": 1,
                "human_labeled": human.to_numpy().astype("int64"),
                "model_labeled": model.to_numpy().astype("int64"),
                "unlabeled": (~human & ~model).to_numpy().astype("int64"),
            }
        )
        out = flags.groupby("year", as_index=False).sum().sort_values("year", ignore_index=True)
        out["human_coverage"] = out["human_labeled"] / out["total"]
        return out[list(COVERAGE_COLUMNS)]

    def organization_timeline(self, slug: str) -> pd.DataFrame:
        """Return the incidents of one organization (all roles) sorted by date."""
        if not slug or not slug.strip():
            raise InputValidationError("organization slug must not be blank")
        ents = self._entities[self._entities["organization_slug"] == slug.strip()]
        if ents.empty:
            return _empty(TIMELINE_COLUMNS)
        labelled = self._labelled(include_predicted=True)
        merged = ents[["incident_id", "role"]].merge(
            labelled[["incident_id", "incident_date", "year", "risk_domain", "label_source"]],
            on="incident_id",
            how="inner",
        )
        if merged.empty:
            return _empty(TIMELINE_COLUMNS)
        merged = merged.sort_values(
            ["incident_date", "incident_id", "role"], na_position="last", ignore_index=True
        )
        return merged[list(TIMELINE_COLUMNS)]

    def _labelled(self, include_predicted: bool) -> pd.DataFrame:
        """Return incidents with effective risk_domain and label_source (human wins)."""
        inc = self._incidents
        human = inc["mit_risk_domain"].notna()
        domain = inc["mit_risk_domain"].astype("object").where(human, None)
        source = pd.Series(NO_SOURCE, index=inc.index, dtype="object").mask(
            human, RiskLabelSource.HUMAN.value
        )
        if include_predicted:
            use_model = ~human & inc["predicted_domain"].notna()
            domain = domain.mask(use_model, inc["predicted_domain"].astype("object"))
            source = source.mask(use_model, RiskLabelSource.MODEL.value)
        domain = domain.where(domain.notna(), UNLABELED)
        return inc.assign(risk_domain=domain.astype(str), label_source=source.astype(str))

    @staticmethod
    def _year_filter(df: pd.DataFrame, year_from: int | None, year_to: int | None) -> pd.DataFrame:
        """Keep rows within the inclusive year bounds (NA years dropped when a bound is set)."""
        if year_from is None and year_to is None:
            return df
        mask = df["year"].notna()
        if year_from is not None:
            mask &= df["year"] >= year_from
        if year_to is not None:
            mask &= df["year"] <= year_to
        return df[mask.fillna(False).astype(bool)]

    def _partial_end(
        self, df: pd.DataFrame, year_from: int | None, year_to: int | None
    ) -> date | None:
        """Return the snapshot date when its period lies inside the result's year range."""
        snap = self._snapshot_date
        if snap is None:
            return None
        years = df["year"].dropna().astype("int64")
        lo = year_from if year_from is not None else (int(years.min()) if len(years) else None)
        hi = year_to if year_to is not None else (int(years.max()) if len(years) else None)
        if lo is None or hi is None:
            return None
        return snap if lo <= snap.year <= hi else None
