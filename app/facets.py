"""Facet computation.

Rule (the core of this ticket): the counts of one group are computed with all
filters of the other groups applied, but never with the group's own filter.
So after picking category A the category panel still describes the full slice
(all 8 options keep their global counts, zero-count options can be greyed out),
while the industry panel only counts resources inside category A.

total, on the other hand, applies every filter and therefore equals the list
endpoint total for the same parameters.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models, queries
from app.clock import utcnow
from app.constants import CATEGORIES, INDUSTRY_TAG_LIMIT, RESOURCE_TYPES
from app.filters import GROUP_CATEGORY, GROUP_INDUSTRY, GROUP_STREET, GROUP_TYPE, ResourceFilters


def _group_counts(
    session: Session,
    filters: ResourceFilters,
    column_name: str,
    group: str,
    moment: datetime,
) -> dict[str, int]:
    sub = queries.build_resource_query(
        filters, exclude=frozenset({group}), now=moment
    ).subquery()
    column = sub.c[column_name]
    rows = session.execute(select(column, func.count()).group_by(column)).all()
    return {str(row[0]): int(row[1]) for row in rows if row[0] is not None}


def _industry_counts(
    session: Session,
    filters: ResourceFilters,
    moment: datetime,
    limit: int,
) -> list[dict]:
    sub = queries.build_resource_query(
        filters, exclude=frozenset({GROUP_INDUSTRY}), now=moment
    ).subquery()
    assoc = models.resource_industry_tags
    stmt = (
        select(assoc.c.tag_code, models.IndustryTag.name, func.count())
        .select_from(sub.join(assoc, assoc.c.resource_id == sub.c.id))
        .join(models.IndustryTag, models.IndustryTag.code == assoc.c.tag_code)
        .group_by(assoc.c.tag_code, models.IndustryTag.name)
        .order_by(func.count().desc(), assoc.c.tag_code.asc())
        .limit(limit)
    )
    return [
        {"code": row[0], "name": row[1], "count": int(row[2])}
        for row in session.execute(stmt).all()
    ]


def _street_counts(
    session: Session, filters: ResourceFilters, moment: datetime
) -> list[dict]:
    sub = queries.build_resource_query(
        filters, exclude=frozenset({GROUP_STREET}), now=moment
    ).subquery()
    stmt = (
        select(
            sub.c.street_code,
            models.Street.name,
            models.Street.district,
            func.count(),
        )
        .select_from(sub.join(models.Street, models.Street.code == sub.c.street_code))
        .group_by(sub.c.street_code, models.Street.name, models.Street.district)
        .order_by(func.count().desc(), sub.c.street_code.asc())
    )
    return [
        {"code": row[0], "name": row[1], "district": row[2], "count": int(row[3])}
        for row in session.execute(stmt).all()
    ]


def compute_facets(
    session: Session,
    filters: ResourceFilters,
    *,
    now: datetime | None = None,
    industry_limit: int = INDUSTRY_TAG_LIMIT,
) -> dict:
    """Build the whole facet payload for one filter selection."""
    moment = now or utcnow()

    # total is the only number that applies every filter.
    total = queries.count_resources(session, filters, now=moment)

    type_counts = _group_counts(session, filters, "resource_type", GROUP_TYPE, moment)
    category_counts = _group_counts(
        session, filters, "category_code", GROUP_CATEGORY, moment
    )

    return {
        "types": [
            {"code": code, "name": name, "count": type_counts.get(code, 0)}
            for code, name in RESOURCE_TYPES
        ],
        "categories": [
            {"code": code, "name": name, "count": category_counts.get(code, 0)}
            for code, name in CATEGORIES
        ],
        "industry_tags": _industry_counts(session, filters, moment, industry_limit),
        "streets": _street_counts(session, filters, moment),
        "total": total,
    }
