"""The list endpoint is the reference for the facet total."""

from __future__ import annotations

from tests.seed_data import resource_id


def test_list_returns_the_on_shelf_slice(ctx):
    payload = ctx.resources(page_size=100).json()
    assert payload["total"] == 13
    assert len(payload["items"]) == 13
    ids = {item["id"] for item in payload["items"]}
    assert str(resource_id("R13")) not in ids
    assert str(resource_id("R15")) not in ids
    assert str(resource_id("R16")) not in ids
    assert str(resource_id("R17")) in ids


def test_list_pagination_is_disjoint_and_complete(ctx):
    first = ctx.resources(page=1, page_size=5).json()
    second = ctx.resources(page=2, page_size=5).json()
    assert first["total"] == second["total"] == 13
    ids_first = {item["id"] for item in first["items"]}
    ids_second = {item["id"] for item in second["items"]}
    assert len(ids_first) == 5
    assert not ids_first & ids_second


def test_list_filters(ctx):
    assert ctx.resources(type="supply").json()["total"] == 9
    assert ctx.resources(category="venue").json()["total"] == 4
    assert ctx.resources(industry="TAG-01").json()["total"] == 4
    assert ctx.resources(street="ST-01").json()["total"] == 4
    assert ctx.resources(type="supply", category="venue").json()["total"] == 3


def test_keyword_is_escaped(ctx):
    assert ctx.resources(q="共享").json()["total"] == 6
    assert ctx.resources(q="100%").json()["total"] == 0
    assert ctx.resources(q="_").json()["total"] == 0


def test_invalid_filter_values_are_rejected(ctx):
    assert ctx.resources(type="lease").status_code == 422
    assert ctx.resources(category="unknown").status_code == 422
    assert ctx.resources(site_id="not-a-uuid").status_code == 422
    assert ctx.facets(type="lease").status_code == 422


def test_list_item_shape_has_no_company_fields(ctx):
    item = ctx.resources(page_size=1).json()["items"][0]
    assert set(item) == {
        "id",
        "title",
        "type",
        "category",
        "industry_tags",
        "street",
        "published_at",
    }
    assert set(item["street"]) == {"code", "name", "district"}
