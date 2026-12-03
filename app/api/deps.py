"""Shared dependencies.

Both endpoints take their filters from resource_filters, so "the list endpoint
and the facet endpoint accept the same parameters" is true by construction,
not by copy pasted signatures.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Iterator

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.cache import FacetCache
from app.config import Settings
from app.constants import CATEGORY_CODES, TYPE_CODES
from app.filters import ResourceFilters, normalize_values


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    session: Session = factory()
    try:
        yield session
    finally:
        session.close()


def get_cache(request: Request) -> FacetCache:
    return request.app.state.facet_cache


def get_now(request: Request) -> datetime:
    return request.app.state.now_provider()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def resource_filters(
    resource_type: list[str] | None = Query(
        default=None, alias="type", description="supply / demand, repeatable"
    ),
    category: list[str] | None = Query(
        default=None, description="one of the 8 fixed category codes, repeatable"
    ),
    industry: list[str] | None = Query(
        default=None, description="industry tag codes, repeatable"
    ),
    street: list[str] | None = Query(default=None, description="street codes, repeatable"),
    q: str | None = Query(default=None, max_length=100, description="title keyword"),
    site_id: str | None = Query(default=None, description="site UUID"),
) -> ResourceFilters:
    types = normalize_values(resource_type)
    categories = normalize_values(category)
    bad_types = [value for value in types if value not in TYPE_CODES]
    if bad_types:
        raise HTTPException(
            status_code=422,
            detail={"field": "type", "invalid": bad_types, "allowed": list(TYPE_CODES)},
        )
    bad_categories = [value for value in categories if value not in CATEGORY_CODES]
    if bad_categories:
        raise HTTPException(
            status_code=422,
            detail={
                "field": "category",
                "invalid": bad_categories,
                "allowed": list(CATEGORY_CODES),
            },
        )
    parsed_site: uuid.UUID | None = None
    if site_id:
        try:
            parsed_site = uuid.UUID(site_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail={"field": "site_id", "invalid": site_id}
            ) from exc
    keyword = q.strip() if q else None
    return ResourceFilters(
        types=types,
        categories=categories,
        industry_tags=normalize_values(industry),
        streets=normalize_values(street),
        keyword=keyword or None,
        site_id=parsed_site,
    )


FiltersDep = Depends(resource_filters)
