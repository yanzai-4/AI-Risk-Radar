"""Tests for domain filters and MIT risk-label helpers."""

from __future__ import annotations

import pytest

from risk_radar.core.errors import InputValidationError
from risk_radar.domain.models import SearchFilters
from risk_radar.domain.risk import (
    MIT_RISK_DOMAINS,
    normalize_risk_domain,
    risk_domain_of_subdomain,
)


def test_filters_accept_valid_ranges() -> None:
    """A normal filter validates and returns itself."""
    filters = SearchFilters(year_from=2020, year_to=2024, risk_domains=(MIT_RISK_DOMAINS[0],))
    assert filters.validate() is filters


def test_filters_reject_reversed_years() -> None:
    """year_from > year_to is invalid input."""
    with pytest.raises(InputValidationError, match="year_from"):
        SearchFilters(year_from=2025, year_to=2020).validate()


def test_filters_reject_unknown_domain() -> None:
    """Unknown risk domains are rejected."""
    with pytest.raises(InputValidationError, match="unknown risk domain"):
        SearchFilters(risk_domains=("8. Aliens",)).validate()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("4. Malicious Actors & Misuse", "4. Malicious Actors & Misuse"),
        ("4", "4. Malicious Actors & Misuse"),
        ("  ", None),
        (None, None),
        ("9. Unknown", None),
    ],
)
def test_normalize_risk_domain(raw: str | None, expected: str | None) -> None:
    """Raw labels and bare numbers map to canonical domain labels."""
    assert normalize_risk_domain(raw) == expected


def test_subdomain_maps_to_parent_domain() -> None:
    """'4.3. Fraud ...' belongs to domain 4."""
    assert risk_domain_of_subdomain("4.3. Fraud, scams, and targeted manipulation") == (
        "4. Malicious Actors & Misuse"
    )
