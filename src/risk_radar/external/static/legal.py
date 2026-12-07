"""Aggregation of court decisions on AI hallucinations into the legal labs file."""

from __future__ import annotations

from collections import Counter
from typing import Any

import pandas as pd

from risk_radar.core.errors import DataQualityError

#: Outcome labels kept by name; the rest are counted as "Other".
TOP_OUTCOMES = 12
OTHER = "Other"
NOT_STATED = "Not stated"


def _outcome_tokens(outcome: Any) -> list[str]:
    """Split an outcome cell on ';' into trimmed, whitespace-collapsed labels."""
    if outcome is None or outcome is pd.NA or (isinstance(outcome, float) and pd.isna(outcome)):
        return [NOT_STATED]
    tokens = [" ".join(t.split()) for t in str(outcome).split(";")]
    tokens = [t for t in tokens if t]
    return tokens or [NOT_STATED]


def _outcomes(cases: pd.DataFrame) -> dict[str, int]:
    """Count outcome labels case-insensitively; keep the most common spelling and top labels."""
    counts: Counter[str] = Counter()
    spellings: dict[str, Counter[str]] = {}
    for outcome in cases["outcome"]:
        for token in _outcome_tokens(outcome):
            key = token.casefold()
            counts[key] += 1
            spellings.setdefault(key, Counter())[token] += 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    out: dict[str, int] = {}
    other = 0
    for index, (key, count) in enumerate(ranked):
        if index < TOP_OUTCOMES:
            label = sorted(spellings[key].items(), key=lambda item: (-item[1], item[0]))[0][0]
            out[label] = count
        else:
            other += count
    if other:
        out[OTHER] = out.get(OTHER, 0) + other
    return out


def legal_data(cases: pd.DataFrame) -> dict[str, Any]:
    """Return monthly decision counts by party and category, outcome counts and the last date."""
    dated = cases[cases["decision_date"].notna()]
    if not len(dated):
        raise DataQualityError("no dated court decisions", details={"rows": len(cases)})
    months: dict[str, dict[str, Any]] = {}
    for row in dated.itertuples(index=False):
        month = row.decision_date.strftime("%Y-%m")
        entry = months.setdefault(
            month, {"month": month, "total": 0, "by_party": Counter(), "by_category": Counter()}
        )
        entry["total"] += 1
        entry["by_party"].update(set(row.parties))
        entry["by_category"].update(set(row.categories))
    ordered = [
        {**entry, "by_party": dict(entry["by_party"]), "by_category": dict(entry["by_category"])}
        for _, entry in sorted(months.items())
    ]
    last = pd.Timestamp(max(dated["decision_date"])).date()
    return {
        "months": ordered,
        "outcomes": _outcomes(cases),
        "last_decision_date": last.isoformat(),
    }
