"""Tests for schemas, the tool registry and both planners."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from risk_radar.agent.planner import HeuristicPlanner, LLMQueryPlanner, parse_incident_ids
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.schemas import PlannedAction, QueryPlan, build_plan_schema, make_action
from risk_radar.core.errors import (
    ConfigurationError,
    InputValidationError,
    LLMFormatError,
    NotFoundError,
)
from risk_radar.llm.schema import strict_schema_for


@pytest.fixture
def registry(fakes) -> ToolRegistry:
    """Registry with the three tools the heuristic planner uses plus a required-arg tool."""
    search = fakes.StaticTool("semantic_search")
    search.required_args = ("query",)
    lookup = fakes.StaticTool("incident_lookup")
    lookup.required_args = ("incident_id",)
    related = fakes.StaticTool("related_incidents")
    related.required_args = ("incident_id",)
    return ToolRegistry([search, lookup, related])


def test_plan_schema_restricts_tool_names_and_is_strict() -> None:
    """The dynamic schema rejects unknown tools and produces a strict JSON schema."""
    schema = build_plan_schema(["semantic_search"], max_actions=2)
    action = make_action("semantic_search", query="x").model_dump()
    assert schema.model_validate({"intent": "i", "actions": [action]})
    with pytest.raises(ValidationError):
        schema.model_validate({"intent": "i", "actions": [{**action, "tool": "nope"}]})
    with pytest.raises(ValidationError):
        schema.model_validate({"intent": "i", "actions": [action] * 3})
    fmt = strict_schema_for(schema)
    assert fmt.strict


def test_registry_rejects_duplicates_and_empty(fakes) -> None:
    """Duplicate names and empty registries are configuration errors."""
    with pytest.raises(ConfigurationError):
        ToolRegistry([fakes.StaticTool("a"), fakes.StaticTool("a")])
    with pytest.raises(ConfigurationError):
        ToolRegistry([])


def test_registry_lookup_and_validation(registry: ToolRegistry) -> None:
    """Unknown names raise, missing required args raise, valid actions pass."""
    assert registry.names == ("semantic_search", "incident_lookup", "related_incidents")
    with pytest.raises(NotFoundError):
        registry.get("nope")
    with pytest.raises(InputValidationError):
        registry.validate_action(make_action("nope"))
    with pytest.raises(InputValidationError):
        registry.validate_action(make_action("incident_lookup"))
    with pytest.raises(InputValidationError):
        registry.validate_action(make_action("semantic_search", query="x", limit=0))
    with pytest.raises(InputValidationError):
        registry.validate_action(
            make_action("semantic_search", query="x", year_from=2024, year_to=2020)
        )
    registry.validate_action(make_action("incident_lookup", incident_id=3))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("what happened in #123?", [123]),
        ("Tell me about incident 45 and incident #45", [45]),
        ("compare Incident 7 with #8", [7, 8]),
        ("facial recognition in 2023", []),
    ],
)
def test_parse_incident_ids(text: str, expected: list[int]) -> None:
    """Ids are found only in `#N` / `incident N` forms, de-duplicated in order."""
    assert parse_incident_ids(text) == expected


def test_heuristic_plan_for_incident_id(registry: ToolRegistry) -> None:
    """An explicit id plans lookup + related for that id."""
    plan = HeuristicPlanner(registry, max_actions=3).plan("explain #12", []).plan
    assert [(a.tool, a.incident_id) for a in plan.actions] == [
        ("incident_lookup", 12),
        ("related_incidents", 12),
    ]


def test_heuristic_plan_defaults_to_search_and_truncates(registry: ToolRegistry) -> None:
    """Without ids it searches with the question; plans respect max_actions."""
    plan = HeuristicPlanner(registry, max_actions=3).plan("chatbot leaks data", []).plan
    assert [(a.tool, a.query) for a in plan.actions] == [("semantic_search", "chatbot leaks data")]
    plan = HeuristicPlanner(registry, max_actions=3).plan("#1 and #2", []).plan
    assert len(plan.actions) == 3


def test_heuristic_planner_requires_search(fakes) -> None:
    """Without semantic_search the heuristic planner cannot be built."""
    with pytest.raises(ConfigurationError):
        HeuristicPlanner(ToolRegistry([fakes.StaticTool("x")]), max_actions=2)


def _plan(*actions: PlannedAction) -> QueryPlan:
    """Build a plan."""
    return QueryPlan(intent="test", actions=list(actions))


def test_llm_plan_used_when_valid(fakes, registry: ToolRegistry) -> None:
    """A valid LLM plan is returned with its call ids."""
    plan = _plan(make_action("semantic_search", query="bias in hiring"))
    port = fakes.ScriptedPort({"chat_plan": [plan]})
    outcome = LLMQueryPlanner(port, registry, max_actions=3).plan("q", [])
    assert outcome.planner == "llm"
    assert outcome.plan.actions[0].query == "bias in hiring"
    assert outcome.llm_call_ids == ("chat_plan-1",)
    assert port.calls[0]["schema"].model_fields["actions"].annotation is not None


@pytest.mark.parametrize(
    "bad_action",
    [make_action("unknown_tool", query="x"), make_action("incident_lookup")],
)
def test_invalid_llm_plan_falls_back_to_heuristic(
    fakes, registry: ToolRegistry, bad_action: PlannedAction
) -> None:
    """Unknown tool or missing args → validator rejection → LLMFormatError → heuristic plan."""
    port = fakes.ScriptedPort({"chat_plan": [_plan(bad_action)]})
    outcome = LLMQueryPlanner(port, registry, max_actions=3).plan("about incident 9", [])
    assert outcome.planner == "heuristic"
    assert outcome.warnings
    assert [a.tool for a in outcome.plan.actions] == ["incident_lookup", "related_incidents"]


def test_llm_format_error_falls_back(fakes, registry: ToolRegistry) -> None:
    """Exhausted format retries fall back to the heuristic planner."""
    port = fakes.ScriptedPort({"chat_plan": [LLMFormatError("bad")]})
    outcome = LLMQueryPlanner(port, registry, max_actions=3).plan("deepfakes", [])
    assert outcome.planner == "heuristic"
    assert outcome.plan.actions[0].tool == "semantic_search"


def test_unavailable_llm_plans_heuristically_without_call(fakes, registry: ToolRegistry) -> None:
    """With the LLM disabled the planner never calls it."""
    port = fakes.ScriptedPort(available=False)
    outcome = LLMQueryPlanner(port, registry, max_actions=3).plan("deepfakes", [])
    assert outcome.planner == "heuristic"
    assert port.calls == []


@pytest.mark.parametrize(
    "question",
    [
        "How do we MITIGATE bias in hiring models?",
        "Which safeguards exist for chatbots?",
        "how to prevent data leaks",
        "What should we do about deepfakes?",
        "access controls for LLM agents",
    ],
)
def test_heuristic_plan_adds_mitigation_search(fakes, question: str) -> None:
    """Mitigation-style questions plan semantic search plus mitigation_search."""
    registry = ToolRegistry(
        [fakes.StaticTool("semantic_search"), fakes.StaticTool("mitigation_search")]
    )
    plan = HeuristicPlanner(registry, max_actions=3).plan(question, []).plan
    assert [a.tool for a in plan.actions] == ["semantic_search", "mitigation_search"]
    assert plan.actions[1].query == question


def test_heuristic_mitigation_route_respects_limits(fakes) -> None:
    """No route without the tool or keyword; max_actions keeps mitigation_search last."""
    with_tool = ToolRegistry(
        [
            fakes.StaticTool("semantic_search"),
            fakes.StaticTool("incident_lookup"),
            fakes.StaticTool("related_incidents"),
            fakes.StaticTool("mitigation_search"),
        ]
    )
    plain = HeuristicPlanner(with_tool, max_actions=3).plan("chatbot leaks data", []).plan
    assert [a.tool for a in plain.actions] == ["semantic_search"]
    capped = HeuristicPlanner(with_tool, max_actions=2).plan("mitigate #5", []).plan
    assert [a.tool for a in capped.actions] == ["incident_lookup", "mitigation_search"]
    one = HeuristicPlanner(with_tool, max_actions=1).plan("mitigate bias", []).plan
    assert [a.tool for a in one.actions] == ["mitigation_search"]
    without = ToolRegistry([fakes.StaticTool("semantic_search")])
    plan = HeuristicPlanner(without, max_actions=3).plan("mitigate bias", []).plan
    assert [a.tool for a in plan.actions] == ["semantic_search"]
