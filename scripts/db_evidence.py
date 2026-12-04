"""Capture the PostgreSQL 16 schema and indexes as raw psql output.

Usage: python scripts/db_evidence.py > docs/checks/08-indexes-pg16.log
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.harness import DATABASE_URL

PSQL = os.environ.get(
    "PSQL_BIN",
    r"C:\AIpg\env\Lib\site-packages\pgserver\pginstall\bin\psql.exe",
)


def run(*args: str) -> str:
    process = subprocess.run(
        [PSQL, *args],
        capture_output=True,
        text=True,
        env={**os.environ, "PGCLIENTENCODING": "UTF8"},
    )
    return (process.stdout + process.stderr).replace("\r\n", "\n")


def main() -> int:
    # DATABASE_URL looks like postgresql+psycopg://user@host:port/db
    without_driver = DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
    from urllib.parse import urlsplit

    parts = urlsplit(without_driver)
    base = ["-h", parts.hostname or "localhost", "-p", str(parts.port or 5432)]
    if parts.username:
        base += ["-U", parts.username]
    base += ["-d", parts.path.lstrip("/")]

    print("== psql session ==")
    print(run(*base, "-c", "select version();"))
    print("== tables ==")
    print(
        run(
            *base,
            "-c",
            "select tablename from pg_tables where schemaname = 'public' order by 1;",
        )
    )
    print("== resources ==")
    print(run(*base, "-c", "\\d resources"))
    print("== resource_industry_tags ==")
    print(run(*base, "-c", "\\d resource_industry_tags"))
    print("== index count by table ==")
    print(
        run(
            *base,
            "-c",
            "select tablename, count(*) from pg_indexes "
            "where schemaname = 'public' group by 1 order by 1;",
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
