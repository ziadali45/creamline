"""Repository hygiene and documentation guards.

These tests fail if internal notes or private material enter the
tracked tree, if a module grows past the size cap, if the generated
command reference drifts, or if quality numbers disagree between
the places that state them.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN_TRACKED = {
    "STATE.md",
    "TODO.md",
    "PLAN.md",
    "NOTES.md",
    "SCRATCH.md",
    ".env",
    "checkpoint.md",
}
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
    committed = (ROOT / "docs" / "commands.md").read_text()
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
