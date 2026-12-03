"""Facet response cache.

Keys are namespace + epoch + sha256(sorted parameters). The epoch gives a
cheap, race free invalidation: bumping it makes every old key unreachable even
if a delete fails, and the keys themselves are deleted best effort so Redis
does not grow. TTL is 600 seconds per the ticket.
"""

from __future__ import annotations

import fnmatch
import json
import logging
import time
from typing import Any, Iterator

from app.config import Settings
from app.constants import CACHE_NAMESPACE, CACHE_TTL_SECONDS
from app.filters import ResourceFilters

try:  # redis is a runtime dependency, but keep import failures non fatal
    import redis as redis_module
except ImportError:  # pragma: no cover - exercised only without the package
    redis_module = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class InMemoryRedis:
    """Minimal Redis subset used by tests and by single process local dev.

    Implements exactly the commands FacetCache needs. TTL uses a monotonic
    clock so tests never sleep.
    """

    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}
        self.commands: list[tuple[str, str]] = []

    def _purge(self, key: str) -> None:
        item = self._data.get(key)
        if item is None:
            return
        _, expires_at = item
        if expires_at is not None and expires_at <= time.monotonic():
            del self._data[key]

    def get(self, key: str) -> str | None:
        self.commands.append(("get", key))
        self._purge(key)
        item = self._data.get(key)
        return None if item is None else item[0]

    def set(self, key: str, value: str) -> bool:
        self.commands.append(("set", key))
        self._data[key] = (value, None)
        return True

    def setex(self, key: str, ttl_seconds: int, value: str) -> bool:
        self.commands.append(("setex", key))
        self._data[key] = (value, time.monotonic() + int(ttl_seconds))
        return True

    def incr(self, key: str) -> int:
        self.commands.append(("incr", key))
        self._purge(key)
        current = int(self._data[key][0]) if key in self._data else 0
        value = current + 1
        self._data[key] = (str(value), None)
        return value

    def delete(self, *keys: str) -> int:
        self.commands.append(("delete", ",".join(keys)))
        removed = 0
        for key in keys:
            if key in self._data:
                del self._data[key]
                removed += 1
        return removed

    def scan_iter(self, match: str = "*") -> Iterator[str]:
        self.commands.append(("scan_iter", match))
        for key in list(self._data.keys()):
            self._purge(key)
            if fnmatch.fnmatchcase(key, match):
                yield key

    def exists(self, key: str) -> int:
        self.commands.append(("exists", key))
        self._purge(key)
        return 1 if key in self._data else 0

    def ttl(self, key: str) -> int:
        self.commands.append(("ttl", key))
        self._purge(key)
        item = self._data.get(key)
        if item is None:
            return -2
        expires_at = item[1]
        if expires_at is None:
            return -1
        return max(0, int(round(expires_at - time.monotonic())))

    def flushdb(self) -> bool:
        self._data.clear()
        return True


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
        self._client.setex(
            key, self.ttl_seconds, json.dumps(payload, ensure_ascii=False, sort_keys=True)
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
    if settings.redis_url:
        if redis_module is None:  # pragma: no cover
            raise RuntimeError("REDIS_URL is set but the redis package is not installed")
        client = redis_module.Redis.from_url(settings.redis_url, decode_responses=True)
        return FacetCache(
            client,
            ttl_seconds=settings.facet_cache_ttl_seconds,
            namespace=settings.facet_cache_namespace,
        )
    logger.warning(
        "REDIS_URL is not set; falling back to the in-process cache. "
        "Set REDIS_URL in production so every worker shares one cache."
    )
    return FacetCache(
        InMemoryRedis(),
        ttl_seconds=settings.facet_cache_ttl_seconds,
        namespace=settings.facet_cache_namespace,
    )
