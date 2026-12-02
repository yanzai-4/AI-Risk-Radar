"""Per-request citation schemas reach the client as integer/string enums."""

from __future__ import annotations

import json

import pytest

from risk_radar.agent.schemas import answer_schema_for
from risk_radar.core.errors import LLMFormatError
from risk_radar.llm.base import LLMMessage
from risk_radar.llm.schema import strict_schema_for
from risk_radar.services.summary import SummaryCitationValidator, summary_schema_for

DT = "1. Discrimination and Toxicity"
SAFETY = "7. AI system safety, failures, and limitations"
MESSAGES = [LLMMessage("user", "summarise")]


def _summary(ids: list[int], domain: str = DT) -> str:
    """Return summary JSON citing `ids` under `domain`."""
    return json.dumps(
        {
            "headline": "h",
            "key_risks": [{"risk_domain": domain, "rationale": "r", "cited_incident_ids": ids}],
            "recommended_actions": ["a"],
        }
    )


def test_summary_schema_restricts_ids_and_domains() -> None:
    """Ids become an integer enum and domains a string enum; the schema name is stable."""
    fmt = strict_schema_for(summary_schema_for([37, 95, 37], [DT]))
    assert fmt.name == "AssessmentSummary"
    props = fmt.schema["$defs"]["KeyRisk"]["properties"]
    assert props["cited_incident_ids"]["items"] == {"type": "integer", "enum": [37, 95]}
    assert props["risk_domain"] == {"type": "string", "enum": [DT], "title": "Risk Domain"}
    with pytest.raises(ValueError, match="ranked domain"):
        summary_schema_for([1], [])


def test_answer_schema_restricts_ids_or_forces_empty() -> None:
    """Chat citations are an enum of shown ids; without evidence only an empty list fits."""
    fmt = strict_schema_for(answer_schema_for([7, 8]))
    assert fmt.name == "ChatAnswer"
    assert fmt.schema["properties"]["cited_incident_ids"]["items"] == {
        "type": "integer",
        "enum": [7, 8],
    }
    empty = strict_schema_for(answer_schema_for([])).schema["properties"]["cited_incident_ids"]
    assert empty["maxItems"] == 0
    with pytest.raises(ValueError, match="at most 0"):
        answer_schema_for([]).model_validate(
            {"answer": "x", "cited_incident_ids": [1], "follow_up_questions": []}
        )


def test_runner_sends_restricted_schema_and_rejects_foreign_ids(
    make_runner, client, make_raw
) -> None:
    """The client receives the enum schema; ids outside the prompt fail schema validation."""
    client.script = [make_raw(_summary([628])), make_raw(_summary([37]))]
    schema = summary_schema_for([37, 95], [DT])
    result = make_runner(format_retries=1).run(
        purpose="assessment_summary",
        schema=schema,
        messages=MESSAGES,
        validators=(SummaryCitationValidator([37, 95], [DT]),),
    )
    sent = client.formats[0].schema["$defs"]["KeyRisk"]["properties"]
    assert sent["cited_incident_ids"]["items"]["enum"] == [37, 95]
    assert result.value.key_risks[0].cited_incident_ids == [37]
    assert "schema validation failed" in client.calls[1][-1].content


def test_runner_rejects_unranked_domain(make_runner, client, make_raw) -> None:
    """A domain outside the ranking can no longer pass the schema."""
    client.script = [make_raw(_summary([37], SAFETY))]
    with pytest.raises(LLMFormatError):
        make_runner(format_retries=0).run(
            purpose="assessment_summary",
            schema=summary_schema_for([37], [DT]),
            messages=MESSAGES,
        )
