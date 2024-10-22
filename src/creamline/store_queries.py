"""Read queries: filtered listing, exhaustive paging, aggregates.

Listing is exhaustive-or-refuse: callers either get every matching
row (paging internally) or a typed refusal when the match exceeds
the scan bound. A partial answer is never dressed as complete.
Filters are nullable bound parameters; columns come only from the
declaration allowlist; LIKE wildcards in search text are escaped.
"""

from __future__ import annotations

import json
import sqlite3

from creamline.declarations import Entity, Record, Value
from creamline.errors import ValidationError
from creamline.registry import Registry
from creamline.schema import check_column, ident

SCAN_BOUND = 250_000
PAGE_SIZE = 1_000


def escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _where(
    registry: Registry, entity: Entity, filters: dict[str, Value], search: str
) -> tuple[str, list[Value]]:
    clauses: list[str] = []
    params: list[Value] = []
    for column, value in sorted(filters.items()):
        checked = check_column(registry, entity, column)
        if value is None:
            clauses.append(f"{checked} IS NULL")
        else:
            clauses.append(f"{checked} = ?")
            params.append(value)
    if search:
        searchable = entity.searchable()
        if searchable:
            likes = " OR ".join(f"{ident(column)} LIKE ? ESCAPE '\\'" for column in searchable)
            clauses.append(f"({likes})")
            params.extend([f"%{escape_like(search)}%"] * len(searchable))
    if not clauses:
        return "", params
    return " WHERE " + " AND ".join(clauses), params


def _rows(cursor: sqlite3.Cursor) -> list[Record]:
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def list_records(
    conn: sqlite3.Connection,
    registry: Registry,
    entity: Entity,
    filters: dict[str, Value] | None = None,
    search: str = "",
    limit: int = 100,
    offset: int = 0,
    order_by: str = "code",
) -> tuple[list[Record], int]:
    """One page plus the total; limit/offset validated before SQL."""
    if limit < 1 or limit > PAGE_SIZE:
        raise ValidationError(
            "invalid_limit", f"limit must be between 1 and {PAGE_SIZE}, got {limit}"
        )
    if offset < 0:
        raise ValidationError("invalid_offset", f"offset must not be negative, got {offset}")
    where, params = _where(registry, entity, filters or {}, search)
    table = ident(entity.table_name())
    total = int(conn.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0])
    order = check_column(registry, entity, order_by)
    cursor = conn.execute(
        f"SELECT * FROM {table}{where} ORDER BY {order} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    )
    return _rows(cursor), total


def all_records(
    conn: sqlite3.Connection,
    registry: Registry,
    entity: Entity,
    filters: dict[str, Value] | None = None,
    search: str = "",
) -> list[Record]:
    """Every matching row, or a typed refusal past the scan bound.

    A page that returns no rows while the total says more exist is
    treated as a vanished scan and refused, never returned as a
    silently partial list and never looped on forever.
    """
    where, params = _where(registry, entity, filters or {}, search)
    table = ident(entity.table_name())
    total = int(conn.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0])
    if total > SCAN_BOUND:
        raise ValidationError(
            "scan_bound",
            f"{entity.name} match of {total} rows exceeds the {SCAN_BOUND} scan bound; "
            "narrow the filters",
        )
    collected: list[Record] = []
    offset = 0
    while len(collected) < total:
        cursor = conn.execute(
            f"SELECT * FROM {table}{where} ORDER BY code LIMIT ? OFFSET ?",
            [*params, PAGE_SIZE, offset],
        )
        page = _rows(cursor)
        if not page:
            raise ValidationError(
                "vanishing_scan",
                f"{entity.name} scan returned no rows at offset {offset} "
                f"with {total - len(collected)} still expected",
            )
        collected.extend(page)
        offset += len(page)
    return collected


def count_by_status(conn: sqlite3.Connection, entity: Entity) -> dict[str, int]:
    rows = conn.execute(
        f"SELECT status, COUNT(*) FROM {ident(entity.table_name())} GROUP BY status"
    ).fetchall()
    counts = {state: 0 for state in entity.states}
    for status, amount in rows:
        counts[str(status)] = int(amount)
    return counts


def sum_column(
    conn: sqlite3.Connection,
    registry: Registry,
    entity: Entity,
    column: str,
    filters: dict[str, Value] | None = None,
) -> int:
    """SQL-side sum of an integer column; empty matches sum to zero."""
    checked = check_column(registry, entity, column)
    where, params = _where(registry, entity, filters or {}, "")
    row = conn.execute(
        f"SELECT COALESCE(SUM({checked}), 0) FROM {ident(entity.table_name())}{where}",
        params,
    ).fetchone()
    return int(row[0])


def group_sum(
    conn: sqlite3.Connection,
    registry: Registry,
    entity: Entity,
    group_column: str,
    sum_col: str,
    filters: dict[str, Value] | None = None,
) -> dict[str, int]:
    """Grouped sums in one set-based query, keyed by group value."""
    group_checked = check_column(registry, entity, group_column)
    sum_checked = check_column(registry, entity, sum_col)
    where, params = _where(registry, entity, filters or {}, "")
    rows = conn.execute(
        f"SELECT {group_checked}, COALESCE(SUM({sum_checked}), 0) "
        f"FROM {ident(entity.table_name())}{where} GROUP BY {group_checked}",
        params,
    ).fetchall()
    return {str(row[0]): int(row[1]) for row in rows if row[0] is not None}


def group_count(
    conn: sqlite3.Connection,
    registry: Registry,
    entity: Entity,
    group_column: str,
    filters: dict[str, Value] | None = None,
    statuses: tuple[str, ...] = (),
) -> dict[str, int]:
    """Row counts grouped by one column, optionally status-scoped.

    Capacity checks (wheels held per room) need counts by parent
    across a status set; stating that here keeps domain modules
    off literal table names and per-room query loops.
    """
    checked = check_column(registry, entity, group_column)
    where, params = _where(registry, entity, filters or {}, "")
    if statuses:
        marks = ", ".join("?" for _ in statuses)
        where += (" AND " if where else " WHERE ") + f"status IN ({marks})"
        params = [*params, *statuses]
    rows = conn.execute(
        f"SELECT {checked}, COUNT(*) FROM {ident(entity.table_name())}{where} GROUP BY {checked}",
        params,
    ).fetchall()
    return {str(row[0]): int(row[1]) for row in rows if row[0] is not None}


def registry_counts(conn: sqlite3.Connection, registry: Registry) -> dict[str, int]:
    """Row counts for every entity, chunked under SQLite's cap.

    A single UNION ALL over hundreds of entities exceeds SQLite's
    compound-SELECT limit, so counts are gathered in chunks of 100
    tables per statement.
    """
    entities = list(registry.entities.values())
    counts: dict[str, int] = {}
    for start in range(0, len(entities), 100):
        chunk = entities[start : start + 100]
        parts = [
            f"SELECT '{entity.name}' AS name, COUNT(*) AS amount FROM {ident(entity.table_name())}"
            for entity in chunk
        ]
        rows = conn.execute(" UNION ALL ".join(parts)).fetchall()
        for name, amount in rows:
            counts[str(name)] = int(amount)
    return counts


def codes_exist(conn: sqlite3.Connection, entity: Entity, codes: list[str]) -> set[str]:
    if not codes:
        return set()
    rows = conn.execute(
        f"SELECT code FROM {ident(entity.table_name())} "
        "WHERE code IN (SELECT value FROM json_each(?))",
        (json.dumps(sorted(set(codes))),),
    ).fetchall()
    return {str(row[0]) for row in rows}
