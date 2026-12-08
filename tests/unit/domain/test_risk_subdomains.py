"""MIT subdomain constants and normalisation."""

from __future__ import annotations

import pytest

from risk_radar.domain.risk import (
    MIT_RISK_DOMAINS,
    MIT_RISK_SUBDOMAINS,
    normalize_risk_subdomain,
    risk_domain_of_subdomain,
)


def test_subdomains_cover_the_taxonomy() -> None:
    """The 24 subdomains are unique and together cover all 7 domains."""
    assert len(MIT_RISK_SUBDOMAINS) == 24
    assert len(set(MIT_RISK_SUBDOMAINS)) == 24
    assert {risk_domain_of_subdomain(s) for s in MIT_RISK_SUBDOMAINS} == set(MIT_RISK_DOMAINS)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "4.3. Fraud, scams, and targeted manipulation",
            "4.3. Fraud, scams, and targeted manipulation",
        ),
        ("7.3 Lack of capability or robustness", "7.3. Lack of capability or robustness"),
        ("2.2", "2.2. AI system security vulnerabilities and attacks"),
        (" 7.6. Multi-agent risks ", "7.6. Multi-agent risks"),
        ("9.9 Unknown", None),
        ("", None),
        (None, None),
    ],
)
def test_normalize_risk_subdomain(raw: str | None, expected: str | None) -> None:
    """Labels, MIT tracker style codes and bare codes map to the canonical label."""
    assert normalize_risk_subdomain(raw) == expected
