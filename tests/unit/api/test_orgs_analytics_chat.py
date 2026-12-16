"""Organization, analytics, model and chat endpoints."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

API = "/api/v1"


def test_organization_search_and_profile(client: TestClient) -> None:
    """Prefix search finds canonical organizations; the profile includes the graph part."""
    items = client.get(f"{API}/organizations", params={"prefix": "goo"}).json()["items"]
    assert {"slug": "google", "display_name": "Google"} in items
    profile = client.get(f"{API}/organizations/google").json()
    assert profile["organization"]["slug"] == "google"
    assert profile["incident_count"] >= 1
    assert profile["graph"]["incidents_by_role"] == {"deployer": 1}
    assert profile["warnings"] == []


def test_organization_profile_degrades_without_graph(client: TestClient, fake_graph: Any) -> None:
    """A graph outage omits the graph part with a warning."""
    fake_graph.fail = True
    profile = client.get(f"{API}/organizations/youtube").json()
    assert profile["graph"] is None
    assert profile["warnings"]


def test_organization_errors(client: TestClient, check_error: Any) -> None:
    """Missing prefix, oversized limit and unknown slugs are rejected."""
    check_error(client.get(f"{API}/organizations"), 400, "validation_error")
    check_error(client.get(f"{API}/organizations?prefix=g&limit=500"), 400, "validation_error")
    check_error(client.get(f"{API}/organizations/no-such-org"), 404, "not_found")
    assert client.get(f"{API}/organizations", params={"prefix": "zzzz"}).json() == {"items": []}


def test_trend_flags_partial_period(client: TestClient) -> None:
    """The trend reports the snapshot date as partial period end when the range includes it."""
    body = client.get(f"{API}/analytics/trend", params={"year_to": 2026}).json()
    assert body["columns"] == ["period", "risk_domain", "label_source", "count"]
    assert body["partial_period_end"] == "2026-11-23"
    assert body["total"] == sum(row["count"] for row in body["rows"])
    old = client.get(f"{API}/analytics/trend", params={"year_to": 2016}).json()
    assert old["partial_period_end"] is None


def test_trend_monthly_and_invalid(client: TestClient, check_error: Any) -> None:
    """Monthly periods use YYYY-MM; bad granularity, years or domains are 400."""
    body = client.get(f"{API}/analytics/trend", params={"granularity": "month"}).json()
    assert all(len(row["period"]) == 7 for row in body["rows"])
    for params in (
        {"granularity": "week"},
        {"year_from": 2020, "year_to": 2010},
        {"risk_domain": "nonsense"},
    ):
        check_error(client.get(f"{API}/analytics/trend", params=params), 400, "validation_error")


def test_top_organizations(client: TestClient, check_error: Any) -> None:
    """Top organizations are sorted by incident count; n and role are validated."""
    body = client.get(f"{API}/analytics/top-organizations", params={"role": "deployer"}).json()
    counts = [row["incidents"] for row in body["rows"]]
    assert counts == sorted(counts, reverse=True)
    assert body["total"] == len(body["rows"])
    url = f"{API}/analytics/top-organizations"
    check_error(client.get(url, params={"n": 0}), 400, "validation_error")
    check_error(client.get(url, params={"role": "ceo"}), 400, "validation_error")


def test_risk_distribution_and_label_coverage(client: TestClient) -> None:
    """Distribution shares sum to one; coverage lists one row per year."""
    dist = client.get(f"{API}/analytics/risk-distribution").json()
    labelled = [row["share"] for row in dist["rows"] if row["share"] is not None]
    assert abs(sum(labelled) - 1.0) < 1e-6
    coverage = client.get(f"{API}/analytics/label-coverage").json()
    years = [row["year"] for row in coverage["rows"]]
    assert years == sorted(set(years))


def test_organization_timeline(client: TestClient) -> None:
    """The timeline lists the organization's incidents once per role."""
    body = client.get(f"{API}/analytics/organizations/youtube/timeline").json()
    assert {(row["incident_id"], row["role"]) for row in body["rows"]} == {
        (1, "deployer"),
        (1, "developer"),
    }


def test_active_model_report(client: TestClient) -> None:
    """The active model report lists candidates and the confusion matrix."""
    body = client.get(f"{API}/models/active").json()
    assert body["best_candidate"] == "tfidf_logreg"
    assert set(body["candidates"]) == {"tfidf_logreg"}
    assert set(body["candidates"]["tfidf_logreg"]) == {
        "macro_f1_mean",
        "macro_f1_std",
        "accuracy_mean",
    }
    assert set(body["baselines"]) == {"majority", "random"}
    assert body["candidates_macro_f1"] == {
        "tfidf_logreg": body["candidates"]["tfidf_logreg"]["macro_f1_mean"]
    }
    size = len(body["confusion_labels"])
    assert len(body["confusion_matrix"]) == size


def test_active_model_404_without_training(empty_client: TestClient, check_error: Any) -> None:
    """Without a trained model the report is 404."""
    check_error(empty_client.get(f"{API}/models/active"), 404, "not_found")


def test_empty_database_lists_nothing(empty_client: TestClient) -> None:
    """Before ingestion the incident list and analytics are empty."""
    assert empty_client.get(f"{API}/incidents").json() == {
        "items": [],
        "next_cursor": None,
        "total": 0,
    }
    trend = empty_client.get(f"{API}/analytics/trend").json()
    assert trend["rows"] == []
    assert trend["total"] == 0


def test_chat_round_trip_and_soft_delete(client: TestClient, check_error: Any) -> None:
    """Create, send, list, delete; a deleted session is 404 afterwards."""
    created = client.post(f"{API}/chat/sessions", json={"title": "My system"})
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    turn = client.post(f"{API}/chat/sessions/{session_id}/messages", json={"message": "Risks?"})
    assert turn.status_code == 200
    body = turn.json()
    assert body["answer"] == "See [1]."
    assert body["citations"] == [1]
    assert body["evidence"][0]["incident_id"] == 1
    messages = client.get(f"{API}/chat/sessions/{session_id}/messages").json()["items"]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert client.delete(f"{API}/chat/sessions/{session_id}").status_code == 204
    check_error(client.get(f"{API}/chat/sessions/{session_id}/messages"), 404, "not_found")
    check_error(
        client.post(f"{API}/chat/sessions/{session_id}/messages", json={"message": "again"}),
        404,
        "not_found",
    )
    check_error(client.delete(f"{API}/chat/sessions/{session_id}"), 404, "not_found")


def test_chat_session_without_body_and_invalid_message(
    client: TestClient, check_error: Any
) -> None:
    """A session can be created without a body; blank messages are 400."""
    session_id = client.post(f"{API}/chat/sessions").json()["session_id"]
    url = f"{API}/chat/sessions/{session_id}/messages"
    check_error(client.post(url, json={"message": "  "}), 400, "validation_error")
    check_error(client.post(url, json={}), 400, "validation_error")
    check_error(client.get(url, params={"limit": 0}), 400, "validation_error")
