"""Reads Damien Charlotin's AI Hallucination Cases CSV into a tidy frame (never Details)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from risk_radar.core.errors import DataQualityError
from risk_radar.core.logging import get_logger, kv
from risk_radar.ingestion.schema import DataQualityReport

_logger = get_logger(__name__)

TABLE = "legal_ai_cases"
#: Source column -> output column (the only columns read; `Details` is never loaded).
SOURCE_COLUMNS: dict[str, str] = {
    "case_id": "case_id",
    "Case Name": "case_name",
    "Court": "court",
    "State(s)": "states",
    "Date": "decision_date",
    "Party(ies)": "parties",
    "AI Tool": "ai_tool",
    "Hallucination Items": "categories",
    "Outcome": "outcome",
    "Monetary Penalty": "monetary_penalty",
    "Legal Field Primary": "legal_field",
}
COLUMNS: tuple[str, ...] = (
    "case_id",
    "case_name",
    "court",
    "states",
    "decision_date",
    "parties",
    "ai_tool",
    "categories",
    "outcome",
    "monetary_penalty",
    "legal_field",
)
PARTY_REPAIRS: dict[str, str] = {"Governement Lawyer": "Government Lawyer"}
CATEGORY_MAX = 64
ACTIONS: dict[str, Literal["repaired", "dropped", "kept"]] = {
    "invalid_case_id": "dropped",
    "missing_case_name": "dropped",
    "invalid_decision_date": "dropped",
    "duplicate_case_id": "dropped",
    "unparsed_item": "dropped",
    "party_typo": "repaired",
    "ai_tool_case": "repaired",
}
_READ_ERRORS = (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError)


def _text(value: str) -> str | None:
    """Collapse whitespace; blank becomes None."""
    return " ".join(value.split()) or None


def _split(value: str) -> tuple[str, ...]:
    """Split a ';'-separated list, dropping blanks and repeats (order kept)."""
    parts = (" ".join(p.split()) for p in value.split(";"))
    return tuple(dict.fromkeys(p for p in parts if p))


def item_categories(value: str, issues: dict[str, list[str]], case_id: int) -> tuple[str, ...]:
    """Return the distinct 'Kind: Subject' categories of the '||'-joined hallucination items."""
    found: list[str] = []
    for item in value.split("||"):
        text = item.strip()
        if not text:
            continue
        head = " ".join(text.split(" | ", 1)[0].split())
        if ":" in head and len(head) <= CATEGORY_MAX:
            found.append(head)
        else:
            issues["unparsed_item"].append(f"{case_id}: {head[:60]}")
    return tuple(dict.fromkeys(found))


def _read(path: Path) -> pd.DataFrame:
    """Read the needed columns as strings, failing on missing columns."""
    try:
        header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
        missing = [c for c in SOURCE_COLUMNS if c not in header.columns]
        if missing:
            raise DataQualityError(
                "Charlotin file is missing columns", details={"path": str(path), "missing": missing}
            )
        frame = pd.read_csv(
            path,
            dtype=str,
            usecols=list(SOURCE_COLUMNS),
            encoding="utf-8-sig",
            keep_default_na=False,
        )
    except _READ_ERRORS as exc:
        raise DataQualityError("Charlotin file unreadable", details={"path": str(path)}) from exc
    return frame.loc[:, list(SOURCE_COLUMNS)]


def _decision_date(text: str) -> date | None:
    """Parse YYYY-MM-DD or return None."""
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _case(values: dict[str, str], case_id: int, issues: dict[str, list[str]]) -> dict[str, Any]:
    """Convert one valid row into an output record, counting repairs."""
    parties = []
    for party in _split(values["Party(ies)"]):
        fixed = PARTY_REPAIRS.get(party, party)
        if fixed != party:
            issues["party_typo"].append(f"{case_id}: {party}")
        parties.append(fixed)
    tool = _text(values["AI Tool"])
    if tool is not None and tool.islower():
        issues["ai_tool_case"].append(f"{case_id}: {tool}")
        tool = tool[0].upper() + tool[1:]
    return {
        "case_id": case_id,
        "case_name": _text(values["Case Name"]),
        "court": _text(values["Court"]),
        "states": _split(values["State(s)"]),
        "decision_date": _decision_date(values["Date"]),
        "parties": tuple(dict.fromkeys(parties)),
        "ai_tool": tool,
        "categories": item_categories(values["Hallucination Items"], issues, case_id),
        "outcome": _text(values["Outcome"]),
        "monetary_penalty": _text(values["Monetary Penalty"]),
        "legal_field": _text(values["Legal Field Primary"]),
    }


def _frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Return the typed, sorted output frame."""

    def column(name: str) -> list[Any]:
        """Return one column of the records."""
        return [r[name] for r in records]

    frame = pd.DataFrame(
        {
            "case_id": pd.array(column("case_id"), dtype="Int64"),
            "case_name": pd.array(column("case_name"), dtype="string"),
            "court": pd.array(column("court"), dtype="string"),
            "states": pd.Series(column("states"), dtype="object"),
            "decision_date": pd.to_datetime(column("decision_date")).astype("datetime64[s]"),
            "parties": pd.Series(column("parties"), dtype="object"),
            "ai_tool": pd.array(column("ai_tool"), dtype="string"),
            "categories": pd.Series(column("categories"), dtype="object"),
            "outcome": pd.array(column("outcome"), dtype="string"),
            "monetary_penalty": pd.array(column("monetary_penalty"), dtype="string"),
            "legal_field": pd.array(column("legal_field"), dtype="string"),
        }
    )
    return frame.sort_values(["decision_date", "case_id"], kind="stable").reset_index(drop=True)


def read_cases(path: Path) -> tuple[pd.DataFrame, DataQualityReport]:
    """Return one row per valid case (see COLUMNS) and the data-quality report of the read."""
    raw = _read(path)
    quality = DataQualityReport()
    quality.raw_rows[TABLE] = len(raw)
    issues: dict[str, list[str]] = defaultdict(list)
    seen: set[int] = set()
    records: list[dict[str, Any]] = []
    for row in raw.itertuples(index=False, name=None):
        values = dict(zip(SOURCE_COLUMNS, (str(v) for v in row), strict=True))
        raw_id = values["case_id"].strip()
        if not raw_id.isdigit():
            issues["invalid_case_id"].append(raw_id[:40])
            continue
        case_id = int(raw_id)
        if _text(values["Case Name"]) is None:
            issues["missing_case_name"].append(str(case_id))
            continue
        if _decision_date(values["Date"]) is None:
            issues["invalid_decision_date"].append(f"{case_id}: {values['Date']}")
            continue
        if case_id in seen:
            issues["duplicate_case_id"].append(str(case_id))
            continue
        seen.add(case_id)
        records.append(_case(values, case_id, issues))
    for rule, examples in issues.items():
        quality.add(TABLE, rule, len(examples), ACTIONS[rule], examples)
    frame = _frame(records)
    quality.clean_rows[TABLE] = len(frame)
    if quality.issues:
        _logger.warning(
            "charlotin rows repaired or dropped",
            extra=kv(issues=[(i.table, i.rule, i.count, i.action) for i in quality.issues]),
        )
    _logger.info("charlotin cases read", extra=kv(rows=len(frame), raw=len(raw)))
    return frame, quality
