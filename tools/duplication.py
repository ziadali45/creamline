#!/usr/bin/env python3
"""Measure code duplication honestly and gate it in CI.

Metrics over src/ and tests/ Python files:
- raw duplicate-line %: extra occurrences of identical stripped
  non-blank, non-comment lines, as a share of all such lines.
- filtered duplicate-line %: the same after removing structural
  boilerplate (imports incl. parenthesised blocks, returns,
  brackets, decorators), which every Python codebase repeats
  without duplicating logic.
- repeated 6-line blocks over the filtered stream per file.
- near-duplicate function pairs at >= 0.80 token-set similarity.

Ceilings ratchet down only: when this gate goes red, deduplicate;
never raise a ceiling to make it green. Frozen migration modules
(``migrations_*.py``) are excluded: their DDL is historical text
that must not be refactored, because editing it changes migration
checksums and breaks existing databases. The gate measures logic
duplication, not frozen schema history.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections import Counter
from pathlib import Path

_TRIVIAL = re.compile(
    r"^("
    r"import |from |return\b|pass$|else:$|try:$|finally:$|except\b|"
    r"\)|\]|\}|\(|\[|\{|\"\"\"|'''|@|#|raise\b|assert\b|"
    r"def |class |if __name__"
    r")"
)
_IMPORT_OPEN = re.compile(r"^(from|import) .*\($")


def _lines(path: Path) -> list[str]:
    lines: list[str] = []
    in_import = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if in_import:
            if stripped.endswith(")"):
                in_import = False
            continue
        if _IMPORT_OPEN.match(stripped):
            in_import = True
            continue
        if stripped and not stripped.startswith("#"):
            lines.append(stripped)
    return lines


def _filtered(lines: list[str]) -> list[str]:
    return [line for line in lines if not _TRIVIAL.match(line) and len(line) > 3]


def _duplicate_percent(lines: list[str]) -> tuple[float, int]:
    if not lines:
        return 0.0, 0
    counts = Counter(lines)
    extra = sum(count - 1 for count in counts.values() if count > 1)
    return extra * 100.0 / len(lines), extra


def _repeated_blocks(per_file: list[list[str]], size: int = 6) -> int:
    blocks: Counter[tuple[str, ...]] = Counter()
    for lines in per_file:
        for index in range(len(lines) - size + 1):
            blocks[tuple(lines[index : index + size])] += 1
    return sum(1 for count in blocks.values() if count > 1)


def _functions(path: Path) -> list[tuple[str, frozenset[str]]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[tuple[str, frozenset[str]]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            tokens = frozenset(
                child.id for child in ast.walk(node) if isinstance(child, ast.Name)
            ) | frozenset(
                child.attr for child in ast.walk(node) if isinstance(child, ast.Attribute)
            )
            if len(tokens) >= 8:
                found.append((f"{path.name}:{node.name}", tokens))
    return found


def _near_duplicate_pairs(files: list[Path], threshold: float = 0.80) -> list[str]:
    functions: list[tuple[str, frozenset[str]]] = []
    for path in files:
        functions.extend(_functions(path))
    pairs: list[str] = []
    for index, (name_a, tokens_a) in enumerate(functions):
        for name_b, tokens_b in functions[index + 1 :]:
            smaller, larger = sorted((len(tokens_a), len(tokens_b)))
            if smaller / larger < threshold:
                continue
            similarity = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
            if similarity >= threshold:
                pairs.append(f"{name_a} ~ {name_b} ({similarity:.2f})")
    return pairs


def measure(root: Path) -> dict[str, object]:
    files = sorted(
        path
        for base in (root / "src", root / "tests")
        if base.exists()
        for path in base.rglob("*.py")
        if not path.name.startswith("migrations_")
    )
    raw_lines: list[str] = []
    filtered_per_file: list[list[str]] = []
    for path in files:
        lines = _lines(path)
        raw_lines.extend(lines)
        filtered_per_file.append(_filtered(lines))
    filtered_lines = [line for per_file in filtered_per_file for line in per_file]
    raw_percent, raw_extra = _duplicate_percent(raw_lines)
    filtered_percent, filtered_extra = _duplicate_percent(filtered_lines)
    return {
        "files": len(files),
        "raw_percent": raw_percent,
        "raw_extra": raw_extra,
        "raw_total": len(raw_lines),
        "filtered_percent": filtered_percent,
        "filtered_extra": filtered_extra,
        "filtered_total": len(filtered_lines),
        "repeated_blocks": _repeated_blocks(filtered_per_file),
        "near_duplicates": _near_duplicate_pairs(files),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--max-filtered-percent", type=float, default=100.0)
    parser.add_argument("--max-repeated-blocks", type=int, default=10**9)
    parser.add_argument("--show-near", action="store_true")
    args = parser.parse_args(argv)
    result = measure(Path(args.root))
    near = result["near_duplicates"]
    if not isinstance(near, list):
        raise TypeError("near_duplicates must be a list")
    print(
        f"duplication: raw {result['raw_percent']:.2f}% "
        f"({result['raw_extra']}/{result['raw_total']}), "
        f"filtered {result['filtered_percent']:.2f}% "
        f"({result['filtered_extra']}/{result['filtered_total']}), "
        f"repeated blocks {result['repeated_blocks']}, "
        f"near-duplicate pairs {len(near)}, files {result['files']}"
    )
    if args.show_near:
        for pair in near:
            print(f"  near: {pair}")
    failed = False
    if float(result["filtered_percent"]) > args.max_filtered_percent:
        print(
            f"FAIL: filtered {result['filtered_percent']:.2f}% exceeds "
            f"ceiling {args.max_filtered_percent:.2f}% — deduplicate, never raise it",
            file=sys.stderr,
        )
        failed = True
    if int(result["repeated_blocks"]) > args.max_repeated_blocks:
        print(
            f"FAIL: repeated blocks {result['repeated_blocks']} exceeds "
            f"ceiling {args.max_repeated_blocks} — deduplicate, never raise it",
            file=sys.stderr,
        )
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
