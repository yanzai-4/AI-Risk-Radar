"""ChatService: persistent chat sessions around the ChatAgent."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from risk_radar.agent.agent import ChatAgent, validate_question
from risk_radar.agent.context import assessment_context
from risk_radar.agent.tools import Evidence
from risk_radar.core.context import new_id
from risk_radar.core.errors import InputValidationError
from risk_radar.core.logging import get_logger, kv
from risk_radar.db.models import ChatMessage
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import ChatRole
from risk_radar.services.assessment import AssessmentResult

_logger = get_logger(__name__)

MAX_TITLE_CHARS = 255
MAX_MESSAGES_LIMIT = 200


def _uuid(value: str) -> str:
    """Return the canonical form of a UUID string or raise InputValidationError."""
    try:
        return str(uuid.UUID(str(value)))
    except ValueError as exc:
        raise InputValidationError(
            "assessment_id must be a UUID", details={"assessment_id": str(value)[:64]}
        ) from exc


@dataclass(frozen=True, slots=True)
class ChatTurn:
    """The assistant's reply to one user message."""

    session_id: str
    message_id: str
    answer: str
    citations: tuple[int, ...]
    evidence: tuple[Evidence, ...]
    mode: str
    follow_ups: tuple[str, ...]
    warnings: tuple[str, ...]
    created_at: datetime

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "session_id": self.session_id,
            "message_id": self.message_id,
            "answer": self.answer,
            "citations": list(self.citations),
            "evidence": [e.to_dict() for e in self.evidence],
            "mode": self.mode,
            "follow_ups": list(self.follow_ups),
            "warnings": list(self.warnings),
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class ChatMessageView:
    """One stored chat message."""

    message_id: str
    role: str
    content: str
    citations: tuple[int, ...]
    mode: str | None
    created_at: datetime

    @classmethod
    def from_row(cls, row: ChatMessage) -> ChatMessageView:
        """Build a view from an ORM row."""
        return cls(
            message_id=row.message_id,
            role=row.role,
            content=row.content,
            citations=tuple(row.citations or ()),
            mode=row.mode,
            created_at=row.created_at,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "message_id": self.message_id,
            "role": self.role,
            "content": self.content,
            "citations": list(self.citations),
            "mode": self.mode,
            "created_at": self.created_at.isoformat(),
        }


class ChatService:
    """Creates sessions, runs the agent per message and persists both sides of the turn."""

    def __init__(self, db: Database, agent: ChatAgent, *, history_turns: int) -> None:
        """Wire the database and the agent."""
        if history_turns < 0:
            raise ValueError("history_turns must be >= 0")
        self._db = db
        self._agent = agent
        self._history_turns = history_turns

    def create_session(self, title: str | None = None, assessment_id: str | None = None) -> str:
        """Create a session (optionally about one stored assessment) and return its id."""
        clean = title.strip()[:MAX_TITLE_CHARS] if title and title.strip() else None
        linked = None if assessment_id is None else _uuid(assessment_id)
        session_id = new_id()
        with UnitOfWork(self._db) as uow:
            if linked is not None:
                uow.assessments.get(linked)
            uow.chat.create_session(session_id, clean, linked)
        _logger.info("chat session created", extra=kv(session_id=session_id, assessment_id=linked))
        return session_id

    def send(self, session_id: str, message: str) -> ChatTurn:
        """Answer a message, then persist the user and assistant messages in one transaction."""
        question = validate_question(message)
        context = None
        with UnitOfWork(self._db) as uow:
            session = uow.chat.require_session(session_id)
            if session.assessment_id is not None:
                stored = uow.assessments.get(session.assessment_id)
                context = assessment_context(AssessmentResult.model_validate(stored.result))
            history: list[dict[str, str]] = []
            if self._history_turns:
                rows = uow.chat.recent_messages(session_id, limit=self._history_turns)
                history = [{"role": r.role, "content": r.content} for r in rows]
        reply = self._agent.respond(question, history, context)
        plan = reply.plan.model_dump()
        plan["planner"] = reply.planner
        with UnitOfWork(self._db) as uow:
            uow.chat.add_message(session_id=session_id, role=ChatRole.USER, content=question)
            row = uow.chat.add_message(
                session_id=session_id,
                role=ChatRole.ASSISTANT,
                content=reply.answer,
                mode=reply.mode,
                citations=reply.citations,
                plan=plan,
                evidence=[e.to_dict() for e in reply.evidence],
                llm_call_ids=reply.llm_call_ids,
            )
            message_id, created_at = row.message_id, row.created_at
        return ChatTurn(
            session_id=session_id,
            message_id=message_id,
            answer=reply.answer,
            citations=reply.citations,
            evidence=reply.evidence,
            mode=reply.mode.value,
            follow_ups=reply.follow_ups,
            warnings=reply.warnings,
            created_at=created_at,
        )

    def messages(self, session_id: str, *, limit: int = 50) -> list[ChatMessageView]:
        """Return the last `limit` messages of a live session, oldest first."""
        if not 1 <= limit <= MAX_MESSAGES_LIMIT:
            raise InputValidationError(
                "limit out of range", details={"limit": limit, "maximum": MAX_MESSAGES_LIMIT}
            )
        with UnitOfWork(self._db) as uow:
            return [
                ChatMessageView.from_row(r)
                for r in uow.chat.recent_messages(session_id, limit=limit)
            ]

    def delete_session(self, session_id: str) -> None:
        """Soft-delete a session and its messages."""
        with UnitOfWork(self._db) as uow:
            uow.chat.soft_delete_session(session_id)
        _logger.info("chat session deleted", extra=kv(session_id=session_id))
