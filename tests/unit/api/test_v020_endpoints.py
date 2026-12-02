"""API v0.2.0 additions: overview, incident map, totals, levels, chat links, headers, CORS."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.core.config import ApiSettings
from risk_radar.core.errors import VectorStoreError

API = "/api/v1"


class _DownMap:
    """Incident-map service fake whose vector store is down."""

    def get(self) -> Any:
        """Fail like an unreachable Qdrant."""
        raise VectorStoreError("qdrant unreachable")


def test_stats_overview_shape(client: TestClient) -> None:
    """The overview has every contract field and counts match the incident list total."""
    body = client.get(f"{API}/stats/overview").json()
    assert set(body) == {
        "incidents",
        "reports",
        "labeled_incidents",
        "mitigations",
        "snapshot_id",
        "snapshot_date",
        "model_version",
        "data_version",
    }
    assert body["incidents"] == client.get(f"{API}/incidents").json()["total"]
    assert body["mitigations"] == 4
    assert body["snapshot_date"] == "2026-11-23"


def test_incident_map_shape(client: TestClient) -> None:
    """Map rows follow the declared columns with x/y in 0..1 and one row per active incident."""
    body = client.get(f"{API}/analytics/incident-map").json()
    assert body["columns"] == ["id", "x", "y", "domain", "year", "title"]
    total = client.get(f"{API}/incidents").json()["total"]
    assert len(body["rows"]) == total
    for row in body["rows"]:
        assert 0 <= row[1] <= 1
        assert 0 <= row[2] <= 1
        assert row[3] in range(8)
    assert body["data_version"]


def test_incident_map_unavailable(container: Container, check_error: Any) -> None:
    """A vector-store outage answers 503 map_unavailable with a retry hint."""
    container.override(incident_map=_DownMap())
    with TestClient(create_app(container), raise_server_exceptions=False) as client:
        response = client.get(f"{API}/analytics/incident-map")
    error = check_error(response, 503, "map_unavailable")
    assert error["details"]["retry_after_seconds"] > 0
    assert response.headers["Retry-After"] == str(error["details"]["retry_after_seconds"])


def test_incidents_total_respects_filters(client: TestClient) -> None:
    """`total` counts all pages of the same filters while `limit` caps the items."""
    everything = client.get(f"{API}/incidents", params={"limit": 1}).json()
    assert len(everything["items"]) == 1
    assert everything["total"] > 1
    page = client.get(f"{API}/incidents", params={"limit": 100}).json()["items"]
    year = next(item["year"] for item in page if item["year"] is not None)
    filtered = client.get(f"{API}/incidents", params={"year_from": year, "year_to": year}).json()
    assert 1 <= filtered["total"] < everything["total"]
    assert filtered["total"] == len(filtered["items"])


def test_assessment_risks_have_levels(client: TestClient) -> None:
    """Every ranked risk carries the level derived from its score."""
    created = client.post(
        f"{API}/assessments",
        json={"description": "A recommendation algorithm for videos shown to children", "k": 5},
    ).json()
    assert created["ranked_risks"]
    for risk in created["ranked_risks"]:
        score = risk["score"]
        expected = "high" if score >= 0.25 else "elevated" if score >= 0.12 else "low"
        assert risk["level"] == expected


def test_chat_session_assessment_id(client: TestClient, fake_chat: Any, check_error: Any) -> None:
    """A valid UUID is passed to the chat service; malformed ids are 400."""
    assessment_id = "6f1c1d4e-1b7e-4a39-9d2a-0d3c0b3f5a10"
    created = client.post(f"{API}/chat/sessions", json={"assessment_id": assessment_id})
    assert created.status_code == 201
    assert fake_chat.linked[created.json()["session_id"]] == assessment_id
    check_error(
        client.post(f"{API}/chat/sessions", json={"assessment_id": "abc"}),
        400,
        "validation_error",
    )


def test_security_headers(client: TestClient) -> None:
    """JSON responses are no-store; nosniff and no-referrer are on every response."""
    ok = client.get(f"{API}/health")
    missing = client.get(f"{API}/incidents/999999")
    report = client.get("/openapi.json")
    for response in (ok, missing, report):
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "no-referrer"
    assert ok.headers["Cache-Control"] == "no-store"
    assert missing.headers["Cache-Control"] == "no-store"
    assert "Cross-Origin-Resource-Policy" not in ok.headers


def test_default_cors_allows_vite_dev_and_preview(empty_container: Container) -> None:
    """Default origins cover Vite dev/preview; preflights allow our headers and expose the id."""
    assert set(ApiSettings().cors_origins) >= {
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:4173",
    }
    with TestClient(create_app(empty_container)) as client:
        preflight = client.options(
            f"{API}/chat/sessions",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "x-request-id,content-type",
            },
        )
        simple = client.get(f"{API}/health", headers={"Origin": "http://127.0.0.1:5173"})
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    allowed = preflight.headers["access-control-allow-headers"].lower()
    assert "x-request-id" in allowed
    assert "content-type" in allowed
    assert preflight.headers["X-Content-Type-Options"] == "nosniff"
    assert "x-request-id" in simple.headers["access-control-expose-headers"].lower()


def test_organization_names_batch(client: TestClient, check_error: Any) -> None:
    """Known slugs map to display names, unknown ones are omitted, more than 100 is a 400."""
    known = client.get(f"{API}/organizations", params={"prefix": "a", "limit": 2}).json()["items"]
    assert known
    slugs = [item["slug"] for item in known]
    body = client.get(
        f"{API}/organizations/names", params={"slug": [*slugs, "no-such-org-xyz"]}
    ).json()
    assert body == {"names": {item["slug"]: item["display_name"] for item in known}}
    check_error(
        client.get(f"{API}/organizations/names", params={"slug": [f"s{i}" for i in range(101)]}),
        400,
        "validation_error",
    )
    check_error(client.get(f"{API}/organizations/names"), 400, "validation_error")
