"""Resource lifecycle events.

An event arrives after the writer already changed the resource row, so the
handler only has to drop the cached facet payloads: every response computed
before the event may contain counts that are now wrong.
"""

from __future__ import annotations

from app.cache import FacetCache
from app.constants import CACHE_INVALIDATING_EVENTS


class UnknownEventError(ValueError):
    pass


def invalidate_for_event(cache: FacetCache, event_name: str) -> int:
    if event_name not in CACHE_INVALIDATING_EVENTS:
        raise UnknownEventError(f"unsupported resource event: {event_name}")
    return cache.invalidate()
