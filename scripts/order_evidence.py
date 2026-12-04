"""Prove the tie-break order on PostgreSQL 16.

Two industry tags share the same count, three streets include a tie, and the
API must return count descending then code ascending every time.

Usage: python scripts/order_evidence.py
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import models
from app.cache import FacetCache
from app.config import Settings
from app.main import create_app
from scripts.harness import (
    CACHE_NAMESPACE,
    DATABASE_URL,
    NOW,
    REDIS_PROTOCOL,
    REDIS_URL,
    clear_cache,
    truncate_all,
)

ORG = UUID("11111111-1111-1111-1111-111111111111")
SITE = UUID("22222222-2222-2222-2222-222222222222")
AUTHOR = UUID("33333333-3333-3333-3333-333333333333")


def seed(session, now: datetime) -> None:
    session.add_all(
        [
            models.Street(code="ST-A1", name="甲街", district="一区"),
            models.Street(code="ST-B2", name="乙街", district="一区"),
            models.Street(code="ST-C3", name="丙街", district="二区"),
            models.IndustryTag(code="TAG-A", name="甲标签"),
            models.IndustryTag(code="TAG-B", name="乙标签"),
            models.IndustryTag(code="TAG-C", name="丙标签"),
        ]
    )
    session.flush()
    tags = {tag.code: tag for tag in session.query(models.IndustryTag).all()}
    streets = {street.code: street for street in session.query(models.Street).all()}

    # TAG-A twice, TAG-B twice, TAG-C once; ST-A1 twice, ST-B2 once, ST-C3 once.
    specs = [
        ("T-01", "venue", "ST-A1", ["TAG-A"]),
        ("T-02", "venue", "ST-A1", ["TAG-A", "TAG-B"]),
        ("T-03", "venue", "ST-B2", ["TAG-B"]),
        ("T-04", "venue", "ST-C3", ["TAG-C"]),
    ]
    for suffix, category, street, tag_codes in specs:
        resource = models.Resource(
            id=UUID(f"44444444-4444-4444-4444-4444444444{suffix[2:]}"),
            org_id=ORG,
            site_id=SITE,
            title=f"并列样本 {suffix}",
            resource_type="supply",
            category_code=category,
            street_code=street,
            status="listed",
            published_at=now - timedelta(days=1),
            created_at=now - timedelta(days=30),
            created_by=AUTHOR,
            updated_at=now - timedelta(hours=1),
        )
        resource.industry_tags = [tags[code] for code in tag_codes]
        session.add(resource)
    session.flush()


def main() -> int:
    engine = create_engine(DATABASE_URL, future=True)
    truncate_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)
    with Session() as session:
        seed(session, NOW)
        session.commit()

    import redis

    client = redis.Redis.from_url(REDIS_URL, decode_responses=True, protocol=REDIS_PROTOCOL)
    clear_cache(client)
    settings = Settings(
        database_url=DATABASE_URL,
        redis_url=REDIS_URL,
        facet_cache_ttl_seconds=600,
        facet_cache_namespace=CACHE_NAMESPACE,
        industry_tag_limit=30,
        internal_event_token=None,
        redis_protocol=REDIS_PROTOCOL,
    )
    app = create_app(
        settings=settings,
        session_factory=Session,
        cache=FacetCache(client, ttl_seconds=600, namespace=CACHE_NAMESPACE),
        now_provider=lambda: NOW,
    )
    from fastapi.testclient import TestClient

    body = TestClient(app).get("/api/mini/resources/facets").json()
    with engine.connect() as connection:
        pg_version = connection.execute(text("SHOW server_version")).scalar()
    print(f"server | postgresql={pg_version}")

    industries = [(option["count"], option["code"]) for option in body["industry_tags"]]
    print(f"industry_tags_observed | {industries}")
    expected_industries = [(2, "TAG-A"), (2, "TAG-B"), (1, "TAG-C")]
    print(f"industry_tags_expected | {expected_industries}")
    assert industries == expected_industries, industries
    assert industries == sorted(industries, key=lambda item: (-item[0], item[1]))

    streets = [(option["count"], option["code"]) for option in body["streets"]]
    print(f"streets_observed | {streets}")
    expected_streets = [(2, "ST-A1"), (1, "ST-B2"), (1, "ST-C3")]
    print(f"streets_expected | {expected_streets}")
    assert streets == expected_streets, streets
    assert streets == sorted(streets, key=lambda item: (-item[0], item[1]))
    print("result | tie_break_by_code_ascending=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())