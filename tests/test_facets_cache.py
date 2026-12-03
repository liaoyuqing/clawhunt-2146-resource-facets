"""AC2: the second identical request is served from cache, and a lifecycle
event drops it. A cache hit is proven by both the response header and the
absence of any SQL statement, never by the header alone."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import update

from app import models
from tests.seed_data import AUTHOR, ORG_ID, SITE_A, resource_id


def test_second_request_hits_cache(ctx):
    params = {"category": "venue", "type": "supply"}

    first = ctx.facets(**params)
    assert first.status_code == 200
    assert first.headers["X-Facet-Cache"] == "miss"
    reads_after_first = ctx.counter.count
    assert reads_after_first > 0

    second = ctx.facets(**params)
    assert second.status_code == 200
    assert second.headers["X-Facet-Cache"] == "hit"
    assert ctx.counter.count == reads_after_first, "a cache hit must not touch the database"
    assert second.json() == first.json()


def test_cached_payload_has_a_ten_minute_ttl(ctx):
    ctx.facets(industry="TAG-01")
    keys = ctx.cache_keys()
    assert len(keys) == 1
    assert 590 <= ctx.redis.ttl(keys[0]) <= 600


def test_cache_key_covers_every_filter_parameter(ctx):
    selections = [
        {},
        {"type": "supply"},
        {"category": "venue"},
        {"industry": "TAG-01"},
        {"street": "ST-01"},
        {"q": "共享"},
        {"site_id": str(SITE_A)},
    ]
    fingerprints = set()
    for params in selections:
        response = ctx.facets(**params)
        assert response.status_code == 200
        assert response.headers["X-Facet-Cache"] == "miss", params
        fingerprints.add(response.headers["X-Facet-Key"])

    assert len(fingerprints) == len(selections)
    assert len(ctx.cache_keys()) == len(selections)


def test_cache_key_is_canonical(ctx):
    first = ctx.client.get("/api/mini/resources/facets?category=venue&type=supply")
    second = ctx.client.get("/api/mini/resources/facets?type=supply&category=venue")
    assert second.headers["X-Facet-Cache"] == "hit"
    assert first.headers["X-Facet-Key"] == second.headers["X-Facet-Key"]

    comma = ctx.client.get("/api/mini/resources/facets?category=venue,service")
    repeated = ctx.client.get("/api/mini/resources/facets?category=service&category=venue")
    assert repeated.headers["X-Facet-Cache"] == "hit"
    assert comma.headers["X-Facet-Key"] == repeated.headers["X-Facet-Key"]


@pytest.mark.parametrize(
    "event, mutate",
    [
        ("resource.unpublished", "unpublish"),
        ("resource.published", "publish"),
        ("resource.expired", "expire"),
    ],
)
def test_lifecycle_event_clears_the_cache(ctx, event, mutate):
    before = ctx.facets().json()
    keys = ctx.cache_keys()
    assert len(keys) == 1
    key = keys[0]
    epoch_before = ctx.epoch

    with ctx.session() as session:
        if mutate == "unpublish":
            session.execute(
                update(models.Resource)
                .where(models.Resource.id == resource_id("R01"))
                .values(status="unlisted")
            )
        elif mutate == "publish":
            session.add(
                models.Resource(
                    id=resource_id("R19"),
                    org_id=ORG_ID,
                    site_id=SITE_A,
                    title="新上架 共享办公",
                    resource_type="supply",
                    category_code="venue",
                    street_code="ST-01",
                    status="listed",
                    published_at=ctx.now,
                    created_at=ctx.now,
                    created_by=AUTHOR,
                    updated_at=ctx.now,
                )
            )
        else:
            session.execute(
                update(models.Resource)
                .where(models.Resource.id == resource_id("R02"))
                .values(expires_at=ctx.now - timedelta(minutes=5))
            )
        session.commit()

    # Before the event arrives the stale payload is still cached on purpose.
    assert ctx.redis.exists(key) == 1

    response = ctx.client.post(
        "/api/internal/resource-events",
        json={"event": event, "resource_id": str(resource_id("R01"))},
    )
    assert response.status_code == 202
    assert response.json()["accepted"] is True
    assert response.json()["invalidated_keys"] >= 1
    assert ctx.epoch == epoch_before + 1
    assert ctx.redis.exists(key) == 0, "the cached payload must be gone"

    after = ctx.facets()
    assert after.headers["X-Facet-Cache"] == "miss"
    expected_delta = -1 if mutate in {"unpublish", "expire"} else 1
    assert after.json()["total"] == before["total"] + expected_delta


def test_unpublish_updates_category_and_industry_counts(ctx):
    before = ctx.facets(category="venue").json()
    with ctx.session() as session:
        session.execute(
            update(models.Resource)
            .where(models.Resource.id == resource_id("R01"))
            .values(status="unlisted")
        )
        session.commit()
    ctx.client.post("/api/internal/resource-events", json={"event": "resource.unpublished"})

    after = ctx.facets(category="venue").json()
    assert after["total"] == before["total"] - 1
    before_tags = {o["code"]: o["count"] for o in before["industry_tags"]}
    after_tags = {o["code"]: o["count"] for o in after["industry_tags"]}
    assert after_tags["TAG-01"] == before_tags["TAG-01"] - 1
    assert after_tags.get("TAG-02", 0) == before_tags["TAG-02"] - 1


def test_invalidation_leaves_other_namespaces_alone(ctx):
    ctx.facets()
    ctx.redis.set("other:key", "keep-me")
    ctx.client.post("/api/internal/resource-events", json={"event": "resource.unpublished"})
    assert ctx.redis.exists("other:key") == 1
    assert len(ctx.cache_keys()) == 0


def test_cache_is_repopulated_after_invalidation(ctx):
    ctx.facets()
    ctx.client.post("/api/internal/resource-events", json={"event": "resource.unpublished"})
    first = ctx.facets()
    assert first.headers["X-Facet-Cache"] == "miss"
    second = ctx.facets()
    assert second.headers["X-Facet-Cache"] == "hit"
    assert second.json() == first.json()
