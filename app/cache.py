"""Facet response cache.

Keys are namespace + epoch + sha256(sorted parameters). The epoch gives a
cheap, race free invalidation: bumping it makes every old key unreachable even
if a delete fails, and the keys themselves are deleted best effort so Redis
does not grow. TTL is 600 seconds per the ticket.

The cache always talks to a real Redis server through redis-py; the runtime
path has no in-process substitute.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.config import Settings
from app.constants import CACHE_NAMESPACE, CACHE_TTL_SECONDS
from app.filters import ResourceFilters

try:  # redis is a runtime dependency, but keep import failures non fatal
    import redis as redis_module
except ImportError:  # pragma: no cover - exercised only without the package
    redis_module = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class FacetCache:
    def __init__(
        self,
        client: Any,
        *,
        ttl_seconds: int = CACHE_TTL_SECONDS,
        namespace: str = CACHE_NAMESPACE,
    ) -> None:
        self._client = client
        self.ttl_seconds = int(ttl_seconds)
        self.namespace = namespace
        self.hits = 0
        self.misses = 0
        self.invalidations = 0

    @property
    def epoch_key(self) -> str:
        return f"{self.namespace}:epoch"

    def current_epoch(self) -> int:
        raw = self._client.get(self.epoch_key)
        return int(raw) if raw not in (None, "") else 0

    def key_for(self, filters: ResourceFilters) -> str:
        return f"{self.namespace}:e{self.current_epoch()}:{filters.cache_fingerprint()}"

    def get(self, filters: ResourceFilters) -> dict | None:
        raw = self._client.get(self.key_for(filters))
        if raw is None:
            self.misses += 1
            return None
        self.hits += 1
        return json.loads(raw)

    def set(self, filters: ResourceFilters, payload: dict) -> str:
        key = self.key_for(filters)
        self._client.set(
            key,
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            ex=self.ttl_seconds,
        )
        return key

    def invalidate(self) -> int:
        """Drop every cached facet response; returns how many keys were removed."""
        self._client.incr(self.epoch_key)
        pattern = f"{self.namespace}:e*:*"
        deleted = 0
        for key in list(self._client.scan_iter(match=pattern)):
            deleted += int(self._client.delete(key) or 0)
        self.invalidations += 1
        return deleted


def build_cache(settings: Settings) -> FacetCache:
    """Connect to the configured Redis server and wrap it in the facet cache."""
    if redis_module is None:  # pragma: no cover
        raise RuntimeError("the redis package is required to serve the facet cache")
    # RESP2 is used on purpose: redis-py defaults to RESP3 (HELLO), which the
    # Redis 3.0 series does not implement. RESP2 is understood by every
    # Redis release, so the same setting works on old and new servers.
    client = redis_module.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        protocol=settings.redis_protocol,
    )
    return FacetCache(
        client,
        ttl_seconds=settings.facet_cache_ttl_seconds,
        namespace=settings.facet_cache_namespace,
    )
