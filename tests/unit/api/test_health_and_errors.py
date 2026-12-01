"""Health, readiness, request ids, error envelope and the 500 handler."""

from __future__ import annotations

import re
from typing import Any

from fastapi.testclient import TestClient

from risk_radar import __version__
from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.core.errors import DatabaseError

API = "/api/v1"


def test_health_reports_version(client: TestClient) -> None:
    """GET /health returns ok and the package version."""
    response = client.get(f"{API}/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_openapi_metadata(client: TestClient) -> None:
    """OpenAPI title and version are set and request limits are documented."""
    spec = client.get("/openapi.json").json()
    assert spec["info"] == {"title": "AI Risk Radar API", "version": __version__}
    text = spec["components"]["schemas"]["SimilarSearchRequest"]["properties"]["text"]
    assert text["maxLength"] == 4000


def test_ready_ok_with_model_and_data_version(client: TestClient) -> None:
    """/ready reports every dependency and the active versions."""
    body = client.get(f"{API}/ready").json()
    assert body["status"] == "ready"
    assert body["checks"] == {"mysql": "ok", "qdrant": "ok", "neo4j": "ok", "llm": "disabled"}
    assert body["active_model_version"]
    assert body["data_version"].startswith("20261123100712:")


def test_ready_reports_failing_graph_but_stays_200(client: TestClient, fake_graph: Any) -> None:
    """A graph outage is reported as an error without failing readiness."""
    fake_graph.fail = True
    response = client.get(f"{API}/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["neo4j"] == "error: graph_store_error"


class _DownDatabase:
    """Database stand-in whose ping fails."""

    def ping(self) -> None:
        """Raise the outage error."""
        raise DatabaseError("database unreachable")


def test_ready_is_503_when_mysql_down(empty_container: Container) -> None:
    """/ready returns 503 when the system of record is unreachable."""
    container = Container(empty_container.settings)
    container.override(db=_DownDatabase(), graph_store=empty_container.graph_store)
    with TestClient(create_app(container)) as client:
        response = client.get(f"{API}/ready")
    container.close()
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["mysql"] == "error: database_error"
    assert body["data_version"] is None


def test_request_id_is_echoed(client: TestClient) -> None:
    """A valid X-Request-ID is echoed back unchanged."""
    response = client.get(f"{API}/health", headers={"X-Request-ID": "abc.DEF-123_x"})
    assert response.headers["X-Request-ID"] == "abc.DEF-123_x"


def test_request_id_generated_when_missing_or_invalid(client: TestClient) -> None:
    """Missing or malformed ids are replaced by a generated one."""
    generated = client.get(f"{API}/health").headers["X-Request-ID"]
    replaced = client.get(f"{API}/health", headers={"X-Request-ID": "bad id!"}).headers[
        "X-Request-ID"
    ]
    too_long = client.get(f"{API}/health", headers={"X-Request-ID": "a" * 65}).headers[
        "X-Request-ID"
    ]
    for value in (generated, replaced, too_long):
        assert re.fullmatch(r"[A-Za-z0-9._-]{1,64}", value)
    assert replaced != "bad id!"
    assert too_long != "a" * 65
    assert generated != replaced


def test_error_envelope_carries_request_id(client: TestClient, check_error: Any) -> None:
    """Domain errors use the envelope with the caller's request id."""
    response = client.get(f"{API}/incidents/999999", headers={"X-Request-ID": "req-1"})
    error = check_error(response, 404, "not_found")
    assert error["request_id"] == "req-1"


def test_unknown_route_uses_envelope(client: TestClient, check_error: Any) -> None:
    """Unknown paths return the 404 envelope."""
    check_error(client.get(f"{API}/nope"), 404, "not_found")


class _ExplodingIncidents:
    """Incident service raising an unexpected error that contains a secret."""

    def get_detail(self, incident_id: int) -> None:
        """Raise a non-domain error."""
        raise RuntimeError("password=secret-xyz")


def test_unexpected_error_is_hidden(empty_container: Container, check_error: Any) -> None:
    """Unexpected exceptions become a generic 500 without internals."""
    container = Container(empty_container.settings)
    container.override(incidents=_ExplodingIncidents())
    with TestClient(create_app(container), raise_server_exceptions=False) as client:
        response = client.get(f"{API}/incidents/1")
    container.close()
    error = check_error(response, 500, "internal_error")
    assert error["message"] == "internal server error"
    assert "secret" not in response.text
    assert "Traceback" not in response.text


class _DownIncidents:
    """Incident service failing with an infrastructure error."""

    def get_detail(self, incident_id: int) -> None:
        """Raise a database outage with sensitive details."""
        raise DatabaseError("database unreachable", details={"error": "secret-dsn"})


def test_infrastructure_error_hides_details(empty_container: Container, check_error: Any) -> None:
    """5xx domain errors keep their code but drop driver details."""
    container = Container(empty_container.settings)
    container.override(incidents=_DownIncidents())
    with TestClient(create_app(container)) as client:
        response = client.get(f"{API}/incidents/1")
    container.close()
    error = check_error(response, 503, "database_error")
    assert error["details"] == {}
    assert "secret" not in response.text


def test_cors_only_for_configured_origins(empty_container: Container) -> None:
    """CORS headers are sent only for configured origins."""
    settings = empty_container.settings.model_copy(
        update={
            "api": empty_container.settings.api.model_copy(
                update={"cors_origins": ("http://ui.test",)}
            )
        }
    )
    container = Container(settings)
    with TestClient(create_app(container)) as client:
        allowed = client.get(f"{API}/health", headers={"Origin": "http://ui.test"})
        denied = client.get(f"{API}/health", headers={"Origin": "http://evil.test"})
    container.close()
    assert allowed.headers["access-control-allow-origin"] == "http://ui.test"
    assert "access-control-allow-origin" not in denied.headers
