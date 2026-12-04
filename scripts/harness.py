"""Shared bootstrap for the standalone evidence scripts.

The scripts run outside pytest, but they use the very same production
dependencies as the test suite: a real PostgreSQL 16 (schema built by the
Alembic chain) and a real Redis server.
"""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import redis
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.cache import FacetCache  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.seed_data import seed_canonical  # noqa: E402

NOW = datetime(2026, 12, 3, 12, 0, 0)
CACHE_NAMESPACE = "mini:facets"
REDIS_PROTOCOL = int(os.environ.get("REDIS_PROTOCOL", "2"))
DATABASE_URL = os.environ.get("DATABASE_URL")
REDIS_URL = os.environ.get("REDIS_URL")

if not DATABASE_URL or not REDIS_URL:
    raise RuntimeError(
        "DATABASE_URL and REDIS_URL must point at a real PostgreSQL 16 and a real "
        "Redis instance."
    )


@dataclass
class Env:
    engine: object
    app: object
    client: TestClient
    session_factory: object
    cache: FacetCache
    redis: redis.Redis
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


def upgrade_to_head() -> str:
    """Run the Alembic migration chain and return its raw output."""
    env = dict(os.environ)
    env["DATABASE_URL"] = DATABASE_URL
    process = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    output = process.stdout + process.stderr
    if process.returncode != 0:
        raise RuntimeError("alembic upgrade head failed:\n" + output)
    return output


def reset_schema() -> None:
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


def truncate_all(engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE resources, resource_industry_tags, industry_tags, streets"
            )
        )


def clear_cache(client: redis.Redis) -> None:
    keys = list(client.scan_iter(match=f"{CACHE_NAMESPACE}:*"))
    keys.extend(client.scan_iter(match="other:key"))
    if keys:
        client.delete(*keys)


def server_versions(engine, client: redis.Redis) -> tuple[str, str]:
    with engine.connect() as connection:
        pg_version = str(connection.execute(text("SHOW server_version")).scalar())
    redis_version = str(client.info("server").get("redis_version"))
    return pg_version, redis_version


def build_env(*, seed=seed_canonical, now: datetime = NOW, token: str | None = None) -> Env:
    engine = create_engine(DATABASE_URL, future=True)
    truncate_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)
    with Session() as session:
        seed(session, now)
        session.commit()

    client = redis.Redis.from_url(
        REDIS_URL, decode_responses=True, protocol=REDIS_PROTOCOL
    )
    clear_cache(client)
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
    return Env(
        engine=engine,
        app=app,
        client=TestClient(app),
        session_factory=Session,
        cache=cache,
        redis=client,
        now=now,
    )