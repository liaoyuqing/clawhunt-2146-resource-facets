"""Event intake contract."""

from __future__ import annotations


def test_unknown_event_is_rejected_without_touching_the_cache(ctx):
    ctx.facets()
    epoch_before = ctx.epoch
    response = ctx.client.post("/api/internal/resource-events", json={"event": "resource.sold"})
    assert response.status_code == 422
    assert ctx.epoch == epoch_before
    assert len(ctx.cache_keys()) == 1


def test_event_without_resource_id_is_accepted(ctx):
    ctx.facets()
    response = ctx.client.post(
        "/api/internal/resource-events", json={"event": "resource.unpublished"}
    )
    assert response.status_code == 202
    assert response.json()["invalidated_keys"] == 1


def test_known_events_are_documented_in_the_response(ctx):
    ctx.facets()
    response = ctx.client.post(
        "/api/internal/resource-events",
        json={"event": "resource.published", "resource_id": "not-checked"},
    )
    assert response.status_code == 202
    body = response.json()
    assert body["event"] == "resource.published"
    assert body["cache_epoch"] == 1


def test_internal_token_is_enforced_when_configured(build_env):
    env = build_env(token="local-test-token")
    env.facets()
    payload = {"event": "resource.unpublished"}

    assert env.client.post("/api/internal/resource-events", json=payload).status_code == 401
    assert len(env.cache_keys()) == 1

    allowed = env.client.post(
        "/api/internal/resource-events",
        json=payload,
        headers={"X-Internal-Token": "local-test-token"},
    )
    assert allowed.status_code == 202
    assert len(env.cache_keys()) == 0


def test_healthz(ctx):
    assert ctx.client.get("/healthz").json() == {"status": "ok"}
