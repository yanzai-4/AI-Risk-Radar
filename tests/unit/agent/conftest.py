"""Fakes for the agent tests: scripted LLM port, fixed-evidence services and tools."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest

from risk_radar.agent.schemas import PlannedAction
from risk_radar.agent.tools import Evidence, Tool, ToolContext, ToolResult
from risk_radar.core.errors import LLMFormatError, LLMUnavailableError, NotFoundError
from risk_radar.domain.enums import RiskLabelSource
from risk_radar.domain.models import (
    IncidentDetail,
    IncidentSummary,
    OrganizationRef,
    RiskLabel,
    SimilarIncident,
)
from risk_radar.graph.base import RelatedIncident
from risk_radar.llm.base import LLMMessage, StructuredResult


class ScriptedPort:
    """StructuredOutputPort fake returning scripted values or raising scripted errors."""

    def __init__(self, script: dict[str, list[Any]] | None = None, *, available: bool = True):
        """Store per-purpose scripts (values or exceptions)."""
        self._script = {k: list(v) for k, v in (script or {}).items()}
        self._available = available
        self.calls: list[dict[str, Any]] = []

    @property
    def available(self) -> bool:
        """Return the configured availability."""
        return self._available

    def run(
        self,
        *,
        purpose: str,
        schema: type,
        messages: Sequence[LLMMessage],
        validators: Sequence[Callable[[Any], None]] = (),
        use_cache: bool = True,
    ) -> StructuredResult:
        """Return the next scripted value; validator failures surface as LLMFormatError."""
        self.calls.append({"purpose": purpose, "schema": schema, "messages": list(messages)})
        if not self._available:
            raise LLMUnavailableError("disabled")
        item = self._script[purpose].pop(0)
        if isinstance(item, BaseException):
            raise item
        for validator in validators:
            try:
                validator(item)
            except ValueError as exc:
                raise LLMFormatError(
                    "validator rejected output", details={"error": str(exc)}
                ) from exc
        return StructuredResult(value=item, model="fake", attempts=1, call_ids=(f"{purpose}-1",))


def summary(incident_id: int, title: str = "", domain: str | None = None) -> IncidentSummary:
    """Build an incident summary."""
    risk = (
        RiskLabel(domain=domain, subdomain=None, source=RiskLabelSource.HUMAN) if domain else None
    )
    return IncidentSummary(
        incident_id=incident_id,
        title=title or f"Incident {incident_id}",
        incident_date=date(2023, 5, 1),
        year=2023,
        risk=risk,
        deployers=("acme",),
    )


class FakeSearch:
    """SimilarIncidentSearch fake returning fixed hits."""

    max_k = 10

    def __init__(self, hits: Sequence[tuple[int, float]]):
        """Store (incident_id, score) hits."""
        self._hits = hits
        self.calls: list[dict[str, Any]] = []

    def search(self, text: str, *, k: int = 10, filters: Any = None) -> list[SimilarIncident]:
        """Return the fixed hits truncated to k."""
        self.calls.append({"text": text, "k": k, "filters": filters})
        return [SimilarIncident(incident=summary(i), score=s) for i, s in self._hits[:k]]


class FakeIncidents:
    """IncidentService fake knowing a fixed set of ids."""

    def __init__(self, known: Sequence[int]):
        """Store the known ids."""
        self._known = set(known)

    def get_detail(self, incident_id: int) -> IncidentDetail:
        """Return a detail or raise NotFoundError."""
        if incident_id not in self._known:
            raise NotFoundError("incident not found")
        return IncidentDetail(
            summary=summary(incident_id),
            description=f"Description of {incident_id}",
            developers=("dev",),
            harmed_parties=("users",),
            reports=(),
            classifications={},
        )


class FakeGraph:
    """GraphStore fake returning fixed related incidents."""

    def __init__(self, related: Sequence[RelatedIncident]):
        """Store the related incidents."""
        self._related = related

    def related_incidents(self, incident_id: int, *, limit: int = 10) -> list[RelatedIncident]:
        """Return the fixed list."""
        return list(self._related[:limit])


class FakeOrganizations:
    """OrganizationService fake with prefix search over a fixed list."""

    def __init__(self, refs: Sequence[OrganizationRef], profile: Any = None):
        """Store organizations and the profile returned for any slug."""
        self._refs = refs
        self._profile = profile

    def search(self, prefix: str, *, limit: int = 10) -> list[OrganizationRef]:
        """Return refs whose slug or name starts with the prefix."""
        p = prefix.lower()
        return [
            r for r in self._refs if r.slug.startswith(p) or r.display_name.lower().startswith(p)
        ][:limit]

    def profile(self, slug: str) -> Any:
        """Return the fixed profile."""
        return self._profile


class StaticTool(Tool):
    """Tool returning fixed evidence after an optional event wait or raising an error."""

    required_args = ()

    def __init__(
        self,
        name: str,
        evidence: Sequence[Evidence] = (),
        *,
        block: threading.Event | None = None,
        error: Exception | None = None,
        probe: Callable[[], None] | None = None,
    ):
        """Configure the behaviour."""
        self.name = name
        self.description = f"static {name}"
        self._evidence = tuple(evidence)
        self._block = block
        self._error = error
        self._probe = probe

    def _run(self, action: PlannedAction, ctx: ToolContext) -> ToolResult:
        """Return the evidence, optionally blocking, failing or probing first."""
        if self._probe is not None:
            self._probe()
        if self._block is not None:
            self._block.wait(5)
        if self._error is not None:
            raise self._error
        return ToolResult(tool=self.name, evidence=self._evidence)


def ev(incident_id: int, score: float, source: str = "semantic_search") -> Evidence:
    """Build an evidence item."""
    return Evidence(
        incident_id=incident_id,
        title=f"Incident {incident_id}",
        snippet="",
        score=score,
        source=source,
    )


@pytest.fixture
def executor() -> Iterator[ThreadPoolExecutor]:
    """Return a small thread pool shut down after the test."""
    pool = ThreadPoolExecutor(max_workers=4)
    yield pool
    pool.shutdown(wait=False, cancel_futures=True)


@pytest.fixture
def fakes() -> SimpleNamespace:
    """Expose the fake classes and builders to test modules (no cross-module imports)."""
    return SimpleNamespace(
        ScriptedPort=ScriptedPort,
        FakeSearch=FakeSearch,
        FakeIncidents=FakeIncidents,
        FakeGraph=FakeGraph,
        FakeOrganizations=FakeOrganizations,
        StaticTool=StaticTool,
        ev=ev,
        summary=summary,
    )
