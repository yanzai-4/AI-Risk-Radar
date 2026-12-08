"""Aggregation of court decisions on AI hallucinations into the legal labs file."""

from __future__ import annotations

from collections import Counter
from typing import Any

import pandas as pd

from risk_radar.core.errors import DataQualityError


def legal_data(cases: pd.DataFrame) -> dict[str, Any]:
    """Return monthly decision counts and the last decision date."""
    dated = cases[cases["decision_date"].notna()]
    if not len(dated):
        raise DataQualityError("no dated court decisions", details={"rows": len(cases)})
    totals = Counter(pd.Timestamp(d).strftime("%Y-%m") for d in dated["decision_date"])
    last = pd.Timestamp(max(dated["decision_date"])).date()
    return {
        "months": [{"month": m, "total": n} for m, n in sorted(totals.items())],
        "last_decision_date": last.isoformat(),
    }
