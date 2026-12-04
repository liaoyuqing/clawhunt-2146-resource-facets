"""Write one real facet response and one list response to docs/checks/api-sample.json.

Runs against a real PostgreSQL 16 and a real Redis server.

Usage: python scripts/sample_response.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.harness import build_env, server_versions


def main() -> int:
    env = build_env(token=None)
    params = {"category": "venue", "street": "ST-01"}

    facets = env.facets(**params)
    listing = env.resources(**params, page=1, page_size=3)

    payload = {
        "environment": {
            "postgresql": server_versions(env.engine, env.redis)[0],
            "redis": server_versions(env.engine, env.redis)[1],
        },
        "request": {"method": "GET", "path": "/api/mini/resources/facets", "params": params},
        "status": facets.status_code,
        "headers": {
            "X-Facet-Cache": facets.headers.get("X-Facet-Cache"),
            "X-Facet-Key": facets.headers.get("X-Facet-Key"),
        },
        "facets": facets.json(),
        "list": {
            "request": {"path": "/api/mini/resources", "params": {**params, "page": 1, "page_size": 3}},
            "status": listing.status_code,
            "body": listing.json(),
        },
    }
    target = ROOT / "docs" / "checks" / "api-sample.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)}")
    print(f"facets.total={payload['facets']['total']} list.total={payload['list']['body']['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())