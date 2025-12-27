"""Read side of the store, split at the read/write seam.

The write side (create/update/transition with hooks and audit)
lives in ``store.py``; everything here is a pure read delegating to
``store_queries`` set-based SQL. ``Store`` inherits this mixin.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

from creamline import store_queries
from creamline.declarations import Entity, Record, Value
from creamline.errors import NotFoundError, conflict
from creamline.migrations import current_version
from creamline.registry import Registry
from creamline.schema import ident


class ReadMixin:
    conn: sqlite3.Connection
    registry: Registry
    path: Path

    def entity(self, name: str) -> Entity:
        return self.registry.get(name)

    def get(self, entity_name: str, code: str) -> Record:
        entity = self.entity(entity_name)
        cursor = self.conn.execute(
            f"SELECT * FROM {ident(entity.table_name())} WHERE code = ?", (code,)
        )
        row = cursor.fetchone()
        if row is None:
            raise NotFoundError("not_found", f"{entity_name} {code!r} does not exist")
        columns = [item[0] for item in cursor.description]
        return dict(zip(columns, row, strict=True))

    def find(self, entity_name: str, code: str) -> Record | None:
        try:
            return self.get(entity_name, code)
        except NotFoundError:
            return None

    def list_records(
        self,
        entity_name: str,
        filters: dict[str, Value] | None = None,
        search: str = "",
        limit: int = 100,
        offset: int = 0,
        order_by: str = "code",
    ) -> tuple[list[Record], int]:
        entity = self.entity(entity_name)
        return store_queries.list_records(
            self.conn, self.registry, entity, filters, search, limit, offset, order_by
        )

    def all_records(
        self, entity_name: str, filters: dict[str, Value] | None = None, search: str = ""
    ) -> list[Record]:
        entity = self.entity(entity_name)
        return store_queries.all_records(self.conn, self.registry, entity, filters, search)

    def conflicting_code(
        self,
        entity_name: str,
        filters: dict[str, Value],
        *,
        exclude_statuses: tuple[str, ...] = (),
        existing_code: str | None = None,
    ) -> str | None:
        """First other record matching filters, for uniqueness rules.

        Domain validators state which fields must be unique among
        live records; the scan, status exclusion, and self-skip
        live here instead of copied SQL in every area.
        """
        rival = self.first_rival(
            entity_name,
            filters,
            where=lambda row: (
                row["status"] not in exclude_statuses and row["code"] != existing_code
            ),
        )
        return str(rival["code"]) if rival is not None else None

    def first_rival(
        self,
        entity_name: str,
        filters: dict[str, Value],
        *,
        existing: Record | None = None,
        where: Callable[[Record], bool] | None = None,
    ) -> Record | None:
        """First other record matching ``filters`` (and ``where``), or None.

        Uniqueness validators across areas share this shape: scan the
        filtered siblings, skip the record being edited, and name the
        first rival in the refusal. The filters and predicate are the
        rule; the scan is copied shape. ``where`` carries conditions
        filters cannot state (case-insensitive matches, date overlap,
        status sets). One home beside ``conflicting_code``, which is
        this scan returning only the rival's code.
        """
        own = str(existing["code"]) if existing else ""
        for row in self.all_records(entity_name, filters=filters):
            if str(row["code"]) != own and (where is None or where(row)):
                return row
        return None

    def require_unique(
        self,
        entity_name: str,
        filters: dict[str, Value],
        code: str,
        subject: str,
        *,
        existing: Record | None = None,
        where: Callable[[Record], bool] | None = None,
    ) -> None:
        """Refuse when a rival record already matches ``filters``.

        Uniqueness validators state the rival scan and the subject in
        words ("a live promise for invoice 'inv-1'"); the refusal
        shape — stable code, subject, rival code — lives here so
        messages cannot drift between areas.
        """
        rival = self.first_rival(entity_name, filters, existing=existing, where=where)
        if rival is not None:
            raise conflict(code, f"{subject} already stands as {rival['code']!r}")

    def count_by_status(self, entity_name: str) -> dict[str, int]:
        return store_queries.count_by_status(self.conn, self.entity(entity_name))

    def sum_column(
        self, entity_name: str, column: str, filters: dict[str, Value] | None = None
    ) -> int:
        entity = self.entity(entity_name)
        return store_queries.sum_column(self.conn, self.registry, entity, column, filters)

    def group_sum(
        self,
        entity_name: str,
        group_column: str,
        sum_col: str,
        filters: dict[str, Value] | None = None,
    ) -> dict[str, int]:
        entity = self.entity(entity_name)
        return store_queries.group_sum(
            self.conn, self.registry, entity, group_column, sum_col, filters
        )

    def group_count(
        self,
        entity_name: str,
        group_column: str,
        filters: dict[str, Value] | None = None,
        statuses: tuple[str, ...] = (),
    ) -> dict[str, int]:
        return store_queries.group_count(
            self.conn, self.registry, self.entity(entity_name), group_column, filters, statuses
        )

    def health(self) -> dict[str, object]:
        integrity = self.conn.execute("PRAGMA integrity_check").fetchone()[0]
        counts = store_queries.registry_counts(self.conn, self.registry)
        return {
            "ok": integrity == "ok",
            "integrity": str(integrity),
            "schema_version": current_version(self.conn),
            "entities": len(self.registry.entities),
            "records": sum(counts.values()),
            "database": str(self.path),
        }
