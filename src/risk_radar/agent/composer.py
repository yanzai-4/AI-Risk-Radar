"""Answer composers: LLM grounded answer with a deterministic template fallback."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Protocol

from risk_radar.agent.context import ASSESSMENT_CONTEXT_TOOL
from risk_radar.agent.prompts import (
    EVIDENCE_LIMIT,
    attribution_lines,
    build_answer_messages,
    results_attribution,
)
from risk_radar.agent.schemas import ChatAnswer, answer_schema_for
from risk_radar.agent.tools import Evidence, ToolResult
from risk_radar.core.errors import ExternalServiceError, LLMOutputError, OperationTimeoutError
from risk_radar.core.logging import get_logger, kv
from risk_radar.domain.enums import AnswerMode
from risk_radar.llm.base import StructuredOutputPort
from risk_radar.services.usage import US_ONLY_DATASETS

_logger = get_logger(__name__)

ANSWER_PURPOSE = "chat_answer"
TEMPLATE_INCIDENTS = 5
TEMPLATE_MITIGATIONS = 5
TEMPLATE_EXTERNAL = 5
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


def _mitigation_lines(data: Mapping[str, Any]) -> list[str]:
    """List the top mitigations of mitigation_search data with their sources."""
    items = list(data.get("mitigations", []))[:TEMPLATE_MITIGATIONS]
    if not items:
        return []
    lines = ["Recommended mitigations (MIT AI Risk Mitigation Repository):"]
    for m in items:
        source = m.get("source_reference") or "source n/a"
        url = f" ({m['source_url']})" if m.get("source_url") else ""
        lines.append(f"- {m.get('name', '?')} - {source}{url}")
    return lines + _attribution_lines(data)


def _attribution_lines(data: Mapping[str, Any]) -> list[str]:
    """Return the attribution lines of tool data."""
    return attribution_lines(data.get("attribution"))


def _us(metric: Mapping[str, Any]) -> str:
    """Return ' (US users)' for datasets that cover US users only."""
    return " (US users)" if metric.get("dataset") in US_ONLY_DATASETS else ""


def _usage_lines(data: Mapping[str, Any]) -> list[str]:
    """List matched work activities with their vendor metrics."""
    activities = list(data.get("activities", []))[:TEMPLATE_EXTERNAL]
    if not activities:
        return []
    lines = ["AI usage for this kind of work (vendor data, descriptive only):"]
    for a in activities:
        metrics = (
            "; ".join(
                f"{m['vendor']}{_us(m)} {m['metric']} {m['value']} {m.get('unit', '')}".rstrip()
                for m in a.get("metrics", [])[:4]
            )
            or "no vendor data"
        )
        lines.append(f"- {a.get('title', '?')} ({a.get('work_area', '?')}): {metrics}")
    return lines + _attribution_lines(data)


def _disclosure_lines(data: Mapping[str, Any]) -> list[str]:
    """List vendor-disclosed cases by title and report (no internal ids)."""
    items = list(data.get("disclosures", []))[:TEMPLATE_EXTERNAL]
    if not items:
        return []
    lines = ["Cases disclosed by the AI vendors themselves:"]
    for d in items:
        lines.append(
            f"- {d.get('title', '?')} - {d.get('report_title', '?')} ({d.get('report_url', '')})"
        )
    return lines + _attribution_lines(data)


def _atlas_lines(data: Mapping[str, Any]) -> list[str]:
    """List ATLAS techniques with their tactics."""
    items = list(data.get("techniques", []))[:TEMPLATE_EXTERNAL]
    if not items:
        return []
    lines = ["MITRE ATLAS attack techniques:"]
    for t in items:
        tactics = ", ".join(t.get("tactics", [])) or "n/a"
        lines.append(f"- {t.get('name', '?')} ({t.get('atlas_id', '?')}) - tactics: {tactics}")
    return lines + _attribution_lines(data)


def _benchmark_lines(data: Mapping[str, Any]) -> list[str]:
    """List an organization's ratings and model statistics."""
    ratings = list(data.get("ratings", []))
    models = data.get("models")
    if not data.get("found") or (not ratings and not models):
        return []
    lines = [f"External ratings of {data.get('organization', '?')}:"]
    for r in ratings[:TEMPLATE_EXTERNAL]:
        value = r.get("value_text") if r.get("value_num") is None else r.get("value_num")
        entity = r.get("rated_entity")
        rated = f" ({entity})" if entity else ""
        lines.append(f"- {r.get('source')} {r.get('edition')} {r.get('metric')}{rated}: {value}")
    if models:
        lines.append(
            f"- Epoch AI: {models.get('notable_models')} notable models, latest "
            f"{models.get('latest_model') or 'n/a'}"
        )
    return lines + _attribution_lines(data)


_EXTERNAL_FORMATTERS = MappingProxyType(
    {
        "ai_usage": _usage_lines,
        "vendor_disclosures": _disclosure_lines,
        "atlas_techniques": _atlas_lines,
        "company_benchmarks": _benchmark_lines,
    }
)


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
        mitigation_lines: list[str] = []
        external_lines: list[str] = []
        for result in results:
            if result.tool == ASSESSMENT_CONTEXT_TOOL and result.data.get("headline"):
                lines.append(f"Your risk check: {result.data['headline']}")
            elif result.tool == "risk_statistics" and result.data:
                line = _statistics_line(result.data)
                if line:
                    lines.append(line)
            elif result.tool == "mitigation_search" and result.data:
                mitigation_lines += _mitigation_lines(result.data)
            elif result.tool in _EXTERNAL_FORMATTERS and result.data:
                external_lines += _EXTERNAL_FORMATTERS[result.tool](result.data)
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
        elif not lines and not mitigation_lines and not external_lines:
            lines.append("No matching incidents were found in the AI Incident Database.")
        lines += mitigation_lines
        lines += external_lines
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
        shown_ids = [e.incident_id for e in shown]
        messages = build_answer_messages(question, history, shown, results, warnings)
        try:
            result = self._llm.run(
                purpose=ANSWER_PURPOSE,
                schema=answer_schema_for(shown_ids),
                messages=messages,
                validators=(CitationValidator(shown_ids),),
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
        answer = ChatAnswer.model_validate(result.value.model_dump())
        missing = [line for line in results_attribution(results) if line not in answer.answer]
        if missing:
            answer = answer.model_copy(
                update={"answer": "\n\n".join([answer.answer, "\n".join(missing)])}
            )
        return ComposedAnswer(
            answer=answer,
            mode=AnswerMode.LLM,
            llm_call_ids=tuple(result.call_ids),
        )
