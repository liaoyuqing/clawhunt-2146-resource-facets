"""Mini program resource hall: facet panel and list."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, queries
from app.api.deps import get_cache, get_now, get_session, get_settings, resource_filters
from app.cache import FacetCache
from app.config import Settings
from app.facets import compute_facets
from app.filters import ResourceFilters
from app.schemas import FacetResponse, ResourceItem, ResourceListResponse, StreetRef

router = APIRouter(prefix="/api/mini/resources", tags=["mini-resources"])


@router.get(
    "/facets",
    response_model=FacetResponse,
    summary="Filter options and on-shelf counts for the resource hall panel",
)
def read_facets(
    request: Request,
    response: Response,
    filters: ResourceFilters = Depends(resource_filters),
    session: Session = Depends(get_session),
    cache: FacetCache = Depends(get_cache),
    now: datetime = Depends(get_now),
    settings: Settings = Depends(get_settings),
) -> FacetResponse:
    cached = cache.get(filters)
    response.headers["X-Facet-Cache"] = "miss" if cached is None else "hit"
    response.headers["X-Facet-Key"] = filters.cache_fingerprint()[:16]
    if cached is not None:
        return FacetResponse.model_validate(cached)

    payload = compute_facets(
        session, filters, now=now, industry_limit=settings.industry_tag_limit
    )
    cache.set(filters, payload)
    return FacetResponse.model_validate(payload)


@router.get(
    "",
    response_model=ResourceListResponse,
    summary="On-shelf resources; total shares the facet query constructor",
)
def list_resources(
    filters: ResourceFilters = Depends(resource_filters),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
    now: datetime = Depends(get_now),
) -> ResourceListResponse:
    total = queries.count_resources(session, filters, now=now)
    stmt = (
        queries.build_resource_query(filters, now=now)
        .order_by(
            models.Resource.published_at.is_(None),
            models.Resource.published_at.desc(),
            models.Resource.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = list(session.scalars(stmt).all())

    street_codes = {row.street_code for row in rows if row.street_code}
    streets: dict[str, models.Street] = {}
    if street_codes:
        streets = {
            street.code: street
            for street in session.scalars(
                select(models.Street).where(models.Street.code.in_(street_codes))
            ).all()
        }

    items: list[ResourceItem] = []
    for row in rows:
        street = streets.get(row.street_code) if row.street_code else None
        items.append(
            ResourceItem(
                id=str(row.id),
                title=row.title,
                type=row.resource_type,
                category=row.category_code,
                industry_tags=sorted(tag.code for tag in row.industry_tags),
                street=(
                    StreetRef(code=street.code, name=street.name, district=street.district)
                    if street is not None
                    else None
                ),
                published_at=row.published_at,
            )
        )
    return ResourceListResponse(total=total, page=page, page_size=page_size, items=items)
