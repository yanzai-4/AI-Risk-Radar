"""ChatAgent: plan, execute tools in parallel under a deadline, compose a cited answer."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from functools import partial

from risk_radar.agent.composer import AnswerComposer
from risk_radar.agent.planner import QueryPlanner
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.schemas import PlannedAction, QueryPlan
from risk_radar.agent.tools import Evidence, ToolContext, ToolResult
from risk_radar.core.context import with_current_context
from risk_radar.core.errors import InputValidationError, RiskRadarError
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.domain.enums import AnswerMode

_logger = get_logger(__name__)

MAX_QUESTION_CHARS = 2000


@dataclass(frozen=True, slots=True)
class AgentReply:
    """The agent's answer with its evidence, plan and provenance."""

    answer: str
    citations: tuple[int, ...]
    evidence: tuple[Evidence, ...]
    plan: QueryPlan
    planner: str
    mode: AnswerMode
    follow_ups: tuple[str, ...]
    warnings: tuple[str, ...]
    llm_call_ids: tuple[str, ...]


def validate_question(question: str) -> str:
    """Return the stripped question or raise InputValidationError when blank or too long."""
    text = (question or "").strip()
    if not text:
        raise InputValidationError("question must not be blank")
    if len(text) > MAX_QUESTION_CHARS:
        raise InputValidationError(
            "question too long", details={"length": len(text), "maximum": MAX_QUESTION_CHARS}
        )
    return text


def merge_evidence(results: Sequence[ToolResult]) -> tuple[Evidence, ...]:
    """De-duplicate evidence by incident id keeping the best score; best first."""
    best: dict[int, Evidence] = {}
    for result in results:
        for item in result.evidence:
            current = best.get(item.incident_id)
            if current is None or item.score > current.score:
                best[item.incident_id] = item
    return tuple(sorted(best.values(), key=lambda e: (-e.score, e.incident_id)))


def context_turn(context: ToolResult) -> dict[str, str]:
    """Render a context result as a history turn for the planner."""
    payload = json.dumps(
        {"tool": context.tool, "data": context.data}, default=str, separators=(",", ":")
    )
    return {"role": "context", "content": payload}


class ChatAgent:
    """Orchestrates planner, tools and composer; tool failures degrade to warnings."""

    def __init__(
        self,
        registry: ToolRegistry,
        planner: QueryPlanner,
        composer: AnswerComposer,
        *,
        executor: ThreadPoolExecutor,
        tool_timeout_seconds: float,
        history_turns: int,
    ) -> None:
        """Wire the collaborators and execution limits."""
        if tool_timeout_seconds <= 0:
            raise ValueError("tool_timeout_seconds must be > 0")
        self._registry = registry
        self._planner = planner
        self._composer = composer
        self._executor = executor
        self._timeout = tool_timeout_seconds
        self._history_turns = history_turns

    def respond(
        self,
        question: str,
        history: Sequence[Mapping[str, str]] = (),
        context: ToolResult | None = None,
    ) -> AgentReply:
        """Answer a question given prior turns (`{"role", "content"}` dicts, oldest first).

        `context` (e.g. the user's risk check) is shown to the planner as a leading turn and
        handed to the composer as the first tool result, so its incidents can be cited.
        """
        text = validate_question(question)
        recent = list(history)[-self._history_turns :] if self._history_turns else []
        with log_duration(_logger, "chat agent reply") as out:
            plan_history = recent if context is None else [context_turn(context), *recent]
            planned = self._planner.plan(text, plan_history)
            results, tool_warnings = self._execute(planned.plan.actions, ToolContext(text))
            if context is not None:
                results.insert(0, context)
            evidence = merge_evidence(results)
            composed = self._composer.compose(text, recent, evidence, results, tool_warnings)
            out.update(actions=len(planned.plan.actions), evidence=len(evidence))
        answer = composed.answer
        return AgentReply(
            answer=answer.answer,
            citations=tuple(dict.fromkeys(answer.cited_incident_ids)),
            evidence=evidence,
            plan=planned.plan,
            planner=planned.planner,
            mode=composed.mode,
            follow_ups=tuple(answer.follow_up_questions),
            warnings=planned.warnings + tuple(tool_warnings) + composed.warnings,
            llm_call_ids=planned.llm_call_ids + composed.llm_call_ids,
        )

    def _execute(
        self, actions: Sequence[PlannedAction], ctx: ToolContext
    ) -> tuple[list[ToolResult], list[str]]:
        """Run all actions concurrently with one shared deadline; collect results and warnings."""
        futures: list[tuple[PlannedAction, Future[ToolResult]]] = []
        for action in actions:
            tool = self._registry.get(action.tool)
            futures.append(
                (
                    action,
                    self._executor.submit(with_current_context(partial(tool.run, action, ctx))),
                )
            )
        wait([f for _, f in futures], timeout=self._timeout)
        results: list[ToolResult] = []
        warnings: list[str] = []
        for action, future in futures:
            if not future.done():
                future.cancel()
                warnings.append(f"tool {action.tool} timed out after {self._timeout:.1f}s")
                _logger.warning(
                    "agent tool timed out", extra=kv(tool=action.tool, timeout=self._timeout)
                )
                continue
            try:
                results.append(future.result())
            except RiskRadarError as exc:
                warnings.append(f"tool {action.tool} failed: {exc.message}")
                _logger.warning(
                    "agent tool failed: %s", exc, extra=kv(tool=action.tool, code=exc.code.value)
                )
            except Exception as exc:
                warnings.append(f"tool {action.tool} failed unexpectedly")
                _logger.error("agent tool crashed", exc_info=exc, extra=kv(tool=action.tool))
        return results, warnings
