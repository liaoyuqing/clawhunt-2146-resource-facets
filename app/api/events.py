"""Internal resource lifecycle event intake.

The publishing service posts here after it has written the new resource state,
so the only job of this endpoint is to drop the cached facet payloads.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.api.deps import get_cache
from app.cache import FacetCache
from app.events import UnknownEventError, invalidate_for_event

router = APIRouter(prefix="/api/internal", tags=["internal"])


class ResourceEventIn(BaseModel):
    event: str
    resource_id: str | None = None
    occurred_at: datetime | None = None


@router.post("/resource-events", status_code=202)
def ingest_resource_event(
    payload: ResourceEventIn,
    request: Request,
    cache: FacetCache = Depends(get_cache),
) -> dict:
    expected_token = request.app.state.settings.internal_event_token
    if expected_token and request.headers.get("X-Internal-Token") != expected_token:
        raise HTTPException(status_code=401, detail="invalid internal event token")
    try:
        deleted = invalidate_for_event(cache, payload.event)
    except UnknownEventError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "accepted": True,
        "event": payload.event,
        "invalidated_keys": deleted,
        "cache_epoch": cache.current_epoch(),
    }
