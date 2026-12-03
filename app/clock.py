"""Single clock source.

All persisted timestamps are naive UTC. Keeping one helper makes the
"on shelf" predicate reproducible in tests and in production.
"""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Return the current time as naive UTC."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
