"""Tests for RiskAssessmentService, ranking helpers and the summary validator/template."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from risk_radar.cache.backend import TheineCacheBackend
from risk_radar.cache.service import CacheService
from risk_radar.core.errors import (
    CircuitOpenError,
    InputValidationError,
    LLMFormatError,
    LLMRefusalError,
    LLMUnavailableError,
    NotFoundError,
    OperationTimeoutError,
    VectorStoreError,
)
from risk_radar.db.session import Database
from risk_radar.domain.enums import AnswerMode, RiskLabelSource
from risk_radar.domain.models import IncidentSummary, RiskLabel, SimilarIncident
from risk_radar.knowledge.checklists import ChecklistProvider
from risk_radar.mitigations.schema import ATTRIBUTION
from risk_radar.services.assessment import (
    WARN_LLM_DISABLED,
    WARN_MITIGATIONS_FAILED,
    WARN_NO_MITIGATIONS,
    WARN_NO_MODEL,
    WARN_NON_ENGLISH,
    AssessmentResult,
    RiskAssessmentService,
    looks_non_english,
    neighbour_distribution,
    rank_risks,
)
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.models import AssessmentRequest
from risk_radar.services.search import SimilarIncidentSearch
from risk_radar.services.summary import (
    AssessmentSummary,
    SummaryCitationValidator,
    TemplateSummaryBuilder,
)
from risk_radar.services.versions import DataVersionProvider

DT = "1. Discrimination and Toxicity"
SAFETY = "7. AI system safety, failures, and limitations"
TEXT = "Self-driving shuttle bus carrying passengers in Las Vegas; pedestrian detection"

Factory = Callable[..., RiskAssessmentService]


@pytest.fixture
def make_service(
    similar_search: SimilarIncidentSearch,
    checklists: ChecklistProvider,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    clock: Any,
    fakes: SimpleNamespace,
) -> Factory:
    """Return a factory building the service with a given LLM, model and cache."""

    def build(
        llm: Any = None,
        model: Any = None,
        cache_: CacheService | None = None,
        mitigations: MitigationService | None = None,
    ) -> RiskAssessmentService:
        """Build one service instance."""
        return RiskAssessmentService(
            similar_search,
            fakes.FixedModelProvider(model),
            checklists,
            llm or fakes.ScriptedLLM(available=False),
            db,
            cache_ or cache,
            versions,
            clock=clock,
            mitigations=mitigations,
        )

    return build


def _summary_value(result_ids: list[int], domain: str) -> dict[str, Any]:
    """Return a valid scripted LLM summary citing the given ids."""
    return {
        "headline": "Safety failures dominate",
        "key_risks": [
            {
                "risk_domain": domain,
                "rationale": "Similar crashes.",
                "cited_incident_ids": result_ids,
            }
        ],
        "recommended_actions": ["Test edge cases."],
    }


def test_offline_assessment_without_model(make_service: Factory) -> None:
    """Without model and LLM the ranking is the neighbour share and the template is used."""
    result = make_service().assess(AssessmentRequest(description=TEXT, k=5))
    assert result.mode is AnswerMode.OFFLINE
    assert WARN_NO_MODEL in result.warnings
    assert WARN_LLM_DISABLED in result.warnings
    assert result.model_version is None
    assert result.ranked_risks[0].domain == SAFETY
    assert all(r.classifier_probability is None for r in result.ranked_risks)
    assert all(r.score == r.neighbour_share for r in result.ranked_risks)
    assert sum(r.neighbour_share for r in result.ranked_risks) == pytest.approx(1.0)
    assert [c.domain for c in result.checklist] == [r.domain for r in result.ranked_risks[:3]]
    assert result.summary is not None
    assert result.summary.key_risks[0].risk_domain == SAFETY
    similar_ids = {s.incident.incident_id for s in result.similar_incidents}
    for risk in result.summary.key_risks:
        assert set(risk.cited_incident_ids) <= similar_ids


def test_combined_score_uses_classifier_and_neighbours(
    make_service: Factory, fakes: SimpleNamespace
) -> None:
    """With a model the score is 0.75 * probability + 0.25 * neighbour share."""
    model = fakes.FixedModel({DT: 0.9, SAFETY: 0.1})
    result = make_service(model=model).assess(AssessmentRequest(description=TEXT, k=5))
    assert result.model_version == "abc123"
    assert WARN_NO_MODEL not in result.warnings
    for r in result.ranked_risks:
        blend = 0.75 * r.classifier_probability + 0.25 * r.neighbour_share
        assert r.score == pytest.approx(blend, abs=2e-6)
    assert result.ranked_risks[0].domain == DT


def test_stored_result_of_other_score_weights_is_not_reused(
    make_service: Factory, fakes: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After the score weights change, the same request is computed again, not read back."""
    model = fakes.FixedModel({DT: 0.9, SAFETY: 0.1})
    request = AssessmentRequest(description=TEXT, k=5)
    first = make_service(model=model).assess(request)
    monkeypatch.setattr("risk_radar.services.assessment.CLASSIFIER_WEIGHT", 0.5)
    monkeypatch.setattr("risk_radar.services.assessment.NEIGHBOUR_WEIGHT", 0.5)
    fresh_cache = CacheService(TheineCacheBackend(100), default_ttl=timedelta(minutes=1))
    second = make_service(model=model, cache_=fresh_cache).assess(request)
    assert model.calls == 2
    assert second.assessment_id != first.assessment_id
    for r in second.ranked_risks:
        blend = 0.5 * r.classifier_probability + 0.5 * r.neighbour_share
        assert r.score == pytest.approx(blend, abs=2e-6)


def test_identical_requests_are_reproducible_and_cached(
    make_service: Factory, fakes: SimpleNamespace, embedder: Any
) -> None:
    """The second identical request is a cache hit; a new service reuses the stored row."""
    model = fakes.FixedModel({DT: 0.3, SAFETY: 0.7})
    service = make_service(model=model)
    first = service.assess(AssessmentRequest(description=TEXT, k=5))
    second = service.assess(AssessmentRequest(description=f"  {TEXT}  ", k=5))
    assert second is first
    assert model.calls == 1
    fresh_cache = CacheService(TheineCacheBackend(100), default_ttl=timedelta(minutes=1))
    third = make_service(model=model, cache_=fresh_cache).assess(
        AssessmentRequest(description=TEXT, k=5)
    )
    assert third == first
    assert model.calls == 1
    other = service.assess(AssessmentRequest(description=TEXT, k=4))
    assert other.assessment_id != first.assessment_id


def test_llm_summary_success(
    make_service: Factory, similar_search: SimilarIncidentSearch, fakes: SimpleNamespace
) -> None:
    """A grounded LLM summary is used verbatim with mode=llm; the prompt has only safe data."""
    ids = [s.incident.incident_id for s in similar_search.search(TEXT, k=5)][:2]
    llm = fakes.ScriptedLLM(value=_summary_value(ids, SAFETY))
    result = make_service(llm=llm).assess(AssessmentRequest(description=TEXT, k=5))
    assert result.mode is AnswerMode.LLM
    assert result.summary is not None
    assert result.summary.headline == "Safety failures dominate"
    prompt = "\n".join(m.content for m in llm.calls[0])
    assert TEXT in prompt
    assert "Las Vegas Self-Driving Bus Involved in Accident" in prompt
    assert "api_key" not in prompt.lower()


@pytest.mark.parametrize(
    "error",
    [
        LLMUnavailableError("down"),
        CircuitOpenError("open"),
        LLMFormatError("bad"),
        LLMRefusalError("no"),
        OperationTimeoutError("slow"),
    ],
)
def test_llm_errors_fall_back_to_template(
    make_service: Factory, fakes: SimpleNamespace, error: Exception
) -> None:
    """Each LLM error type yields the template summary, mode=offline and a warning."""
    llm = fakes.ScriptedLLM(error=error)
    result = make_service(llm=llm).assess(AssessmentRequest(description=TEXT, k=5))
    assert len(llm.calls) == 1
    assert result.mode is AnswerMode.OFFLINE
    assert result.summary is not None
    assert result.summary.headline.startswith("Highest risk:")
    assert any(error.code.value in w for w in result.warnings)


def test_ungrounded_citation_falls_back(make_service: Factory, fakes: SimpleNamespace) -> None:
    """An LLM summary citing an unknown incident is rejected by the validator."""
    llm = fakes.ScriptedLLM(value=_summary_value([999999], SAFETY))
    result = make_service(llm=llm).assess(AssessmentRequest(description=TEXT, k=5))
    assert result.mode is AnswerMode.OFFLINE
    assert any("llm_format_error" in w for w in result.warnings)


def test_summary_can_be_skipped(make_service: Factory, fakes: SimpleNamespace) -> None:
    """include_summary=False never calls the LLM and returns no summary."""
    llm = fakes.ScriptedLLM(value=_summary_value([4], SAFETY))
    result = make_service(llm=llm).assess(
        AssessmentRequest(description=TEXT, k=5, include_summary=False)
    )
    assert result.summary is None
    assert llm.calls == []


def test_persisted_and_retrievable(make_service: Factory) -> None:
    """Results are stored and `get` returns an equal result; unknown ids raise NotFound."""
    service = make_service()
    result = service.assess(AssessmentRequest(description=TEXT, k=3, year_from=2015))
    loaded = service.get(result.assessment_id)
    assert loaded == result
    assert loaded.to_dict()["request"]["year_from"] == 2015
    with pytest.raises(NotFoundError):
        service.get("missing")


def test_non_english_warning(make_service: Factory) -> None:
    """Mostly non-ASCII descriptions trigger the language warning."""
    description = "беспилотный автобус сбил пешехода"
    result = make_service().assess(AssessmentRequest(description=description, k=3))
    assert WARN_NON_ENGLISH in result.warnings


@pytest.mark.parametrize(
    "request_",
    [
        AssessmentRequest(description="   "),
        AssessmentRequest(description=TEXT, k=0),
        AssessmentRequest(description=TEXT, k=21),
        AssessmentRequest(description=TEXT, risk_domains=("9. Space",)),
        AssessmentRequest(description=TEXT, year_from=2020, year_to=2000),
    ],
)
def test_invalid_requests(make_service: Factory, request_: AssessmentRequest) -> None:
    """Blank text, bad k, unknown domain and reversed years raise InputValidationError."""
    with pytest.raises(InputValidationError):
        make_service().assess(request_)


def _similar(incident_id: int, score: float, domain: str | None, sub: str | None = None):
    """Build a SimilarIncident with an optional human label."""
    risk = None if domain is None else RiskLabel(domain, sub, RiskLabelSource.HUMAN)
    return SimilarIncident(IncidentSummary(incident_id, f"t{incident_id}", None, None, risk), score)


def test_neighbour_distribution_is_score_weighted() -> None:
    """Shares are weighted by score over labelled neighbours only."""
    similar = [
        _similar(1, 0.6, DT, "1.1. x"),
        _similar(2, 0.2, SAFETY),
        _similar(3, 0.9, None),
        _similar(4, 0.2, DT, "1.2. y"),
    ]
    shares, subs, support = neighbour_distribution(similar)
    assert shares == pytest.approx({DT: 0.8, SAFETY: 0.2})
    assert subs == pytest.approx({"1.1. x": 0.75, "1.2. y": 0.25})
    assert support == {DT: [1, 4], SAFETY: [2]}
    assert neighbour_distribution([]) == ({}, {}, {})


def test_rank_risks_ties_follow_taxonomy_order() -> None:
    """Equal scores are ordered by MIT domain number; zero scores are omitted."""
    ranked = rank_risks({SAFETY: 0.5, DT: 0.5}, {}, {})
    assert [r.domain for r in ranked] == [DT, SAFETY]
    assert rank_risks(None, {}, {}) == []


def test_looks_non_english() -> None:
    """ASCII text is English-like; text with no letters is not flagged."""
    assert not looks_non_english("A chatbot for banking")
    assert not looks_non_english("1234 !!")
    assert looks_non_english("Чат-бот для банка")


def test_citation_validator_rejects_unknown_ids_and_domains() -> None:
    """Unknown cited ids and domains outside the ranking raise ValueError."""
    validator = SummaryCitationValidator([1, 2], [SAFETY])
    ok = AssessmentSummary.model_validate(_summary_value([1], SAFETY))
    validator(ok)
    with pytest.raises(ValueError, match="cited_incident_ids"):
        validator(AssessmentSummary.model_validate(_summary_value([3], SAFETY)))
    with pytest.raises(ValueError, match="risk_domain"):
        validator(AssessmentSummary.model_validate(_summary_value([1], DT)))


def test_template_requires_ranked_risks(checklists: ChecklistProvider) -> None:
    """The template refuses an empty ranking and caps actions at six."""
    builder = TemplateSummaryBuilder()
    with pytest.raises(ValueError, match="ranked risk"):
        builder.build([], [], [])
    ranked = rank_risks(None, {DT: 0.5, SAFETY: 0.3, "3. Misinformation": 0.2}, {DT: [1]})
    summary = builder.build(ranked, [_similar(1, 0.5, DT)], checklists.all())
    assert len(summary.recommended_actions) == 6
    assert summary.key_risks[0].cited_incident_ids == [1]


def test_offline_fallback_not_cached_and_llm_retried(
    make_service: Factory, similar_search: SimilarIncidentSearch, fakes: SimpleNamespace
) -> None:
    """After an LLM failure, an identical request calls the LLM again and gets the LLM summary."""
    ids = [s.incident.incident_id for s in similar_search.search(TEXT, k=5)][:1]
    llm = fakes.ScriptedLLM(error=LLMUnavailableError("down"))
    service = make_service(llm=llm)
    first = service.assess(AssessmentRequest(description=TEXT, k=5))
    assert first.mode is AnswerMode.OFFLINE
    llm.error = None
    llm.value = _summary_value(ids, SAFETY)
    second = service.assess(AssessmentRequest(description=TEXT, k=5))
    assert len(llm.calls) == 2
    assert second.mode is AnswerMode.LLM
    assert service.assess(AssessmentRequest(description=TEXT, k=5)) is second


class _SwappingProvider:
    """ActiveModelProvider returning a different model on every call."""

    def __init__(self, models: list[Any]) -> None:
        """Store the models to hand out in order (last one repeats)."""
        self._models = models
        self.calls = 0

    def current(self) -> Any:
        """Return the next model."""
        model = self._models[min(self.calls, len(self._models) - 1)]
        self.calls += 1
        return model


def test_model_read_once_per_request(
    similar_search: SimilarIncidentSearch,
    checklists: ChecklistProvider,
    db: Database,
    cache: CacheService,
    versions: DataVersionProvider,
    clock: Any,
    fakes: SimpleNamespace,
) -> None:
    """A model swap mid-request cannot mix versions: one model is used for key and compute."""
    old = fakes.FixedModel({DT: 0.9}, version="aaa111")
    new = fakes.FixedModel({SAFETY: 0.9}, version="bbb222")
    provider = _SwappingProvider([old, new])
    service = RiskAssessmentService(
        similar_search,
        provider,
        checklists,
        fakes.ScriptedLLM(available=False),
        db,
        cache,
        versions,
        clock=clock,
    )
    result = service.assess(AssessmentRequest(description=TEXT, k=5))
    assert provider.calls == 1
    assert result.model_version == "aaa111"
    assert (old.calls, new.calls) == (1, 0)


def test_assessment_recommends_mitigations_for_top_domains(
    make_service: Factory, mitigation_service: MitigationService, fakes: SimpleNamespace
) -> None:
    """Mitigations cover the checklist domains, carry attribution and reach the template."""
    model = fakes.FixedModel({SAFETY: 0.9, DT: 0.1})
    result = make_service(model=model, mitigations=mitigation_service).assess(
        AssessmentRequest(description=TEXT, k=5)
    )
    top = [r.domain for r in result.ranked_risks[:3]]
    assert list(result.mitigations) == [d for d in top if d in (SAFETY, DT)]
    assert {m.mitigation_id for m in result.mitigations[SAFETY]} <= {"M1", "M2"}
    assert result.mitigation_attribution == ATTRIBUTION
    assert result.summary is not None
    assert any("(M1)" in a or "(M2)" in a for a in result.summary.recommended_actions)
    assert WARN_NO_MITIGATIONS not in result.warnings


def test_llm_prompt_lists_mitigations(
    make_service: Factory, mitigation_service: MitigationService, fakes: SimpleNamespace
) -> None:
    """The summary prompt includes the recommended mitigations (name + id)."""
    model = fakes.FixedModel({SAFETY: 0.9, DT: 0.1})
    llm = fakes.ScriptedLLM(value=_summary_value([], SAFETY))
    make_service(llm=llm, model=model, mitigations=mitigation_service).assess(
        AssessmentRequest(description=TEXT, k=5)
    )
    prompt = json.loads(llm.calls[0][1].content)
    names = {m["mitigation_id"] for m in prompt["recommended_mitigations"][SAFETY]}
    assert names <= {"M1", "M2"}
    assert names
    assert "recommended_mitigations" in llm.calls[0][0].content


class _BrokenMitigations:
    """MitigationService stand-in whose vector store is down."""

    def recommend(self, text: str, domains: Any, **_: Any) -> dict[str, list[Any]]:
        """Raise a vector store error."""
        raise VectorStoreError("qdrant down")


class _EmptyMitigations:
    """MitigationService stand-in with an empty collection."""

    def recommend(self, text: str, domains: Any, **_: Any) -> dict[str, list[Any]]:
        """Return empty lists for every domain."""
        return {d: [] for d in domains}


@pytest.mark.parametrize(
    ("service", "warning"),
    [
        (_BrokenMitigations(), WARN_MITIGATIONS_FAILED.format(code="vector_store_error")),
        (_EmptyMitigations(), WARN_NO_MITIGATIONS),
    ],
)
def test_mitigation_problems_only_warn(make_service: Factory, service: Any, warning: str) -> None:
    """A failing or empty mitigation source never fails the assessment."""
    result = make_service(mitigations=service).assess(AssessmentRequest(description=TEXT, k=5))
    assert result.mitigations == {}
    assert result.mitigation_attribution is None
    assert warning in result.warnings
    assert result.ranked_risks


def test_stored_results_without_mitigations_still_load(make_service: Factory) -> None:
    """Results persisted before mitigations existed deserialize with an empty mapping."""
    payload = make_service().assess(AssessmentRequest(description=TEXT, k=5)).to_dict()
    payload.pop("mitigations")
    payload.pop("mitigation_attribution")
    restored = AssessmentResult.model_validate(payload)
    assert restored.mitigations == {}
    assert restored.mitigation_attribution is None
