"""AC1: a facet group never filters itself, but other groups do affect it."""

from __future__ import annotations

import pytest

from app.constants import CATEGORY_CODES
from app.filters import GROUP_CATEGORY, GROUP_INDUSTRY, GROUP_STREET, GROUP_TYPE
from tests import oracle


def option_counts(payload: dict, group: str) -> dict[str, int]:
    return {option["code"]: option["count"] for option in payload[group]}


@pytest.mark.parametrize("category", CATEGORY_CODES)
def test_category_group_ignores_its_own_filter(ctx, category):
    base = ctx.facets().json()
    filtered = ctx.facets(category=category).json()

    assert option_counts(filtered, "categories") == option_counts(base, "categories")

    with ctx.session() as session:
        expected_total = oracle.total(session, ctx.now, categories=(category,))
    assert filtered["total"] == expected_total
    assert filtered["total"] <= base["total"]


def test_category_self_exclusion_differs_from_the_naive_result(ctx):
    """The obvious wrong implementation applies the category filter inside the panel.

    Applying it would collapse the panel to a single non zero option, so this
    assertion fails loudly for that implementation.
    """
    payload = ctx.facets(category="venue").json()
    observed = option_counts(payload, "categories")

    with ctx.session() as session:
        naive = oracle.group_counts(session, ctx.now, "category_code", categories=("venue",))

    assert naive == {"venue": 4}
    assert observed != naive
    assert set(observed) == set(CATEGORY_CODES)
    assert observed["service"] == 2
    assert observed["capital"] == 2


def test_type_group_ignores_selected_type(ctx):
    base = ctx.facets().json()
    filtered = ctx.facets(type="supply").json()
    assert option_counts(filtered, "types") == option_counts(base, "types")
    with ctx.session() as session:
        assert filtered["total"] == oracle.total(session, ctx.now, types=("supply",))
    assert filtered["total"] < base["total"]


def test_street_group_ignores_selected_street(ctx):
    base = ctx.facets().json()
    filtered = ctx.facets(street="ST-01").json()
    assert option_counts(filtered, "streets") == option_counts(base, "streets")
    with ctx.session() as session:
        assert filtered["total"] == oracle.total(session, ctx.now, streets=("ST-01",))


def test_industry_group_ignores_selected_industry(ctx):
    base = ctx.facets().json()
    filtered = ctx.facets(industry="TAG-01").json()
    assert option_counts(filtered, "industry_tags") == option_counts(base, "industry_tags")

    # Selecting one tag must not hide the other tags: a naive filter would
    # leave only TAG-01 visible.
    assert option_counts(filtered, "industry_tags")["TAG-02"] == 3
    with ctx.session() as session:
        assert filtered["total"] == oracle.total(session, ctx.now, tags=("TAG-01",))


def test_industry_group_only_counts_the_selected_category(ctx):
    """AC1 core: category A picked -> industry counts only cover category A."""
    payload = ctx.facets(category="venue").json()
    tags = option_counts(payload, "industry_tags")

    with ctx.session() as session:
        expected = dict(oracle.industry_counts(session, ctx.now, categories=("venue",)))

    assert tags == expected
    assert tags["TAG-01"] == 2
    assert tags["TAG-02"] == 1
    assert tags["TAG-12"] == 1
    assert "TAG-05" not in tags, "TAG-05 only exists in the capital category"
    assert "TAG-11" not in tags, "TAG-11 only exists on off-shelf resources"


def test_industry_panel_is_narrower_than_the_global_panel(ctx):
    global_tags = option_counts(ctx.facets().json(), "industry_tags")
    venue_tags = option_counts(ctx.facets(category="venue").json(), "industry_tags")
    assert sum(venue_tags.values()) < sum(global_tags.values())
    for code, count in venue_tags.items():
        assert count <= global_tags[code]


@pytest.mark.parametrize("category", ["venue", "service", "capital", "talent"])
def test_industry_counts_follow_category_and_type(ctx, category):
    payload = ctx.facets(category=category, type="supply").json()
    with ctx.session() as session:
        expected = dict(
            oracle.industry_counts(
                session, ctx.now, categories=(category,), types=("supply",)
            )
        )
    assert option_counts(payload, "industry_tags") == expected


def test_each_group_sees_the_others(ctx):
    """Category and street selected: each other panel reflects the other group."""
    payload = ctx.facets(category="venue", street="ST-01").json()
    with ctx.session() as session:
        expected_streets = dict(
            oracle.street_counts(session, ctx.now, categories=("venue",))
        )
        expected_industry = dict(
            oracle.industry_counts(session, ctx.now, categories=("venue",), streets=("ST-01",))
        )
        expected_categories = {
            code: count
            for code, count in oracle.group_counts(
                session, ctx.now, "category_code", streets=("ST-01",)
            ).items()
        }
        expected_total = oracle.total(
            session, ctx.now, categories=("venue",), streets=("ST-01",)
        )

    assert option_counts(payload, "streets") == expected_streets
    assert option_counts(payload, "industry_tags") == expected_industry
    observed_categories = {
        code: count for code, count in option_counts(payload, "categories").items() if count
    }
    assert observed_categories == expected_categories
    assert payload["total"] == expected_total == 2


def test_keyword_applies_to_every_group(ctx):
    """q is not a facet group, so it narrows every panel and the total."""
    payload = ctx.facets(q="共享").json()
    with ctx.session() as session:
        expected_categories = {
            code: count
            for code, count in oracle.group_counts(
                session, ctx.now, "category_code", keyword="共享"
            ).items()
        }
        expected_types = {
            code: count
            for code, count in oracle.group_counts(
                session, ctx.now, "resource_type", keyword="共享"
            ).items()
        }
        expected_industry = dict(oracle.industry_counts(session, ctx.now, keyword="共享"))
        expected_total = oracle.total(session, ctx.now, keyword="共享")

    observed_categories = {
        code: count for code, count in option_counts(payload, "categories").items() if count
    }
    observed_types = {
        code: count for code, count in option_counts(payload, "types").items() if count
    }
    assert observed_categories == expected_categories
    assert observed_types == expected_types
    assert option_counts(payload, "industry_tags") == expected_industry
    assert payload["total"] == expected_total


def test_exclude_set_is_per_group(ctx):
    """The builder drops exactly the requested group and nothing else."""
    from app import queries
    from app.filters import ResourceFilters

    filters = ResourceFilters(
        types=("supply",), categories=("venue",), industry_tags=("TAG-01",), streets=("ST-01",)
    )
    full = str(queries.build_resource_query(filters, now=ctx.now).compile(
        compile_kwargs={"literal_binds": True}
    ))
    for group in (GROUP_TYPE, GROUP_CATEGORY, GROUP_INDUSTRY, GROUP_STREET):
        text = str(
            queries.build_resource_query(
                filters, exclude=frozenset({group}), now=ctx.now
            ).compile(compile_kwargs={"literal_binds": True})
        )
        assert text != full
        with ctx.session() as session:
            expected = oracle.total(
                session,
                ctx.now,
                types=() if group == GROUP_TYPE else ("supply",),
                categories=() if group == GROUP_CATEGORY else ("venue",),
                tags=() if group == GROUP_INDUSTRY else ("TAG-01",),
                streets=() if group == GROUP_STREET else ("ST-01",),
            )
            observed = queries.count_resources(
                session, filters, exclude=frozenset({group}), now=ctx.now
            )
        assert observed == expected
