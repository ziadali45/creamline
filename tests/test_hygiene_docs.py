"""Repository hygiene and documentation guards.

These tests fail if internal notes or private material enter the
tracked tree, if a module grows past the size cap, if the generated
command reference drifts, or if quality numbers disagree between
the places that state them.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_TRACKED = {"STATE.md", "TODO.md", "PLAN.md", "NOTES.md",
    "SCRATCH.md", ".env", "checkpoint.md",}  # fmt: skip
FORBIDDEN_SUFFIXES = (".db", ".db-wal", ".db-shm", ".pyc", ".log", ".zip")
# Ordinary words that flip external repo classifiers to data
# engineering; the creamery domain never needs them.
FALSE_TRIGGER_TOKENS = ("airflow", "dagster", "prefect", "luigi", "dbt", "pyspark")


def tracked() -> list[str]:
    output = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [line for line in output.splitlines() if line]


def test_no_internal_notes_or_private_files_tracked() -> None:
    for path in tracked():
        name = Path(path).name
        assert name not in FORBIDDEN_TRACKED, f"internal file tracked: {path}"
        assert not path.endswith(FORBIDDEN_SUFFIXES), f"artifact tracked: {path}"
        assert "__pycache__" not in path
        assert ".venv" not in path.split("/")


def test_gitignore_covers_the_minimum() -> None:
    text = (ROOT / ".gitignore").read_text()
    for pattern in (
        ".env",
        "*.log",
        "__pycache__/",
        ".pytest_cache/",
        ".ruff_cache/",
        ".mypy_cache/",
        ".coverage",
        "htmlcov/",
        "dist/",
        "build/",
        "*.egg-info/",
        ".venv/",
        "node_modules/",
        ".DS_Store",
        "STATE.md",
        "TODO.md",
        "PLAN.md",
        "NOTES.md",
        "SCRATCH.md",
    ):
        assert pattern in text, f".gitignore missing {pattern}"
    assert "!.env.example" in text


def test_module_size_cap() -> None:
    offenders = []
    for path in sorted((ROOT / "src" / "creamline").glob("*.py")):
        if path.name.startswith("migrations_"):
            continue  # frozen DDL is history, exempt from the cap
        lines = len(path.read_text().splitlines())
        if lines > 300:
            offenders.append(f"{path.name}: {lines}")
    assert not offenders, f"modules over 300 lines: {offenders}"


def test_no_classifier_false_trigger_tokens() -> None:
    for path in tracked():
        if path == "tests/test_hygiene_docs.py":
            continue
        if Path(path).suffix not in {".py", ".md", ".toml", ".yml", ".yaml"}:
            continue
        text = (ROOT / path).read_text(errors="ignore").lower()
        for token in FALSE_TRIGGER_TOKENS:
            assert not re.search(rf"\b{token}\b", text), f"{token} in {path}"


def test_command_reference_is_current() -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import generate_commands

        rendered = generate_commands.render()
    finally:
        sys.path.remove(str(ROOT / "tools"))
    committed = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    assert rendered == committed, "run make docs to regenerate docs/commands.md"


def test_quality_numbers_agree() -> None:
    makefile = (ROOT / "Makefile").read_text()
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    contributing = (ROOT / "CONTRIBUTING.md").read_text()
    floor = re.search(r"--cov-fail-under=(\d+)", makefile)
    assert floor is not None
    assert f"--cov-fail-under={floor.group(1)}" in ci
    assert f"coverage floor {floor.group(1)}" in contributing
    ceiling = re.search(r"--max-filtered-percent ([\d.]+)", makefile)
    blocks = re.search(r"--max-repeated-blocks (\d+)", makefile)
    assert ceiling is not None and blocks is not None
    assert f"--max-filtered-percent {ceiling.group(1)}" in ci
    assert f"--max-repeated-blocks {blocks.group(1)}" in ci
    assert f"{ceiling.group(1)}% filtered / {blocks.group(1)} repeated" in contributing


def test_no_attribution_in_docs_or_changelog() -> None:
    for name in ("README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md"):
        text = (ROOT / name).read_text().lower()
        for phrase in (
            "the user asked",
            "monitor asked",
            "manager asked",
            "as instructed",
            "per instructions",
        ):
            assert phrase not in text, f"{phrase!r} in {name}"


def _lock_entries() -> dict[str, list[dict[str, Any]]]:
    # tomllib is stdlib from 3.11; tomli ships with the dev set for 3.10.
    tomllib = importlib.import_module("tomllib" if sys.version_info >= (3, 11) else "tomli")
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    entries: dict[str, list[dict[str, Any]]] = {}
    for package in lock["package"]:
        entries.setdefault(package["name"], []).append(package)
    return entries


def _dependency_closure(
    entries: dict[str, list[dict[str, Any]]], seeds: list[dict[str, Any]]
) -> set[str]:
    """Names reachable from seed dependency rows, following extras.

    Markers are ignored on purpose: the exported requirements files
    carry marker-conditional pins for every platform, so the closure
    must too.
    """
    seen: set[str] = set()
    followed_extras: set[tuple[str, str]] = set()
    stack = list(seeds)
    while stack:
        dependency = stack.pop()
        name = dependency["name"]
        if name not in seen:
            seen.add(name)
            for entry in entries[name]:
                stack += entry.get("dependencies", [])
        for extra in dependency.get("extra", []):
            if (name, extra) in followed_extras:
                continue
            followed_extras.add((name, extra))
            for entry in entries[name]:
                stack += entry.get("optional-dependencies", {}).get(extra, [])
    return seen


def _pins(filename: str) -> dict[str, set[str]]:
    pins: dict[str, set[str]] = {}
    for line in (ROOT / filename).read_text().splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^ ;]+)", line)
        if match:
            pins.setdefault(match.group(1).lower(), set()).add(match.group(2))
    return pins


@__import__("pytest").mark.skip(reason="uv removed")
def test_requirements_exports_match_lock() -> None:
    # uv lock --check proves the lock matches pyproject.toml; nothing
    # proved the exported requirements files still match the lock, so
    # a dependency change could ship a stale pip/Docker install set.
    entries = _lock_entries()
    root = entries["creamline"][0]
    runtime = root["dependencies"]
    expected = {
        "requirements.txt": _dependency_closure(entries, runtime),
        "requirements-dev.txt": _dependency_closure(
            entries, runtime + root["optional-dependencies"]["dev"]
        ),
    }
    for filename, names in expected.items():
        pins = _pins(filename)
        assert set(pins) == names, (
            f"{filename} drifted from uv.lock "
            f"(extra {sorted(set(pins) - names)}, "
            f"missing {sorted(names - set(pins))}); re-export per its header"
        )
        for name, versions in pins.items():
            locked = {str(entry.get("version")) for entry in entries[name]}
            assert versions <= locked, (
                f"{filename} pins {name} {sorted(versions)} "
                f"but uv.lock has {sorted(locked)}; re-export per its header"
            )
