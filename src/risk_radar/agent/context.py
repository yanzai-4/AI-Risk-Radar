"""Turns a stored risk assessment into context for chat answers."""

from __future__ import annotations

from risk_radar.agent.tools import Evidence, ToolResult
from risk_radar.services.assessment import AssessmentResult

ASSESSMENT_CONTEXT_TOOL = "assessment_context"
CONTEXT_RISKS = 3
CONTEXT_MATCHES = 5
CONTEXT_DESCRIPTION_CHARS = 400


def assessment_context(result: AssessmentResult) -> ToolResult:
    """Return the check's summary, top risks and matches as a pseudo tool result."""
    matches = result.similar_incidents[:CONTEXT_MATCHES]
    data = {
        "assessment_id": result.assessment_id,
        "system_description": result.request.description[:CONTEXT_DESCRIPTION_CHARS],
        "headline": None if result.summary is None else result.summary.headline,
        "top_risks": [
            {"domain": r.domain, "level": r.level, "score": round(r.score, 4)}
            for r in result.ranked_risks[:CONTEXT_RISKS]
        ],
        "recommended_actions": [] if result.summary is None else result.summary.recommended_actions,
        "matched_incident_ids": [m.incident.incident_id for m in matches],
    }
    evidence = tuple(
        Evidence(
            incident_id=m.incident.incident_id,
            title=m.incident.title,
            snippet="matched by your risk check",
            score=m.score,
            source=ASSESSMENT_CONTEXT_TOOL,
        )
        for m in matches
    )
    return ToolResult(tool=ASSESSMENT_CONTEXT_TOOL, evidence=evidence, data=data)


__all__ = ["ASSESSMENT_CONTEXT_TOOL", "assessment_context"]
