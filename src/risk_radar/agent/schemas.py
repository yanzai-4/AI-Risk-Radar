"""Structured LLM schemas of the chat agent: query plan and grounded answer."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, create_model

from risk_radar.services.summary import RiskDomainLabel, id_list_type

MAX_FOLLOW_UPS = 3


class PlannedAction(BaseModel):
    """One tool invocation chosen by a planner; every field is present, unused ones are null."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tool: str
    query: str | None
    incident_id: int | None
    organization: str | None
    year_from: int | None
    year_to: int | None
    risk_domain: RiskDomainLabel | None
    limit: int | None


class QueryPlan(BaseModel):
    """The intent of a question plus the tool actions that gather its evidence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    intent: str
    actions: list[PlannedAction] = Field(min_length=1)


class ChatAnswer(BaseModel):
    """A grounded answer with the incident ids it cites and optional follow-up questions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer: str
    cited_incident_ids: list[int]
    follow_up_questions: list[str] = Field(max_length=MAX_FOLLOW_UPS)


def answer_schema_for(incident_ids: Sequence[int]) -> type[ChatAnswer]:
    """Return a ChatAnswer subclass citing only `incident_ids` (empty list when there are none)."""
    return create_model(
        "ChatAnswer", __base__=ChatAnswer, cited_incident_ids=id_list_type(incident_ids)
    )


def make_action(tool: str, **fields: Any) -> PlannedAction:
    """Return a PlannedAction with every unspecified argument set to None."""
    values: dict[str, Any] = dict.fromkeys(PlannedAction.model_fields, None)
    values.update(fields, tool=tool)
    return PlannedAction(**values)


def build_plan_schema(tool_names: Sequence[str], *, max_actions: int) -> type[QueryPlan]:
    """Return a QueryPlan subclass whose `tool` is a Literal of the registered names."""
    names = tuple(tool_names)
    if not names:
        raise ValueError("at least one tool must be registered")
    action_cls = create_model(
        "PlannedAction",
        __base__=PlannedAction,
        tool=(Literal[names], ...),  # type: ignore[valid-type]
    )
    return create_model(
        "QueryPlan",
        __base__=QueryPlan,
        actions=(list[action_cls], Field(min_length=1, max_length=max_actions)),  # type: ignore[valid-type]
    )
