"""Environment driven settings. No secret is ever hard coded."""

from __future__ import annotations

import os
from dataclasses import dataclass

from app.constants import CACHE_NAMESPACE, CACHE_TTL_SECONDS, INDUSTRY_TAG_LIMIT

# The service refuses to start without a real PostgreSQL 16 and a real Redis.
# There is no in-process substitute in the runtime path, so a stub can never
# be mistaken for the production dependency.
DEFAULT_REDIS_PROTOCOL = 2


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    facet_cache_ttl_seconds: int = CACHE_TTL_SECONDS
    facet_cache_namespace: str = CACHE_NAMESPACE
    industry_tag_limit: int = INDUSTRY_TAG_LIMIT
    internal_event_token: str | None = None
    redis_protocol: int = DEFAULT_REDIS_PROTOCOL


def load_settings() -> Settings:
    """Read settings from the process environment."""
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is required: it must point at the PostgreSQL 16 instance."
        )
    redis_url = os.environ.get("REDIS_URL")
    if not redis_url:
        raise RuntimeError("REDIS_URL is required: it must point at the Redis instance.")
    return Settings(
        database_url=database_url,
        redis_url=redis_url,
        facet_cache_ttl_seconds=int(
            os.environ.get("FACET_CACHE_TTL_SECONDS", str(CACHE_TTL_SECONDS))
        ),
        facet_cache_namespace=os.environ.get("FACET_CACHE_NAMESPACE", CACHE_NAMESPACE),
        industry_tag_limit=int(os.environ.get("INDUSTRY_TAG_LIMIT", str(INDUSTRY_TAG_LIMIT))),
        internal_event_token=os.environ.get("INTERNAL_EVENT_TOKEN") or None,
        redis_protocol=int(
            os.environ.get("REDIS_PROTOCOL", str(DEFAULT_REDIS_PROTOCOL))
        ),
    )
