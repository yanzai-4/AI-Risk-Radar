"""Risk assessment: similar incidents + classifier -> ranked MIT domains, checklist, summary."""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from risk_radar.cache.service import CacheService
from risk_radar.core.clock import Clock
from risk_radar.core.context import with_current_context
from risk_radar.core.errors import (
    CircuitOpenError,
    ErrorCode,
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
from risk_radar.db.repositories.incident_extras import IncidentExtrasRepository
from risk_radar.db.session import Database
from risk_radar.db.unit_of_work import UnitOfWork
from risk_radar.domain.enums import AnswerMode
from risk_radar.domain.external import (
    CAUSAL_DIMENSIONS,
    AtlasTechniqueRef,
    CausalLabels,
    CausalMix,
    DisclosureHit,
    UsageContext,
)
from risk_radar.domain.models import MitigationRef, SimilarIncident
from risk_radar.domain.risk import MIT_RISK_DOMAINS
from risk_radar.knowledge.checklists import ChecklistProvider, ChecklistSection
from risk_radar.knowledge.sources import SourceCatalog
from risk_radar.llm.base import StructuredOutputPort
from risk_radar.mitigations.schema import ATTRIBUTION as MITIGATION_ATTRIBUTION
from risk_radar.ml.base import ActiveModelProvider, RiskModel
from risk_radar.services.atlas import ATLAS_SOURCE_ID, AtlasService
from risk_radar.services.disclosures import DisclosureService, disclosure_source_ids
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
from risk_radar.services.usage import UsageService
from risk_radar.services.versions import DataVersionProvider

_logger = get_logger(__name__)

ASSESSMENT_NAMESPACE = "assessment"
SUMMARY_PURPOSE = "assessment_summary"
#: Blend weights of the ranking score, chosen on a full weight grid with
#: tools/evaluate_risk_model.py: macro-F1 rises up to about 0.85 and is flat from there to 1.0,
#: so 0.85 is the flat part's weight that keeps the most neighbour evidence
#: (design/M10-EVAL-RESULTS.md, ruling in PROGRESS.md).
CLASSIFIER_WEIGHT = 0.85
NEIGHBOUR_WEIGHT = 0.15
CHECKLIST_DOMAINS = 3
MIN_ASCII_LETTER_SHARE = 0.5

WARN_NON_ENGLISH = "description looks non-English; similarity and classification may be weaker"
WARN_NO_MODEL = "no trained model yet; ranking uses similar incidents only"
WARN_NO_SIGNAL = "no risk signal found: no labelled similar incidents and no model"
WARN_LLM_DISABLED = "LLM unavailable (not configured or usage limit); summary generated offline"
WARN_LLM_FAILED = "LLM summary failed ({code}); summary generated offline"
WARN_NO_MITIGATIONS = "no mitigations available yet; run the ingestion pipeline"
WARN_MITIGATIONS_FAILED = "mitigation recommendations unavailable ({code})"
WARN_USAGE_FAILED = "AI usage context unavailable ({code})"
WARN_ATLAS_FAILED = "MITRE ATLAS techniques unavailable ({code})"
WARN_DISCLOSURES_FAILED = "vendor disclosures unavailable ({code})"
#: ATLAS techniques are only looked up when this domain ranks in the top CHECKLIST_DOMAINS.
ATLAS_TRIGGER_DOMAIN = "2. Privacy & Security"
SEVERITY_SOURCE_ID = "mit_tracker"
CAUSAL_SOURCE_ID = "mit_risk_repository"
_SERVICE_ERRORS = (ExternalServiceError, OperationTimeoutError)
#: Warning prefixes of failed external lookups; results carrying one are stored but never reused.
_LOOKUP_FAILED_PREFIXES = tuple(
    w.split("{code}")[0] for w in (WARN_USAGE_FAILED, WARN_ATLAS_FAILED, WARN_DISCLOSURES_FAILED)
)


def lookup_failed(warnings: Sequence[str]) -> bool:
    """Return True when an optional external lookup failed while producing a result."""
    return any(w.startswith(_LOOKUP_FAILED_PREFIXES) for w in warnings)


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
    #: Similarity-weighted human causal labels of the similar incidents (None = none labelled).
    causal_mix: CausalMix | None = None
    #: AI usage for the described kind of work (descriptive only; never scored).
    usage_context: UsageContext | None = None
    #: MITRE ATLAS techniques (only when Privacy & Security ranks in the top 3).
    atlas_techniques: tuple[AtlasTechniqueRef, ...] = ()
    #: Most similar vendor-disclosed cases (self-reported; never scored, never in the summary).
    vendor_disclosures: tuple[DisclosureHit, ...] = ()
    #: Attribution lines of every external source used in this result.
    external_attribution: tuple[str, ...] = ()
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
    """Blend classifier and neighbour evidence: `0.85 * p + 0.15 * share` (share only, no model)."""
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


def request_fingerprint(request: AssessmentRequest) -> str:
    """Fingerprint a request with the score weights, so results of other weights are not reused."""
    return fingerprint(
        {**request.to_dict(), "score_weights": [CLASSIFIER_WEIGHT, NEIGHBOUR_WEIGHT]}
    )


def _shares(weights: Mapping[str, float]) -> dict[str, float]:
    """Return weights normalised to shares, largest first (empty when the total is zero)."""
    total = sum(weights.values())
    if total <= 0:
        return {}
    ordered = sorted(weights.items(), key=lambda kv_: (-kv_[1], kv_[0]))
    return {label: round(w / total, 6) for label, w in ordered}


def causal_mix(
    similar: Sequence[SimilarIncident], labels: Mapping[int, CausalLabels]
) -> CausalMix | None:
    """Return score-weighted causal label shares per dimension, or None without labels."""
    weights: dict[str, dict[str, float]] = {d: defaultdict(float) for d in CAUSAL_DIMENSIONS}
    labelled = 0
    for s in similar:
        found = labels.get(s.incident.incident_id)
        if found is None:
            continue
        labelled += 1
        weight = max(s.score, 0.0)
        for dimension in CAUSAL_DIMENSIONS:
            value = getattr(found, dimension)
            if value is not None:
                weights[dimension][value] += weight
    if labelled == 0:
        return None
    return CausalMix(
        entity=_shares(weights["entity"]),
        intent=_shares(weights["intent"]),
        timing=_shares(weights["timing"]),
        labelled=labelled,
    )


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
        lookup_timeout_seconds: float = 30.0,
        mitigations: MitigationService | None = None,
        usage: UsageService | None = None,
        atlas: AtlasService | None = None,
        disclosures: DisclosureService | None = None,
        sources: SourceCatalog | None = None,
    ) -> None:
        """Wire every collaborator; all of them are injected (external services are optional)."""
        if lookup_timeout_seconds <= 0:
            raise InputValidationError(
                "lookup_timeout_seconds must be > 0",
                details={"lookup_timeout_seconds": lookup_timeout_seconds},
            )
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
        self._lookup_timeout = lookup_timeout_seconds
        self._locks = KeyedLock()
        self._mitigations = mitigations
        self._usage = usage
        self._atlas = atlas
        self._disclosures = disclosures
        self._sources = sources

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
            input_hash=request_fingerprint(request),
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
            if (ctx.llm_requested and result.mode is AnswerMode.OFFLINE) or lookup_failed(
                result.warnings
            ):
                _logger.debug(
                    "fallback result not cached",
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
                stored = AssessmentResult.model_validate(row.result)
                if not lookup_failed(stored.warnings):
                    _logger.debug(
                        "stored assessment reused", extra=kv(assessment_id=row.assessment_id)
                    )
                    return stored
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
            causal = self._causal_mix(similar)
            usage, atlas, disclosures = self._external_lookups(
                request.description, top_domains, warnings
            )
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
            causal_mix=causal,
            usage_context=usage,
            atlas_techniques=atlas,
            vendor_disclosures=disclosures,
            external_attribution=self._external_attribution(
                similar, causal, usage, atlas, disclosures
            ),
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

    def _external_lookups(
        self, description: str, top_domains: Sequence[str], warnings: list[str]
    ) -> tuple[UsageContext | None, tuple[AtlasTechniqueRef, ...], tuple[DisclosureHit, ...]]:
        """Run the optional usage / ATLAS / disclosure lookups concurrently with one deadline.

        A lookup still running at the deadline counts as failed (warning, result not reused);
        warnings are appended in a fixed order (usage, ATLAS, disclosures).
        """
        steps = (
            (WARN_USAGE_FAILED, None, lambda w: self._usage_context(description, w)),
            (WARN_ATLAS_FAILED, (), lambda w: self._atlas_techniques(description, top_domains, w)),
            (WARN_DISCLOSURES_FAILED, (), lambda w: self._vendor_disclosures(description, w)),
        )
        pool = ThreadPoolExecutor(max_workers=len(steps), thread_name_prefix="assess-lookup")
        try:
            jobs: list[tuple[list[str], Future[Any]]] = []
            for _, _, step in steps:
                own: list[str] = []
                jobs.append((own, pool.submit(with_current_context(step), own)))
            wait([f for _, f in jobs], timeout=self._lookup_timeout)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        values: list[Any] = []
        timeout_code = ErrorCode.TIMEOUT.value
        for (template, empty, _), (own, future) in zip(steps, jobs, strict=True):
            if future.done():
                values.append(future.result())
                warnings.extend(own)
            else:
                _logger.warning(
                    "external lookup timed out; assessment continues without it",
                    extra=kv(timeout=self._lookup_timeout, warning=template),
                )
                values.append(empty)
                warnings.append(template.format(code=timeout_code))
        return values[0], values[1], values[2]

    def _causal_mix(self, similar: Sequence[SimilarIncident]) -> CausalMix | None:
        """Return the causal mix of the similar incidents from their human labels."""
        if not similar:
            return None
        with UnitOfWork(self._db) as uow:
            labels = uow.repo(IncidentExtrasRepository).causal_for(
                [s.incident.incident_id for s in similar]
            )
        return causal_mix(similar, labels)

    def _usage_context(self, description: str, warnings: list[str]) -> UsageContext | None:
        """Return the usage context; failures and missing matches only add a warning."""
        if self._usage is None:
            return None
        try:
            context = self._usage.context(description)
        except _SERVICE_ERRORS as exc:
            _warn_failed("usage context", exc)
            warnings.append(WARN_USAGE_FAILED.format(code=exc.code.value))
            return None
        if not context.activities:
            warnings.extend(context.warnings)
            return None
        return context

    def _atlas_techniques(
        self, description: str, top_domains: Sequence[str], warnings: list[str]
    ) -> tuple[AtlasTechniqueRef, ...]:
        """Return ATLAS techniques when Privacy & Security is a top domain; failures only warn."""
        if self._atlas is None or ATLAS_TRIGGER_DOMAIN not in top_domains:
            return ()
        try:
            return self._atlas.techniques_for(description)
        except _SERVICE_ERRORS as exc:
            _warn_failed("atlas techniques", exc)
            warnings.append(WARN_ATLAS_FAILED.format(code=exc.code.value))
            return ()

    def _vendor_disclosures(
        self, description: str, warnings: list[str]
    ) -> tuple[DisclosureHit, ...]:
        """Return the most similar vendor disclosures; failures only add a warning."""
        if self._disclosures is None:
            return ()
        try:
            return self._disclosures.similar(description)
        except _SERVICE_ERRORS as exc:
            _warn_failed("vendor disclosures", exc)
            warnings.append(WARN_DISCLOSURES_FAILED.format(code=exc.code.value))
            return ()

    def _external_attribution(
        self,
        similar: Sequence[SimilarIncident],
        causal: CausalMix | None,
        usage: UsageContext | None,
        atlas: Sequence[AtlasTechniqueRef],
        disclosures: Sequence[DisclosureHit],
    ) -> tuple[str, ...]:
        """Return the attribution lines of the external sources this result uses."""
        if self._sources is None:
            return ()
        ids: list[str] = []
        if any(s.severity is not None for s in similar):
            ids.append(SEVERITY_SOURCE_ID)
        if causal is not None:
            ids.append(CAUSAL_SOURCE_ID)
        if usage is not None:
            ids.extend(usage.source_ids)
        if atlas:
            ids.append(ATLAS_SOURCE_ID)
        ids.extend(disclosure_source_ids(h.disclosure.vendor for h in disclosures))
        return self._sources.attribution(ids)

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


def _warn_failed(what: str, exc: ExternalServiceError | OperationTimeoutError) -> None:
    """Log that an optional external lookup failed and the assessment continues without it."""
    _logger.warning(
        "%s failed; assessment continues without them",
        what,
        extra=kv(error_code=exc.code.value, error=exc.message),
    )
