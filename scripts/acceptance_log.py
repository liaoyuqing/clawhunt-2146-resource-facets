"""Produce the raw acceptance log for the delivered repository.

Runs the full pytest suite against the live PostgreSQL 16 and Redis instance,
prints the raw pytest output unchanged, then appends one machine readable
summary line with the real server versions.

Usage: python scripts/acceptance_log.py
Exit code equals the pytest exit code.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import redis
from sqlalchemy import create_engine, text

from scripts.harness import DATABASE_URL, REDIS_PROTOCOL, REDIS_URL


def main() -> int:
    process = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rf"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=dict(os.environ),
    )
    sys.stdout.write(process.stdout)
    sys.stderr.write(process.stderr)

    engine = create_engine(DATABASE_URL, future=True)
    with engine.connect() as connection:
        pg_version = str(connection.execute(text("SHOW server_version")).scalar())
    engine.dispose()
    client = redis.Redis.from_url(
        REDIS_URL, decode_responses=True, protocol=REDIS_PROTOCOL
    )
    redis_version = str(client.info("server").get("redis_version"))

    last = [line for line in process.stdout.splitlines() if "passed" in line or "failed" in line]
    counts = re.search(r"(\d+) passed", last[-1]) if last else None
    failed = re.search(r"(\d+) failed", last[-1]) if last else None
    passed = counts.group(1) if counts else "0"
    failures = failed.group(1) if failed else "0"

    print(
        f"summary | passed={passed} | failures={failures} | "
        f"engine=PostgreSQL+{pg_version}+Redis+{redis_version} | exit={process.returncode}"
    )
    return process.returncode


if __name__ == "__main__":
    raise SystemExit(main())
