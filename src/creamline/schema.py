"""Schema derivation and the closed identifier allowlist.

Migrations are frozen literal DDL in ``migrations_*.py`` modules;
this module is the derivation used to author those literals and to
check them. Identifiers reach SQL only through :func:`ident`, which
accepts names the declarations themselves produced — never caller
text. Values are always bound parameters.
"""

from __future__ import annotations

import re

from creamline.declarations import Entity, Field
from creamline.errors import ValidationError
from creamline.registry import Registry

_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]*$")

SQL_TYPES = {
    "text": "TEXT",
    "choice": "TEXT",
    "date": "TEXT",
    "ref": "TEXT",
    "int": "INTEGER",
    "cents": "INTEGER",
    "ml": "INTEGER",
    "grams": "INTEGER",
    "bp": "INTEGER",
    "mdeg": "INTEGER",
    "count": "INTEGER",
    "bool": "INTEGER",
}

BASE_COLUMNS = (
    "id INTEGER PRIMARY KEY",
    "code TEXT NOT NULL UNIQUE",
    "status TEXT NOT NULL",
    "version INTEGER NOT NULL DEFAULT 1",
    "created_at TEXT NOT NULL",
    "updated_at TEXT NOT NULL",
    "created_by TEXT NOT NULL",
)

AUDIT_DDL = (
    "CREATE TABLE IF NOT EXISTS audit_log ("
    "id INTEGER PRIMARY KEY, "
    "created_at TEXT NOT NULL, "
    "actor TEXT NOT NULL, "
    "action TEXT NOT NULL, "
    "entity TEXT NOT NULL, "
    "record_code TEXT NOT NULL, "
    "detail TEXT NOT NULL DEFAULT '', "
    "prev_hash TEXT NOT NULL DEFAULT '', "
    "entry_hash TEXT NOT NULL DEFAULT '')"
)

META_DDL = "CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"


def ident(name: str) -> str:
    """Return a declared identifier or refuse it.

    Only lowercase snake-case names the declarations can produce are
    allowed, quoted for SQLite. Anything else is a programming or
    injection error and fails loudly.
    """
    if not _IDENT_RE.match(name):
        raise ValidationError("bad_identifier", f"identifier {name!r} is not allowlisted")
    return f'"{name}"'


def column_ddl(item: Field) -> str:
    parts = [ident(item.name), SQL_TYPES[item.kind]]
    if item.required:
        parts.append("NOT NULL")
    if item.unique:
        parts.append("UNIQUE")
    if item.default is not None:
        if isinstance(item.default, int):
            parts.append(f"DEFAULT {item.default}")
        else:
            escaped = str(item.default).replace("'", "''")
            parts.append(f"DEFAULT '{escaped}'")
    return " ".join(parts)


def ddl_for(entity: Entity) -> str:
    """CREATE TABLE statement for one entity, derived from its spec.

    Used when authoring a frozen migration; the migration module
    stores the resulting literal so later declaration edits cannot
    rewrite landed schema history.
    """
    columns = list(BASE_COLUMNS)
    columns.extend(column_ddl(item) for item in entity.fields)
    body = ", ".join(columns)
    return f"CREATE TABLE IF NOT EXISTS {ident(entity.table_name())} ({body})"


def index_ddl(entity: Entity) -> tuple[str, ...]:
    """Indexes for status scans and reference lookups."""
    table = entity.table_name()
    statements = [
        f"CREATE INDEX IF NOT EXISTS {ident('idx_' + table + '_status')} ON {ident(table)} (status)"
    ]
    for item in entity.fields:
        if item.kind == "ref":
            statements.append(
                f"CREATE INDEX IF NOT EXISTS {ident('idx_' + table + '_' + item.name)} "
                f"ON {ident(table)} ({ident(item.name)})"
            )
    return tuple(statements)


def migration_statements(entities: list[Entity]) -> tuple[str, ...]:
    """All DDL for a migration, in declaration order."""
    statements: list[str] = []
    for entity in entities:
        statements.append(ddl_for(entity))
        statements.extend(index_ddl(entity))
    return tuple(statements)


def known_columns(registry: Registry, entity: Entity) -> frozenset[str]:
    """Every column a caller may filter or sort by, closed set."""
    base = {"id", "code", "status", "version", "created_at", "updated_at", "created_by"}
    return frozenset(base | {item.name for item in entity.fields})


def check_column(registry: Registry, entity: Entity, column: str) -> str:
    if column not in known_columns(registry, entity):
        raise ValidationError(
            "unknown_column", f"{entity.name} has no column {column!r} to filter or sort by"
        )
    return ident(column)
