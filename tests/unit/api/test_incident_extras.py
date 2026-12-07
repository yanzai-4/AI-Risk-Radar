"""Incident detail extras, the causal analytics route and similar-incident severity."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.db.bulk import BulkSynchronizer
from risk_radar.db.models import IncidentLinkRow, IncidentRatingRow
from risk_radar.external.schema import INCIDENT_LINKS, INCIDENT_RATINGS
from risk_radar.ingestion.schema import FrameSpec, content_hash_of

API = "/api/v1"
OECD_112 = "https://oecd.ai/en/incidents/2023-01-20-52f2"


def _hashed(spec: FrameSpec, **values: Any) -> dict[str, Any]:
    """Return a record with its content hash for the given frame spec."""
    record = {name: values.get(name) for name in spec.payload_columns}
    record["content_hash"] = content_hash_of(record, spec)
    return record


@pytest.fixture
def extras_client(container: Container) -> Iterator[TestClient]:
    """Seed one OECD link and one MIT Tracker rating, then serve the container."""
    sync = BulkSynchronizer(container.db)
    sync.sync(
        IncidentLinkRow,
        [
            _hashed(
                INCIDENT_LINKS,
                incident_id=112,
                source="oecd_aim",
                url=OECD_112,
                external_id="2023-01-20-52f2",
            )
        ],
        snapshot_id="aiid-oecd-2026-07-30",
    )
    sync.sync(
        IncidentRatingRow,
        [
            _hashed(
                INCIDENT_RATINGS,
                incident_id=4,
                source="mit_tracker",
                highest_severity=3,
                llm_subdomain="7.3. Lack of capability or robustness",
                ai_system="Uber autonomous vehicle",
                snapshot_date=date(2026, 12, 7),
            )
        ],
        snapshot_id="mit-tracker-20261207",
    )
    container.notify_data_changed()
    with TestClient(create_app(container), raise_server_exceptions=False) as client:
        yield client


def test_detail_exposes_extras_and_source_ids(extras_client: TestClient) -> None:
    """Incident 4 has a rating, causal labels and CSET; incident 112 an OECD link."""
    body = extras_client.get(f"{API}/incidents/4").json()
    assert body["ratings"] == [
        {
            "source": "mit_tracker",
            "highest_severity": 3,
            "llm_subdomain": "7.3. Lack of capability or robustness",
            "ai_system": "Uber autonomous vehicle",
            "snapshot_date": "2026-12-07",
        }
    ]
    assert body["causal"] == {
        "entity": "AI",
        "intent": "Unintentional",
        "timing": "Post-deployment",
    }
    assert body["gmf"] is None
    assert body["cset"]["ai_harm_level"] == "AI tangible harm event"
    assert body["cset"]["harm_distribution_basis"] == ["none"]
    assert body["links"] == []
    assert body["source_ids"] == ["aiid", "mit_risk_repository", "cset_harm", "mit_tracker"]
    other = extras_client.get(f"{API}/incidents/112").json()
    assert other["links"] == [
        {"source": "oecd_aim", "url": OECD_112, "external_id": "2023-01-20-52f2"}
    ]
    assert {"aiid_oecd", "oecd_aim", "gmf"} <= set(other["source_ids"])


def test_causal_route(extras_client: TestClient, check_error: Any) -> None:
    """The causal route returns the analytics table; bad parameters are 400."""
    body = extras_client.get(f"{API}/analytics/causal", params={"dimension": "entity"}).json()
    assert body["columns"] == ["period", "value", "incidents"]
    assert body["total"] == 10
    assert body["source_ids"] == ["aiid", "mit_risk_repository"]
    assert {"period": "2017", "value": "Human", "incidents": 2} in body["rows"]
    monthly = extras_client.get(
        f"{API}/analytics/causal", params={"dimension": "timing", "granularity": "month"}
    ).json()
    assert all(len(r["period"]) == 7 for r in monthly["rows"])
    check_error(
        extras_client.get(f"{API}/analytics/causal", params={"dimension": "color"}),
        400,
        "validation_error",
    )
    check_error(extras_client.get(f"{API}/analytics/causal"), 400, "validation_error")
    check_error(
        extras_client.get(
            f"{API}/analytics/causal", params={"dimension": "entity", "granularity": "week"}
        ),
        400,
        "validation_error",
    )


def test_similar_items_have_severity(extras_client: TestClient) -> None:
    """Similar-incident items carry the MIT Tracker severity (null when unknown)."""
    items = extras_client.post(
        f"{API}/search/similar", json={"text": "self-driving car killed a pedestrian", "k": 20}
    ).json()["items"]
    assert items
    assert all("severity" in item for item in items)
    by_id = {item["incident"]["incident_id"]: item["severity"] for item in items}
    assert by_id.get(4) == 3
    assert all(v is None for k, v in by_id.items() if k != 4)
    assert body_source_ids(extras_client, "self-driving car killed a pedestrian") == ["mit_tracker"]


def test_similar_without_severity_has_no_source_ids(extras_client: TestClient) -> None:
    """Hits without any severity carry no external source ids."""
    text = "facial recognition misidentified a shopper"
    items = extras_client.post(f"{API}/search/similar", json={"text": text, "k": 3}).json()["items"]
    assert items
    assert all(item["severity"] is None for item in items)
    assert body_source_ids(extras_client, text, k=3) == []


def body_source_ids(client: TestClient, text: str, k: int = 20) -> list[str]:
    """Return the source_ids of a similar-search response."""
    return client.post(f"{API}/search/similar", json={"text": text, "k": k}).json()["source_ids"]
