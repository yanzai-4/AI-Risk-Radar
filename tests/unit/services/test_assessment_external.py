"""Assessment with external data: causal mix, usage, ATLAS, disclosures, degradation, scoring."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.errors import LLMUnavailableError, OperationTimeoutError, VectorStoreError
from risk_radar.db.repositories.incident_extras import IncidentExtrasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import RiskLabelSource
from risk_radar.domain.external import CausalLabels
from risk_radar.domain.models import IncidentSummary, RiskLabel, SimilarIncident
from risk_radar.knowledge.checklists import ChecklistProvider
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.services.assessment import (
    ATLAS_TRIGGER_DOMAIN,
    WARN_ATLAS_FAILED,
    WARN_DISCLOSURES_FAILED,
    WARN_USAGE_FAILED,
    AssessmentResult,
    RiskAssessmentService,
    causal_mix,
)
from risk_radar.services.atlas import AtlasService
from risk_radar.services.disclosures import DisclosureService
from risk_radar.services.models import AssessmentRequest
from risk_radar.services.search import SimilarIncidentSearch
from risk_radar.services.usage import WARN_NO_ACTIVITY, UsageService
from risk_radar.services.versions import DataVersionProvider

SAFETY = "7. AI system safety, failures, and limitations"
TEXT = "Self-driving shuttle bus carrying passengers in Las Vegas; pedestrian detection"
NEW_FIELDS = (
    "causal_mix",
    "usage_context",
    "atlas_techniques",
    "vendor_disclosures",
    "external_attribution",
)

Factory = Callable[..., RiskAssessmentService]


@pytest.fixture
def make_service(
    similar_search: SimilarIncidentSearch,
    checklists: ChecklistProvider,
    m8_db: Database,
    versions: DataVersionProvider,
    clock: Any,
    fakes: SimpleNamespace,
) -> Factory:
    """Return a factory; every service gets its own cache so nothing is shared by accident."""

    def build(*, llm: Any = None, model: Any = None, **external: Any) -> RiskAssessmentService:
        """Build one service with the given optional external services."""
        return RiskAssessmentService(
            similar_search,
            fakes.FixedModelProvider(model),
            checklists,
            llm or fakes.ScriptedLLM(available=False),
            m8_db,
            CacheService(TheineCacheBackend(100), default_ttl=timedelta(minutes=5)),
            versions,
            clock=clock,
            **external,
        )

    return build


@pytest.fixture
def external(
    usage_service: UsageService,
    atlas_service: AtlasService,
    disclosure_service: DisclosureService,
) -> dict[str, Any]:
    """Return all external services plus the packaged source registry."""
    return {
        "usage": usage_service,
        "atlas": atlas_service,
        "disclosures": disclosure_service,
        "sources": SourceCatalog(),
    }


def _similar(incident_id: int, score: float) -> SimilarIncident:
    """Build a SimilarIncident with a human safety label."""
    risk = RiskLabel(SAFETY, None, RiskLabelSource.HUMAN)
    return SimilarIncident(IncidentSummary(incident_id, f"t{incident_id}", None, None, risk), score)


# --------------------------------------------------------------------- causal_mix


def test_causal_mix_is_score_weighted_per_dimension() -> None:
    """Each dimension normalises over incidents that have a value for it."""
    similar = [_similar(1, 0.6), _similar(2, 0.2), _similar(3, 0.9), _similar(4, -0.1)]
    labels = {
        1: CausalLabels("AI", "Unintentional", "Post-deployment"),
        2: CausalLabels("Human", "Intentional", None),
        4: CausalLabels("Human", None, None),
    }
    mix = causal_mix(similar, labels)
    assert mix is not None
    assert mix.labelled == 3
    assert dict(mix.entity) == {"AI": 0.75, "Human": 0.25}
    assert dict(mix.intent) == {"Unintentional": 0.75, "Intentional": 0.25}
    assert dict(mix.timing) == {"Post-deployment": 1.0}
    assert list(mix.entity) == ["AI", "Human"]


def test_causal_mix_none_without_labels() -> None:
    """No labelled neighbour (or no neighbours) gives None."""
    assert causal_mix([_similar(1, 0.5)], {}) is None
    assert causal_mix([], {}) is None


def test_causal_mix_zero_weights_give_empty_shares() -> None:
    """Labelled neighbours with zero score count but contribute no shares."""
    mix = causal_mix([_similar(1, 0.0)], {1: CausalLabels("AI", None, None)})
    assert mix is not None
    assert (mix.labelled, dict(mix.entity)) == (1, {})


# --------------------------------------------------------------------- integration


def test_full_result_carries_external_fields(
    make_service: Factory, external: dict[str, Any], fakes: SimpleNamespace, m8_db: Database
) -> None:
    """Usage, disclosures and attribution are filled; causal mix matches the repository labels."""
    result = make_service(**external).assess(AssessmentRequest(description=TEXT, k=5))
    ids = [s.incident.incident_id for s in result.similar_incidents]
    with UnitOfWork(m8_db) as uow:
        labels = uow.repo(IncidentExtrasRepository).causal_for(ids)
    assert result.causal_mix == causal_mix(result.similar_incidents, labels)
    assert result.usage_context is not None
    assert result.usage_context.activities[0].match.iwa_code == "4.A.3.b.1.I02"
    assert len(result.vendor_disclosures) <= 3
    catalog = SourceCatalog()
    assert catalog.get("onet").attribution in result.external_attribution
    vendors = {h.disclosure.vendor for h in result.vendor_disclosures}
    for vendor in vendors:
        assert catalog.get(f"disclosures_{vendor}").attribution in result.external_attribution
    assert len(set(result.external_attribution)) == len(result.external_attribution)


def test_atlas_only_when_privacy_is_a_top_domain(
    make_service: Factory, external: dict[str, Any], fakes: SimpleNamespace
) -> None:
    """ATLAS techniques appear when Privacy & Security ranks top 3, never otherwise."""
    privacy = fakes.FixedModel({ATLAS_TRIGGER_DOMAIN: 0.95})
    with_privacy = make_service(model=privacy, **external).assess(
        AssessmentRequest(description="LLM prompt injection leaks private data", k=5)
    )
    assert ATLAS_TRIGGER_DOMAIN in [r.domain for r in with_privacy.ranked_risks[:3]]
    assert with_privacy.atlas_techniques
    assert SourceCatalog().get("mitre_atlas").attribution in with_privacy.external_attribution
    safety = fakes.FixedModel({SAFETY: 1.0})
    without = make_service(model=safety, **external).assess(
        AssessmentRequest(description="pedestrian detection failure", k=1)
    )
    assert ATLAS_TRIGGER_DOMAIN not in [r.domain for r in without.ranked_risks[:3]]
    assert without.atlas_techniques == ()


class _Broken:
    """Stand-in whose every call raises the given error."""

    def __init__(self, error: Exception) -> None:
        """Remember the error."""
        self._error = error

    def __getattr__(self, name: str) -> Any:
        """Return a callable raising the error."""

        def fail(*_: Any, **__: Any) -> Any:
            """Raise the scripted error."""
            raise self._error

        return fail


@pytest.mark.parametrize("error", [VectorStoreError("qdrant down"), OperationTimeoutError("slow")])
def test_service_failures_only_warn(
    make_service: Factory, fakes: SimpleNamespace, error: Exception
) -> None:
    """Failing usage, ATLAS and disclosure services add warnings; the assessment completes."""
    broken = _Broken(error)
    model = fakes.FixedModel({ATLAS_TRIGGER_DOMAIN: 0.95})
    result = make_service(
        model=model, usage=broken, atlas=broken, disclosures=broken, sources=SourceCatalog()
    ).assess(AssessmentRequest(description=TEXT, k=5))
    code = error.code.value
    for warning in (WARN_USAGE_FAILED, WARN_ATLAS_FAILED, WARN_DISCLOSURES_FAILED):
        assert warning.format(code=code) in result.warnings
    assert (result.usage_context, result.atlas_techniques, result.vendor_disclosures) == (
        None,
        (),
        (),
    )
    assert result.ranked_risks


def test_no_activity_match_gives_null_usage_and_warning(
    make_service: Factory,
    fakes: SimpleNamespace,
    m8_db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
) -> None:
    """Without a close work activity the usage context is null and the reason is a warning."""
    usage = UsageService(fakes.FakeMatcher(()), m8_db, cache, versions)
    result = make_service(usage=usage).assess(AssessmentRequest(description=TEXT, k=5))
    assert result.usage_context is None
    assert WARN_NO_ACTIVITY in result.warnings


def test_without_injections_new_fields_are_empty(make_service: Factory) -> None:
    """The old wiring yields empty external fields (causal mix still comes from MySQL)."""
    result = make_service().assess(AssessmentRequest(description=TEXT, k=5))
    assert (result.usage_context, result.atlas_techniques) == (None, ())
    assert (result.vendor_disclosures, result.external_attribution) == ((), ())


def test_stored_results_without_new_fields_still_load(make_service: Factory) -> None:
    """Results persisted before M8 deserialize with defaults; the JSON round-trips."""
    payload = make_service().assess(AssessmentRequest(description=TEXT, k=5)).to_dict()
    for name in NEW_FIELDS:
        payload.pop(name)
    for item in payload["similar_incidents"]:
        item.pop("severity", None)
    restored = AssessmentResult.model_validate(payload)
    assert restored.causal_mix is None
    assert restored.usage_context is None
    assert restored.atlas_techniques == ()
    assert restored.vendor_disclosures == ()
    assert restored.external_attribution == ()


def test_full_result_round_trips_through_json(
    make_service: Factory, external: dict[str, Any], fakes: SimpleNamespace
) -> None:
    """A result with every external field survives to_dict -> model_validate."""
    model = fakes.FixedModel({ATLAS_TRIGGER_DOMAIN: 0.95})
    result = make_service(model=model, **external).assess(
        AssessmentRequest(description="LLM prompt injection leaks private data", k=5)
    )
    restored = AssessmentResult.model_validate(json.loads(json.dumps(result.to_dict())))
    assert restored == result


# ------------------------------------------------------------------- scoring unchanged


def test_scoring_identical_with_and_without_external_services(
    make_service: Factory, external: dict[str, Any], fakes: SimpleNamespace
) -> None:
    """Regression: ranked risks, similar incidents, subdomains and checklist do not change.

    The LLM is scripted to fail, so neither result is reused or cached and both are computed.
    """
    model = fakes.FixedModel({ATLAS_TRIGGER_DOMAIN: 0.6, SAFETY: 0.4})
    request = AssessmentRequest(description=TEXT, k=5)
    down = LLMUnavailableError("down")
    plain = make_service(llm=fakes.ScriptedLLM(error=down), model=model).assess(request)
    rich = make_service(llm=fakes.ScriptedLLM(error=down), model=model, **external).assess(request)
    assert plain.assessment_id != rich.assessment_id
    assert rich.ranked_risks == plain.ranked_risks
    assert rich.similar_incidents == plain.similar_incidents
    assert rich.subdomains == plain.subdomains
    assert rich.checklist == plain.checklist
    assert rich.vendor_disclosures


def test_disclosures_never_enter_the_summary_prompt(
    make_service: Factory, external: dict[str, Any], fakes: SimpleNamespace
) -> None:
    """The summary prompt is byte-identical with and without the external services."""
    model = fakes.FixedModel({ATLAS_TRIGGER_DOMAIN: 0.95})
    request = AssessmentRequest(description="LLM prompt injection leaks private data", k=5)
    plain_llm = fakes.ScriptedLLM(error=LLMUnavailableError("down"))
    rich_llm = fakes.ScriptedLLM(error=LLMUnavailableError("down"))
    make_service(llm=plain_llm, model=model).assess(request)
    rich = make_service(llm=rich_llm, model=model, **external).assess(request)
    assert rich.vendor_disclosures
    assert rich.atlas_techniques
    assert rich_llm.calls[0] == plain_llm.calls[0]


class _FlakyUsage:
    """Usage service that fails on the first call and delegates afterwards."""

    def __init__(self, inner: UsageService) -> None:
        """Wrap the healthy service."""
        self._inner = inner
        self.calls = 0

    def context(self, text: str) -> Any:
        """Raise once, then return the real context."""
        self.calls += 1
        if self.calls == 1:
            raise VectorStoreError("qdrant down")
        return self._inner.context(text)


def test_result_with_failed_lookup_is_stored_but_not_reused(
    make_service: Factory, usage_service: UsageService
) -> None:
    """A degraded result stays fetchable by id; the next identical request recomputes."""
    flaky = _FlakyUsage(usage_service)
    service = make_service(usage=flaky)
    request = AssessmentRequest(description=TEXT, k=5)
    degraded = service.assess(request)
    warning = WARN_USAGE_FAILED.format(code=VectorStoreError("x").code.value)
    assert warning in degraded.warnings
    assert service.get(degraded.assessment_id) == degraded
    fresh = service.assess(request)
    assert fresh.assessment_id != degraded.assessment_id
    assert warning not in fresh.warnings
    assert fresh.usage_context is not None
    other = make_service(usage=usage_service).assess(request)
    assert other.assessment_id == fresh.assessment_id


class _Waiting:
    """Lookup stand-in that waits on a barrier, so it only finishes when run concurrently."""

    def __init__(self, barrier: Any, value: Any) -> None:
        """Remember the barrier and the value to return."""
        self._barrier = barrier
        self._value = value

    def context(self, text: str) -> Any:
        """Wait for the other lookup, then return the value."""
        self._barrier.wait(timeout=5)
        return self._value

    def similar(self, text: str, k: int | None = None) -> Any:
        """Wait for the other lookup, then return the value."""
        self._barrier.wait(timeout=5)
        return self._value


def test_external_lookups_run_concurrently(
    make_service: Factory, usage_service: UsageService, disclosure_service: DisclosureService
) -> None:
    """Usage and disclosure lookups overlap in time (sequential calls would break the barrier)."""
    import threading

    barrier = threading.Barrier(2)
    usage = _Waiting(barrier, usage_service.context(TEXT))
    disclosures = _Waiting(barrier, disclosure_service.similar(TEXT))
    result = make_service(usage=usage, disclosures=disclosures).assess(
        AssessmentRequest(description=TEXT, k=5)
    )
    assert result.usage_context is not None
    assert result.vendor_disclosures


def test_lookup_deadline_turns_into_failed_lookup(
    make_service: Factory, usage_service: UsageService
) -> None:
    """A lookup still running at the shared deadline is a failed lookup: warned, not reused."""
    import threading

    release = threading.Event()

    class Hanging:
        """Usage stand-in that blocks until released."""

        def context(self, text: str) -> Any:
            """Block, then fail if ever released."""
            release.wait(timeout=5)
            raise OperationTimeoutError("late")

    service = make_service(usage=Hanging(), lookup_timeout_seconds=0.2)
    request = AssessmentRequest(description=TEXT, k=5)
    try:
        first = service.assess(request)
    finally:
        release.set()
    assert first.usage_context is None
    assert any(w.startswith("AI usage context unavailable") for w in first.warnings)
    assert first.ranked_risks
    assert service.assess(request).assessment_id != first.assessment_id


@pytest.mark.parametrize("seconds", [0.0, -1.0])
def test_lookup_timeout_must_be_positive(make_service: Factory, seconds: float) -> None:
    """A non-positive lookup deadline is rejected."""
    from risk_radar.core.errors import InputValidationError

    with pytest.raises(InputValidationError):
        make_service(lookup_timeout_seconds=seconds)
