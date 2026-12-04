"""Machine readable acceptance log.

Fixed fields per line: AC | item | expected | measured | result | evidence.

Runs against a real PostgreSQL 16 (schema built by the Alembic chain) and a
real Redis server, exactly like the pytest suite.

Usage: python scripts/acceptance_report.py
Exit code 0 means every measured value equals the expected value.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import update

from app import models
from scripts.harness import CACHE_NAMESPACE, NOW, build_env, server_versions
from tests import oracle
from tests.seed_data import SITE_A, resource_id

FAILURES = 0


def report(ac: str, item: str, expected, measured, evidence: str) -> None:
    global FAILURES
    ok = expected == measured
    if not ok:
        FAILURES += 1
    print(
        f"AC={ac} | item={item} | expected={expected} | measured={measured} | "
        f"result={'PASS' if ok else 'FAIL'} | evidence={evidence}"
    )


def main() -> int:
    env = build_env()
    facets = env.facets
    listing = env.resources

    base = facets().json()
    picked = facets(category="venue").json()
    base_categories = {option["code"]: option["count"] for option in base["categories"]}
    picked_categories = {option["code"]: option["count"] for option in picked["categories"]}
    report(
        "AC1",
        "category_group_after_selecting_venue",
        base_categories,
        picked_categories,
        "tests/test_facets_self_exclusion.py::test_category_group_ignores_its_own_filter",
    )

    with env.session() as session:
        expected_industry = dict(oracle.industry_counts(session, NOW, categories=("venue",)))
        naive_categories = oracle.group_counts(
            session, NOW, "category_code", categories=("venue",)
        )
    measured_industry = {
        option["code"]: option["count"] for option in picked["industry_tags"]
    }
    report(
        "AC1",
        "industry_group_limited_to_venue",
        expected_industry,
        measured_industry,
        "tests/test_facets_self_exclusion.py::test_industry_group_only_counts_the_selected_category",
    )
    report(
        "AC1",
        "naive_panel_differs_from_delivered_panel",
        True,
        naive_categories != picked_categories,
        "tests/test_facets_self_exclusion.py::test_category_self_exclusion_differs_from_the_naive_result",
    )
    report(
        "AC1",
        "total_applies_selected_category",
        4,
        picked["total"],
        "tests/test_total_matches_list.py::test_total_equals_list_total[category]",
    )

    first = facets(category="venue", type="supply")
    key_after_first = sorted(env.cache_keys())[0]
    ttl_after_first = env.redis.ttl(key_after_first)
    selections_before_second = env.cache.hits
    second = facets(category="venue", type="supply")
    report(
        "AC2",
        "first_request_cache_state",
        "miss",
        first.headers["X-Facet-Cache"],
        "tests/test_facets_cache.py::test_second_request_hits_cache",
    )
    report(
        "AC2",
        "cache_key_name",
        f"{CACHE_NAMESPACE}:e0:<sha256>",
        key_after_first.rsplit(":", 1)[0] + ":<sha256>",
        "docs/checks/09-redis-cache.log",
    )
    report(
        "AC2",
        "cache_ttl_seconds_after_first_request",
        600,
        ttl_after_first,
        "docs/checks/09-redis-cache.log",
    )
    report(
        "AC2",
        "second_request_cache_state",
        "hit",
        second.headers["X-Facet-Cache"],
        "tests/test_facets_cache.py::test_second_request_hits_cache",
    )
    report(
        "AC2",
        "second_request_body_identical",
        True,
        second.json() == first.json(),
        "tests/test_facets_cache.py::test_second_request_hits_cache",
    )

    comparisons = [
        ("empty", {}),
        ("category", {"category": "venue"}),
        ("supply", {"type": "supply"}),
        ("industry", {"industry": "TAG-01"}),
        ("street", {"street": "ST-01"}),
        ("keyword", {"q": "共享"}),
        ("site", {"site_id": str(SITE_A)}),
        ("three-groups", {"category": "venue", "industry": "TAG-01", "street": "ST-01"}),
    ]
    for label, params in comparisons:
        facet_total = facets(**params).json()["total"]
        list_total = listing(**params).json()["total"]
        report(
            "AC3",
            f"facet_total_equals_list_total[{label}]",
            list_total,
            facet_total,
            "tests/test_total_matches_list.py::test_total_equals_list_total",
        )

    cached_key = key_after_first
    total_before_event = base["total"]
    with env.session() as session:
        session.execute(
            update(models.Resource)
            .where(models.Resource.id == resource_id("R01"))
            .values(status="unlisted")
        )
        session.commit()
    event_response = env.client.post(
        "/api/internal/resource-events",
        json={"event": "resource.unpublished", "resource_id": str(resource_id("R01"))},
    )
    report(
        "AC2",
        "unpublish_event_status",
        202,
        event_response.status_code,
        "tests/test_events.py::test_event_without_resource_id_is_accepted",
    )
    report(
        "AC2",
        "cached_key_exists_after_unpublish_event",
        0,
        env.redis.exists(cached_key),
        "tests/test_facets_cache.py::test_lifecycle_event_clears_the_cache[resource.unpublished-unpublish]",
    )
    after_event = facets()
    report(
        "AC2",
        "post_event_request_cache_state",
        "miss",
        after_event.headers["X-Facet-Cache"],
        "tests/test_facets_cache.py::test_lifecycle_event_clears_the_cache[resource.unpublished-unpublish]",
    )
    report(
        "AC2",
        "post_event_total",
        total_before_event - 1,
        after_event.json()["total"],
        "tests/test_facets_cache.py::test_lifecycle_event_clears_the_cache[resource.unpublished-unpublish]",
    )

    pg_version, redis_version = server_versions(env.engine, env.redis)
    print(
        f"summary | failures={FAILURES} | engine=PostgreSQL {pg_version} + Redis {redis_version} "
        f"| app_version=1.0.0"
    )
    return 0 if FAILURES == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())