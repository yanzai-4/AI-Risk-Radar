"""Risk assessments and their Markdown report."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from risk_radar.api.deps import ClientIpDep, ContainerDep, IdPath, annotate
from risk_radar.api.schemas import RequestModels
from risk_radar.core.config import ApiSettings
from risk_radar.domain.enums import AnswerMode
from risk_radar.llm.usage import AI_LIMIT_NOTICE, UsageKind
from risk_radar.services.assessment import AssessmentResult
from risk_radar.services.models import AssessmentRequest

MARKDOWN = "text/markdown; charset=utf-8"


def build_router(api: ApiSettings, models: RequestModels) -> APIRouter:
    """Return the assessments router."""
    router = APIRouter(prefix="/assessments", tags=["assessments"])

    @router.post("", response_model=AssessmentResult, status_code=201)
    @annotate(body=models.assessment)
    def create(body: Any, container: ContainerDep, client: ClientIpDep) -> AssessmentResult:
        """Assess a system description; over the AI limits the offline summary is used."""
        request = AssessmentRequest(
            description=body.description,
            k=body.k,
            year_from=body.year_from,
            year_to=body.year_to,
            risk_domains=tuple(body.risk_domains),
            include_summary=body.include_summary,
        )
        with container.ai_guard.admit(UsageKind.ASSESSMENT, client) as admission:
            result = container.assessments.assess(request)
        if admission.limited and request.include_summary and result.mode is AnswerMode.OFFLINE:
            return result.model_copy(update={"notice": AI_LIMIT_NOTICE})
        return result

    @router.get("/{assessment_id}", response_model=AssessmentResult)
    def get_assessment(assessment_id: IdPath, container: ContainerDep) -> AssessmentResult:
        """Return a stored assessment."""
        return container.assessments.get(assessment_id)

    @router.get(
        "/{assessment_id}/report",
        response_class=PlainTextResponse,
        responses={200: {"content": {"text/markdown": {}}}},
    )
    def get_report(assessment_id: IdPath, container: ContainerDep) -> PlainTextResponse:
        """Return the assessment as a Markdown document."""
        result = container.assessments.get(assessment_id)
        return PlainTextResponse(container.report_exporter.to_markdown(result), media_type=MARKDOWN)

    return router
