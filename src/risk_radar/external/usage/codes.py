"""O*NET / SOC code rules, period helpers and typed frame construction shared by usage readers."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

import pandas as pd

from risk_radar.ingestion.schema import CONTENT_HASH, PANDAS_DTYPES, FrameSpec

#: O*NET Generalized Work Activity element id, e.g. 4.A.1.a.1.
GWA_RE = re.compile(r"^4\.A\.\d\.[a-z]\.\d+$")
#: O*NET Intermediate Work Activity id, e.g. 4.A.1.a.1.I04.
IWA_RE = re.compile(r"^4\.A\.\d\.[a-z]\.\d+\.I\d{2}$")
#: O*NET Detailed Work Activity id, e.g. 4.A.1.a.1.I04.D02.
DWA_RE = re.compile(r"^4\.A\.\d\.[a-z]\.\d+\.I\d{2}\.D\d{2}$")
#: Detailed SOC code (optionally with the O*NET '.NN' suffix).
SOC_RE = re.compile(r"^(\d{2})-\d{4}(?:\.\d{2})?$")

#: SOC 2018 major groups (BLS), keyed by the 'NN-0000' code.
SOC_MAJOR_GROUPS: dict[str, str] = {
    "11-0000": "Management Occupations",
    "13-0000": "Business and Financial Operations Occupations",
    "15-0000": "Computer and Mathematical Occupations",
    "17-0000": "Architecture and Engineering Occupations",
    "19-0000": "Life, Physical, and Social Science Occupations",
    "21-0000": "Community and Social Service Occupations",
    "23-0000": "Legal Occupations",
    "25-0000": "Educational Instruction and Library Occupations",
    "27-0000": "Arts, Design, Entertainment, Sports, and Media Occupations",
    "29-0000": "Healthcare Practitioners and Technical Occupations",
    "31-0000": "Healthcare Support Occupations",
    "33-0000": "Protective Service Occupations",
    "35-0000": "Food Preparation and Serving Related Occupations",
    "37-0000": "Building and Grounds Cleaning and Maintenance Occupations",
    "39-0000": "Personal Care and Service Occupations",
    "41-0000": "Sales and Related Occupations",
    "43-0000": "Office and Administrative Support Occupations",
    "45-0000": "Farming, Fishing, and Forestry Occupations",
    "47-0000": "Construction and Extraction Occupations",
    "49-0000": "Installation, Maintenance, and Repair Occupations",
    "51-0000": "Production Occupations",
    "53-0000": "Transportation and Material Moving Occupations",
    "55-0000": "Military Specific Occupations",
}


def gwa_of(iwa_code: str) -> str:
    """Return the GWA element id of an IWA id (the IWA id without its '.Inn' suffix)."""
    return iwa_code.rsplit(".", 1)[0]


def soc_major(code: str) -> str | None:
    """Return the 'NN-0000' major group of a detailed SOC code or a bare 'NN', else None."""
    text = code.strip()
    if re.fullmatch(r"\d{2}", text):
        major = f"{text}-0000"
    else:
        match = SOC_RE.fullmatch(text)
        if match is None:
            return None
        major = f"{match.group(1)}-0000"
    return major if major in SOC_MAJOR_GROUPS else None


def month_end(start: date) -> date:
    """Return the last day of the month that starts on `start`."""
    following = date(start.year + start.month // 12, start.month % 12 + 1, 1)
    return following - timedelta(days=1)


def quarter_end(start: date) -> date:
    """Return the last day of the quarter that starts on `start`."""
    month = start.month + 2
    return month_end(date(start.year, month, 1))


def parse_date(value: str) -> date | None:
    """Parse an ISO 'YYYY-MM-DD' string, or return None."""
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def typed_frame(records: Iterable[Mapping[str, Any]], spec: FrameSpec) -> pd.DataFrame:
    """Build a frame with the spec's payload columns and pandas dtypes (no content_hash)."""
    rows = list(records)
    columns = [c for c in spec.columns if c.name != CONTENT_HASH]
    data: dict[str, Any] = {}
    for column in columns:
        values = [row.get(column.name) for row in rows]
        dtype = PANDAS_DTYPES[column.kind]
        if column.kind in ("date", "datetime"):
            data[column.name] = pd.Series(pd.to_datetime(values), dtype="datetime64[ns]").astype(
                dtype
            )
        else:
            data[column.name] = pd.array(values, dtype=dtype)
    return pd.DataFrame(data, columns=[c.name for c in columns])


def concat_typed(frames: Iterable[pd.DataFrame], spec: FrameSpec) -> pd.DataFrame:
    """Concatenate typed frames of one spec, keeping the spec dtypes when all are empty."""
    parts = [f for f in frames if len(f)]
    if not parts:
        return typed_frame((), spec)
    return pd.concat(parts, ignore_index=True)
