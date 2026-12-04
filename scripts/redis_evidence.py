"""Capture the three cache interactions AC2 asks for, against a real Redis.

Usage: python scripts/redis_evidence.py

Steps: first request writes the key with TTL 600, the second request is served
from that key, and a resource.unpublished event deletes it - the DEL is
captured from a live MONITOR session, so no client library is involved.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text, update

from app import models
from scripts.harness import CACHE_NAMESPACE, build_env
from tests.seed_data import resource_id

REDIS_CLI = os.environ.get("REDIS_CLI", r"C:\Program Files\Redis\redis-cli.exe")
HOST_ARGS = ["-h", "127.0.0.1", "-p", "6379"]


def cli(*args: str) -> str:
    """Ask the server directly through redis-cli, so no client library is involved."""
    process = subprocess.run(
        [REDIS_CLI, *HOST_ARGS, *args], capture_output=True, text=True
    )
    return (process.stdout + process.stderr).strip() or "(none)"


def show(label: str, value: str) -> None:
    print(f"{label} | {value}")


def main() -> int:
    env = build_env()
    with env.engine.connect() as connection:
        pg_version = connection.execute(text("SHOW server_version")).scalar()
    info = env.redis.info("server")
    print(
        f"server | postgresql={pg_version} | redis={info.get('redis_version')} | "
        f"os={info.get('os')}"
    )

    first = env.facets(category="venue", type="supply")
    keys = sorted(env.cache_keys())
    key = keys[0]
    print(
        f"step=1_first_request | status={first.status_code} | "
        f"header_X-Facet-Cache={first.headers['X-Facet-Cache']}"
    )
    show("step=1_keys", f"count={len(keys)} | key={key}")
    show("step=1_ttl_redis_py", f"seconds={env.redis.ttl(key)}")
    show("step=1_keys_redis_cli", cli("KEYS", f"{CACHE_NAMESPACE}:e*:*"))
    show("step=1_ttl_redis_cli", cli("TTL", key))
    show("step=1_total", f"facets_total={first.json()['total']}")

    hits_before = env.cache.hits
    second = env.facets(category="venue", type="supply")
    print(
        f"step=2_second_request | header_X-Facet-Cache={second.headers['X-Facet-Cache']} | "
        f"cache_hits_delta={env.cache.hits - hits_before} | "
        f"body_identical={second.json() == first.json()}"
    )
    show("step=2_ttl_after_hit", cli("TTL", key))

    monitor_log = ROOT / "docs" / "checks" / ".monitor.tmp"
    with monitor_log.open("w", encoding="utf-8") as handle:
        monitor = subprocess.Popen(
            [REDIS_CLI, *HOST_ARGS, "MONITOR"], stdout=handle, stderr=handle, text=True
        )
    time.sleep(1.0)

    with env.session() as session:
        session.execute(
            update(models.Resource)
            .where(models.Resource.id == resource_id("R01"))
            .values(status="unlisted")
        )
        session.commit()
    event = env.client.post(
        "/api/internal/resource-events",
        json={"event": "resource.unpublished", "resource_id": str(resource_id("R01"))},
    )
    time.sleep(0.5)
    monitor.terminate()
    try:
        monitor.wait(timeout=5)
    except subprocess.TimeoutExpired:
        monitor.kill()

    print(f"step=3_event | status={event.status_code} | body={event.json()}")
    show("step=3_key_exists_after", str(env.redis.exists(key)))
    show("step=3_keys_after", cli("KEYS", f"{CACHE_NAMESPACE}:e*:*"))
    show("step=3_epoch", cli("GET", f"{CACHE_NAMESPACE}:epoch"))
    raw = monitor_log.read_text(encoding="utf-8", errors="replace")
    relevant = [
        line
        for line in raw.splitlines()
        if key in line or f"{CACHE_NAMESPACE}:epoch" in line
    ]
    print("step=3_monitor_lines | count=" + str(len(relevant)))
    for line in relevant:
        print(f"step=3_monitor | {line}")
    monitor_log.unlink(missing_ok=True)

    third = env.facets(category="venue", type="supply")
    print(
        f"step=4_after_event_request | header_X-Facet-Cache={third.headers['X-Facet-Cache']} | "
        f"total={third.json()['total']}"
    )
    print(f"namespace | {CACHE_NAMESPACE}:e<epoch>:<sha256_of_sorted_parameters>")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
