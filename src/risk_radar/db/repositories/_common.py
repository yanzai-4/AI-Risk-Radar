"""Query helpers shared by the repositories (chunking, active-incident filter, active model)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import TypeVar

from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.orm import Session

from risk_radar.core.errors import InputValidationError
from risk_radar.db.models import Incident, MLModel

T = TypeVar("T")

#: Upper bound for ids in one SQL `IN (...)` list.
IN_CHUNK = 1000

MAX_PAGE_SIZE = 200


def chunked(items: Iterable[T], size: int = IN_CHUNK) -> Iterator[list[T]]:
    """Yield consecutive lists of at most `size` items."""
    batch: list[T] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch


def unique_ints(ids: Iterable[int]) -> list[int]:
    """Return the distinct ids in first-seen order."""
    return list(dict.fromkeys(int(i) for i in ids))


def check_limit(limit: int, *, maximum: int = MAX_PAGE_SIZE) -> int:
    """Validate a page size (1..maximum) and return it."""
    if not 1 <= limit <= maximum:
        raise InputValidationError(
            "limit out of range", details={"limit": limit, "maximum": maximum}
        )
    return limit


def active_incident() -> ColumnElement[bool]:
    """Return the condition for active canonical incidents (not deleted, not a duplicate)."""
    return and_(Incident.is_deleted.is_(False), Incident.canonical_incident_id.is_(None))


def active_model_version(session: Session) -> str | None:
    """Return the version of the active, non-deleted ML model, if any."""
    stmt = (
        select(MLModel.model_version)
        .where(MLModel.is_active.is_(True), MLModel.is_deleted.is_(False))
        .order_by(MLModel.trained_at.desc(), MLModel.id.desc())
        .limit(1)
    )
    return session.execute(stmt).scalar_one_or_none()


def dialect_of(session: Session) -> str:
    """Return the dialect name of the session's bind."""
    return session.get_bind().dialect.name
