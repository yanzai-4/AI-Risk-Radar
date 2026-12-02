"""Tests for GET /api/v1/mitigations and mitigations in assessment responses."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from risk_radar.mitigations.schema import ATTRIBUTION

API = "/api/v1"
SAFETY = "7. AI system safety, failures, and limitations"


def test_list_filters_and_pages(client: TestClient) -> None:
    """Domain/actor filters apply; keyset paging walks every row once; attribution included."""
    body = client.get(f"{API}/mitigations", params={"limit": 2}).json()
    assert body["attribution"] == ATTRIBUTION
    assert len(body["items"]) == 2
    rest = client.get(
        f"{API}/mitigations", params={"limit": 2, "cursor": body["next_cursor"]}
    ).json()
    ids = [m["mitigation_id"] for m in [*body["items"], *rest["items"]]]
    assert sorted(ids) == ["M1", "M2", "M3", "M4"]
    safety = client.get(
        f"{API}/mitigations", params=[("risk_domain", SAFETY), ("actor", "Developer")]
    ).json()
    assert [m["mitigation_id"] for m in safety["items"]] == ["M1"]
    assert safety["items"][0]["source_url"] == "https://example.org/M1"
    multi = client.get(
        f"{API}/mitigations", params=[("actor", "Developer"), ("actor", "Governance Actor")]
    ).json()
    assert {m["mitigation_id"] for m in multi["items"]} == {"M1", "M4"}


def test_list_rejects_invalid_parameters(client: TestClient, check_error: Any) -> None:
    """Unknown domains and out-of-range limits are 400 validation errors."""
    check_error(
        client.get(f"{API}/mitigations", params={"risk_domain": "nope"}), 400, "validation_error"
    )
    check_error(client.get(f"{API}/mitigations", params={"limit": 0}), 400, "validation_error")
    check_error(client.get(f"{API}/mitigations", params={"limit": 101}), 400, "validation_error")


def test_empty_database_lists_nothing(empty_client: TestClient) -> None:
    """Without data the endpoint returns an empty page."""
    body = empty_client.get(f"{API}/mitigations").json()
    assert body["items"] == []
    assert body["next_cursor"] is None


def test_assessment_includes_mitigations(client: TestClient) -> None:
    """Assessment responses carry per-domain mitigations and the attribution; report lists them."""
    response = client.post(
        f"{API}/assessments",
        json={"description": "Self-driving car hits a pedestrian at night", "k": 5},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["mitigations"]
    assert body["mitigation_attribution"] == ATTRIBUTION
    for domain, refs in body["mitigations"].items():
        assert all(r["risk_domain"] == domain for r in refs)
        assert all(r["actor"] != "Governance Actor" for r in refs)
    report = client.get(f"{API}/assessments/{body['assessment_id']}/report").text
    assert "Recommended mitigations (MIT AI Risk Mitigation Repository)" in report
