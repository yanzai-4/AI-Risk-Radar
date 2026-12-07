"""Incident, similar-search and assessment endpoints."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

API = "/api/v1"


def test_list_incidents_newest_first(client: TestClient) -> None:
    """The first page lists active incidents in descending id order."""
    body = client.get(f"{API}/incidents", params={"limit": 100}).json()
    ids = [item["incident_id"] for item in body["items"]]
    assert ids == sorted(ids, reverse=True)
    assert 1 in ids
    assert 90003 not in ids  # blank title is dropped by cleaning
    assert body["next_cursor"] is None


def test_pagination_walks_every_incident_once(client: TestClient) -> None:
    """Following next_cursor returns every incident exactly once and then stops."""
    everything = [
        i["incident_id"] for i in client.get(f"{API}/incidents?limit=100").json()["items"]
    ]
    seen: list[int] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"limit": 3}
        if cursor is not None:
            params["cursor"] = cursor
        body = client.get(f"{API}/incidents", params=params).json()
        seen.extend(item["incident_id"] for item in body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert seen == everything


def test_list_filters_by_year_and_organization(client: TestClient) -> None:
    """Year and organization filters narrow the page."""
    body = client.get(f"{API}/incidents", params={"year_from": 2015, "year_to": 2015}).json()
    assert body["items"]
    assert {item["year"] for item in body["items"]} == {2015}
    youtube = client.get(f"{API}/incidents", params={"organization": "youtube"}).json()
    assert [item["incident_id"] for item in youtube["items"]] == [1]


def test_list_empty_result(client: TestClient) -> None:
    """A filter matching nothing returns an empty page without a cursor and total 0."""
    body = client.get(f"{API}/incidents", params={"year_from": 1950, "year_to": 1951}).json()
    assert body == {"items": [], "next_cursor": None, "total": 0}


def test_list_rejects_invalid_parameters(client: TestClient, check_error: Any) -> None:
    """Out-of-range limits, reversed years and unknown domains are 400 validation errors."""
    for params in (
        {"limit": 0},
        {"limit": 101},
        {"cursor": 0},
        {"year_from": 1800},
        {"year_from": 2020, "year_to": 2010},
        {"risk_domain": "9. Space hazards"},
    ):
        check_error(client.get(f"{API}/incidents", params=params), 400, "validation_error")


def test_validation_error_lists_fields(client: TestClient, check_error: Any) -> None:
    """FastAPI validation errors carry the failing field locations."""
    error = check_error(client.get(f"{API}/incidents?limit=abc"), 400, "validation_error")
    assert error["details"]["errors"][0]["loc"] == ["query", "limit"]


def test_incident_detail_and_404(client: TestClient, check_error: Any) -> None:
    """Detail returns the full view; unknown ids are 404."""
    body = client.get(f"{API}/incidents/1").json()
    assert body["summary"]["incident_id"] == 1
    assert body["summary"]["deployers"] == ["youtube"]
    assert body["reports"]
    check_error(client.get(f"{API}/incidents/999999"), 404, "not_found")
    check_error(client.get(f"{API}/incidents/0"), 400, "validation_error")


def test_incident_history(client: TestClient, check_error: Any) -> None:
    """History lists the audit INSERT of the incident; unknown incidents are 404."""
    body = client.get(f"{API}/incidents/1/history", params={"limit": 5}).json()
    assert [entry["action"] for entry in body["items"]] == ["INSERT"]
    assert body["items"][0]["entity_key"] == "incident_id=1"
    check_error(client.get(f"{API}/incidents/999999/history"), 404, "not_found")


def test_related_incidents_from_graph(client: TestClient) -> None:
    """Related incidents are hydrated from MySQL: MySQL titles, unknown ids dropped."""
    body = client.get(f"{API}/incidents/1/related").json()
    assert body["warnings"] == []
    assert body["items"] == [
        {
            "incident_id": 18,
            "title": "Gender Biases of Google Image Search",
            "score": 3.0,
            "reasons": ["deployer:google"],
        },
        {
            "incident_id": 4,
            "title": "Uber AV Killed Pedestrian in Arizona",
            "score": 1.0,
            "reasons": ["subdomain:x"],
        },
    ]


def test_limits_match_services(client: TestClient, check_error: Any) -> None:
    """Query and chat message limits equal the service limits (200 and 2000 chars)."""
    url = f"{API}/incidents"
    check_error(client.get(url, params={"query": "q" * 201}), 400, "validation_error")
    assert client.get(url, params={"query": "q" * 200}).status_code == 200
    session_id = client.post(f"{API}/chat/sessions").json()["session_id"]
    message_url = f"{API}/chat/sessions/{session_id}/messages"
    check_error(client.post(message_url, json={"message": "m" * 2001}), 400, "validation_error")
    assert client.post(message_url, json={"message": "m" * 2000}).status_code == 200


def test_related_incidents_degrade_when_graph_down(
    client: TestClient, fake_graph: Any, check_error: Any
) -> None:
    """A graph outage yields an empty list plus a warning; unknown incidents stay 404."""
    fake_graph.fail = True
    body = client.get(f"{API}/incidents/1/related").json()
    assert body["items"] == []
    assert body["warnings"] == ["knowledge graph unavailable; related incidents omitted"]
    check_error(client.get(f"{API}/incidents/999999/related"), 404, "not_found")


def test_similar_search(client: TestClient) -> None:
    """Similar search returns at most k incidents, best first."""
    response = client.post(
        f"{API}/search/similar",
        json={"text": "self-driving car hit a pedestrian", "k": 3},
    )
    assert response.status_code == 200
    items = response.json()["items"]
    assert 0 < len(items) <= 3
    scores = [item["score"] for item in items]
    assert scores == sorted(scores, reverse=True)


def test_similar_search_empty_with_filters(client: TestClient) -> None:
    """Filters that exclude everything return no items."""
    response = client.post(
        f"{API}/search/similar", json={"text": "car", "year_from": 1950, "year_to": 1951}
    )
    assert response.json() == {"items": [], "source_ids": [], "attribution": []}


def test_similar_search_rejects_bad_input(client: TestClient, check_error: Any) -> None:
    """Blank or too long text, k out of range, unknown fields and bad filters are 400."""
    for payload in (
        {"text": "   "},
        {"text": "x" * 4001},
        {"text": "car", "k": 51},
        {"text": "car", "k": 0},
        {"text": "car", "unexpected": 1},
        {"text": "car", "year_from": 2020, "year_to": 2010},
        {"text": "car", "risk_domains": ["9. Space hazards"]},
    ):
        response = client.post(f"{API}/search/similar", json=payload)
        check_error(response, 400, "validation_error")


def test_assessment_create_get_and_report(client: TestClient, check_error: Any) -> None:
    """An assessment is created (201), readable by id and exportable as Markdown."""
    response = client.post(
        f"{API}/assessments",
        json={"description": "A recommendation algorithm for videos shown to children", "k": 5},
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["mode"] == "offline"
    assert created["similar_incidents"]
    assert created["checklist"]
    fetched = client.get(f"{API}/assessments/{created['assessment_id']}")
    assert fetched.json() == created
    report = client.get(f"{API}/assessments/{created['assessment_id']}/report")
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/markdown")
    assert report.text.startswith("# AI Risk Radar assessment")
    check_error(client.get(f"{API}/assessments/unknown-id"), 404, "not_found")
    check_error(client.get(f"{API}/assessments/unknown-id/report"), 404, "not_found")


def test_assessment_rejects_invalid_input(client: TestClient, check_error: Any) -> None:
    """Missing or too long descriptions and k above the limit are 400."""
    for payload in ({}, {"description": "y" * 4001}, {"description": "ok text", "k": 99}):
        check_error(client.post(f"{API}/assessments", json=payload), 400, "validation_error")
