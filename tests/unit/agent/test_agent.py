"""Tests for the composers, the ChatAgent and the ChatService."""

from __future__ import annotations

import json
import threading

import pytest

from risk_radar.agent.agent import ChatAgent, merge_evidence
from risk_radar.agent.composer import (
    CitationValidator,
    LLMAnswerComposer,
    TemplateAnswerComposer,
)
from risk_radar.agent.planner import HeuristicPlanner, LLMQueryPlanner
from risk_radar.agent.registry import ToolRegistry
from risk_radar.agent.schemas import ChatAnswer, QueryPlan, make_action
from risk_radar.agent.service import ChatService
from risk_radar.agent.tools import ToolResult
from risk_radar.core.context import bind_context, current_request_id
from risk_radar.core.errors import (
    CircuitOpenError,
    InputValidationError,
    LLMFormatError,
    NotFoundError,
    OperationTimeoutError,
    RiskRadarError,
)
from risk_radar.domain.enums import AnswerMode


def _answer(text: str, cited: list[int]) -> ChatAnswer:
    """Build a chat answer."""
    return ChatAnswer(answer=text, cited_incident_ids=cited, follow_up_questions=["more?"])


def _agent(registry, planner, composer, executor, *, timeout: float = 2.0) -> ChatAgent:
    """Build an agent with test limits."""
    return ChatAgent(
        registry,
        planner,
        composer,
        executor=executor,
        tool_timeout_seconds=timeout,
        history_turns=4,
    )


def test_citation_validator(fakes) -> None:
    """Unknown citations and empty answers are rejected; grounded answers pass."""
    validator = CitationValidator([1, 2])
    validator(_answer("ok", [1]))
    with pytest.raises(ValueError, match=r"\[3\]"):
        validator(_answer("ok", [1, 3]))
    with pytest.raises(ValueError, match="empty"):
        validator(_answer("  ", []))


def test_llm_composer_rejects_unknown_citation_and_falls_back(fakes) -> None:
    """A citation outside the evidence → format error → offline template answer."""
    port = fakes.ScriptedPort({"chat_answer": [_answer("see #99", [99])]})
    composed = LLMAnswerComposer(port).compose("q", [], [fakes.ev(1, 0.9)], [])
    assert composed.mode is AnswerMode.OFFLINE
    assert composed.answer.cited_incident_ids == [1]
    assert composed.warnings


def test_llm_composer_success(fakes) -> None:
    """A grounded LLM answer is returned in llm mode with its call ids."""
    port = fakes.ScriptedPort({"chat_answer": [_answer("Incident 1 shows bias.", [1])]})
    composed = LLMAnswerComposer(port).compose(
        "q", [{"role": "user", "content": "hi"}], [fakes.ev(1, 0.9)], []
    )
    assert composed.mode is AnswerMode.LLM
    assert composed.llm_call_ids == ("chat_answer-1",)
    assert '"hi"' in port.calls[0]["messages"][1].content


def test_template_composer_lists_links_and_handles_empty(fakes) -> None:
    """The template cites the top evidence with AIID links; no evidence gives a clear message."""
    composed = TemplateAnswerComposer().compose("q", [], [fakes.ev(7, 0.5)], [])
    assert "https://incidentdatabase.ai/cite/7/" in composed.answer.answer
    assert composed.answer.cited_incident_ids == [7]
    empty = TemplateAnswerComposer().compose("q", [], [], [])
    assert "No matching incidents" in empty.answer.answer
    stats = ToolResult(
        tool="risk_statistics",
        data={
            "trend": {"extra": {"total": 12}},
            "distribution": {"rows": [{"label": "x", "count": 3}]},
        },
    )
    with_stats = TemplateAnswerComposer().compose("q", [], [], [stats])
    assert "12 incidents" in with_stats.answer.answer
    assert "x: 3" in with_stats.answer.answer


def test_merge_evidence_keeps_best_score() -> None:
    """Duplicates collapse to the highest score and results are sorted best first."""
    from risk_radar.agent.tools import Evidence

    def item(i: int, s: float, src: str) -> Evidence:
        """Build evidence."""
        return Evidence(incident_id=i, title="t", snippet="", score=s, source=src)

    merged = merge_evidence(
        [
            ToolResult(tool="a", evidence=(item(1, 0.4, "a"), item(2, 0.7, "a"))),
            ToolResult(tool="b", evidence=(item(1, 0.9, "b"),)),
        ]
    )
    assert [(e.incident_id, e.source) for e in merged] == [(1, "b"), (2, "a")]


class _FixedPlanner:
    """Planner returning a fixed plan over the given tool names."""

    def __init__(self, *tools: str) -> None:
        """Store tool names."""
        self._tools = tools

    def plan(self, question, history):
        """Return one action per tool."""
        from risk_radar.agent.planner import PlanOutcome

        actions = [make_action(t) for t in self._tools]
        return PlanOutcome(plan=QueryPlan(intent="i", actions=actions), planner="fixed")


def test_timed_out_tool_becomes_warning(fakes, executor) -> None:
    """One slow tool times out while the other's evidence is still used."""
    gate = threading.Event()
    registry = ToolRegistry(
        [
            fakes.StaticTool("fast", [fakes.ev(1, 0.8)]),
            fakes.StaticTool("slow", [fakes.ev(2, 0.9)], block=gate),
        ]
    )
    agent = _agent(
        registry, _FixedPlanner("fast", "slow"), TemplateAnswerComposer(), executor, timeout=0.2
    )
    try:
        reply = agent.respond("question")
    finally:
        gate.set()
    assert [e.incident_id for e in reply.evidence] == [1]
    assert any("slow" in w and "timed out" in w for w in reply.warnings)


def test_failing_tool_becomes_warning(fakes, executor) -> None:
    """A tool raising a domain error does not fail the reply."""
    registry = ToolRegistry(
        [
            fakes.StaticTool("ok", [fakes.ev(1, 0.8)]),
            fakes.StaticTool("bad", error=RiskRadarError("graph down")),
        ]
    )
    reply = _agent(
        registry, _FixedPlanner("ok", "bad"), TemplateAnswerComposer(), executor
    ).respond("q")
    assert reply.citations == (1,)
    assert any("graph down" in w for w in reply.warnings)


def test_request_context_visible_in_tool_threads(fakes, executor) -> None:
    """Tools observe the caller's request id."""
    seen: list[str | None] = []
    registry = ToolRegistry(
        [fakes.StaticTool("probe", probe=lambda: seen.append(current_request_id()))]
    )
    agent = _agent(registry, _FixedPlanner("probe"), TemplateAnswerComposer(), executor)
    with bind_context(request_id="req-42"):
        agent.respond("q")
    assert seen == ["req-42"]


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
def test_invalid_questions_rejected(fakes, executor, question: str) -> None:
    """Blank or too long questions are input errors."""
    registry = ToolRegistry([fakes.StaticTool("semantic_search")])
    agent = _agent(registry, _FixedPlanner("semantic_search"), TemplateAnswerComposer(), executor)
    with pytest.raises(InputValidationError):
        agent.respond(question)


def _search_registry(fakes) -> ToolRegistry:
    """Registry with a semantic search tool over fixed hits."""
    from risk_radar.agent.tools import SemanticSearchTool

    return ToolRegistry([SemanticSearchTool(fakes.FakeSearch([(3, 0.9), (4, 0.6)]))])


def test_offline_end_to_end(fakes, executor) -> None:
    """With the LLM unavailable the agent plans heuristically and answers offline."""
    port = fakes.ScriptedPort(available=False)
    registry = _search_registry(fakes)
    agent = _agent(
        registry, LLMQueryPlanner(port, registry, max_actions=3), LLMAnswerComposer(port), executor
    )
    reply = agent.respond("chatbot gives medical advice")
    assert reply.mode is AnswerMode.OFFLINE
    assert reply.planner == "heuristic"
    assert reply.citations == (3, 4)
    assert reply.llm_call_ids == ()
    assert port.calls == []


def test_llm_end_to_end_with_fallback_plan(fakes, executor) -> None:
    """Planner format error falls back; the composer still answers via the LLM."""
    port = fakes.ScriptedPort(
        {"chat_plan": [LLMFormatError("bad")], "chat_answer": [_answer("Incident 3.", [3])]}
    )
    registry = _search_registry(fakes)
    agent = _agent(
        registry, LLMQueryPlanner(port, registry, max_actions=3), LLMAnswerComposer(port), executor
    )
    reply = agent.respond("q")
    assert reply.mode is AnswerMode.LLM
    assert reply.planner == "heuristic"
    assert reply.citations == (3,)
    assert reply.follow_ups == ("more?",)
    assert reply.llm_call_ids == ("chat_answer-1",)


@pytest.fixture
def chat(fakes, executor, sqlite_db) -> ChatService:
    """Chat service over SQLite with an offline agent."""
    port = fakes.ScriptedPort(available=False)
    registry = _search_registry(fakes)
    agent = _agent(
        registry,
        HeuristicPlanner(registry, max_actions=3),
        LLMAnswerComposer(port),
        executor,
    )
    return ChatService(sqlite_db, agent, history_turns=4)


def test_chat_service_round_trip(chat: ChatService, sqlite_db) -> None:
    """Both messages are stored; the assistant row keeps plan, evidence and citations."""
    from risk_radar.db.unit_of_work import UnitOfWork

    session_id = chat.create_session("  My chat  ")
    turn = chat.send(session_id, "  deepfake scams  ")
    assert turn.mode == "offline"
    assert turn.citations == (3, 4)
    assert turn.to_dict()["evidence"][0]["incident_id"] == 3
    messages = chat.messages(session_id)
    assert next((m.role, m.content) for m in messages) == ("user", "deepfake scams")
    assert messages[1].message_id == turn.message_id
    assert messages[1].citations == (3, 4)
    with UnitOfWork(sqlite_db) as uow:
        row = uow.chat.recent_messages(session_id, limit=1)[0]
        assert row.plan["planner"] == "heuristic"
        assert row.plan["actions"][0]["tool"] == "semantic_search"
        assert row.evidence[1]["incident_id"] == 4
        assert uow.chat.require_session(session_id).title == "My chat"


def test_chat_service_passes_history(chat: ChatService, fakes, executor, sqlite_db) -> None:
    """Earlier turns reach the agent as history."""
    seen: list[list[dict]] = []

    class _Recording(TemplateAnswerComposer):
        """Template composer recording the history it receives."""

        def compose(self, question, history, evidence, results, warnings=()):
            """Record history then delegate."""
            seen.append(list(history))
            return super().compose(question, history, evidence, results, warnings)

    registry = _search_registry(fakes)
    agent = _agent(registry, HeuristicPlanner(registry, max_actions=3), _Recording(), executor)
    service = ChatService(sqlite_db, agent, history_turns=4)
    session_id = service.create_session()
    service.send(session_id, "first")
    service.send(session_id, "second")
    assert seen[0] == []
    assert [h["role"] for h in seen[1]] == ["user", "assistant"]
    assert seen[1][0]["content"] == "first"


def test_deleted_or_unknown_session_not_found(chat: ChatService) -> None:
    """Soft-deleted and unknown sessions raise NotFoundError for every operation."""
    session_id = chat.create_session()
    chat.send(session_id, "hello")
    chat.delete_session(session_id)
    with pytest.raises(NotFoundError):
        chat.send(session_id, "again")
    with pytest.raises(NotFoundError):
        chat.messages(session_id)
    with pytest.raises(NotFoundError):
        chat.delete_session(session_id)
    with pytest.raises(NotFoundError):
        chat.send("missing", "hi")


def test_chat_service_rejects_invalid_input(chat: ChatService) -> None:
    """Blank messages and bad limits are input errors and nothing is stored."""
    session_id = chat.create_session()
    with pytest.raises(InputValidationError):
        chat.send(session_id, "   ")
    with pytest.raises(InputValidationError):
        chat.messages(session_id, limit=0)
    assert chat.messages(session_id) == []


class _BrokenAgent:
    """Agent fake that fails once, then delegates."""

    def __init__(self, inner) -> None:
        """Wrap a real agent."""
        self._inner = inner
        self.fail = True
        self.histories: list[list[dict]] = []

    def respond(self, question, history=(), context=None):
        """Record history, then fail or delegate."""
        self.histories.append(list(history))
        if self.fail:
            raise RiskRadarError("database down")
        return self._inner.respond(question, history, context)


def test_agent_failure_persists_nothing(fakes, executor, sqlite_db) -> None:
    """A failing agent stores no messages; the next send sees unchanged history."""
    registry = _search_registry(fakes)
    inner = _agent(
        registry, HeuristicPlanner(registry, max_actions=3), TemplateAnswerComposer(), executor
    )
    broken = _BrokenAgent(inner)
    service = ChatService(sqlite_db, broken, history_turns=4)
    session_id = service.create_session()
    with pytest.raises(RiskRadarError, match="database down"):
        service.send(session_id, "first")
    assert service.messages(session_id) == []
    broken.fail = False
    service.send(session_id, "second")
    assert broken.histories[1] == []
    assert next((m.role, m.content) for m in service.messages(session_id)) == ("user", "second")


def test_successful_send_stores_two_rows_in_order(chat: ChatService) -> None:
    """One send stores exactly the user then the assistant message."""
    session_id = chat.create_session()
    turn = chat.send(session_id, "hello")
    messages = chat.messages(session_id)
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[1].message_id == turn.message_id


@pytest.mark.parametrize(
    "error",
    [OperationTimeoutError("llm slow"), CircuitOpenError("circuit open")],
)
def test_llm_timeout_or_open_circuit_falls_back(fakes, executor, error) -> None:
    """Timeouts and open circuits in both LLM calls degrade to heuristic plan + offline answer."""
    port = fakes.ScriptedPort({"chat_plan": [error], "chat_answer": [error]})
    registry = _search_registry(fakes)
    agent = _agent(
        registry, LLMQueryPlanner(port, registry, max_actions=3), LLMAnswerComposer(port), executor
    )
    reply = agent.respond("q")
    assert reply.planner == "heuristic"
    assert reply.mode is AnswerMode.OFFLINE
    assert len(reply.warnings) == 2


def test_all_tools_failed_reports_unavailable(fakes, executor) -> None:
    """When every tool fails the offline answer reports unavailability, not absence."""
    registry = ToolRegistry([fakes.StaticTool("bad", error=RiskRadarError("graph down"))])
    reply = _agent(registry, _FixedPlanner("bad"), TemplateAnswerComposer(), executor).respond("q")
    assert "currently unavailable" in reply.answer
    assert "graph down" in reply.answer
    assert "No matching incidents" not in reply.answer


def test_llm_prompt_lists_unavailable_tools(fakes) -> None:
    """Tool failures reach the answer prompt."""
    port = fakes.ScriptedPort({"chat_answer": [_answer("Sources unavailable.", [])]})
    LLMAnswerComposer(port).compose("q", [], [], [], ["tool x timed out"])
    assert "tool x timed out" in port.calls[0]["messages"][1].content


MITIGATION_DATA = {
    "mitigations": [
        {
            "mitigation_id": "M1",
            "name": "Red teaming",
            "source_reference": "Smith 2024",
            "source_url": "https://example.org/m1",
        }
    ],
    "attribution": "CC BY 4.0 attribution",
}


def test_template_composer_lists_mitigations(fakes) -> None:
    """Mitigation results are listed with sources; citations stay incident-only."""
    result = ToolResult(tool="mitigation_search", data=MITIGATION_DATA)
    composed = TemplateAnswerComposer().compose("q", [], [fakes.ev(7, 0.5)], [result])
    text = composed.answer.answer
    assert "- Red teaming - Smith 2024 (https://example.org/m1)" in text
    assert "CC BY 4.0 attribution" in text
    assert composed.answer.cited_incident_ids == [7]
    only = TemplateAnswerComposer().compose("q", [], [], [result])
    assert "No matching incidents" not in only.answer.answer
    assert "Red teaming" in only.answer.answer


def test_llm_prompt_includes_mitigation_data(fakes) -> None:
    """The answer prompt carries mitigation data and the instruction to recommend it."""
    port = fakes.ScriptedPort({"chat_answer": [_answer("Use red teaming.", [])]})
    result = ToolResult(tool="mitigation_search", data=MITIGATION_DATA)
    LLMAnswerComposer(port).compose("q", [], [], [result])
    system, user = port.calls[0]["messages"]
    assert "mitigations" in system.content
    assert "Red teaming" in user.content


def test_llm_prompt_keeps_mitigations_despite_large_tool_data(fakes) -> None:
    """Large other tool data cannot truncate mitigations away; entries are compacted."""
    port = fakes.ScriptedPort({"chat_answer": [_answer("ok", [])]})
    big = ToolResult(tool="risk_statistics", data={"blob": "x" * 10_000})
    mitigation = ToolResult(tool="mitigation_search", data=MITIGATION_DATA)
    LLMAnswerComposer(port).compose("q", [], [], [big, mitigation])
    payload = json.loads(port.calls[0]["messages"][1].content)
    entries = json.loads(payload["mitigations"])
    assert entries == [{"mitigation_id": "M1", "name": "Red teaming", "source": "Smith 2024"}]
    assert "mitigation_search" not in payload["tool_data"]


def _stored_assessment(sqlite_db, assessment_id: str) -> None:
    """Persist a minimal assessment that matched incidents 3 and 4."""
    from datetime import UTC, datetime

    from risk_radar.db.unit_of_work import UnitOfWork
    from risk_radar.domain.models import IncidentSummary, SimilarIncident
    from risk_radar.services.assessment import AssessmentResult
    from risk_radar.services.models import AssessmentRequest, RankedRisk
    from risk_radar.services.summary import AssessmentSummary, KeyRisk

    domain = "4. Malicious Actors & Misuse"
    result = AssessmentResult(
        assessment_id=assessment_id,
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        input_hash="h",
        request=AssessmentRequest(description="voice cloning app"),
        similar_incidents=tuple(
            SimilarIncident(IncidentSummary(i, f"Incident {i}", None, 2024, None), 0.9 - i / 10)
            for i in (3, 4)
        ),
        ranked_risks=(
            RankedRisk(domain=domain, score=0.4, classifier_probability=None, neighbour_share=0.4),
        ),
        subdomains=(),
        checklist=(),
        summary=AssessmentSummary(
            headline="Misuse for fraud is the top risk",
            key_risks=[KeyRisk(risk_domain=domain, rationale="r", cited_incident_ids=[3])],
            recommended_actions=["Add consent checks"],
        ),
        mode=AnswerMode.OFFLINE,
        warnings=(),
        data_version="v",
        model_version=None,
    )
    with UnitOfWork(sqlite_db) as uow:
        uow.assessments.save(
            assessment_id=assessment_id,
            input_hash="h",
            input_text="voice cloning app",
            parameters={},
            result=result.to_dict(),
            data_version="v",
            model_version=None,
            mode="offline",
        )


def test_session_with_assessment_uses_it_as_context(fakes, executor, sqlite_db) -> None:
    """A linked check reaches the agent: its headline and matches appear in the answer."""
    from risk_radar.agent.context import ASSESSMENT_CONTEXT_TOOL

    registry = _search_registry(fakes)
    inner = _agent(
        registry, HeuristicPlanner(registry, max_actions=3), TemplateAnswerComposer(), executor
    )
    recorder = _BrokenAgent(inner)
    recorder.fail = False
    service = ChatService(sqlite_db, recorder, history_turns=4)
    assessment_id = "6f1c1d4e-1b7e-4a39-9d2a-0d3c0b3f5a10"
    _stored_assessment(sqlite_db, assessment_id)
    session_id = service.create_session(assessment_id=assessment_id.upper())
    turn = service.send(session_id, "what should I fix first?")
    assert "Your risk check: Misuse for fraud is the top risk" in turn.answer
    sources = {e.incident_id: e.source for e in turn.evidence}
    assert {3, 4} <= set(sources)
    plain = ChatService(sqlite_db, recorder, history_turns=4)
    other = plain.send(plain.create_session(), "what should I fix first?")
    assert "Your risk check" not in other.answer
    assert ASSESSMENT_CONTEXT_TOOL not in {e.source for e in other.evidence}


def test_session_assessment_id_validated(chat: ChatService) -> None:
    """Non-UUID ids are a validation error; unknown UUIDs are not found."""
    with pytest.raises(InputValidationError):
        chat.create_session(assessment_id="not-a-uuid")
    with pytest.raises(NotFoundError):
        chat.create_session(assessment_id="00000000-0000-0000-0000-000000000000")


def test_llm_answer_gets_missing_attribution_lines(fakes) -> None:
    """Attribution lines of the tool results are appended to an LLM answer that lacks them."""
    port = fakes.ScriptedPort({"chat_answer": [_answer("Incident 1 shows bias.\nLine A", [1])]})
    results = [ToolResult(tool="ai_usage", data={"attribution": ["Line A", "Line B"]})]
    composed = LLMAnswerComposer(port).compose("q", [], [fakes.ev(1, 0.9)], results)
    assert composed.mode is AnswerMode.LLM
    assert composed.answer.answer == "Incident 1 shows bias.\nLine A\n\nLine B"
