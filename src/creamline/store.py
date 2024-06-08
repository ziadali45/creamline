"""SQLite store: one transaction boundary per multi-row write.

Writes run under ``BEGIN IMMEDIATE`` so check-then-write domain
rules re-read inside the lock; nested calls join the outer
transaction instead of committing halfway. Every mutation writes
its audit entry in the same transaction. The database file and its
WAL sidecars are created ``0600``.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from creamline import audit as audit_log
from creamline.declarations import (
    APPROVAL_STATES,
    Record,
    Value,
)
from creamline.errors import (
    ConflictError,
    EnvironmentError_,
    TransitionError,
    ValidationError,
)
from creamline.hooks import hooks_for, load_domain
from creamline.migrations import apply_migrations
from creamline.registry import Registry, load_all
from creamline.schema import ident
from creamline.store_reads import ReadMixin
from creamline.validation import check_references, validate_values


def _chmod_private(path: Path) -> None:
    for candidate in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
        if candidate.exists():
            os.chmod(candidate, 0o600)


class Store(ReadMixin):
    def __init__(self, path: str | Path, registry: Registry | None = None) -> None:
        self.path = Path(path)
        self.registry = registry or load_all()
        load_domain()
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.conn = sqlite3.connect(str(path), isolation_level=None)
        except sqlite3.Error as exc:
            raise EnvironmentError_(
                "database_unusable", f"cannot open database {path}: {exc}"
            ) from exc
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self._depth = 0
        try:
            self.schema_version = apply_migrations(self.conn)
        except sqlite3.Error as exc:
            raise EnvironmentError_(
                "database_unusable", f"cannot migrate database {path}: {exc}"
            ) from exc
        if str(path) != ":memory:":
            _chmod_private(self.path)

    def close(self) -> None:
        """Close idempotently; a second close is not an error."""
        if getattr(self, "_closed", False):
            return
        self._closed = True
        self.conn.close()

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """BEGIN IMMEDIATE boundary; nested calls join the outer one."""
        if self._depth > 0:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self.conn.execute("BEGIN IMMEDIATE")
        self._depth = 1
        try:
            yield
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        else:
            self.conn.execute("COMMIT")
        finally:
            self._depth = 0
            if str(self.path) != ":memory:":
                _chmod_private(self.path)

    # -- writes ----------------------------------------------------
    def create(
        self,
        entity_name: str,
        code: str,
        values: dict[str, Value],
        actor: str,
        *,
        status: str | None = None,
    ) -> Record:
        entity = self.entity(entity_name)
        if not code.strip():
            raise ValidationError("missing_code", f"{entity_name} code must not be blank")
        target_status = status or entity.initial
        if target_status not in entity.states:
            raise ValidationError(
                "invalid_status",
                f"{entity_name} status must be one of {', '.join(entity.states)}",
            )
        with self.transaction():
            cleaned = validate_values(entity, values)
            check_references(self.conn, self.registry, entity, cleaned)
            hooks = hooks_for(entity_name)
            if hooks.validate is not None:
                hooks.validate(self, cleaned, None)
            if self.find(entity_name, code) is not None:
                raise ConflictError("duplicate_code", f"{entity_name} {code!r} already exists")
            now = audit_log.now_iso()
            columns = ["code", "status", "created_at", "updated_at", "created_by"]
            params: list[Value] = [code, target_status, now, now, actor]
            for item in entity.fields:
                columns.append(item.name)
                params.append(cleaned[item.name])
            placeholders = ", ".join("?" for _ in columns)
            column_sql = ", ".join(ident(column) for column in columns)
            try:
                self.conn.execute(
                    f"INSERT INTO {ident(entity.table_name())} ({column_sql}) "
                    f"VALUES ({placeholders})",
                    params,
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError("integrity_conflict", f"{entity_name} {code!r}: {exc}") from exc
            audit_log.append_entry(self.conn, actor, "create", entity_name, code)
            record = self.get(entity_name, code)
            if hooks.after_create is not None:
                hooks.after_create(self, record, actor)
            return self.get(entity_name, code)

    def update(
        self,
        entity_name: str,
        code: str,
        values: dict[str, Value],
        actor: str,
        *,
        expected_version: int | None = None,
    ) -> Record:
        entity = self.entity(entity_name)
        if "status" in values:
            raise ValidationError(
                "status_via_transition",
                "status changes go through transition, not update",
            )
        with self.transaction():
            existing = self.get(entity_name, code)
            if expected_version is not None and int(existing["version"] or 0) != expected_version:
                raise ConflictError(
                    "version_conflict",
                    f"{entity_name} {code!r} is at version {existing['version']}, "
                    f"not {expected_version}; re-read before updating",
                )
            cleaned = validate_values(entity, values, partial=True)
            merged = {**existing, **cleaned}
            check_references(self.conn, self.registry, entity, merged)
            hooks = hooks_for(entity_name)
            if hooks.validate is not None:
                hooks.validate(self, merged, existing)
            if not cleaned:
                return existing
            assignments = ", ".join(f"{ident(name)} = ?" for name in cleaned)
            params: list[Value] = [*cleaned.values(), audit_log.now_iso(), code]
            self.conn.execute(
                f"UPDATE {ident(entity.table_name())} "
                f"SET {assignments}, updated_at = ?, version = version + 1 WHERE code = ?",
                params,
            )
            detail = ",".join(sorted(cleaned))
            audit_log.append_entry(self.conn, actor, "update", entity_name, code, detail)
            return self.get(entity_name, code)

    def transition(self, entity_name: str, code: str, target: str, actor: str) -> Record:
        entity = self.entity(entity_name)
        with self.transaction():
            existing = self.get(entity_name, code)
            current = str(existing["status"])
            allowed = entity.transition_map().get(current, ())
            if target not in entity.states:
                raise ValidationError(
                    "invalid_status",
                    f"{entity_name} status must be one of {', '.join(entity.states)}",
                )
            if target not in allowed:
                raise TransitionError(
                    "transition_refused",
                    f"{entity_name} {code!r} cannot move {current} -> {target}"
                    + (f"; allowed: {', '.join(allowed)}" if allowed else "; it is final"),
                )
            if target in APPROVAL_STATES and str(existing["created_by"]) == actor:
                raise TransitionError(
                    "segregation_of_duties",
                    f"{actor} created {entity_name} {code!r} and cannot move it to "
                    f"{target}; a second actor must approve",
                )
            hooks = hooks_for(entity_name)
            if hooks.before_transition is not None:
                hooks.before_transition(self, existing, target, actor)
            self.conn.execute(
                f"UPDATE {ident(entity.table_name())} "
                "SET status = ?, updated_at = ?, version = version + 1 WHERE code = ?",
                (target, audit_log.now_iso(), code),
            )
            audit_log.append_entry(
                self.conn, actor, "transition", entity_name, code, f"{current}->{target}"
            )
            record = self.get(entity_name, code)
            if hooks.after_transition is not None:
                hooks.after_transition(self, record, actor)
            return self.get(entity_name, code)
