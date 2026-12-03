"""Prove that the test suite rejects naive implementations.

Each mutation breaks one rule this ticket is about. The suite must go red for
every mutation, otherwise an acceptance test could pass for the wrong reason.

Usage: python scripts/mutation_check.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (label, relative file, text to replace, replacement, acceptance criterion)
MUTATIONS: list[tuple[str, str, str, str, str]] = [
    (
        "own_filter_applied",
        "app/queries.py",
        "if filters.categories and GROUP_CATEGORY not in exclude:",
        "if filters.categories:",
        "AC1",
    ),
    (
        "industry_filter_applied_to_itself",
        "app/queries.py",
        "if filters.industry_tags and GROUP_INDUSTRY not in exclude:",
        "if filters.industry_tags:",
        "AC1",
    ),
    (
        "event_does_not_invalidate",
        "app/events.py",
        "    return cache.invalidate()",
        "    return 0",
        "AC2",
    ),
    (
        "cache_key_ignores_parameters",
        "app/filters.py",
        'return hashlib.sha256(self.canonical_string().encode("utf-8")).hexdigest()',
        'return hashlib.sha256(b"static").hexdigest()',
        "AC2",
    ),
    (
        "total_uses_a_group_scope",
        "app/facets.py",
        "total = queries.count_resources(session, filters, now=moment)",
        'total = queries.count_resources(session, filters, exclude=frozenset({"category"}), now=moment)',
        "AC3",
    ),
    (
        "keyword_not_escaped",
        "app/queries.py",
        "resource.title.contains(filters.keyword.strip(), autoescape=True)",
        "resource.title.contains(filters.keyword.strip(), autoescape=False)",
        "AC3",
    ),
]


def run_pytest(project: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(project)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rf"],
        cwd=project,
        capture_output=True,
        text=True,
        env=env,
    )


def main() -> int:
    print("AC | mutation | expected | observed | first failing test | suite result")
    uncaught = 0
    for label, rel, old, new, ac in MUTATIONS:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "repo"
            shutil.copytree(
                ROOT,
                project,
                ignore=shutil.ignore_patterns(
                    ".git", "__pycache__", ".pytest_cache", "*.db", "docs"
                ),
            )
            target = project / rel
            text = target.read_text(encoding="utf-8")
            if old not in text:
                print(f"{ac} | {label} | red | anchor missing | ERROR")
                uncaught += 1
                continue
            target.write_text(text.replace(old, new, 1), encoding="utf-8")
            proc = run_pytest(project)
            lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
            summary = next(
                (line for line in reversed(lines) if "passed" in line or "failed" in line),
                "<no output>",
            )
            failures = [line for line in lines if line.startswith("FAILED ")]
            first = failures[0][len("FAILED "):].split(" - ")[0] if failures else "<none>"
            caught = proc.returncode != 0
            if not caught:
                uncaught += 1
            print(f"{ac} | {label} | red | {'red' if caught else 'green'} | {first} | {summary}")
    print(f"uncaught_mutations={uncaught}")
    return 0 if uncaught == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
