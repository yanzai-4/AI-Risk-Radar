"""Request/run context propagated through contextvars (request id, run id, actor)."""

from __future__ import annotations

import contextvars
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import ParamSpec, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

SYSTEM_ACTOR = "system"

_request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
_run_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("run_id", default=None)
_actor: contextvars.ContextVar[str] = contextvars.ContextVar("actor", default=SYSTEM_ACTOR)

_UNSET = object()


def new_id() -> str:
    """Return a new random UUID4 string (36 chars) for requests, runs and entities."""
    return str(uuid.uuid4())


def current_request_id() -> str | None:
    """Return the request id bound to the current context, if any."""
    return _request_id.get()


def current_run_id() -> str | None:
    """Return the ingestion/pipeline run id bound to the current context, if any."""
    return _run_id.get()


def current_actor() -> str:
    """Return the actor (user or system component) responsible for current writes."""
    return _actor.get()


def context_snapshot() -> dict[str, str | None]:
    """Return all context values as a dict for logs and audit rows."""
    return {"request_id": _request_id.get(), "run_id": _run_id.get(), "actor": _actor.get()}


@contextmanager
def bind_context(
    *,
    request_id: str | object | None = _UNSET,
    run_id: str | object | None = _UNSET,
    actor: str | object = _UNSET,
) -> Iterator[None]:
    """Bind context values for the duration of a with-block and restore them afterwards."""
    tokens: list[tuple[contextvars.ContextVar, contextvars.Token]] = []
    if request_id is not _UNSET:
        tokens.append((_request_id, _request_id.set(request_id)))  # type: ignore[arg-type]
    if run_id is not _UNSET:
        tokens.append((_run_id, _run_id.set(run_id)))  # type: ignore[arg-type]
    if actor is not _UNSET:
        tokens.append((_actor, _actor.set(actor)))  # type: ignore[arg-type]
    try:
        yield
    finally:
        for var, token in reversed(tokens):
            var.reset(token)


def with_current_context(fn: Callable[P, R]) -> Callable[P, R]:
    """Wrap a callable so it runs inside a copy of the caller's context (for thread pools)."""
    ctx = contextvars.copy_context()

    def runner(*args: P.args, **kwargs: P.kwargs) -> R:
        """Execute the wrapped callable inside the captured context."""
        return ctx.run(fn, *args, **kwargs)

    return runner
