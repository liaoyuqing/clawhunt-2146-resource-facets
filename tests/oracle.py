"""Independent counting oracle.

The oracle rebuilds the expectation straight from the ORM tables with its own
WHERE clauses and distinct counts. It never calls app.queries, so a wrong
facet implementation cannot make these assertions agree with itself.
"""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import models


def shelf(now):
    resource = models.Resource
    return and_(
        resource.status == "listed",
        resource.deleted_at.is_(None),
        or_(resource.expires_at.is_(None), resource.expires_at > now),
    )


def conditions(
    now,
    *,
    types=(),
    categories=(),
    tags=(),
    streets=(),
    keyword=None,
    site_id=None,
):
    resource = models.Resource
    parts = [shelf(now)]
    if types:
        parts.append(resource.resource_type.in_(tuple(types)))
    if categories:
        parts.append(resource.category_code.in_(tuple(categories)))
    if streets:
        parts.append(resource.street_code.in_(tuple(streets)))
    if tags:
        assoc = models.resource_industry_tags
        parts.append(
            resource.id.in_(select(assoc.c.resource_id).where(assoc.c.tag_code.in_(tuple(tags))))
        )
    if keyword:
        parts.append(resource.title.contains(keyword, autoescape=True))
    if site_id is not None:
        parts.append(resource.site_id == site_id)
    return and_(*parts)


def select_titles():
    resource = models.Resource
    return select(resource.title).where(resource.deleted_at.is_(None))


def total(session: Session, now, **kwargs) -> int:
    resource = models.Resource
    stmt = select(func.count(func.distinct(resource.id))).where(conditions(now, **kwargs))
    return int(session.scalar(stmt) or 0)


def group_counts(session: Session, now, column: str, **kwargs) -> dict[str, int]:
    resource = models.Resource
    attr = getattr(resource, column)
    stmt = (
        select(attr, func.count(func.distinct(resource.id)))
        .where(conditions(now, **kwargs))
        .group_by(attr)
    )
    return {str(row[0]): int(row[1]) for row in session.execute(stmt).all() if row[0] is not None}


def industry_counts(session: Session, now, limit: int = 30, **kwargs) -> list[tuple[str, int]]:
    resource = models.Resource
    assoc = models.resource_industry_tags
    sub = select(resource.id).where(conditions(now, **kwargs)).subquery()
    stmt = (
        select(assoc.c.tag_code, func.count())
        .select_from(sub.join(assoc, assoc.c.resource_id == sub.c.id))
        .group_by(assoc.c.tag_code)
        .order_by(func.count().desc(), assoc.c.tag_code.asc())
        .limit(limit)
    )
    return [(row[0], int(row[1])) for row in session.execute(stmt).all()]


def street_counts(session: Session, now, **kwargs) -> list[tuple[str, int]]:
    resource = models.Resource
    street = models.Street
    sub = select(resource.id, resource.street_code).where(conditions(now, **kwargs)).subquery()
    stmt = (
        select(sub.c.street_code, func.count())
        .select_from(sub.join(street, street.code == sub.c.street_code))
        .group_by(sub.c.street_code)
        .order_by(func.count().desc(), sub.c.street_code.asc())
    )
    return [(row[0], int(row[1])) for row in session.execute(stmt).all()]
