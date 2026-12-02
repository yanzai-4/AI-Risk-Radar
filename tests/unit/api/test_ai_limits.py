"""Over the AI usage limits, assessments and chat still succeed offline and say so (`notice`)."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from risk_radar.api import create_app
from risk_radar.container import Container
from risk_radar.core.config import AiLimitSettings
from risk_radar.core.errors import LLMUnavailableError
from risk_radar.llm.usage import AI_LIMIT_NOTICE, AiUsageGuard

API = "/api/v1"


class FailingLLM:
    """Configured LLM whose calls fail, so the service falls back and the calls can be counted."""

    available = True

    def __init__(self) -> None:
        """Start with no calls."""
        self.calls = 0

    def run(self, **kwargs: Any) -> Any:
        """Count the call and fail like an outage."""
        self.calls += 1
        raise LLMUnavailableError("outage")


def limited_client(container: Container, llm: FailingLLM) -> TestClient:
    """Return a client whose container allows one AI request per kind and client per hour."""
    guard = AiUsageGuard(AiLimitSettings(assessments_per_hour=1, chat_messages_per_hour=1))
    container.override(llm_backend=llm, ai_guard=guard)
    return TestClient(create_app(container), raise_server_exceptions=False)


def test_assessment_over_limit_uses_template_and_sets_notice(container: Container) -> None:
    """The second check in an hour skips the LLM, still returns 201 and carries `ai_limit`."""
    llm = FailingLLM()
    body = {"description": "A recommendation algorithm for videos shown to children", "k": 5}
    with limited_client(container, llm) as client:
        first = client.post(f"{API}/assessments", json=body)
        assert first.status_code == 201, first.text
        assert first.json()["notice"] is None
        assert llm.calls == 1
        second = client.post(f"{API}/assessments", json={**body, "k": 4})
        assert second.status_code == 201, second.text
        payload = second.json()
        assert payload["mode"] == "offline"
        assert payload["summary"] is not None
        assert payload["notice"] == AI_LIMIT_NOTICE
        assert llm.calls == 1
        stored = client.get(f"{API}/assessments/{payload['assessment_id']}").json()
        assert stored["notice"] is None


def test_assessment_without_summary_never_gets_notice(container: Container) -> None:
    """A request that did not ask for a summary is not told that AI was busy."""
    llm = FailingLLM()
    body = {"description": "Face recognition at a stadium gate", "k": 3, "include_summary": False}
    with limited_client(container, llm) as client:
        client.post(f"{API}/assessments", json=body)
        response = client.post(f"{API}/assessments", json={**body, "k": 2})
    assert response.status_code == 201, response.text
    assert response.json()["notice"] is None


def test_chat_over_limit_hides_llm_and_sets_notice(container: Container, fake_chat: Any) -> None:
    """The second chat message sees the LLM as unavailable and the reply carries `ai_limit`."""
    seen: list[bool] = []
    send = fake_chat.send

    def spying_send(session_id: str, message: str) -> Any:
        """Record LLM availability during the call, then answer."""
        seen.append(container.llm.available)
        return send(session_id, message)

    fake_chat.send = spying_send  # type: ignore[method-assign]
    with limited_client(container, FailingLLM()) as client:
        session = client.post(f"{API}/chat/sessions").json()["session_id"]
        first = client.post(f"{API}/chat/sessions/{session}/messages", json={"message": "Hi?"})
        second = client.post(f"{API}/chat/sessions/{session}/messages", json={"message": "And?"})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert seen == [True, False]
    assert first.json()["notice"] is None
    assert second.json()["notice"] == AI_LIMIT_NOTICE
