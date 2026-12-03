"""Test harness: in-memory SQLite + in-memory Redis + frozen clock.

Both are real substitutions of the production dependencies (SQLAlchemy and the
Redis command surface), so the code under test is the same code that runs
against PostgreSQL 16 and Redis 7.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.cache import FacetCache, InMemoryRedis
from app.config import Settings
from app.main import create_app
from app.models import Base
from tests.seed_data import seed_canonical

NOW = datetime(2026, 12, 3, 12, 0, 0)


class SelectCounter:
    """Counts SELECT statements so a cached hit can be proven, not claimed."""

    def __init__(self, engine) -> None:
        self.count = 0
        self._engine = engine
        event.listen(engine, "before_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, parameters, context, executemany) -> None:
        if statement.lstrip().upper().startswith("SELECT"):
            self.count += 1

    def reset(self) -> None:
        self.count = 0


@dataclass
class Ctx:
    app: object
    client: TestClient
    session_factory: object
    cache: FacetCache
    redis: InMemoryRedis
    counter: SelectCounter
    now: datetime

    def session(self):
        return self.session_factory()

    def facets(self, **params):
        return self.client.get("/api/mini/resources/facets", params=params or None)

    def resources(self, **params):
        return self.client.get("/api/mini/resources", params=params or None)

    def cache_keys(self) -> list[str]:
        return list(self.redis.scan_iter(match="mini:facets:e*:*"))

    @property
    def epoch(self) -> int:
        return self.cache.current_epoch()


@pytest.fixture()
def build_env():
    engines = []

    def _build(seed=seed_canonical, now: datetime = NOW, token: str | None = None):
        engine = create_engine(
            "sqlite+pysqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)
        with Session() as session:
            seed(session, now)
            session.commit()

        redis = InMemoryRedis()
        cache = FacetCache(redis, ttl_seconds=600)
        settings = Settings(
            database_url="sqlite+pysqlite://",
            redis_url=None,
            facet_cache_ttl_seconds=600,
            facet_cache_namespace="mini:facets",
            industry_tag_limit=30,
            internal_event_token=token,
        )
        app = create_app(
            settings=settings,
            session_factory=Session,
            cache=cache,
            now_provider=lambda: now,
        )
        engines.append(engine)
        return Ctx(
            app=app,
            client=TestClient(app),
            session_factory=Session,
            cache=cache,
            redis=redis,
            counter=SelectCounter(engine),
            now=now,
        )

    yield _build
    for engine in engines:
        engine.dispose()


@pytest.fixture()
def ctx(build_env):
    return build_env()
