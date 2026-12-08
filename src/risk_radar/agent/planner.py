"""Query planners: LLM structured plan with a deterministic heuristic fallback."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from risk_radar.agent.prompts import build_plan_messages
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.schemas import PlannedAction, QueryPlan, build_plan_schema, make_action
from risk_radar.core.errors import (
    ConfigurationError,
    ExternalServiceError,
    LLMOutputError,
    OperationTimeoutError,
)
from risk_radar.core.logging import get_logger, kv
from risk_radar.llm.base import StructuredOutputPort

_logger = get_logger(__name__)

PLAN_PURPOSE = "chat_plan"
SEARCH_TOOL = "semantic_search"
LOOKUP_TOOL = "incident_lookup"
RELATED_TOOL = "related_incidents"
MITIGATION_TOOL = "mitigation_search"
_MITIGATION_INTENT = re.compile(
    r"\b(?:mitigat\w*|safeguards?|prevent\w*|controls?|what\s+should\s+we\s+do)\b", re.I
)
USAGE_TOOL = "ai_usage"
DISCLOSURE_TOOL = "vendor_disclosures"
ATLAS_TOOL = "atlas_techniques"
BENCHMARK_TOOL = "company_benchmarks"
_USAGE_INTENT = re.compile(r"\b(?:usage|adoption|adopt\w*|automat\w*)\b", re.I)
_DISCLOSURE_INTENT = re.compile(r"\b(?:disclos\w*|threat\s+reports?|misuse\w*|misalign\w*)\b", re.I)
_ATLAS_INTENT = re.compile(r"\b(?:attack\s+techniques?|atlas)\b", re.I)
_BENCHMARK_INTENT = re.compile(r"\b(?:ratings?|transparency\s+index|safety\s+index)\b", re.I)
_VENDOR_NAME = re.compile(r"\b(openai|anthropic|google|microsoft|meta)\b", re.I)
#: Capitalised words that are not organization names on their own.
_GENERIC_WORDS = frozenset({"ai", "ml", "llm", "llms", "the", "a", "an", "it", "us", "eu", "uk"})
#: A name word: starts with a capital, or contains one after lower-case letters (xAI, iFlytek).
_NAME_WORD = r"(?:[A-Z][\w.&-]*|[a-z][a-z0-9]*[A-Z][\w.&-]*)"
_ORG_AFTER = re.compile(rf"\b(?:of|for|from|by)\s+({_NAME_WORD}(?:\s+{_NAME_WORD})*)")


def organization_name(question: str) -> str | None:
    """Return a vendor name (lower case) or a capitalised name after of/for/from/by, else None."""
    vendor = _VENDOR_NAME.search(question)
    if vendor is not None:
        return vendor.group(1).lower()
    for named in _ORG_AFTER.finditer(question):
        name = named.group(1)
        if any(word.lower() not in _GENERIC_WORDS for word in name.split()):
            return name
    return None


_INCIDENT_ID = re.compile(r"(?:#\s*|\bincident\s+(?:#\s*|id\s+|no\.?\s*)?)(\d{1,7})\b", re.I)


@dataclass(frozen=True, slots=True)
class PlanOutcome:
    """A plan plus how it was produced."""

    plan: QueryPlan
    planner: str
    llm_call_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class QueryPlanner(Protocol):
    """Turns a question (and recent history) into tool actions."""

    def plan(self, question: str, history: Sequence[Mapping[str, str]]) -> PlanOutcome:
        """Return the plan for a question."""
        ...


def parse_incident_ids(text: str) -> list[int]:
    """Return incident ids referenced as `#123` or `incident 123`, in order, without repeats."""
    return list(dict.fromkeys(int(m) for m in _INCIDENT_ID.findall(text)))


class HeuristicPlanner:
    """Deterministic planner: explicit incident ids → lookup + related, else semantic search."""

    def __init__(self, registry: ToolRegistry, *, max_actions: int) -> None:
        """Require the semantic search tool, which is the universal fallback action."""
        if SEARCH_TOOL not in registry:
            raise ConfigurationError("heuristic planner needs the semantic_search tool")
        if max_actions < 1:
            raise ConfigurationError("max_actions must be >= 1")
        self._registry = registry
        self._max_actions = max_actions

    def plan(self, question: str, history: Sequence[Mapping[str, str]]) -> PlanOutcome:
        """Build the plan from incident ids, then add tools whose keywords appear."""
        actions: list[PlannedAction] = []
        ids = parse_incident_ids(question)
        for incident_id in ids:
            for tool in (LOOKUP_TOOL, RELATED_TOOL):
                if tool in self._registry:
                    actions.append(make_action(tool, incident_id=incident_id))
        if not actions:
            actions.append(make_action(SEARCH_TOOL, query=question))
            intent = "find similar incidents"
        else:
            intent = f"explain incident(s) {', '.join(str(i) for i in ids)}"
        extras: list[PlannedAction] = []
        for tool, pattern, label in (
            (MITIGATION_TOOL, _MITIGATION_INTENT, "recommend mitigations"),
            (USAGE_TOOL, _USAGE_INTENT, "describe AI usage"),
            (DISCLOSURE_TOOL, _DISCLOSURE_INTENT, "list vendor-disclosed cases"),
            (ATLAS_TOOL, _ATLAS_INTENT, "list ATLAS attack techniques"),
        ):
            if tool in self._registry and pattern.search(question):
                extras.append(make_action(tool, query=question))
                intent += f" and {label}"
        organization = organization_name(question)
        if (
            BENCHMARK_TOOL in self._registry
            and organization is not None
            and _BENCHMARK_INTENT.search(question)
        ):
            extras.append(make_action(BENCHMARK_TOOL, organization=organization))
            intent += " and show company ratings"
        if extras:
            keep = max(self._max_actions - len(extras), 1)
            actions = [*actions[:keep], *extras][: self._max_actions]
        plan = QueryPlan(intent=intent, actions=actions[: self._max_actions])
        return PlanOutcome(plan=plan, planner="heuristic")


class LLMQueryPlanner:
    """Asks the LLM for a structured plan; falls back to the heuristic planner on failure."""

    def __init__(
        self, llm: StructuredOutputPort, registry: ToolRegistry, *, max_actions: int
    ) -> None:
        """Build the per-registry plan schema and the heuristic fallback."""
        self._llm = llm
        self._registry = registry
        self._max_actions = max_actions
        self._schema = build_plan_schema(registry.names, max_actions=max_actions)
        self._fallback = HeuristicPlanner(registry, max_actions=max_actions)

    def plan(self, question: str, history: Sequence[Mapping[str, str]]) -> PlanOutcome:
        """Return the LLM plan, or the heuristic plan when the LLM is unusable."""
        if not self._llm.available:
            return self._fallback.plan(question, history)
        messages = build_plan_messages(
            question, history, self._registry.describe(), max_actions=self._max_actions
        )
        try:
            result = self._llm.run(
                purpose=PLAN_PURPOSE,
                schema=self._schema,
                messages=messages,
                validators=(self._registry.plan_validator,),
            )
        except (ExternalServiceError, LLMOutputError, OperationTimeoutError) as exc:
            _logger.warning(
                "LLM planning failed, using heuristic plan: %s",
                exc,
                extra=kv(error=type(exc).__name__),
            )
            outcome = self._fallback.plan(question, history)
            return PlanOutcome(
                plan=outcome.plan,
                planner=outcome.planner,
                warnings=("planning LLM unavailable; used heuristic plan",),
            )
        plan = QueryPlan.model_validate(result.value.model_dump())
        return PlanOutcome(plan=plan, planner="llm", llm_call_ids=tuple(result.call_ids))
