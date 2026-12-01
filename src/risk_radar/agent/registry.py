"""Tool registry: lookup by name, prompt descriptions and plan validation."""

from __future__ import annotations

from collections.abc import Iterable

from risk_radar.agent.schemas import PlannedAction, QueryPlan
from risk_radar.agent.tools import Tool
from risk_radar.core.errors import ConfigurationError, InputValidationError, NotFoundError


class ToolRegistry:
    """Immutable set of tools keyed by name; adding a tool requires no other change."""

    def __init__(self, tools: Iterable[Tool]) -> None:
        """Index the tools by name; duplicate or empty registries are configuration errors."""
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ConfigurationError("duplicate tool name", details={"tool": tool.name})
            self._tools[tool.name] = tool
        if not self._tools:
            raise ConfigurationError("a tool registry needs at least one tool")

    @property
    def names(self) -> tuple[str, ...]:
        """Return the registered tool names in registration order."""
        return tuple(self._tools)

    def __contains__(self, name: object) -> bool:
        """Return whether a tool with this name is registered."""
        return name in self._tools

    def get(self, name: str) -> Tool:
        """Return a tool or raise NotFoundError."""
        try:
            return self._tools[name]
        except KeyError as exc:
            raise NotFoundError("unknown tool", details={"tool": name}) from exc

    def describe(self) -> list[dict[str, object]]:
        """Return the tool descriptions shown to the planner LLM."""
        return [
            {"name": t.name, "description": t.description, "required_args": list(t.required_args)}
            for t in self._tools.values()
        ]

    def validate_action(self, action: PlannedAction) -> None:
        """Raise InputValidationError for unknown tools or invalid arguments."""
        if action.tool not in self._tools:
            raise InputValidationError(
                "unknown tool", details={"tool": action.tool, "allowed": list(self._tools)}
            )
        self._tools[action.tool].validate(action)

    def plan_validator(self, plan: QueryPlan) -> None:
        """Output validator for LLM plans: raise ValueError with an actionable reason."""
        for index, action in enumerate(plan.actions):
            try:
                self.validate_action(action)
            except InputValidationError as exc:
                raise ValueError(
                    f"actions[{index}] ({action.tool!r}) is invalid: {exc} {exc.details}; "
                    f"allowed tools: {list(self._tools)}"
                ) from exc
