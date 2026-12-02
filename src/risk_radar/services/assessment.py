"""Risk assessment: similar incidents + classifier -> ranked MIT domains, checklist, summary."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from risk_radar.cache.service import CacheService
from risk_radar.core.clock import Clock
from risk_radar.core.errors import (
    CircuitOpenError,
    ExternalServiceError,
    InputValidationError,
    LLMFormatError,
    LLMRefusalError,
    LLMUnavailableError,
    OperationTimeoutError,
)
from risk_radar.core.hashing import fingerprint
from risk_radar.core.logging import get_logger, kv, log_duration
from risk_radar.core.resilience import KeyedLock
from risk_radar.db.models import Incident
from risk_radar.db.repositories._common import chunked
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import AnswerMode
from risk_radar.domain.models import MitigationRef, SimilarIncident
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.knowledge.checklists import ChecklistProvider, ChecklistSection
from risk_radar.llm.base import StructuredOutputPort
from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION
from risk_radar.ml.base import ActiveModelProvider, RiskModel
from risk_radar.services.mitigations import MitigationService
from risk_radar.services.models import AssessmentRequest, RankedRisk, SubdomainShare
from risk_radar.services.search import SimilarIncidentSearch, normalize_text
from risk_radar.services.summary import (
    AssessmentSummary,
    SummaryCitationValidator,
    TemplateSummaryBuilder,
    build_summary_messages,
    summary_schema_for,
)
from risk_radar.services.versions import DataVersionProvider

_logger = get_logger(__name__)

ASSESSMENT_NAMESPACE = "assessment"
SUMMARY_PURPOSE = "assessment_summary"
CLASSIFIER_WEIGHT = 0.5
NEIGHBOUR_WEIGHT = 0.5
CHECKLIST_DOMAINS = 3
MIN_ASCII_LETTER_SHARE = 0.5

WARN_NON_ENGLISH = "description looks non-English; similarity and classification may be weaker"
WARN_NO_MODEL = "no trained model yet; ranking uses similar incidents only"
WARN_NO_SIGNAL = "no risk signal found: no labelled similar incidents and no model"
WARN_LLM_DISABLED = "LLM unavailable (not configured or usage limit); summary generated offline"
WARN_LLM_FAILED = "LLM summary failed ({code}); summary generated offline"
WARN_NO_MITIGATIONS = "no mitigations available yet; run the ingestion pipeline"
WARN_MITIGATIONS_FAILED = "mitigation recommendations unavailable ({code})"


class AssessmentResult(BaseModel):
    """Complete, JSON-serialisable outcome of one assessment."""

    model_config = ConfigDict(frozen=True)

    assessment_id: str
    created_at: datetime
    input_hash: str
    request: AssessmentRequest
    similar_incidents: tuple[SimilarIncident, ...]
    ranked_risks: tuple[RankedRisk, ...]
    subdomains: tuple[SubdomainShare, ...]
    checklist: tuple[ChecklistSection, ...]
    summary: AssessmentSummary | None
    mode: AnswerMode
    warnings: tuple[str, ...]
    data_version: str
    model_version: str | None
    mitigations: dict[str, tuple[MitigationRef, ...]] = {}
    mitigation_attribution: str | None = None
    #: Per-response hint for clients (`ai_limit` when usage limits forced the offline path).
    notice: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return self.model_dump(mode="json")


@dataclass(frozen=True, slots=True)
class _Context:
    """Versions and identity of one assessment request."""

    request: AssessmentRequest
    input_hash: str
    data_version: str
    model: RiskModel | None
    model_version: str | None
    llm_requested: bool


def looks_non_english(text: str) -> bool:
    """Return True when fewer than half of the letters are ASCII."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    ascii_letters = sum(1 for c in letters if c.isascii())
    return ascii_letters / len(letters) < MIN_ASCII_LETTER_SHARE


def neighbour_distribution(
    similar: Sequence[SimilarIncident],
) -> tuple[dict[str, float], dict[str, float], dict[str, list[int]]]:
    """Return score-weighted domain shares, subdomain shares and supporting ids per domain."""
    domain_weight: dict[str, float] = defaultdict(float)
    sub_weight: dict[str, float] = defaultdict(float)
    support: dict[str, list[int]] = defaultdict(list)
    total = 0.0
    sub_total = 0.0
    for s in similar:
        risk = s.incident.risk
        if risk is None or risk.domain not in MIT_RISK_DOMAINS:
            continue
        weight = max(s.score, 0.0)
        domain_weight[risk.domain] += weight
        support[risk.domain].append(s.incident.incident_id)
        total += weight
        if risk.subdomain:
            sub_weight[risk.subdomain] += weight
            sub_total += weight
    domains = {d: w / total for d, w in domain_weight.items()} if total > 0 else {}
    subs = {d: w / sub_total for d, w in sub_weight.items()} if sub_total > 0 else {}
    return domains, subs, dict(support)


def rank_risks(
    probabilities: Mapping[str, float] | None,
    shares: Mapping[str, float],
    support: Mapping[str, Sequence[int]],
) -> list[RankedRisk]:
    """Combine classifier and neighbour evidence: `0.5 * p + 0.5 * share` (share only, no model)."""
    ranked: list[RankedRisk] = []
    for domain in MIT_RISK_DOMAINS:
        share = shares.get(domain, 0.0)
        prob = None if probabilities is None else float(probabilities.get(domain, 0.0))
        score = share if prob is None else CLASSIFIER_WEIGHT * prob + NEIGHBOUR_WEIGHT * share
        if score <= 0:
            continue
        ranked.append(
            RankedRisk(
                domain=domain,
                score=round(score, 6),
                classifier_probability=None if prob is None else round(prob, 6),
                neighbour_share=round(share, 6),
                supporting_incident_ids=tuple(support.get(domain, ())),
            )
        )
    order = {d: i for i, d in enumerate(MIT_RISK_DOMAINS)}
    ranked.sort(key=lambda r: (-r.score, order[r.domain]))
    return ranked


class RiskAssessmentService:
    """Produces, persists and caches reproducible risk assessments."""

    def __init__(
        self,
        search: SimilarIncidentSearch,
        models: ActiveModelProvider,
        checklists: ChecklistProvider,
        llm: StructuredOutputPort,
        db: Database,
        cache: CacheService,
        versions: DataVersionProvider,
        *,
        clock: Clock,
        template: TemplateSummaryBuilder | None = None,
        lock_timeout_seconds: float = 120.0,
        mitigations: MitigationService | None = None,
    ) -> None:
        """Wire every collaborator; all of them are injected."""
        self._search = search
        self._models = models
        self._checklists = checklists
        self._llm = llm
        self._db = db
        self._cache = cache
        self._versions = versions
        self._clock = clock
        self._template = template or TemplateSummaryBuilder()
        self._lock_timeout = lock_timeout_seconds
        self._locks = KeyedLock()
        self._mitigations = mitigations

    # ----------------------------------------------------------------- public

    def assess(self, request: AssessmentRequest) -> AssessmentResult:
        """Assess a system description; identical requests return the identical result.

        Single-flight per cache key (KeyedLock). Results that fell back offline although the LLM
        was requested are returned but not cached, so the LLM summary is retried after recovery.
        """
        request = self._normalize(request)
        model = self._models.current()
        ctx = _Context(
            request=request,
            input_hash=fingerprint(request.to_dict()),
            data_version=self._versions.current(),
            model=model,
            model_version=None if model is None else model.version,
            llm_requested=request.include_summary and self._llm.available,
        )
        params = {
            "input_hash": ctx.input_hash,
            "model_version": ctx.model_version,
            "llm": ctx.llm_requested,
        }
        version = ctx.data_version
        cached, found = self._cache.get(ASSESSMENT_NAMESPACE, params, version=version)
        if found:
            return cached
        key = self._cache.build_key(ASSESSMENT_NAMESPACE, params, version=version)
        with self._locks.hold(key, timeout_seconds=self._lock_timeout):
            cached, found = self._cache.get(ASSESSMENT_NAMESPACE, params, version=version)
            if found:
                return cached
            result = self._reuse_or_compute(ctx)
            if ctx.llm_requested and result.mode is AnswerMode.OFFLINE:
                _logger.debug(
                    "offline fallback result not cached",
                    extra=kv(assessment_id=result.assessment_id),
                )
            else:
                self._cache.set(ASSESSMENT_NAMESPACE, params, result, version=version)
            return result

    def get(self, assessment_id: str) -> AssessmentResult:
        """Return a stored assessment or raise NotFoundError."""
        with UnitOfWork(self._db) as uow:
            row = uow.assessments.get(assessment_id)
            return AssessmentResult.model_validate(row.result)

    # ----------------------------------------------------------------- steps

    def _normalize(self, request: AssessmentRequest) -> AssessmentRequest:
        """Validate the request and return its canonical form."""
        if not isinstance(request.k, int) or isinstance(request.k, bool):
            raise InputValidationError("k must be an integer", details={"k": request.k})
        normalized = replace(
            request,
            description=normalize_text(request.description or ""),
            risk_domains=tuple(sorted(set(request.risk_domains))),
        )
        self._search.validate(normalized.description, normalized.k, normalized.filters)
        return normalized

    def _reuse_or_compute(self, ctx: _Context) -> AssessmentResult:
        """Return a stored equivalent assessment, else compute and persist a new one."""
        with UnitOfWork(self._db) as uow:
            row = uow.assessments.latest_by_input(
                ctx.input_hash, ctx.data_version, ctx.model_version
            )
            if row is not None and (not ctx.llm_requested or row.mode == AnswerMode.LLM.value):
                _logger.debug("stored assessment reused", extra=kv(assessment_id=row.assessment_id))
                return AssessmentResult.model_validate(row.result)
        result = self._compute(ctx)
        with UnitOfWork(self._db) as uow:
            uow.assessments.save(
                assessment_id=result.assessment_id,
                input_hash=ctx.input_hash,
                input_text=ctx.request.description,
                parameters={**ctx.request.to_dict(), "llm_requested": ctx.llm_requested},
                result=result.to_dict(),
                data_version=ctx.data_version,
                model_version=ctx.model_version,
                mode=result.mode.value,
            )
        return result

    def _compute(self, ctx: _Context) -> AssessmentResult:
        """Run retrieval, classification, ranking, checklist selection and summarisation."""
        request = ctx.request
        with log_duration(_logger, "risk assessment", k=request.k) as out:
            warnings: list[str] = []
            if looks_non_english(request.description):
                warnings.append(WARN_NON_ENGLISH)
            similar = self._search.search(request.description, k=request.k, filters=request.filters)
            model = ctx.model
            probabilities: dict[str, float] | None = None
            if model is None:
                warnings.append(WARN_NO_MODEL)
            else:
                probabilities = model.predict_proba([request.description])[0]
            shares, sub_shares, support = neighbour_distribution(similar)
            ranked = rank_risks(probabilities, shares, support)
            if not ranked:
                warnings.append(WARN_NO_SIGNAL)
            top_domains = [r.domain for r in ranked[:CHECKLIST_DOMAINS]]
            checklist = self._checklists.for_domains(top_domains)
            mitigations = self._recommend(request.description, top_domains, warnings)
            summary, mode = self._summarize(ctx, similar, ranked, checklist, mitigations, warnings)
            subdomains = sorted(sub_shares.items(), key=lambda kv_: (-kv_[1], kv_[0]))
            out.update(similar=len(similar), ranked=len(ranked), mode=mode.value)
        return AssessmentResult(
            assessment_id=str(uuid.uuid4()),
            created_at=self._clock.now(),
            input_hash=ctx.input_hash,
            request=request,
            similar_incidents=tuple(similar),
            ranked_risks=tuple(ranked),
            subdomains=tuple(SubdomainShare(subdomain=s, share=round(v, 6)) for s, v in subdomains),
            checklist=tuple(checklist),
            summary=summary,
            mode=mode,
            warnings=tuple(warnings),
            data_version=ctx.data_version,
            model_version=None if model is None else model.version,
            mitigations={d: tuple(refs) for d, refs in mitigations.items()},
            mitigation_attribution=MITIGATION_ATTRIBUTION if mitigations else None,
        )

    def _recommend(
        self, description: str, domains: Sequence[str], warnings: list[str]
    ) -> dict[str, list[MitigationRef]]:
        """Return mitigations for the top domains; failures and empty data only add a warning."""
        if self._mitigations is None or not domains:
            return {}
        try:
            found = self._mitigations.recommend(description, domains)
        except (ExternalServiceError, OperationTimeoutError) as exc:
            _logger.warning(
                "mitigation recommendations failed; assessment continues without them",
                extra=kv(error_code=exc.code.value, error=exc.message),
            )
            warnings.append(WARN_MITIGATIONS_FAILED.format(code=exc.code.value))
            return {}
        found = {d: refs for d, refs in found.items() if refs}
        if not found:
            warnings.append(WARN_NO_MITIGATIONS)
        return found

    def _summarize(
        self,
        ctx: _Context,
        similar: Sequence[SimilarIncident],
        ranked: Sequence[RankedRisk],
        checklist: Sequence[ChecklistSection],
        mitigations: Mapping[str, Sequence[MitigationRef]],
        warnings: list[str],
    ) -> tuple[AssessmentSummary | None, AnswerMode]:
        """Return the LLM summary, else the offline template (with a warning)."""
        if not ctx.request.include_summary or not ranked:
            return None, AnswerMode.OFFLINE
        if not ctx.llm_requested:
            warnings.append(WARN_LLM_DISABLED)
            return self._template.build(ranked, similar, checklist, mitigations), AnswerMode.OFFLINE
        ids = [s.incident.incident_id for s in similar]
        domains = [r.domain for r in ranked]
        messages = build_summary_messages(
            ctx.request.description, similar, self._descriptions(ids), ranked, mitigations
        )
        try:
            result = self._llm.run(
                purpose=SUMMARY_PURPOSE,
                schema=summary_schema_for(ids, domains),
                messages=messages,
                validators=(SummaryCitationValidator(ids, domains),),
            )
        except (
            LLMUnavailableError,
            CircuitOpenError,
            OperationTimeoutError,
            LLMFormatError,
            LLMRefusalError,
        ) as exc:
            _logger.warning(
                "assessment summary fell back to offline template",
                extra=kv(error_code=exc.code.value, error=exc.message),
            )
            warnings.append(WARN_LLM_FAILED.format(code=exc.code.value))
            return self._template.build(ranked, similar, checklist, mitigations), AnswerMode.OFFLINE
        return AssessmentSummary.model_validate(result.value.model_dump()), AnswerMode.LLM

    def _descriptions(self, ids: Sequence[int]) -> dict[int, str]:
        """Return incident descriptions for the prompt in one batched query per 1000 ids."""
        found: dict[int, str] = {}
        with UnitOfWork(self._db) as uow:
            for chunk in chunked(ids):
                stmt = select(Incident.incident_id, Incident.description).where(
                    Incident.incident_id.in_(chunk)
                )
                found.update({i: d or "" for i, d in uow.session.execute(stmt)})
        return found
