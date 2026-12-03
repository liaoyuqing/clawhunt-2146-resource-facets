"""Environment driven settings. No secret is ever hard coded."""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.constants import CACHE_NAMESPACE, CACHE_TTL_SECONDS, INDUSTRY_TAG_LIMIT


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite+pysqlite:///./local.db"
    redis_url: str | None = None
    facet_cache_ttl_seconds: int = CACHE_TTL_SECONDS
    facet_cache_namespace: str = CACHE_NAMESPACE
    industry_tag_limit: int = INDUSTRY_TAG_LIMIT
    internal_event_token: str | None = None


def load_settings() -> Settings:
    """Read settings from the process environment."""
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite+pysqlite:///./local.db"),
        redis_url=os.environ.get("REDIS_URL") or None,
        facet_cache_ttl_seconds=int(
            os.environ.get("FACET_CACHE_TTL_SECONDS", str(CACHE_TTL_SECONDS))
        ),
        facet_cache_namespace=os.environ.get("FACET_CACHE_NAMESPACE", CACHE_NAMESPACE),
        industry_tag_limit=int(os.environ.get("INDUSTRY_TAG_LIMIT", str(INDUSTRY_TAG_LIMIT))),
        internal_event_token=os.environ.get("INTERNAL_EVENT_TOKEN") or None,
    )
