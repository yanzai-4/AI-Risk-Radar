"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from risk_radar import __version__
from risk_radar.api.errors import install_error_handlers
from risk_radar.api.middleware import (
    REQUEST_ID_HEADER,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from risk_radar.api.routers import (
    analytics,
    assessments,
    atlas,
    chat,
    disclosures,
    health,
    incidents,
    mitigations,
    models,
    organizations,
    search,
    sources,
    stats,
    usage,
)
from risk_radar.api.schemas import build_request_models
from risk_radar.container import Container
from risk_radar.core.config import get_settings
from risk_radar.core.logging import configure_logging, get_logger, kv

_logger = get_logger(__name__)

API_PREFIX = "/api/v1"


def create_app(container: Container | None = None) -> FastAPI:
    """Build the API around `container` (created from the environment when None)."""
    owns_container = container is None
    if container is None:
        settings = get_settings()
        configure_logging(settings.log, settings.paths.logs_dir, process_label="api")
        container = Container(settings)
    settings = container.settings
    api = settings.api

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Log startup and close the container this factory created."""
        _logger.info("api started", extra=kv(version=__version__, env=settings.env))
        try:
            yield
        finally:
            if owns_container:
                container.close()
            _logger.info("api stopped")

    app = FastAPI(title="AI Risk Radar API", version=__version__, lifespan=lifespan)
    app.state.container = container
    install_error_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    if api.allowed_hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(api.allowed_hosts))
    if api.cors_origins or api.cors_origin_regex:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(api.cors_origins),
            allow_origin_regex=api.cors_origin_regex,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type", REQUEST_ID_HEADER],
            expose_headers=[REQUEST_ID_HEADER],
        )
    # Added last so it is outermost: CORS preflights and error responses get the headers too.
    app.add_middleware(SecurityHeadersMiddleware)
    request_models = build_request_models(api)
    for router in (
        health.build_router(api),
        stats.build_router(api),
        incidents.build_router(api),
        search.build_router(api, request_models),
        assessments.build_router(api, request_models),
        mitigations.build_router(api),
        organizations.build_router(api),
        sources.build_router(api),
        usage.build_router(api, request_models),
        disclosures.build_router(api),
        atlas.build_router(api),
        analytics.build_router(api),
        models.build_router(api),
        chat.build_router(api, request_models),
    ):
        app.include_router(router, prefix=API_PREFIX)
    return app


__all__ = ["API_PREFIX", "create_app"]
