"""Organization search and profiles."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from risk_radar.api.deps import ContainerDep, SlugPath, annotate, limit_query
from risk_radar.api.schemas import (
    OrganizationListOut,
    OrganizationNamesOut,
    OrganizationOut,
    OrganizationProfileOut,
)
from risk_radar.core.config import ApiSettings
from risk_radar.services.organizations import MAX_NAME_SLUGS


def build_router(api: ApiSettings) -> APIRouter:
    """Return the organizations router."""
    router = APIRouter(prefix="/organizations", tags=["organizations"])

    @router.get("", response_model=OrganizationListOut)
    @annotate(limit=limit_query(api.max_page_size))
    def search_organizations(
        prefix: Annotated[str, Query(min_length=1, max_length=100)],
        container: ContainerDep,
        limit: int = min(10, api.max_page_size),
    ) -> OrganizationListOut:
        """Return canonical organizations whose slug or name starts with `prefix`."""
        refs = container.organizations.search(prefix, limit=limit)
        return OrganizationListOut(items=[OrganizationOut.of(r) for r in refs])

    @router.get("/names", response_model=OrganizationNamesOut)
    def organization_names(
        container: ContainerDep,
        slug: Annotated[
            list[Annotated[str, Query(min_length=1, max_length=200)]],
            Query(max_length=MAX_NAME_SLUGS),
        ],
    ) -> OrganizationNamesOut:
        """Return display names of up to 100 repeatable `slug` values; unknown slugs omitted."""
        return OrganizationNamesOut(names=container.organizations.names(slug))

    @router.get("/{slug}", response_model=OrganizationProfileOut)
    def get_organization(slug: SlugPath, container: ContainerDep) -> OrganizationProfileOut:
        """Return an organization profile (alias slugs resolve to the canonical one)."""
        return OrganizationProfileOut.of(container.organizations.profile(slug))

    return router
