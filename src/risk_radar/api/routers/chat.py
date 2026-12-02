"""Chat sessions with the citation-backed agent."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response

from risk_radar.api.deps import ClientIpDep, ContainerDep, IdPath, annotate, limit_query
from risk_radar.api.schemas import (
    ChatMessageOut,
    ChatMessagesOut,
    ChatSessionCreate,
    ChatSessionOut,
    ChatTurnOut,
    RequestModels,
)
from risk_radar.core.config import ApiSettings
from risk_radar.domain.enums import AnswerMode
from risk_radar.llm.usage import AI_LIMIT_NOTICE, UsageKind


def build_router(api: ApiSettings, models: RequestModels) -> APIRouter:
    """Return the chat router."""
    router = APIRouter(prefix="/chat/sessions", tags=["chat"])

    @router.post("", response_model=ChatSessionOut, status_code=201)
    def create_session(
        container: ContainerDep, body: ChatSessionCreate | None = None
    ) -> ChatSessionOut:
        """Open a new chat session, optionally about one stored assessment (404 if unknown)."""
        title = None if body is None else body.title
        linked = None if body is None or body.assessment_id is None else str(body.assessment_id)
        session_id = container.chat_service.create_session(title=title, assessment_id=linked)
        return ChatSessionOut(session_id=session_id)

    @router.get("/{session_id}/messages", response_model=ChatMessagesOut)
    @annotate(limit=limit_query(api.max_page_size))
    def list_messages(
        session_id: IdPath, container: ContainerDep, limit: int = min(50, api.max_page_size)
    ) -> ChatMessagesOut:
        """Return the messages of a session, oldest first."""
        messages = container.chat_service.messages(session_id, limit=limit)
        return ChatMessagesOut(items=[ChatMessageOut.of(m.to_dict()) for m in messages])

    @router.post("/{session_id}/messages", response_model=ChatTurnOut)
    @annotate(body=models.chat_message)
    def send_message(
        session_id: IdPath, body: Any, container: ContainerDep, client: ClientIpDep
    ) -> ChatTurnOut:
        """Send a user message; over the AI limits the offline answer is returned."""
        with container.ai_guard.admit(UsageKind.CHAT, client) as admission:
            turn = container.chat_service.send(session_id, body.message).to_dict()
        if admission.limited and turn.get("mode") == AnswerMode.OFFLINE.value:
            turn["notice"] = AI_LIMIT_NOTICE
        return ChatTurnOut.of(turn)

    @router.delete("/{session_id}", status_code=204, response_class=Response)
    def delete_session(session_id: IdPath, container: ContainerDep) -> Response:
        """Soft-delete a session; later access returns 404."""
        container.chat_service.delete_session(session_id)
        return Response(status_code=204)

    return router
