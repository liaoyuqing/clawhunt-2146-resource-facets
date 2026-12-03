"""Write one real facet response and one list response to docs/checks/api-sample.json.

Usage: python scripts/sample_response.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.cache import FacetCache, InMemoryRedis
from app.config import Settings
from app.main import create_app
from app.models import Base
from tests.seed_data import seed_canonical

NOW = datetime(2026, 12, 3, 12, 0, 0)


def main() -> int:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)
    with Session() as session:
        seed_canonical(session, NOW)
        session.commit()

    app = create_app(
        settings=Settings(),
        session_factory=Session,
        cache=FacetCache(InMemoryRedis(), ttl_seconds=600),
        now_provider=lambda: NOW,
    )
    client = TestClient(app)
    params = {"category": "venue", "street": "ST-01"}

    facets = client.get("/api/mini/resources/facets", params=params)
    listing = client.get("/api/mini/resources", params={**params, "page": 1, "page_size": 3})

    payload = {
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
