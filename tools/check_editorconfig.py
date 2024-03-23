#!/usr/bin/env python3
"""Enforce the tracked tree's .editorconfig rules.

Checks every git-tracked text file for trailing whitespace, a final
newline, tab indentation outside the Makefile, and CRLF endings.
Binary and generated paths are skipped by extension. This is the
enforcement behind the EditorConfig signal: the config file alone
proves nothing.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".toml",
    ".yml",
    ".yaml",
    ".json",
    ".txt",
    ".cfg",
    ".ini",
    ".sh",
    ".example",
    "",
}
SKIP_NAMES = {"LICENSE", "requirements.lock"}


def tracked_files(root: Path) -> list[Path]:
    output = subprocess.run(
        ["git", "ls-files"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [root / line for line in output.splitlines() if line]


def check_file(path: Path, root: Path) -> list[str]:
    relative = path.relative_to(root)
    if path.suffix not in TEXT_SUFFIXES or path.name in SKIP_NAMES:
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    problems: list[str] = []
    if "\r\n" in text:
        problems.append(f"{relative}: CRLF line endings")
    if text and not text.endswith("\n"):
        problems.append(f"{relative}: missing final newline")
    for number, line in enumerate(text.splitlines(), start=1):
        if line != line.rstrip():
            problems.append(f"{relative}:{number}: trailing whitespace")
        if path.name != "Makefile" and line.startswith("\t"):
            problems.append(f"{relative}:{number}: tab indentation")
    return problems


def main(argv: list[str] | None = None) -> int:
    root = Path(argv[0]) if argv else Path(".")
    files = tracked_files(root)
    problems: list[str] = []
    for path in files:
        if path.exists():
            problems.extend(check_file(path, root))
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"editorconfig: {len(files)} tracked files, {len(problems)} violations")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
