"""HTTP API (FastAPI): app factory, middleware, error envelope and routers."""

from risk_radar.api.app import API_PREFIX, create_app

__all__ = ["API_PREFIX", "create_app"]
