"""Application factory."""

from __future__ import annotations

from datetime import datetime

from fastapi import FastAPI

from app.api import events as events_api
from app.api import resources as resources_api
from app.cache import FacetCache, build_cache
from app.clock import utcnow
from app.config import Settings, load_settings
from app.db import build_engine, build_session_factory


def create_app(
    *,
    settings: Settings | None = None,
    session_factory=None,
    cache: FacetCache | None = None,
    now_provider=None,
) -> FastAPI:
    cfg = settings or load_settings()
    app = FastAPI(
        title="Mini Program Resource Hall API",
        version="1.0.0",
        description="Facet options and on-shelf counts for the resource hall panel.",
    )
    app.state.settings = cfg

    if session_factory is None:
        engine = build_engine(cfg.database_url)
        app.state.engine = engine
        session_factory = build_session_factory(engine)
    app.state.session_factory = session_factory
    app.state.facet_cache = cache if cache is not None else build_cache(cfg)
    app.state.now_provider = now_provider or utcnow

    app.include_router(resources_api.router)
    app.include_router(events_api.router)

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict:
        return {"status": "ok"}

    return app


__all__ = ["create_app"]
