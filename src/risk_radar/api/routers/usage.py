"""AI usage context for a described kind of work (vendor data aligned on O*NET activities)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from risk_radar.api.deps import ContainerDep, annotate
from risk_radar.api.schemas import RequestModels, UsageMatchOut
from risk_radar.core.config import ApiSettings


def build_router(api: ApiSettings, models: RequestModels) -> APIRouter:
    """Return the usage router."""
    router = APIRouter(prefix="/usage", tags=["usage"])

    @router.post("/match", response_model=UsageMatchOut)
    @annotate(body=models.usage_match)
    def match(body: Any, container: ContainerDep) -> UsageMatchOut:
        """Match the text to O*NET work activities and return the vendors' usage metrics."""
        ctx = container.usage_service.context(body.text)
        return UsageMatchOut(
            activities=list(ctx.activities),
            occupations=list(ctx.occupations),
            source_ids=list(ctx.source_ids),
            warnings=list(ctx.warnings),
            attribution=list(container.source_catalog.attribution(ctx.source_ids)),
        )

    return router
