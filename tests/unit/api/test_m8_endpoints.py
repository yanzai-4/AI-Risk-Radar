"""HTTP tests for the M8 endpoints and the new assessment fields."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.core.config import ExternalSourcesSettings, Settings
from risk_radar.external.disclosures.vectors import DisclosureVectorRows
from risk_radar.external.onet.vectors import OnetVectorRows
from risk_radar.external.schema import disclosure_point_id
from risk_radar.knowledge.sources import DEFAULT_SOURCES_PATH, SourceCatalog

API = "/api/v1"


@pytest.fixture
def settings(settings: Settings) -> Settings:
    """Lower the external thresholds to 0 (hashing-embedder scores are small)."""
    external = ExternalSourcesSettings(
        _env_file=None,
        work_activity_min_score=0.0,
        disclosure_min_score=0.0,
        atlas_min_score=0.0,
    )
    return settings.model_copy(update={"external": external})


@pytest.fixture
def m8_client(container: Container, m8: Any) -> Iterator[TestClient]:
    """Return a client over aiid_mini plus the indexed M8 sample data."""
    m8.seed(container.db)
    m8.index(
        container.db,
        container.embedder,
        disclosures=container.disclosure_vector_store,
        atlas=container.atlas_vector_store,
        onet=container.onet_vector_store,
    )
    container.notify_data_changed()
    with TestClient(create_app(container), raise_server_exceptions=False) as client:
        yield client


def _attribution(*ids: str) -> list[str]:
    """Return the registry attribution lines of the ids."""
    return list(SourceCatalog().attribution(ids))


def test_sources_lists_registry(m8_client: TestClient) -> None:
    """GET /sources returns every entry and the hash of the YAML bytes."""
    body = m8_client.get(f"{API}/sources").json()
    assert body["registry_sha256"] == hashlib.sha256(DEFAULT_SOURCES_PATH.read_bytes()).hexdigest()
    ids = [s["id"] for s in body["items"]]
    assert {"aiid", "onet", "mitre_atlas", "disclosures_meta"} <= set(ids)
    onet = next(s for s in body["items"] if s["id"] == "onet")
    assert onet["category"] == "usage"
    assert isinstance(onet["retrieved"], str)


def test_usage_match_returns_context_and_attribution(
    m8_client: TestClient, container: Container, m8: Any
) -> None:
    """The IWA's own text matches it; vendor metrics and attribution follow the source ids."""
    text = OnetVectorRows(container.db).vector_rows()[0].text
    response = m8_client.post(f"{API}/usage/match", json={"text": text})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["activities"][0]["match"]["iwa_code"] == m8.IWA_CODE
    metric = body["activities"][0]["metrics"][0]
    assert set(metric) == {
        "vendor",
        "dataset",
        "release",
        "period_start",
        "period_end",
        "metric",
        "value",
        "unit",
    }
    assert body["occupations"][0]["soc_code"] == "15-0000"
    assert body["attribution"] == _attribution(*body["source_ids"])


def test_usage_match_validation(m8_client: TestClient, check_error: Any) -> None:
    """Blank, missing, oversized and extra fields are 400s."""
    check_error(m8_client.post(f"{API}/usage/match", json={"text": "  "}), 400, "validation_error")
    check_error(m8_client.post(f"{API}/usage/match", json={}), 400, "validation_error")
    check_error(
        m8_client.post(f"{API}/usage/match", json={"text": "x" * 4001}), 400, "validation_error"
    )
    check_error(
        m8_client.post(f"{API}/usage/match", json={"text": "x", "k": 1}), 400, "validation_error"
    )


def test_disclosures_list_filters_pages_and_attributes(m8_client: TestClient, m8: Any) -> None:
    """Newest first, repeatable filters, keyset paging, total and per-vendor attribution."""
    body = m8_client.get(f"{API}/disclosures", params={"limit": 2}).json()
    assert [d["disclosure_id"] for d in body["items"]] == [m8.AGENT_ID, m8.PHISHING_ID]
    assert body["total"] == 3
    assert body["attribution"] == _attribution("disclosures_openai", "disclosures_anthropic")
    assert body["items"][0]["published_date"] == "2026-09-15"
    rest = m8_client.get(
        f"{API}/disclosures", params={"limit": 2, "cursor": body["next_cursor"]}
    ).json()
    assert [d["disclosure_id"] for d in rest["items"]] == [m8.PERSONA_ID]
    assert rest["next_cursor"] is None
    two = m8_client.get(
        f"{API}/disclosures",
        params=[("vendor", "openai"), ("vendor", "meta"), ("kind", "threat_case")],
    ).json()
    assert {d["disclosure_id"] for d in two["items"]} == {m8.PHISHING_ID, m8.PERSONA_ID}
    assert two["total"] == 2
    privacy = m8_client.get(f"{API}/disclosures", params={"risk_domain": m8.PRIVACY}).json()
    assert [d["disclosure_id"] for d in privacy["items"]] == [m8.PERSONA_ID]
    empty = m8_client.get(f"{API}/disclosures", params={"vendor": "google"}).json()
    assert (empty["items"], empty["total"], empty["attribution"]) == ([], 0, [])


@pytest.mark.parametrize(
    "params",
    [
        {"vendor": "acme"},
        {"kind": "rumour"},
        {"risk_domain": "9. Nope"},
        {"cursor": "nope"},
        {"limit": 0},
        {"limit": 101},
        {"query": "x" * 201},
    ],
)
def test_disclosures_reject_invalid_parameters(
    m8_client: TestClient, check_error: Any, params: dict[str, Any]
) -> None:
    """Unknown filter values, bad cursors and out-of-range limits are 400s."""
    check_error(m8_client.get(f"{API}/disclosures", params=params), 400, "validation_error")


def test_disclosure_stats(m8_client: TestClient, m8: Any) -> None:
    """Stats carry totals, lags and attribution of the vendors present."""
    body = m8_client.get(f"{API}/disclosures/stats").json()
    assert body["totals"]["anthropic"] == 1
    assert body["lags"][0]["disclosure_id"] == m8.AGENT_ID
    assert body["lags"][0]["lag_days"] == 45
    assert body["attribution"] == _attribution(
        "disclosures_openai", "disclosures_anthropic", "disclosures_meta"
    )


def test_atlas_techniques(m8_client: TestClient) -> None:
    """Semantic match returns techniques with tactics and the MITRE attribution."""
    body = m8_client.get(
        f"{API}/atlas/techniques", params={"query": "LLM prompt injection", "limit": 2}
    ).json()
    assert body["attribution"] == _attribution("mitre_atlas")
    assert 1 <= len(body["items"]) <= 2
    assert all(i["atlas_id"].startswith("AML.T") for i in body["items"])
    assert set(body["items"][0]) >= {"atlas_id", "name", "tactics", "mitigations", "score"}


def test_atlas_validation(m8_client: TestClient, check_error: Any) -> None:
    """Missing query and out-of-range limits are 400s."""
    check_error(m8_client.get(f"{API}/atlas/techniques"), 400, "validation_error")
    check_error(
        m8_client.get(f"{API}/atlas/techniques", params={"query": "x", "limit": 0}),
        400,
        "validation_error",
    )
    check_error(
        m8_client.get(f"{API}/atlas/techniques", params={"query": "x", "limit": 21}),
        400,
        "validation_error",
    )


def test_organization_benchmarks(m8_client: TestClient, check_error: Any) -> None:
    """Known org with data, known org without data, unknown org."""
    body = m8_client.get(f"{API}/organizations/google/benchmarks").json()
    assert body["slug"] == "google"
    assert {r["source"] for r in body["ratings"]} == {"fmti", "fli_index"}
    assert body["models"]["latest_model"] == "Gemini 2.5 Pro"
    assert body["models"]["latest_model_date"] == "2025-03-25"
    assert body["attribution"] == _attribution("fmti", "fli_index", "epoch")
    empty = m8_client.get(f"{API}/organizations/youtube/benchmarks").json()
    assert (empty["ratings"], empty["models"], empty["attribution"]) == ([], None, [])
    check_error(m8_client.get(f"{API}/organizations/no-such-org/benchmarks"), 404, "not_found")


def test_assessment_carries_external_fields(
    m8_client: TestClient, container: Container, m8: Any
) -> None:
    """POST and GET return the new fields; the disclosure whose text is used is among the hits."""
    text = next(
        r.text
        for r in DisclosureVectorRows(container.db).vector_rows()
        if r.point_id == disclosure_point_id(m8.PHISHING_ID)
    )
    response = m8_client.post(f"{API}/assessments", json={"description": text, "k": 5})
    assert response.status_code == 201, response.text
    body = response.json()
    for field in (
        "causal_mix",
        "usage_context",
        "atlas_techniques",
        "vendor_disclosures",
        "external_attribution",
    ):
        assert field in body
    assert body["vendor_disclosures"][0]["disclosure"]["disclosure_id"] == m8.PHISHING_ID
    assert _attribution("disclosures_openai")[0] in body["external_attribution"]
    assert "severity" in body["similar_incidents"][0]
    stored = m8_client.get(f"{API}/assessments/{body['assessment_id']}").json()
    assert stored["vendor_disclosures"] == body["vendor_disclosures"]
    report = m8_client.get(f"{API}/assessments/{body['assessment_id']}/report").text
    assert "## Vendor-disclosed similar cases" in report


def test_openapi_lists_new_paths(m8_client: TestClient) -> None:
    """Every M8 route is in the OpenAPI document."""
    paths = m8_client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/v1/sources",
        "/api/v1/usage/match",
        "/api/v1/disclosures",
        "/api/v1/disclosures/stats",
        "/api/v1/atlas/techniques",
        "/api/v1/organizations/{slug}/benchmarks",
    ):
        assert path in paths


def test_source_ids_come_with_attribution(m8_client: TestClient) -> None:
    """Incident detail, similar search and causal analytics carry attribution for their ids."""
    detail = m8_client.get(f"{API}/incidents/1").json()
    assert detail["attribution"] == _attribution(*detail["source_ids"])
    search = m8_client.post(f"{API}/search/similar", json={"text": "bus", "k": 3}).json()
    assert search["attribution"] == _attribution(*search["source_ids"])
    causal = m8_client.get(f"{API}/analytics/causal", params={"dimension": "entity"}).json()
    assert causal["source_ids"]
    assert causal["attribution"] == _attribution(*causal["source_ids"])
