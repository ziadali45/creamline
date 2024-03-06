"""Tamper-evident audit log with a hash chain.

Every mutation appends one entry inside the same transaction as the
write it describes. Each entry hashes the previous entry's hash
together with its own fields, so editing or deleting a historical
entry breaks verification at that point. Legacy rows written before
the chain existed carry empty hashes; they are counted and reported,
never silently re-hashed into apparent integrity.
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone

from creamline.errors import ValidationError

MAX_PAGE = 1000


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _entry_hash(
    prev_hash: str,
    created_at: str,
    actor: str,
    action: str,
    entity: str,
    record_code: str,
    detail: str,
) -> str:
    canonical = "\x1f".join([prev_hash, created_at, actor, action, entity, record_code, detail])
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_entry(
    conn: sqlite3.Connection,
    actor: str,
    action: str,
    entity: str,
    record_code: str,
    detail: str = "",
) -> None:
    """Append one chained entry; caller owns the transaction."""
    if not actor.strip():
        raise ValidationError("missing_actor", "every mutation needs a non-blank actor")
    row = conn.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = str(row[0]) if row else ""
    created_at = now_iso()
    entry_hash = _entry_hash(prev_hash, created_at, actor, action, entity, record_code, detail)
    conn.execute(
        "INSERT INTO audit_log "
        "(created_at, actor, action, entity, record_code, detail, prev_hash, entry_hash) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (created_at, actor, action, entity, record_code, detail, prev_hash, entry_hash),
    )


def verify_chain(conn: sqlite3.Connection) -> dict[str, object]:
    """Recompute the chain; name the first break, count legacy rows."""
    rows = conn.execute(
        "SELECT id, created_at, actor, action, entity, record_code, detail, "
        "prev_hash, entry_hash FROM audit_log ORDER BY id"
    ).fetchall()
    prev_hash = ""
    legacy = 0
    checked = 0
    for row in rows:
        entry_id = int(row[0])
        stored_prev, stored_hash = str(row[7]), str(row[8])
        if not stored_hash:
            legacy += 1
            prev_hash = stored_hash
            continue
        expected = _entry_hash(
            stored_prev,
            str(row[1]),
            str(row[2]),
            str(row[3]),
            str(row[4]),
            str(row[5]),
            str(row[6]),
        )
        if stored_prev != prev_hash or expected != stored_hash:
            return {
                "ok": False,
                "checked": checked,
                "legacy_rows": legacy,
                "first_break_id": entry_id,
            }
        prev_hash = stored_hash
        checked += 1
    return {"ok": True, "checked": checked, "legacy_rows": legacy, "first_break_id": None}


def list_entries(
    conn: sqlite3.Connection, limit: int = 100, offset: int = 0
) -> tuple[list[dict[str, object]], int]:
    """One page of audit entries, newest last, with the total count.

    Limit and offset are validated before they reach SQL: a negative
    SQLite LIMIT has special semantics and must never be reachable
    from caller input.
    """
    if limit < 1 or limit > MAX_PAGE:
        raise ValidationError(
            "invalid_limit", f"audit limit must be between 1 and {MAX_PAGE}, got {limit}"
        )
    if offset < 0:
        raise ValidationError("invalid_offset", f"audit offset must not be negative, got {offset}")
    total = int(conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0])
    rows = conn.execute(
        "SELECT id, created_at, actor, action, entity, record_code, detail "
        "FROM audit_log ORDER BY id LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    entries = [
        {
            "id": int(row[0]),
            "created_at": str(row[1]),
            "actor": str(row[2]),
            "action": str(row[3]),
            "entity": str(row[4]),
            "record_code": str(row[5]),
            "detail": str(row[6]),
        }
        for row in rows
    ]
    return entries, total
