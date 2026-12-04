"""Test harness: PostgreSQL 16 + real Redis + frozen clock.

Both dependencies are the production ones:

* `DATABASE_URL` and `REDIS_URL` come from the environment; the test path
  never instantiates an in-process substitute;
* the tables are created by the Alembic migration chain
  (`alembic upgrade head`), never by `Base.metadata.create_all`;
* the cache talks to a real Redis server through redis-py.

A frozen clock keeps the "on shelf" predicate reproducible.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

from app.cache import FacetCache
from app.config import Settings
from app.main import create_app
from tests.seed_data import seed_canonical

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 3, 12, 0, 0)
CACHE_NAMESPACE = "mini:facets"
REDIS_PROTOCOL = int(os.environ.get("REDIS_PROTOCOL", "2"))

DATABASE_URL = os.environ.get("DATABASE_URL")
REDIS_URL = os.environ.get("REDIS_URL")

if not DATABASE_URL or not REDIS_URL:
    raise RuntimeError(
        "DATABASE_URL and REDIS_URL must point at a real PostgreSQL 16 and a real "
        "Redis instance; this suite refuses to run against a substitute."
    )


class SelectCounter:
    """Counts SELECT statements so a cache hit can be proven, not claimed."""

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
    redis: redis.Redis
    counter: SelectCounter
    now: datetime

    def session(self):
        return self.session_factory()

    def facets(self, **params):
        return self.client.get("/api/mini/resources/facets", params=params or None)

    def resources(self, **params):
        return self.client.get("/api/mini/resources", params=params or None)

    def cache_keys(self) -> list[str]:
        return list(self.redis.scan_iter(match=f"{CACHE_NAMESPACE}:e*:*"))

    @property
    def epoch(self) -> int:
        return self.cache.current_epoch()


def _clear_namespace(client: redis.Redis) -> None:
    """Remove the facet cache namespace so every test starts from a clean cache."""
    keys = list(client.scan_iter(match=f"{CACHE_NAMESPACE}:*"))
    keys.extend(client.scan_iter(match="other:key"))
    if keys:
        client.delete(*keys)


@pytest.fixture(scope="session")
def database() -> list[str]:
    """Build the schema with the Alembic migration chain, like production does."""
    engine = create_engine(DATABASE_URL, future=True)
    with engine.begin() as connection:
        for table in (
            "resource_industry_tags",
            "resources",
            "industry_tags",
            "streets",
            "alembic_version",
        ):
            connection.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
    engine.dispose()

    env = dict(os.environ)
    env["DATABASE_URL"] = DATABASE_URL
    process = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    if process.returncode != 0:
        raise RuntimeError(
            "alembic upgrade head failed:\n" + process.stdout + "\n" + process.stderr
        )

    engine = create_engine(DATABASE_URL, future=True)
    with engine.connect() as connection:
        tables = [
            row[0]
            for row in connection.execute(
                text(
                    "select tablename from pg_tables "
                    "where schemaname = current_schema() order by tablename"
                )
            )
        ]
    engine.dispose()
    return tables


@pytest.fixture(scope="session")
def pg_engine(database):
    engine = create_engine(DATABASE_URL, future=True)
    counter = SelectCounter(engine)
    yield engine, counter
    engine.dispose()


@pytest.fixture()
def build_env(pg_engine):
    engine, counter = pg_engine

    def _build(seed=seed_canonical, now: datetime = NOW, token: str | None = None):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "TRUNCATE resources, resource_industry_tags, "
                    "industry_tags, streets"
                )
            )
        Session = sessionmaker(
            bind=engine, expire_on_commit=False, autoflush=False, future=True
        )
        with Session() as session:
            seed(session, now)
            session.commit()

        client = redis.Redis.from_url(
            REDIS_URL, decode_responses=True, protocol=REDIS_PROTOCOL
        )
        _clear_namespace(client)
        counter.reset()
        cache = FacetCache(client, ttl_seconds=600, namespace=CACHE_NAMESPACE)
        settings = Settings(
            database_url=DATABASE_URL,
            redis_url=REDIS_URL,
            facet_cache_ttl_seconds=600,
            facet_cache_namespace=CACHE_NAMESPACE,
            industry_tag_limit=30,
            internal_event_token=token,
            redis_protocol=REDIS_PROTOCOL,
        )
        app = create_app(
            settings=settings,
            session_factory=Session,
            cache=cache,
            now_provider=lambda: now,
        )
        return Ctx(
            app=app,
            client=TestClient(app),
            session_factory=Session,
            cache=cache,
            redis=client,
            counter=counter,
            now=now,
        )

    yield _build


@pytest.fixture()
def ctx(build_env):
    return build_env()
