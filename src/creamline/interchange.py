"""Bundle export/import with manifest, schema checks, and refusals.

Export returns a manifest (per-entity counts, total rows, schema
version, SHA-256 of the canonical bundle) beside the data; secret
fields never leave the database. Import validates every row
against a JSON Schema derived from the declaration, applies rows
in reference-dependency order inside one transaction with a
savepoint per row, and refuses non-initial lifecycle states unless
the caller explicitly opts in — importing an already-approved
record would bypass transition and segregation checks.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json

import jsonschema

from creamline.declarations import Entity, Value
from creamline.errors import CreamlineError, ValidationError
from creamline.registry import Registry
from creamline.store_api import Store
from creamline.validation import mask_secrets

BUNDLE_FORMAT = "creamline-bundle/1"


def dependency_order(registry: Registry) -> list[str]:
    """Entities ordered so referenced entities come first.

    A reference cycle is refused by name instead of silently falling
    back to declaration order, which would corrupt imports.
    """
    order: list[str] = []
    done: set[str] = set()
    remaining = dict(registry.entities)
    while remaining:
        ready = [
            name
            for name, entity in remaining.items()
            if all(
                item.ref in done or item.ref == name or item.ref not in registry.entities
                for item in entity.fields
                if item.kind == "ref"
            )
        ]
        if not ready:
            stuck = ", ".join(sorted(remaining))
            raise ValidationError("reference_cycle", f"reference cycle among entities: {stuck}")
        for name in ready:
            order.append(name)
            done.add(name)
            del remaining[name]
    return order


def export_bundle(store: Store) -> dict[str, object]:
    entities: dict[str, list[dict[str, Value]]] = {}
    counts: dict[str, int] = {}
    for name in dependency_order(store.registry):
        entity = store.entity(name)
        rows = [mask_secrets(entity, row) for row in store.all_records(name)]
        entities[name] = rows
        counts[name] = len(rows)
    canonical = json.dumps(entities, sort_keys=True, separators=(",", ":"))
    manifest = {
        "format": BUNDLE_FORMAT,
        "schema_version": store.schema_version,
        "counts": counts,
        "total_rows": sum(counts.values()),
        "sha256": hashlib.sha256(canonical.encode()).hexdigest(),
    }
    return {"manifest": manifest, "entities": entities}


def row_schema(entity: Entity) -> dict[str, object]:
    """JSON Schema for one import row, derived from the declaration."""
    properties: dict[str, object] = {
        "code": {"type": "string", "minLength": 1},
        "status": {"type": "string", "enum": list(entity.states)},
        # System fields an export row carries; accepted so a bundle
        # round-trips, ignored on import like the status gate states.
        "id": {"type": ["integer", "null"]},
        "version": {"type": ["integer", "null"]},
        "created_at": {"type": ["string", "null"]},
        "updated_at": {"type": ["string", "null"]},
        "created_by": {"type": ["string", "null"]},
    }
    for item in entity.fields:
        if item.secret:
            continue
        if item.kind in ("int", "cents", "ml", "grams", "bp", "mdeg", "count", "bool"):
            schema: dict[str, object] = {"type": ["integer", "null"]}
            if item.minimum is not None:
                schema["minimum"] = item.minimum
            if item.maximum is not None:
                schema["maximum"] = item.maximum
        elif item.kind == "choice":
            schema = {"type": ["string", "null"], "enum": [*item.choices, None]}
        elif item.kind == "date":
            schema = {"type": ["string", "null"], "pattern": r"^\d{4}-\d{2}-\d{2}$"}
        else:
            schema = {"type": ["string", "null"]}
        properties[item.name] = schema
    required = ["code"] + [item.name for item in entity.fields if item.required and not item.secret]
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def import_bundle(
    store: Store, bundle: dict[str, object], actor: str, *, allow_status_import: bool = False
) -> dict[str, object]:
    """Apply a bundle; typed row failures are reported, not hidden.

    The whole file applies in one transaction with a savepoint per
    row: a crash rolls everything back, while a refused row is
    named in the report and the rest still land. The result is
    partial (exit 1 at the CLI) whenever any row was refused.
    """
    manifest = bundle.get("manifest")
    entities = bundle.get("entities")
    if not isinstance(manifest, dict) or manifest.get("format") != BUNDLE_FORMAT:
        raise ValidationError("bad_bundle", f"bundle manifest format must be {BUNDLE_FORMAT}")
    if not isinstance(entities, dict):
        raise ValidationError("bad_bundle", "bundle has no entities object")
    unknown = sorted(set(entities) - set(store.registry.entities))
    if unknown:
        raise ValidationError("unknown_entity", f"bundle names unknown entities: {unknown}")
    imported: dict[str, int] = {}
    refused: list[dict[str, str]] = []
    with store.transaction():
        for name in dependency_order(store.registry):
            rows = entities.get(name)
            if rows is None:
                continue
            if not isinstance(rows, list):
                raise ValidationError("bad_bundle", f"bundle entity {name} is not a list")
            entity = store.entity(name)
            schema = row_schema(entity)
            count = 0
            for index, row in enumerate(rows):
                savepoint = f"import_{name}_{index}"
                store.conn.execute(f"SAVEPOINT {savepoint}")
                try:
                    _import_row(store, entity, row, schema, actor, allow_status_import)
                except (CreamlineError, jsonschema.ValidationError) as exc:
                    store.conn.execute(f"ROLLBACK TO {savepoint}")
                    code = exc.code if isinstance(exc, CreamlineError) else "schema_invalid"
                    refused.append(
                        {"entity": name, "row": str(index), "code": code, "message": str(exc)[:300]}
                    )
                else:
                    count += 1
                finally:
                    store.conn.execute(f"RELEASE {savepoint}")
            imported[name] = count
    return {
        "imported": imported,
        "imported_rows": sum(imported.values()),
        "refused": refused,
        "refused_rows": len(refused),
        "partial": bool(refused),
    }


def _import_row(
    store: Store,
    entity: Entity,
    row: object,
    schema: dict[str, object],
    actor: str,
    allow_status_import: bool,
) -> None:
    if not isinstance(row, dict):
        raise ValidationError("bad_row", f"{entity.name} row is not an object")
    jsonschema.validate(row, schema)
    status = str(row.get("status") or entity.initial)
    if status != entity.initial and not allow_status_import:
        raise ValidationError(
            "status_import_not_allowed",
            f"{entity.name} row {row.get('code')!r} has status {status!r}; importing "
            "non-initial states bypasses lifecycle checks — pass the explicit "
            "allow-status-import option to accept it",
        )
    values: dict[str, Value] = {}
    for item in entity.fields:
        if item.secret:
            continue
        value = row.get(item.name)
        if value is None or isinstance(value, (str, int)):
            values[item.name] = value
        else:
            raise ValidationError(
                "bad_row", f"{entity.name}.{item.name} must be text, integer, or null"
            )
    store.create(entity.name, str(row["code"]), values, actor, status=status)


def export_csv(store: Store, entity_name: str) -> str:
    entity = store.entity(entity_name)
    rows = [mask_secrets(entity, row) for row in store.all_records(entity_name)]
    buffer = io.StringIO()
    fieldnames = ["code", "status", "version"] + [
        item.name for item in entity.fields if not item.secret
    ]
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: "" if row.get(key) is None else row.get(key) for key in fieldnames})
    return buffer.getvalue()
