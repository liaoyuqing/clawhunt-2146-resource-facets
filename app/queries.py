"""The single query constructor used by both endpoints.

Facets and the list endpoint must agree on what "the current slice" means, so
both call build_resource_query / count_resources here instead of writing their
own WHERE clauses. The only difference between a facet group and the total is
the exclude set: a group never applies its own filter.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app import models
from app.clock import utcnow
from app.filters import (
    GROUP_CATEGORY,
    GROUP_INDUSTRY,
    GROUP_STREET,
    GROUP_TYPE,
    ResourceFilters,
)


def on_shelf_conditions(moment: datetime) -> tuple:
    """A resource is on shelf when it is listed, not deleted and not expired."""
    resource = models.Resource
    return (
        resource.status == "listed",
        resource.deleted_at.is_(None),
        or_(resource.expires_at.is_(None), resource.expires_at > moment),
    )


def build_resource_query(
    filters: ResourceFilters,
    *,
    exclude: frozenset[str] = frozenset(),
    now: datetime | None = None,
) -> Select:
    """Return the row set of the current slice.

    exclude names filter groups that must be ignored. The facet endpoint
    passes the group currently being rendered, which is exactly the
    "own dimension does not filter itself" rule.
    """
    moment = now or utcnow()
    resource = models.Resource
    stmt = select(resource).where(*on_shelf_conditions(moment))

    # Filters with no facet group of their own always apply, including inside
    # every group, because they are not what the user is facet-browsing.
    if filters.site_id is not None:
        stmt = stmt.where(resource.site_id == filters.site_id)
    if filters.keyword:
        stmt = stmt.where(resource.title.contains(filters.keyword.strip(), autoescape=True))

    if filters.types and GROUP_TYPE not in exclude:
        stmt = stmt.where(resource.resource_type.in_(filters.types))
    if filters.categories and GROUP_CATEGORY not in exclude:
        stmt = stmt.where(resource.category_code.in_(filters.categories))
    if filters.streets and GROUP_STREET not in exclude:
        stmt = stmt.where(resource.street_code.in_(filters.streets))
    if filters.industry_tags and GROUP_INDUSTRY not in exclude:
        tagged = select(models.resource_industry_tags.c.resource_id).where(
            models.resource_industry_tags.c.tag_code.in_(filters.industry_tags)
        )
        stmt = stmt.where(resource.id.in_(tagged))
    return stmt


def count_resources(
    session: Session,
    filters: ResourceFilters,
    *,
    exclude: frozenset[str] = frozenset(),
    now: datetime | None = None,
) -> int:
    """Count the rows of the current slice."""
    base = build_resource_query(filters, exclude=exclude, now=now)
    total = session.scalar(select(func.count()).select_from(base.subquery()))
    return int(total or 0)
