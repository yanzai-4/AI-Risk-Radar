"""Chat sessions and messages."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from risk_radar.core.context import new_id
from risk_radar.core.errors import InputValidationError, NotFoundError
from risk_radar.db.audit import json_safe
from risk_radar.db.models import ChatMessage, ChatSession
from risk_radar.db.repositories._common import check_limit
from risk_radar.domain.enums import AnswerMode, ChatRole


def _enum(enum_cls: type[ChatRole] | type[AnswerMode], value: str, field: str) -> str:
    """Validate an enum value and return its string form."""
    try:
        return enum_cls(value).value
    except ValueError as exc:
        raise InputValidationError(f"invalid {field}", details={field: str(value)}) from exc


class ChatRepository:
    """Creates sessions, appends messages, reads history and soft-deletes conversations."""

    def __init__(self, session: Session) -> None:
        """Bind to one unit-of-work session."""
        self._s = session

    def _find(self, session_id: str) -> ChatSession | None:
        """Return the session row (deleted or not), if any."""
        stmt = select(ChatSession).where(ChatSession.session_id == session_id)
        return self._s.execute(stmt).scalar_one_or_none()

    def create_session(
        self, session_id: str, title: str | None, assessment_id: str | None = None
    ) -> ChatSession:
        """Create a chat session; creating an existing live session returns it unchanged."""
        existing = self._find(session_id)
        if existing is not None and not existing.is_deleted:
            return existing
        if existing is not None:
            raise NotFoundError("chat session was deleted", details={"session_id": session_id})
        row = ChatSession(session_id=session_id, title=title, assessment_id=assessment_id)
        self._s.add(row)
        self._s.flush()
        return row

    def require_session(self, session_id: str) -> ChatSession:
        """Return a live session or raise NotFoundError when missing or soft-deleted."""
        row = self._find(session_id)
        if row is None or row.is_deleted:
            raise NotFoundError("chat session not found", details={"session_id": session_id})
        return row

    def add_message(
        self,
        *,
        session_id: str,
        role: ChatRole | str,
        content: str,
        mode: AnswerMode | str | None = None,
        citations: Sequence[int] = (),
        plan: Mapping[str, Any] | None = None,
        evidence: Sequence[Mapping[str, Any]] | None = None,
        llm_call_ids: Sequence[str] = (),
    ) -> ChatMessage:
        """Append a message to a live session and return it."""
        self.require_session(session_id)
        row = ChatMessage(
            message_id=new_id(),
            session_id=session_id,
            role=_enum(ChatRole, role, "role"),
            content=content,
            mode=_enum(AnswerMode, mode, "mode") if mode is not None else None,
            citations=[int(c) for c in citations],
            plan=json_safe(dict(plan)) if plan is not None else None,
            evidence=json_safe([dict(e) for e in evidence]) if evidence is not None else None,
            llm_call_ids=[str(i) for i in llm_call_ids],
        )
        self._s.add(row)
        self._s.flush()
        return row

    def recent_messages(self, session_id: str, *, limit: int = 20) -> list[ChatMessage]:
        """Return the last `limit` live messages of a session in chronological order."""
        check_limit(limit)
        self.require_session(session_id)
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id, ChatMessage.is_deleted.is_(False))
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )
        return list(reversed(self._s.execute(stmt).scalars().all()))

    def soft_delete_session(self, session_id: str) -> None:
        """Soft-delete a session and all of its messages (idempotent for live sessions)."""
        row = self.require_session(session_id)
        row.soft_delete()
        stmt = select(ChatMessage).where(
            ChatMessage.session_id == session_id, ChatMessage.is_deleted.is_(False)
        )
        for message in self._s.execute(stmt).scalars():
            message.soft_delete()
        self._s.flush()
