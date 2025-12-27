"""The store interface domain and command code depend on.

Domain rules, summaries, and command handlers receive a store
and use this surface only: declared-entity reads and writes,
the transaction boundary, and the registry/connection for the
few set-based queries declarations cannot express. Stating the
surface as a protocol keeps those modules from importing the
concrete SQLite store (which imports the domain hooks), and
makes the dependency one-directional: store -> hooks -> domain
-> this interface. ``creamline.store.Store`` is the one
implementation; tests subclass it for seeding verbs.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from creamline.declarations import Entity, Record, Value

if TYPE_CHECKING:
    from creamline.registry import Registry

Filters = dict[str, Value] | None


class Store(Protocol):
    conn: sqlite3.Connection
    registry: Registry
    path: Path
    schema_version: int

    def entity(self, name: str) -> Entity: ...
    def get(self, entity: str, code: str) -> Record: ...
    def find(self, entity: str, code: str) -> Record | None: ...
    def list_records(
        self,
        entity: str,
        filters: Filters = None,
        search: str = "",
        limit: int = 100,
        offset: int = 0,
        order_by: str = "code",
    ) -> tuple[list[Record], int]: ...
    def all_records(
        self, entity: str, filters: Filters = None, search: str = ""
    ) -> list[Record]: ...
    def conflicting_code(
        self,
        entity: str,
        filters: dict[str, Value],
        *,
        exclude_statuses: tuple[str, ...] = (),
        existing_code: str | None = None,
    ) -> str | None: ...
    def first_rival(
        self,
        entity: str,
        filters: dict[str, Value],
        *,
        existing: Record | None = None,
        where: Callable[[Record], bool] | None = None,
    ) -> Record | None: ...
    def require_unique(
        self,
        entity: str,
        filters: dict[str, Value],
        code: str,
        subject: str,
        *,
        existing: Record | None = None,
        where: Callable[[Record], bool] | None = None,
    ) -> None: ...
    def count_by_status(self, entity: str) -> dict[str, int]: ...
    def sum_column(self, entity: str, column: str, filters: Filters = None) -> int: ...
    def group_sum(
        self, entity: str, group_column: str, sum_col: str, filters: Filters = None
    ) -> dict[str, int]: ...
    def group_count(
        self,
        entity: str,
        group_column: str,
        filters: Filters = None,
        statuses: tuple[str, ...] = (),
    ) -> dict[str, int]: ...

    def health(self) -> dict[str, object]: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def create(
        self,
        entity: str,
        code: str,
        values: dict[str, Value],
        actor: str,
        *,
        status: str | None = None,
    ) -> Record: ...
    def update(
        self,
        entity: str,
        code: str,
        values: dict[str, Value],
        actor: str,
        *,
        expected_version: int | None = None,
    ) -> Record: ...
    def transition(self, entity: str, code: str, target: str, actor: str) -> Record: ...
    def adjust(
        self,
        entity: str,
        code: str,
        changes: dict[str, Value],
        actor: str,
        action: str = "update",
        detail: str = "",
        *,
        increments: dict[str, int] | None = None,
        via_transition: bool = False,
    ) -> Record: ...
    def increment_capped(
        self,
        entity: str,
        code: str,
        column: str,
        cap_column: str,
        changes: dict[str, Value],
        actor: str,
        *,
        action: str,
    ) -> bool: ...
    def close(self) -> None: ...
