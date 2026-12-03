"""Response contract: fixed vocabularies, ordering, caps and privacy."""

from __future__ import annotations

import pytest

from app.constants import CATEGORIES, CATEGORY_CODES, INDUSTRY_TAG_LIMIT, TYPE_NAMES
from tests import oracle
from tests.seed_data import seed_many_tags


def walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_keys(child)


def option_counts(payload: dict, group: str) -> dict[str, int]:
    return {option["code"]: option["count"] for option in payload[group]}


def test_response_shape_is_exactly_the_contract(ctx):
    payload = ctx.facets().json()
    assert set(payload) == {"types", "categories", "industry_tags", "streets", "total"}

    for group in ("types", "categories", "industry_tags"):
        assert all(set(option) == {"code", "name", "count"} for option in payload[group])
    assert all(
        set(option) == {"code", "name", "district", "count"} for option in payload["streets"]
    )
    assert isinstance(payload["total"], int) and payload["total"] >= 0
    for group in ("types", "categories", "industry_tags", "streets"):
        assert all(
            isinstance(option["count"], int) and option["count"] >= 0 for option in payload[group]
        )


def test_types_are_fixed_and_ordered(ctx):
    payload = ctx.facets().json()
    assert [option["code"] for option in payload["types"]] == ["supply", "demand"]
    assert {option["code"]: option["name"] for option in payload["types"]} == TYPE_NAMES


def test_categories_are_the_eight_fixed_categories(ctx):
    payload = ctx.facets().json()
    assert [option["code"] for option in payload["categories"]] == list(CATEGORY_CODES)
    assert {option["code"]: option["name"] for option in payload["categories"]} == dict(CATEGORIES)
    assert len(payload["categories"]) == 8


def test_zero_count_options_are_still_returned(ctx):
    payload = ctx.facets(category="policy").json()
    assert len(payload["categories"]) == 8
    assert len(payload["types"]) == 2
    assert all(option["count"] > 0 for option in payload["categories"])

    site_a = ctx.facets(site_id=str(oracle_site_a())).json()
    assert option_counts(site_a, "categories")["channel"] == 0
    assert "channel" in option_counts(site_a, "categories")


def oracle_site_a():
    from tests.seed_data import SITE_A

    return SITE_A


def test_streets_only_list_streets_with_on_shelf_resources(ctx):
    payload = ctx.facets().json()
    streets = option_counts(payload, "streets")
    with ctx.session() as session:
        expected = dict(oracle.street_counts(session, ctx.now))
    assert streets == expected
    assert "ST-09" not in streets, "ST-09 only carries off-shelf resources"
    for option in payload["streets"]:
        assert option["district"]
        assert option["count"] > 0


def test_off_shelf_resources_are_excluded_everywhere(ctx):
    payload = ctx.facets().json()
    assert payload["total"] == 13
    assert option_counts(payload, "categories")["venue"] == 4
    assert "TAG-11" not in option_counts(payload, "industry_tags")


def test_industry_tags_are_ordered_by_count_then_code(ctx):
    payload = ctx.facets().json()
    ordering = [(option["count"], option["code"]) for option in payload["industry_tags"]]
    assert ordering == sorted(ordering, key=lambda item: (-item[0], item[1]))


def test_industry_tags_are_capped_at_thirty(build_env):
    env = build_env(seed=seed_many_tags)
    payload = env.facets().json()
    codes = [option["code"] for option in payload["industry_tags"]]
    assert len(codes) == INDUSTRY_TAG_LIMIT == 30
    assert codes == [f"TAG-{index:02d}" for index in range(1, 31)]


def test_no_company_contact_or_resource_identifier_is_exposed(ctx):
    payload = ctx.facets().json()
    keys = set(walk_keys(payload))
    allowed = {
        "types",
        "categories",
        "industry_tags",
        "streets",
        "total",
        "code",
        "name",
        "count",
        "district",
    }
    assert keys <= allowed, f"unexpected keys leaked: {sorted(keys - allowed)}"

    lowered = " ".join(sorted(keys)).lower()
    for token in ("org", "company", "contact", "phone", "mobile", "email", "owner", "address"):
        assert token not in lowered


def test_facet_response_carries_no_resource_level_data(ctx):
    text = ctx.facets().json()
    assert "items" not in text
    with ctx.session() as session:
        titles = [row[0] for row in session.execute(oracle.select_titles()).all()]
    serialized = str(text)
    for title in titles:
        assert title not in serialized
