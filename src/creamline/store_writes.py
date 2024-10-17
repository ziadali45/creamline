"""Internal write helpers, split at the read/write seam.

Domain hooks adjust balances, counters, and statuses through these
methods instead of hand-written UPDATEs against literal table
names: the table derives from the entity declaration, columns are
checked against it, values are bound, and version, timestamp, and
audit move together in the caller's transaction.
"""

from __future__ import annotations

import sqlite3
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING

from creamline import audit as audit_log
from creamline.declarations import Entity, Record, Value
from creamline.errors import ValidationError
from creamline.schema import ident

if TYPE_CHECKING:
    from creamline.registry import Registry


class WriteMixin:
    conn: sqlite3.Connection
    registry: Registry

    if TYPE_CHECKING:  # provided by ReadMixin and Store

        def entity(self, name: str) -> Entity: ...
        def get(self, entity_name: str, code: str) -> Record: ...
        def transaction(self) -> AbstractContextManager[None]: ...

    def adjust(
        self,
        entity_name: str,
        code: str,
        changes: dict[str, Value],
        actor: str,
        action: str = "update",
        detail: str = "",
        *,
        increments: dict[str, int] | None = None,
    ) -> Record:
        """Internal balance/status write through the declaration.

        Domain hooks use this instead of hand-written UPDATEs against
        literal table names: the table derives from the entity,
        columns are checked against the declaration, values are
        bound, and version, timestamp, and audit move together in
        the caller's transaction. ``increments`` adds exact integer
        deltas (``column = column + ?``) for counters and balances.
        Audit action and detail are positional at call sites —
        ``adjust(entity, code, changes, actor, "wheel_moved", "...")``
        — because every domain write names its audit action.
        """
        entity = self.entity(entity_name)
        allowed = {item.name for item in entity.fields} | {"status"}
        unknown = (set(changes) | set(increments or {})) - allowed
        if unknown:
            raise ValidationError(
                "unknown_column",
                f"{entity_name} has no adjustable column(s): {sorted(unknown)}",
            )
        if "status" in changes and changes["status"] not in entity.states:
            raise ValidationError(
                "invalid_status",
                f"{entity_name} status must be one of {', '.join(entity.states)}",
            )
        with self.transaction():
            self.get(entity_name, code)
            assignments = [f"{ident(name)} = ?" for name in changes]
            params: list[Value] = list(changes.values())
            for name, delta in (increments or {}).items():
                assignments.append(f"{ident(name)} = {ident(name)} + ?")
                params.append(delta)
            assignments += ["updated_at = ?", "version = version + 1"]
            params += [audit_log.now_iso(), code]
            self.conn.execute(
                f"UPDATE {ident(entity.table_name())} SET {', '.join(assignments)} WHERE code = ?",
                params,
            )
            audit_log.append_entry(self.conn, actor, action, entity_name, code, detail)
            return self.get(entity_name, code)

    def increment_capped(
        self,
        entity_name: str,
        code: str,
        column: str,
        cap_column: str,
        changes: dict[str, Value],
        actor: str,
        *,
        action: str,
    ) -> bool:
        """Atomically increment ``column`` unless its cap is reached.

        The cap column holds the limit, with 0 meaning unlimited.
        Check and increment are one UPDATE, so concurrent callers
        cannot overshoot. Returns False when the cap refused.
        """
        entity = self.entity(entity_name)
        allowed = {item.name for item in entity.fields}
        if column not in allowed or cap_column not in allowed or set(changes) - allowed:
            raise ValidationError(
                "unknown_column", f"{entity_name} capped increment names a non-field"
            )
        assignments = [f"{ident(column)} = {ident(column)} + 1"]
        assignments += [f"{ident(name)} = ?" for name in changes]
        assignments += ["updated_at = ?", "version = version + 1"]
        params: list[Value] = [*changes.values(), audit_log.now_iso(), code]
        with self.transaction():
            cursor = self.conn.execute(
                f"UPDATE {ident(entity.table_name())} SET {', '.join(assignments)} "
                f"WHERE code = ? AND ({ident(cap_column)} = 0 "
                f"OR {ident(column)} < {ident(cap_column)})",
                params,
            )
            if cursor.rowcount == 0:
                return False
            audit_log.append_entry(self.conn, actor, action, entity_name, code)
            return True
