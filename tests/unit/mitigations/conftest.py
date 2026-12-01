"""Mitigation test fixtures: the mini workbook and in-memory sheet builders."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from risk_radar.mitigations.reader import DOCUMENT_COLUMNS, REQUIRED_COLUMNS

MINI = Path(__file__).resolve().parents[2] / "fixtures" / "mit_mini" / "mitigations_mini.xlsx"


def raw_row(mitigation_id: str, **overrides: Any) -> dict[str, Any]:
    """Return one valid workbook row (domain 2, Developer) with overrides."""
    row: dict[str, Any] = dict.fromkeys(REQUIRED_COLUMNS)
    row.update(
        {
            "Mitigation ID": mitigation_id,
            "Name": f"Name {mitigation_id}",
            "Definition": f"Definition {mitigation_id}.",
            "Source ID": "Doc2025",
            "Mitigation Domain": "Security & Access Control",
            "Mitigation Function": "Implement",
            "Implementing AI Actor": "Developer",
            "AI Lifecycle Stage": "Deploy",
            "AI Risk Domain code": "2",
            "AI Risk Domain": "Privacy & Security",
            "AI Risk Subdomain": "Compromise of Privacy",
            "NIST AI RMF Function": "Manage",
            "AI Risk: classified by": "Human reviewer",
        }
    )
    row.update(overrides)
    return row


def documents(*rows: dict[str, Any]) -> pd.DataFrame:
    """Return a Documents sheet (default: one document with URL) as strings."""
    data = rows or (
        {
            "Source ID": "Doc2025",
            "Reference": "Doe et al. (2025).",
            "DOI": "10.1/x",
            "URL": "https://example.test/doc",
        },
    )
    return pd.DataFrame(list(data), columns=list(DOCUMENT_COLUMNS), dtype="object")


@pytest.fixture
def mini_workbook() -> Path:
    """Return the path of the committed mini workbook."""
    return MINI


@pytest.fixture
def make_row() -> Any:
    """Return the `raw_row` builder."""
    return raw_row


@pytest.fixture
def make_documents() -> Any:
    """Return the `documents` builder."""
    return documents
