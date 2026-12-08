"""Tests for the built-in agent tools."""

from __future__ import annotations

import pytest

from risk_radar.agent.schemas import make_action
from risk_radar.agent.tools import (
    LOOKUP_SCORE,
    IncidentLookupTool,
    MitigationSearchTool,
    OrganizationProfileTool,
    RelatedIncidentsTool,
    RiskStatisticsTool,
    SemanticSearchTool,
    ToolContext,
    default_tools,
)
from risk_radar.core.errors import InputValidationError
from risk_radar.domain.models import MitigationRef, OrganizationRef
from risk_radar.graph.base import RelatedIncident
from risk_radar.mitigations.schema import ATTRIBUTION
from risk_radar.services.analytics import AnalyticsTable
from risk_radar.services.organizations import OrganizationProfile

CTX = ToolContext("question")


def test_semantic_search_builds_filters_and_evidence(fakes) -> None:
    """Hits become evidence; year/domain become filters; limit is capped at max_k."""
    search = fakes.FakeSearch([(1, 0.9), (2, 0.8)])
    action = make_action(
        "semantic_search",
        query="face",
        year_from=2020,
        risk_domain="3. Misinformation",
        limit=20,
    )
    result = SemanticSearchTool(search).run(action, CTX)
    assert [e.incident_id for e in result.evidence] == [1, 2]
    assert result.evidence[0].score == 0.9
    call = search.calls[0]
    assert call["k"] == 10
    assert call["filters"].year_from == 2020
    assert call["filters"].risk_domains == ("3. Misinformation",)


def test_semantic_search_requires_query(fakes) -> None:
    """A missing or blank query is an input error."""
    tool = SemanticSearchTool(fakes.FakeSearch([]))
    for query in (None, ""):
        with pytest.raises(InputValidationError):
            tool.run(make_action("semantic_search", query=query), CTX)


def test_semantic_search_no_hits_is_empty_result(fakes) -> None:
    """No hits is not an error."""
    result = SemanticSearchTool(fakes.FakeSearch([])).run(
        make_action("semantic_search", query="x"), CTX
    )
    assert result.evidence == ()
    assert result.error is None


def test_incident_lookup_found_and_missing(fakes) -> None:
    """Known ids produce one evidence item; unknown ids an empty 'not found' result."""
    tool = IncidentLookupTool(fakes.FakeIncidents([5]))
    found = tool.run(make_action("incident_lookup", incident_id=5), CTX)
    assert found.evidence[0].incident_id == 5
    assert found.evidence[0].score == LOOKUP_SCORE
    assert found.evidence[0].snippet == "Description of 5"
    missing = tool.run(make_action("incident_lookup", incident_id=6), CTX)
    assert missing.evidence == ()
    assert missing.data["found"] is False


def test_related_incidents_drops_inactive(fakes, sqlite_db) -> None:
    """Related incidents absent from MySQL are dropped; an empty graph result is empty."""
    graph = fakes.FakeGraph([RelatedIncident(incident_id=9, title="t", score=2.0)])
    result = RelatedIncidentsTool(graph, sqlite_db).run(
        make_action("related_incidents", incident_id=1), CTX
    )
    assert result.evidence == ()
    empty = RelatedIncidentsTool(fakes.FakeGraph([]), sqlite_db).run(
        make_action("related_incidents", incident_id=1), CTX
    )
    assert empty.data["related"] == 0


def test_organization_profile_resolves_display_name(fakes) -> None:
    """Names with spaces resolve via the slugified prefix search."""
    ref = OrganizationRef(slug="open-ai", display_name="OpenAI Inc")
    profile = OrganizationProfile(
        organization=ref,
        incidents_by_role={"deployer": 2},
        incident_count=2,
        recent_incidents=(fakes.summary(1), fakes.summary(2)),
        graph=None,
    )
    tool = OrganizationProfileTool(fakes.FakeOrganizations([ref], profile))
    result = tool.run(make_action("organization_profile", organization="Open AI"), CTX)
    assert result.data["organization"] == "open-ai"
    assert [e.incident_id for e in result.evidence] == [1, 2]


def test_organization_profile_unknown_name(fakes) -> None:
    """An unresolvable name is an empty result, not an error."""
    tool = OrganizationProfileTool(fakes.FakeOrganizations([]))
    result = tool.run(make_action("organization_profile", organization="Nobody"), CTX)
    assert result.data["found"] is False
    assert result.evidence == ()


class _Analytics:
    """AnalyticsService fake recording arguments."""

    def __init__(self) -> None:
        """Start with no calls."""
        self.calls: list[tuple[str, dict]] = []

    def trend(self, **kwargs) -> AnalyticsTable:
        """Return an empty trend."""
        self.calls.append(("trend", kwargs))
        return AnalyticsTable(columns=(), rows=(), extra={"total": 4})

    def risk_distribution(self, **kwargs) -> AnalyticsTable:
        """Return one distribution row."""
        self.calls.append(("distribution", kwargs))
        return AnalyticsTable(columns=("label", "count"), rows=({"label": "x", "count": 4},))


def test_risk_statistics_passes_filters() -> None:
    """Domain and years reach the analytics service; output is JSON data without evidence."""
    analytics = _Analytics()
    action = make_action(
        "risk_statistics", year_from=2020, year_to=2022, risk_domain="3. Misinformation"
    )
    result = RiskStatisticsTool(analytics).run(action, CTX)
    assert analytics.calls[0][1]["risk_domains"] == ("3. Misinformation",)
    assert analytics.calls[1][1]["year_to"] == 2022
    assert result.data["trend"]["extra"]["total"] == 4
    assert result.evidence == ()


def test_related_incidents_unknown_incident_is_empty(fakes, sqlite_db) -> None:
    """A graph NotFoundError is an empty result, not an error."""
    from risk_radar.core.errors import NotFoundError

    class _Missing:
        """Graph fake that does not know the incident."""

        def related_incidents(self, incident_id: int, *, limit: int = 10):
            """Raise NotFoundError."""
            raise NotFoundError("unknown incident")

    result = RelatedIncidentsTool(_Missing(), sqlite_db).run(
        make_action("related_incidents", incident_id=1), CTX
    )
    assert result.evidence == ()
    assert result.error is None


class FakeMitigations:
    """MitigationService stand-in recording `similar` calls."""

    def __init__(self, refs: list[MitigationRef]) -> None:
        """Store the refs to return."""
        self.refs = refs
        self.calls: list[dict] = []

    def similar(self, text: str, *, risk_domain=None, limit=None) -> list[MitigationRef]:
        """Record the call and return the refs."""
        self.calls.append({"text": text, "risk_domain": risk_domain, "limit": limit})
        return self.refs


def _ref(mid: str) -> MitigationRef:
    """Build a mitigation ref."""
    return MitigationRef(
        mitigation_id=mid,
        name=f"Name {mid}",
        definition="d",
        risk_domain=DOMAIN,
        risk_subdomain=None,
        actor="Deployer",
        lifecycle_stage="Deploy",
        nist_function=None,
        source_reference="Ref",
        source_url="https://example.org",
        score=0.5,
    )


DOMAIN = "7. AI system safety, failures, and limitations"


def test_mitigation_search_returns_data_not_evidence() -> None:
    """Mitigations go to `data` with attribution; arguments are passed through."""
    service = FakeMitigations([_ref("M1")])
    action = make_action("mitigation_search", query="bus", risk_domain=DOMAIN, limit=3)
    result = MitigationSearchTool(service).run(action, CTX)
    assert result.evidence == ()
    assert result.data["mitigations"][0]["mitigation_id"] == "M1"
    assert result.data["mitigations"][0]["source_url"] == "https://example.org"
    assert result.data["attribution"] == [ATTRIBUTION]
    assert service.calls == [{"text": "bus", "risk_domain": DOMAIN, "limit": 3}]


def test_mitigation_search_empty_and_invalid() -> None:
    """No hits gives an empty list without attribution; missing query or limit > 10 is rejected."""
    tool = MitigationSearchTool(FakeMitigations([]))
    result = tool.run(make_action("mitigation_search", query="bus"), CTX)
    assert result.data == {"mitigations": []}
    with pytest.raises(InputValidationError):
        tool.run(make_action("mitigation_search", query=None), CTX)
    with pytest.raises(InputValidationError):
        tool.run(make_action("mitigation_search", query="bus", limit=11), CTX)


def test_default_tools_adds_mitigation_search_only_when_wired(fakes) -> None:
    """The mitigation tool is registered last, and only with a service."""
    deps = {
        "db": None,
        "incidents": None,
        "search": None,
        "organizations": None,
        "analytics": None,
        "graph": None,
    }
    assert "mitigation_search" not in [t.name for t in default_tools(**deps)]
    names = [t.name for t in default_tools(**deps, mitigations=FakeMitigations([]))]
    assert names[-1] == "mitigation_search"
