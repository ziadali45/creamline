"""Output rendering: format only, never derive.

Handlers return plain data; this module turns it into JSON or
human text. Derivations (totals, verdicts, balances) belong to the
domain layer and arrive already computed, so text and JSON output
can never disagree about a number.
"""

from __future__ import annotations

import json

from creamline.declarations import Record, Value
from creamline.units import format_bp, format_cents, format_grams, format_mdeg, format_ml

_SUFFIX_FORMATS = (
    ("_cents", format_cents),
    ("_ml", format_ml),
    ("_grams", format_grams),
    ("_bp", format_bp),
    ("_mdeg", format_mdeg),
)


def human_value(key: str, value: Value) -> str:
    if value is None:
        return "-"
    if isinstance(value, int):
        for suffix, formatter in _SUFFIX_FORMATS:
            if key.endswith(suffix):
                return formatter(value)
    return str(value)


def render_record(record: Record) -> str:
    lines = []
    for key in sorted(record, key=_key_order):
        lines.append(f"{key}: {human_value(key, record[key])}")
    return "\n".join(lines)


def _key_order(key: str) -> tuple[int, str]:
    head = {"code": 0, "status": 1, "version": 2}
    return (head.get(key, 3), key)


def render_rows(rows: list[Record], total: int) -> str:
    if not rows:
        return f"no records (total {total})"
    keys = [key for key in rows[0] if key not in ("created_at", "updated_at", "created_by")]
    widths = {
        key: max(len(key), *(len(human_value(key, row.get(key))) for row in rows)) for key in keys
    }
    header = "  ".join(key.ljust(widths[key]) for key in keys)
    body = [
        "  ".join(human_value(key, row.get(key)).ljust(widths[key]) for key in keys) for row in rows
    ]
    return "\n".join([header, *body, f"({len(rows)} of {total})"])


def render_value(value: object) -> str:
    """Render any handler result as human text."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        lines: list[str] = []
        for key in sorted(value, key=_key_order):
            item = value[key]
            if isinstance(item, dict):
                lines.append(f"{key}:")
                for sub_key in sorted(item):
                    lines.append(f"  {sub_key}: {human_value(sub_key, _scalar(item[sub_key]))}")
            elif isinstance(item, list):
                lines.append(f"{key}: {len(item)} item(s)")
                for entry in item:
                    if isinstance(entry, dict):
                        lines.append(
                            "  "
                            + ", ".join(
                                f"{k}={human_value(k, _scalar(v))}"
                                for k, v in sorted(entry.items())
                            )
                        )
                    else:
                        lines.append(f"  {entry}")
            else:
                lines.append(f"{key}: {human_value(key, _scalar(item))}")
        return "\n".join(lines)
    if isinstance(value, list):
        return "\n".join(render_value(item) for item in value)
    return str(value)


def _scalar(value: object) -> Value:
    if value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, bool):
        return int(value)
    return str(value)


def render_json(value: object) -> str:
    return json.dumps(value, indent=2, sort_keys=True, default=str)
