"""Taxonomy parsing: MIT causal labels, published GMF lists and CSETv1 harm labels."""

from __future__ import annotations

import pytest

from risk_radar.domain.external import CausalLabels, CsetLabels, GmfLabels
from risk_radar.external.incident_extras.taxonomy import (
    causal_labels,
    cset_labels,
    gmf_labels,
    split_labels,
)

#: Attributes of the published GMF row of incident 72 in the AIID snapshot (snippets omitted).
GMF_72 = {
    "Known AI Goal": "Translation",
    "Known AI Goal Snippets": "Snippet Text: ...",
    "Potential AI Goal": None,
    "Known AI Technology": (
        "Convolutional Neural Network, Recurrent Neural Network, Distributional Learning"
    ),
    "Potential AI Technology": (
        "Intermediate modeling, Classification, Multimodal Learning, Image Classification"
    ),
    "Known AI Technical Failure": "Dataset Imbalance, Distributional Bias",
    "Potential AI Technical Failure": "Generalization Failure",
}

#: Attributes of the published CSETv1 row of incident 4 (Uber AV) in the AIID snapshot (subset).
CSET_4 = {
    "Annotator": None,
    "Harm Domain": "yes",
    "Tangible Harm": "tangible harm definitively occurred",
    "AI System": "yes",
    "Clear link to technology": "yes",
    "AI Harm Level": "AI tangible harm event",
    "Impact on Critical Services": "no",
    "Rights Violation": "no",
    "Involving Minor": "no",
    "Detrimental Content": "no",
    "Protected Characteristic": "no",
    "Harm Distribution Basis": "none",
}


def test_causal_labels_canonicalise_values() -> None:
    """Known values map case-insensitively to the canonical spelling."""
    assert causal_labels(" ai ", "INTENTIONAL", "post-deployment") == CausalLabels(
        "AI", "Intentional", "Post-deployment"
    )


def test_causal_labels_unknown_values_become_none() -> None:
    """Unknown values are dropped per dimension; all-empty input returns None."""
    assert causal_labels("Robot", "Unintentional", None) == CausalLabels(
        None, "Unintentional", None
    )
    assert causal_labels(None, None, None) is None
    assert causal_labels("", "  ", "Sometimes") is None


def test_gmf_labels_split_real_row() -> None:
    """A real GMF row splits into ordered known/potential tuples."""
    assert gmf_labels(GMF_72) == GmfLabels(
        known_goals=("Translation",),
        potential_goals=(),
        known_technologies=(
            "Convolutional Neural Network",
            "Recurrent Neural Network",
            "Distributional Learning",
        ),
        potential_technologies=(
            "Intermediate modeling",
            "Classification",
            "Multimodal Learning",
            "Image Classification",
        ),
        known_failures=("Dataset Imbalance", "Distributional Bias"),
        potential_failures=("Generalization Failure",),
    )


def test_gmf_labels_empty_or_missing_returns_none() -> None:
    """A row without any label (or with unrelated keys only) yields None."""
    assert gmf_labels({"Known AI Goal Snippets": "x"}) is None
    assert gmf_labels({}) is None


def test_cset_labels_real_row() -> None:
    """A real CSETv1 row keeps raw CSET values."""
    assert cset_labels(CSET_4) == CsetLabels(
        harm_domain="yes",
        tangible_harm="tangible harm definitively occurred",
        ai_harm_level="AI tangible harm event",
        ai_system="yes",
        clear_link_to_technology="yes",
        impact_on_critical_services="no",
        rights_violation="no",
        involving_minor="no",
        detrimental_content="no",
        protected_characteristic="no",
        harm_distribution_basis=("none",),
    )


def test_cset_labels_empty_returns_none() -> None:
    """A CSET row with no harm fields (e.g. an unannotated row) yields None."""
    assert cset_labels({"Annotator": "002", "Harm Domain": None}) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "religion, sexual orientation or gender identity, sex, race, nation of origin, "
            "citizenship, immigrant status",
            (
                "religion",
                "sexual orientation or gender identity",
                "sex",
                "race",
                "nation of origin, citizenship, immigrant status",
            ),
        ),
        (
            "familial status (e.g., having or not having children) or pregnancy, age",
            ("familial status (e.g., having or not having children) or pregnancy", "age"),
        ),
        ('["Content Search", "Image Tagging"]', ("Content Search", "Image Tagging")),
        (["A", " A ", "B"], ("A", "B")),
        ("a, , b,", ("a", "b")),
        ("[not json", ("[not json",)),
        (None, ()),
        (3, ()),
    ],
)
def test_split_labels(raw: object, expected: tuple[str, ...]) -> None:
    """Comma lists, JSON lists and compound CSET labels split into distinct labels."""
    assert split_labels(raw) == expected
