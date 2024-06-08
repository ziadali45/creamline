"""Value validation against declarations.

Every write passes through here: unknown fields refused, required
fields present, kinds checked exactly (a bool is not an int, a float
is never a quantity), ranges and choices enforced, dates real, and
references resolved in batched lookups — one query per referenced
table, never one per field.
"""

from __future__ import annotations

import json
import sqlite3

from creamline.declarations import Entity, Field, Value
from creamline.errors import ValidationError
from creamline.registry import Registry
from creamline.schema import ident
from creamline.units import parse_date

_NUMERIC_KINDS = frozenset({"int", "cents", "ml", "grams", "bp", "mdeg", "count"})


def _check_scalar(entity: Entity, item: Field, value: Value) -> Value:
    if value is None:
        if item.required:
            raise ValidationError(
                "missing_field", f"{entity.name}.{item.name} is required and must not be empty"
            )
        return None
    if item.kind in _NUMERIC_KINDS:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValidationError(
                "invalid_integer", f"{entity.name}.{item.name} must be an integer, got {value!r}"
            )
        if item.minimum is not None and value < item.minimum:
            raise ValidationError(
                "out_of_range",
                f"{entity.name}.{item.name} must be at least {item.minimum}, got {value}",
            )
        if item.maximum is not None and value > item.maximum:
            raise ValidationError(
                "out_of_range",
                f"{entity.name}.{item.name} must be at most {item.maximum}, got {value}",
            )
        return value
    if item.kind == "bool":
        if isinstance(value, bool):
            return int(value)
        if value in (0, 1):
            return int(value)
        raise ValidationError(
            "invalid_bool", f"{entity.name}.{item.name} must be 0 or 1, got {value!r}"
        )
    if not isinstance(value, str):
        raise ValidationError(
            "invalid_text", f"{entity.name}.{item.name} must be text, got {value!r}"
        )
    text = value.strip()
    if item.required and not text:
        raise ValidationError(
            "missing_field", f"{entity.name}.{item.name} is required and must not be blank"
        )
    if item.kind == "choice" and text not in item.choices:
        allowed = ", ".join(item.choices)
        raise ValidationError(
            "invalid_choice", f"{entity.name}.{item.name} must be one of {allowed}, got {text!r}"
        )
    if item.kind == "date" and text:
        parse_date(text, f"{entity.name}.{item.name}")
    return text


def validate_values(
    entity: Entity,
    values: dict[str, Value],
    *,
    partial: bool = False,
) -> dict[str, Value]:
    """Check and normalise caller values against the declaration.

    With ``partial`` (updates), absent fields stay absent; present
    fields are still fully checked. Defaults fill absent fields on
    create only.
    """
    known = {item.name: item for item in entity.fields}
    unknown = sorted(set(values) - set(known))
    if unknown:
        raise ValidationError(
            "unknown_field", f"{entity.name} has no field(s): {', '.join(unknown)}"
        )
    cleaned: dict[str, Value] = {}
    for item in entity.fields:
        if item.name in values:
            cleaned[item.name] = _check_scalar(entity, item, values[item.name])
        elif not partial:
            if item.default is not None:
                cleaned[item.name] = _check_scalar(entity, item, item.default)
            elif item.required:
                raise ValidationError("missing_field", f"{entity.name}.{item.name} is required")
            else:
                cleaned[item.name] = None
    return cleaned


def check_references(
    conn: sqlite3.Connection,
    registry: Registry,
    entity: Entity,
    values: dict[str, Value],
) -> None:
    """Resolve ref fields to existing record codes, batched by table.

    References store the target record's code, which is the stable
    human identifier operators use on paper make sheets and labels.
    The first missing reference in declaration order is reported.
    """
    wanted: dict[str, list[tuple[Field, str]]] = {}
    for item in entity.fields:
        if item.kind != "ref":
            continue
        value = values.get(item.name)
        if value is None or value == "":
            continue
        wanted.setdefault(item.ref, []).append((item, str(value)))
    missing: dict[str, str] = {}
    for target_name, pairs in wanted.items():
        target = registry.get(target_name)
        codes = sorted({code for _, code in pairs})
        rows = conn.execute(
            f"SELECT code FROM {ident(target.table_name())} "
            "WHERE code IN (SELECT value FROM json_each(?))",
            (json.dumps(codes),),
        ).fetchall()
        found = {str(row[0]) for row in rows}
        for item, code in pairs:
            if code not in found:
                missing[item.name] = code
    for item in entity.fields:
        if item.name in missing:
            raise ValidationError(
                "missing_reference",
                f"{entity.name}.{item.name} references unknown {item.ref} {missing[item.name]!r}",
            )


def mask_secrets(entity: Entity, record: dict[str, Value]) -> dict[str, Value]:
    """Copy a record with secret fields removed for display/export."""
    secret_names = {item.name for item in entity.fields if item.secret}
    return {key: value for key, value in record.items() if key not in secret_names}
