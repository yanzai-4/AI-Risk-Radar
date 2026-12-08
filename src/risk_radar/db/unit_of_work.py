"""Unit of work: one transactional session plus lazily created repositories."""

from __future__ import annotations

from contextlib import ExitStack
from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session

from risk_radar.core.errors import ConfigurationError
from risk_radar.db.repositories import (
    AssessmentRepository,
    AuditRepository,
    ChatRepository,
    IncidentRepository,
    IngestionRunRepository,
    MitigationRepository,
    OrganizationRepository,
    PredictionRepository,
    SnapshotRepository,
)
from risk_radar.db.session import Database


class UnitOfWork:
    """Context manager that commits on success and rolls back on error."""

    def __init__(self, db: Database) -> None:
        """Bind to a database; the session opens on `__enter__`."""
        self._db = db
        self._stack: ExitStack | None = None
        self._session: Session | None = None
        self._repos: dict[type, object] = {}

    def __enter__(self) -> Self:
        """Open the session."""
        if self._stack is not None:
            raise ConfigurationError("unit of work is already active")
        stack = ExitStack()
        self._session = stack.enter_context(self._db.session())
        self._stack = stack
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> bool | None:
        """Commit (no exception) or roll back, then close the session."""
        stack, self._stack = self._stack, None
        self._session = None
        self._repos.clear()
        assert stack is not None
        return stack.__exit__(exc_type, exc, tb)

    @property
    def session(self) -> Session:
        """Return the active session."""
        if self._session is None:
            raise ConfigurationError("unit of work is not active; use it in a with-block")
        return self._session

    def repo[R](self, cls: type[R]) -> R:
        """Return (creating once) the repository of a class bound to the session; slices use it."""
        repo = self._repos.get(cls)
        if repo is None:
            repo = self._repos[cls] = cls(self.session)  # type: ignore[call-arg]
        return repo  # type: ignore[return-value]

    @property
    def incidents(self) -> IncidentRepository:
        """Return the incident repository."""
        return self.repo(IncidentRepository)

    @property
    def organizations(self) -> OrganizationRepository:
        """Return the organization repository."""
        return self.repo(OrganizationRepository)

    @property
    def audit(self) -> AuditRepository:
        """Return the audit repository."""
        return self.repo(AuditRepository)

    @property
    def runs(self) -> IngestionRunRepository:
        """Return the ingestion-run repository."""
        return self.repo(IngestionRunRepository)

    @property
    def snapshots(self) -> SnapshotRepository:
        """Return the snapshot repository."""
        return self.repo(SnapshotRepository)

    @property
    def predictions(self) -> PredictionRepository:
        """Return the prediction repository."""
        return self.repo(PredictionRepository)

    @property
    def assessments(self) -> AssessmentRepository:
        """Return the assessment repository."""
        return self.repo(AssessmentRepository)

    @property
    def chat(self) -> ChatRepository:
        """Return the chat repository."""
        return self.repo(ChatRepository)

    @property
    def mitigations(self) -> MitigationRepository:
        """Return the mitigation repository."""
        return self.repo(MitigationRepository)
