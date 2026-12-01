"""Tests for each cleaning rule, on the aiid_mini fixture and on small hand-built frames."""

from __future__ import annotations

import pandas as pd
import pytest

from risk_radar.ingestion.aliases import AliasResolver
from risk_radar.ingestion.cleaning import (
    DuplicateResolver,
    EntityCleaner,
    display_name,
    parse_authors,
    parse_json_list,
)
from risk_radar.ingestion.schema import CleanSnapshot, DataQualityReport

EXPECTED_COUNTS = [
    ("incident_duplicates", "duplicate_cycle", 3),
    ("incident_duplicates", "duplicate_chain", 1),
    ("incidents", "missing_title", 1),
    ("incidents", "missing_description", 1),
    ("incidents", "invalid_date", 2),
    ("incidents", "duplicate_still_listed", 2),
    ("incidents", "unpublished_mit_not_joined", 1),
    ("incidents", "unknown_risk_domain", 1),
    ("incident_entities", "malformed_entity_list", 1),
    ("incident_entities", "unparseable_entity_list", 1),
    ("incident_entities", "duplicate_key", 3),
    ("organizations", "alias_applied", 1),
    ("reports", "missing_report_number", 1),
    ("reports", "missing_url", 1),
    ("reports", "title_from_url", 1),
    ("reports", "derived_source_domain", 1),
    ("reports", "date_from_iso_fallback", 1),
    ("reports", "invalid_date", 1),
    ("incident_reports", "malformed_report_list", 1),
    ("incident_reports", "orphan_link", 2),
    ("classifications", "orphan_classification", 1),
    ("classifications", "duplicate_key", 1),
]


@pytest.mark.parametrize(("table", "rule", "count"), EXPECTED_COUNTS)
def test_quality_rule_counts(
    mini_snapshot: CleanSnapshot, table: str, rule: str, count: int
) -> None:
    """Each quality rule fires exactly the expected number of times on the fixture."""
    assert mini_snapshot.quality.count(table, rule) == count


def test_no_unexpected_quality_rules(mini_snapshot: CleanSnapshot) -> None:
    """No rule outside the expected list is reported on the fixture."""
    expected = {(t, r) for t, r, _ in EXPECTED_COUNTS}
    assert {(i.table, i.rule) for i in mini_snapshot.quality.issues} == expected


def test_row_counts(mini_snapshot: CleanSnapshot) -> None:
    """Raw and clean row counts match the fixture contents."""
    assert mini_snapshot.quality.raw_rows == {
        "incidents": 15,
        "reports": 149,
        "classifications": 35,
        "incident_duplicates": 7,
    }
    assert mini_snapshot.quality.clean_rows == {
        "incidents": 14,
        "organizations": 48,
        "incident_entities": 79,
        "reports": 147,
        "incident_reports": 148,
        "classifications": 33,
        "incident_duplicates": 4,
    }


def _incident(snapshot: CleanSnapshot, incident_id: int) -> pd.Series:
    """Return one incident row by id."""
    frame = snapshot.incidents
    return frame[frame["incident_id"] == incident_id].iloc[0]


def test_incident_fields(mini_snapshot: CleanSnapshot) -> None:
    """Dates, derived parts, stripped titles and MIT columns are set as specified."""
    real = _incident(mini_snapshot, 23)
    assert real["incident_date"] == pd.Timestamp("2017-11-08")
    assert (real["year"], real["month"]) == (2017, 11)
    assert real["report_count"] == 23
    assert real["mit_risk_domain"] == "7. AI system safety, failures, and limitations"
    assert real["mit_timing"] == "Post-deployment"
    synthetic = _incident(mini_snapshot, 90001)
    assert synthetic["title"] == "Synthetic malformed incident"
    assert pd.isna(synthetic["incident_date"])
    assert pd.isna(synthetic["year"])
    assert pd.isna(synthetic["mit_risk_domain"])
    assert synthetic["mit_risk_subdomain"] == "9.1. Asteroids"
    assert _incident(mini_snapshot, 90002)["description"] == ""
    assert 90003 not in set(mini_snapshot.incidents["incident_id"])


def test_unpublished_mit_is_not_joined(mini_snapshot: CleanSnapshot) -> None:
    """An unpublished MIT row stays in classifications but does not label the incident."""
    assert pd.isna(_incident(mini_snapshot, 90002)["mit_risk_domain"])
    mit = mini_snapshot.classifications
    row = mit[(mit["namespace"] == "MIT") & (mit["incident_id"] == 90002)].iloc[0]
    assert not row["published"]


def test_canonical_incident_ids(mini_snapshot: CleanSnapshot) -> None:
    """Duplicates still listed point at the resolved canonical incident; others are NA."""
    assert _incident(mini_snapshot, 88)["canonical_incident_id"] == 1057
    assert _incident(mini_snapshot, 637)["canonical_incident_id"] == 112
    assert pd.isna(_incident(mini_snapshot, 1057)["canonical_incident_id"])


def test_duplicate_chain_and_cycle_resolution() -> None:
    """Chains resolve to the final target; cycle members and their feeders are dropped."""
    raw = pd.DataFrame(
        {
            "duplicate_incident_number": ["342", "88", "5", "6", "7", "9", "x"],
            "true_incident_number": ["88", "1057", "6", "5", "5", "9", "1"],
        },
        dtype="string",
    )
    quality = DataQualityReport()
    frame = DuplicateResolver().clean(raw, quality)
    assert dict(
        zip(frame["duplicate_incident_id"], frame["canonical_incident_id"], strict=True)
    ) == {
        88: 1057,
        342: 1057,
    }
    assert quality.count("incident_duplicates", "duplicate_cycle") == 4
    assert quality.count("incident_duplicates", "invalid_id") == 1
    assert quality.count("incident_duplicates", "duplicate_chain") == 1


def test_entities_aliases_and_organizations(mini_snapshot: CleanSnapshot) -> None:
    """Facebook maps to meta in links; both slugs exist as organizations with canonical_slug."""
    orgs = mini_snapshot.organizations.set_index("slug")
    assert orgs.loc["facebook", "canonical_slug"] == "meta"
    assert orgs.loc["meta", "canonical_slug"] == "meta"
    assert orgs.loc["keolis-north-america", "display_name"] == "Keolis North America"
    links = mini_snapshot.incident_entities
    assert "facebook" not in set(links["organization_slug"])
    assert set(links["organization_slug"]) <= set(orgs.index)
    harmed = links[(links["incident_id"] == 90002) & (links["role"] == "harmed")]
    assert list(harmed["organization_slug"]) == ["bus-passengers"]


def test_alias_target_missing_from_data_is_added() -> None:
    """An alias target never seen in the data still gets its own organization row."""
    incidents = pd.DataFrame(
        {
            "incident_id": pd.array([1], dtype="Int64"),
            "Alleged deployer of AI system": ['["facebook","facebook"]'],
            "Alleged developer of AI system": ['["Facebook"]'],
            "Alleged harmed or nearly harmed parties": [pd.NA],
        }
    )
    quality = DataQualityReport()
    orgs, links = EntityCleaner(AliasResolver({"facebook": "meta"})).clean(incidents, quality)
    assert list(orgs["slug"]) == ["facebook", "meta"]
    assert list(zip(links["organization_slug"], links["role"], strict=True)) == [
        ("meta", "deployer"),
        ("meta", "developer"),
    ]
    assert quality.count("incident_entities", "duplicate_key") == 1


def test_reports_fields(mini_snapshot: CleanSnapshot) -> None:
    """Title fallback, derived domain, epoch/ISO dates, language and authors are cleaned."""
    reports = mini_snapshot.reports.set_index("report_number")
    synthetic = reports.loc[90501]
    assert synthetic["title"] == "https://WWW.Example.COM/a/b"
    assert synthetic["source_domain"] == "example.com"
    assert synthetic["date_published"] == pd.Timestamp("2022-03-04")
    assert synthetic["language"] == "en"
    assert synthetic["authors"] == ["Jane Roe", "John Doe"]
    assert reports.loc[90502, "authors"] == ["A. Writer"]
    assert reports.loc[90503, "authors"] is None
    assert reports.loc[90503, "date_published"] == pd.Timestamp("2020-09-13")
    assert pd.isna(reports.loc[90502, "date_published"])
    assert 3447 not in reports.index


def test_incident_report_links(mini_snapshot: CleanSnapshot) -> None:
    """Orphan links are dropped and malformed lists are recovered."""
    links = set(
        zip(
            mini_snapshot.incident_reports["incident_id"],
            mini_snapshot.incident_reports["report_number"],
            strict=True,
        )
    )
    assert (90001, 99999) not in links
    assert (3, 3447) not in links
    assert (90002, 90503) in links
    assert {(90001, 90501), (90001, 90502)} <= links


def test_classification_attributes(mini_snapshot: CleanSnapshot) -> None:
    """Attributes exclude key columns, strip strings and keep the last duplicate row."""
    frame = mini_snapshot.classifications
    gmf = frame[(frame["namespace"] == "GMF") & (frame["incident_id"] == 1)].iloc[0]
    assert gmf["attributes"]["Known AI Goal"] == "synthetic duplicate"
    assert gmf["attributes"]["Known AI Technology"] is None
    assert "Published" not in gmf["attributes"]
    cset = frame[frame["namespace"] == "CSETv1"].iloc[0]["attributes"]
    assert "AI System.1" in cset
    assert set(frame["namespace"]) == {"MIT", "GMF", "CSETv1"}


@pytest.mark.parametrize(
    ("raw", "items", "repaired"),
    [
        ('["a","b"]', ["a", "b"], False),
        ("[]", [], False),
        (pd.NA, [], False),
        ('[navya, "uber"', ["navya", "uber"], True),
        ('{"a": 1}', None, False),
        ("plain words", None, False),
        ("[ , ]", None, False),
    ],
)
def test_parse_json_list(raw: object, items: list[str] | None, repaired: bool) -> None:
    """JSON lists parse strictly, bracketed junk leniently, everything else is unparseable."""
    parsed = parse_json_list(raw)
    assert (parsed.items, parsed.repaired) == (items, repaired)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Alan Levin, Julie Johnsson", ["Alan Levin", "Julie Johnsson"]),
        ('["A", " B "]', ["A", "B"]),
        ("  ", None),
        (pd.NA, None),
        (",,", None),
    ],
)
def test_parse_authors(raw: object, expected: list[str] | None) -> None:
    """Authors become a list of trimmed names, or None when empty."""
    assert parse_authors(raw) == expected


def test_display_name() -> None:
    """Slugs become title-cased words."""
    assert display_name("amazon-web-services") == "Amazon Web Services"
