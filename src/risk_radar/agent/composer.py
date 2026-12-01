"""Answer composers: LLM grounded answer with a deterministic template fallback."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from risk_radar.agent.prompts import EVIDENCE_LIMIT, build_answer_messages
from risk_radar.agent.schemas import ChatAnswer
from risk_radar.agent.tools import Evidence, ToolResult
from risk_radar.core.errors import ExternalServiceError, LLMOutputError, OperationTimeoutError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.enums import AnswerMode
from risk_radar.llm.base import StructuredOutputPort

_logger = get_logger(__name__)

ANSWER_PURPOSE = "chat_answer"
TEMPLATE_INCIDENTS = 5
AIID_CITE_URL = "https://incidentdatabase.ai/cite/{incident_id}/"


@dataclass(frozen=True, slots=True)
class ComposedAnswer:
    """An answer plus how it was produced."""

    answer: ChatAnswer
    mode: AnswerMode
    llm_call_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class AnswerComposer(Protocol):
    """Turns a question and gathered evidence into a cited answer."""

    def compose(
        self,
        question: str,
        history: Sequence[Mapping[str, str]],
        evidence: Sequence[Evidence],
        results: Sequence[ToolResult],
        warnings: Sequence[str] = (),
    ) -> ComposedAnswer:
        """Return the answer for a question."""
        ...


class CitationValidator:
    """Rejects answers that are empty or cite incidents outside the evidence."""

    def __init__(self, incident_ids: Sequence[int]) -> None:
        """Capture the allowed incident ids."""
        self._ids = frozenset(incident_ids)

    def __call__(self, answer: ChatAnswer) -> None:
        """Raise ValueError with an actionable reason when the answer is not grounded."""
        if not answer.answer.strip():
            raise ValueError("answer must not be empty")
        unknown = sorted(set(answer.cited_incident_ids) - self._ids)
        if unknown:
            raise ValueError(
                f"cited_incident_ids {unknown} are not in the evidence; "
                f"allowed ids: {sorted(self._ids)}"
            )


def _statistics_line(data: Mapping[str, Any]) -> str | None:
    """Summarise risk_statistics data in one sentence, if present."""
    distribution = data.get("distribution", {}).get("rows", [])
    total = data.get("trend", {}).get("extra", {}).get("total")
    if not distribution and total is None:
        return None
    parts = [] if total is None else [f"{total} incidents in the selected period"]
    top = [f"{row.get('label', '?')}: {row.get('count', '?')}" for row in distribution[:3]]
    if top:
        parts.append("top risk domains: " + ", ".join(top))
    return "Statistics: " + "; ".join(parts) + "."


class TemplateAnswerComposer:
    """Deterministic offline answer listing the top evidence with AIID links."""

    def compose(
        self,
        question: str,
        history: Sequence[Mapping[str, str]],
        evidence: Sequence[Evidence],
        results: Sequence[ToolResult],
        warnings: Sequence[str] = (),
    ) -> ComposedAnswer:
        """Return the template answer (mode offline); `warnings` are tool failures."""
        lines: list[str] = []
        for result in results:
            if result.tool == "risk_statistics" and result.data:
                line = _statistics_line(result.data)
                if line:
                    lines.append(line)
        top = list(evidence[:TEMPLATE_INCIDENTS])
        if top:
            lines.insert(0, "Most relevant incidents from the AI Incident Database:")
            for e in top:
                url = AIID_CITE_URL.format(incident_id=e.incident_id)
                detail = f" - {e.snippet}" if e.snippet else ""
                lines.append(f"- #{e.incident_id} {e.title}{detail} ({url})")
        elif not results and warnings:
            lines.append(
                "The incident sources are currently unavailable, so no answer can be given:"
            )
            lines.extend(f"- {w}" for w in warnings)
        elif not lines:
            lines.append("No matching incidents were found in the AI Incident Database.")
        answer = ChatAnswer(
            answer="\n".join(lines),
            cited_incident_ids=[e.incident_id for e in top],
            follow_up_questions=[],
        )
        return ComposedAnswer(answer=answer, mode=AnswerMode.OFFLINE)


class LLMAnswerComposer:
    """Asks the LLM for a grounded answer; falls back to the template on failure."""

    def __init__(
        self, llm: StructuredOutputPort, *, fallback: TemplateAnswerComposer | None = None
    ) -> None:
        """Wire the structured-output port and the offline fallback."""
        self._llm = llm
        self._fallback = fallback or TemplateAnswerComposer()

    def compose(
        self,
        question: str,
        history: Sequence[Mapping[str, str]],
        evidence: Sequence[Evidence],
        results: Sequence[ToolResult],
        warnings: Sequence[str] = (),
    ) -> ComposedAnswer:
        """Return the LLM answer, or the template answer when the LLM is unusable."""
        if not self._llm.available:
            return self._fallback.compose(question, history, evidence, results, warnings)
        shown = list(evidence[:EVIDENCE_LIMIT])
        messages = build_answer_messages(question, history, shown, results, warnings)
        try:
            result = self._llm.run(
                purpose=ANSWER_PURPOSE,
                schema=ChatAnswer,
                messages=messages,
                validators=(CitationValidator([e.incident_id for e in shown]),),
            )
        except (ExternalServiceError, LLMOutputError, OperationTimeoutError) as exc:
            _logger.warning(
                "LLM answer failed, using template answer: %s",
                exc,
                extra=kv(error=type(exc).__name__),
            )
            composed = self._fallback.compose(question, history, evidence, results, warnings)
            return ComposedAnswer(
                answer=composed.answer,
                mode=composed.mode,
                warnings=("answer LLM unavailable; returned offline answer",),
            )
        return ComposedAnswer(
            answer=result.value, mode=AnswerMode.LLM, llm_call_ids=tuple(result.call_ids)
        )
