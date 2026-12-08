"""Packaged geo aliases: every country name and code used by the pinned usage files resolves."""

from __future__ import annotations

import pytest

from risk_radar.core.errors import DataQualityError
from risk_radar.knowledge.curated import CuratedLoader

#: The 147 economy names of Microsoft's AI Diffusion Q2 2026 update, as published.
MS_ECONOMIES = (
    "United Arab Emirates",
    "Singapore",
    "Norway",
    "Ireland",
    "France",
    "Spain",
    "New Zealand",
    "United Kingdom",
    "Netherlands",
    "Qatar",
    "Australia",
    "Belgium",
    "Israel",
    "Switzerland",
    "Canada",
    "South Korea",
    "Sweden",
    "Austria",
    "Hungary",
    "Taiwan",
    "United States",
    "Denmark",
    "Germany",
    "Poland",
    "Italy",
    "Czech Republic",
    "Bulgaria",
    "Jordan",
    "Finland",
    "Saudi Arabia",
    "Slovenia",
    "Costa Rica",
    "Lebanon",
    "Oman",
    "Vietnam",
    "Portugal",
    "Slovakia",
    "Croatia",
    "Dominican Republic",
    "Uruguay",
    "Colombia",
    "Lithuania",
    "Serbia",
    "Jamaica",
    "Panama",
    "South Africa",
    "Chile",
    "Japan",
    "Bosnia And Herzegovina",
    "Argentina",
    "Malaysia",
    "Kuwait",
    "Greece",
    "Georgia",
    "Philippines",
    "Mexico",
    "Ecuador",
    "Brazil",
    "Moldova",
    "Albania",
    "El Salvador",
    "Azerbaijan",
    "India",
    "Romania",
    "Türkiye",
    "Mongolia",
    "China",
    "Guatemala",
    "Peru",
    "Kazakhstan",
    "Namibia",
    "Libya",
    "Gabon",
    "Botswana",
    "Egypt",
    "Nepal",
    "Indonesia",
    "Honduras",
    "Senegal",
    "Tunisia",
    "Algeria",
    "Zambia",
    "Cote D'Ivoire",
    "Bolivia",
    "Iran",
    "Iraq",
    "Thailand",
    "Paraguay",
    "Nicaragua",
    "Morocco",
    "Gambia",
    "Pakistan",
    "Angola",
    "Madagascar",
    "Malawi",
    "Mozambique",
    "French Guiana",
    "Guyana",
    "Suriname",
    "Venezuela",
    "Benin",
    "Burkina Faso",
    "Ghana",
    "Guinea",
    "Guinea-Bissau",
    "Liberia",
    "Mali",
    "Mauritania",
    "Niger",
    "Nigeria",
    "Sierra Leone",
    "Togo",
    "Myanmar",
    "Lesotho",
    "Belarus",
    "Kyrgyzstan",
    "Russia",
    "Ukraine",
    "Kenya",
    "Cameroon",
    "Central African Republic",
    "Chad",
    "Congo",
    "Congo (DRC)",
    "Haiti",
    "Zimbabwe",
    "Bangladesh",
    "Laos",
    "Papua New Guinea",
    "Burundi",
    "Eritrea",
    "Ethiopia",
    "Somalia",
    "South Sudan",
    "Sudan",
    "Tanzania",
    "Uganda",
    "Syria",
    "Armenia",
    "Sri Lanka",
    "Uzbekistan",
    "Rwanda",
    "Cuba",
    "Afghanistan",
    "Tajikistan",
    "Turkmenistan",
    "Cambodia",
)
#: Alpha-3 codes seen in the AEI v6 sample plus codes that need care.
AEI_CODES = ("ARE", "MLT", "UGA", "MKD", "PSE", "PRI", "TWN", "KOR", "NOR", "XKX")


@pytest.fixture(scope="module")
def geo():
    """Return the packaged alias map."""
    return CuratedLoader().load().geo


def test_every_ms_economy_resolves(geo) -> None:
    """All 147 published economy names map to distinct alpha-2 codes."""
    codes = [geo.require(name) for name in MS_ECONOMIES]
    assert len(set(codes)) == 147
    assert geo.require("Türkiye") == "TR"
    assert geo.require("Congo (DRC)") == "CD"
    assert geo.require("Congo") == "CG"
    assert geo.require("cote d'ivoire") == "CI"


def test_alpha3_and_alpha2(geo) -> None:
    """Alpha-3 codes map to alpha-2 (Norway is a string, not YAML false); alpha-2 passes through."""
    assert [geo.require(c) for c in AEI_CODES] == [
        "AE",
        "MT",
        "UG",
        "MK",
        "PS",
        "PR",
        "TW",
        "KR",
        "NO",
        "XK",
    ]
    assert geo.require("XK") == "XK"
    assert geo.require("US") == "US"


def test_aggregates_are_ignored_and_unknown_raises(geo) -> None:
    """Aggregate rows are ignored; an unknown name fails loudly."""
    assert geo.ignored("GLOBAL")
    assert geo.ignored("world")
    with pytest.raises(DataQualityError):
        geo.require("Atlantis")
