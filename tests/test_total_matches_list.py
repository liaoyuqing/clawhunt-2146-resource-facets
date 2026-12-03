"""AC3: total is exactly the list endpoint total for the same parameters.

Both endpoints must call the same query constructor; the spy test proves it
structurally and the numeric tests compare against an independent oracle.
"""

from __future__ import annotations

import pytest

from app import queries as queries_module
from tests import oracle
from tests.seed_data import SITE_A

CASES = [
    ("empty", {}, {}),
    ("type", {"type": "supply"}, {"types": ("supply",)}),
    ("category", {"category": "venue"}, {"categories": ("venue",)}),
    ("industry", {"industry": "TAG-01"}, {"tags": ("TAG-01",)}),
    ("street", {"street": "ST-01"}, {"streets": ("ST-01",)}),
    ("keyword", {"q": "共享"}, {"keyword": "共享"}),
    ("site", {"site_id": str(SITE_A)}, {"site_id": SITE_A}),
    (
        "category-and-type",
        {"category": "venue", "type": "supply"},
        {"categories": ("venue",), "types": ("supply",)},
    ),
    (
        "empty-result",
        {"category": "policy", "industry": "TAG-05"},
        {"categories": ("policy",), "tags": ("TAG-05",)},
    ),
    (
        "two-categories",
        {"category": ["venue", "service"]},
        {"categories": ("venue", "service")},
    ),
    (
        "three-groups",
        {"category": ["venue", "service"], "industry": ["TAG-01"], "street": ["ST-01"]},
        {"categories": ("venue", "service"), "tags": ("TAG-01",), "streets": ("ST-01",)},
    ),
]


@pytest.mark.parametrize(
    "label, params, oracle_kwargs", CASES, ids=[case[0] for case in CASES]
)
def test_total_equals_list_total(ctx, label, params, oracle_kwargs):
    facets = ctx.facets(**params)
    listing = ctx.resources(**params, page_size=100)
    assert facets.status_code == 200
    assert listing.status_code == 200

    with ctx.session() as session:
        expected = oracle.total(session, ctx.now, **oracle_kwargs)

    assert facets.json()["total"] == listing.json()["total"] == expected


def test_list_total_counts_every_page(ctx):
    total = ctx.resources(page_size=5).json()["total"]
    collected: list[str] = []
    page = 1
    while True:
        payload = ctx.resources(page=page, page_size=5).json()
        collected.extend(item["id"] for item in payload["items"])
        if page * 5 >= payload["total"]:
            break
        page += 1
    assert len(collected) == total
    assert len(set(collected)) == total


def test_both_endpoints_share_one_count_query(ctx, monkeypatch):
    calls = []
    original = queries_module.count_resources

    def spy(session, filters, **kwargs):
        calls.append((filters, frozenset(kwargs.get("exclude", frozenset()))))
        return original(session, filters, **kwargs)

    monkeypatch.setattr(queries_module, "count_resources", spy)

    params = {"category": "venue", "type": "demand"}
    facets_total = ctx.facets(**params).json()["total"]
    list_total = ctx.resources(**params).json()["total"]

    assert len(calls) == 2
    assert calls[0][0] == calls[1][0], "both endpoints must build the same filter object"
    assert calls[0][1] == calls[1][1] == frozenset(), "total applies every filter"
    assert facets_total == list_total


def test_total_is_not_a_facet_group_sum(ctx):
    payload = ctx.facets().json()
    tag_sum = sum(option["count"] for option in payload["industry_tags"])
    assert tag_sum > payload["total"], "multi tag resources must not be double counted"

    type_sum = sum(option["count"] for option in payload["types"])
    assert type_sum == payload["total"], "types partition the slice"


def test_total_applies_the_selection_while_panels_stay_global(ctx):
    payload = ctx.facets(category="policy").json()
    assert payload["total"] == 1
    assert sum(option["count"] for option in payload["categories"]) == 13
