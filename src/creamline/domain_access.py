"""Access domain rules: last-admin protection and token hygiene.

Authentication mechanics live in access.py; these hooks guard the
records themselves. Suspending or archiving the last active admin
would lock every admin command out of strict mode, so it is refused
inside the transition transaction. Tokens must expire or state a
purpose, and an owner must be active when a token is issued.
"""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register

if TYPE_CHECKING:
    from creamline.store import Store


def _active_admins(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM actors WHERE role = 'admin' AND status = 'active'"
    ).fetchone()
    return int(row[0])


def _actor_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if record["role"] != "admin" or record["status"] != "active" or target == "active":
        return
    if _active_admins(store.conn) <= 1:
        raise conflict(
            "last_admin",
            f"actor {record['code']!r} is the last active admin; "
            "promote another admin before suspending or archiving",
        )


def _token_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    if not values.get("expires_on") and not str(values.get("purpose") or "").strip():
        raise conflict(
            "token_unbounded",
            "a token without an expiry must state a purpose; unbounded unscoped tokens are refused",
        )
    owner = store.conn.execute(
        "SELECT status FROM actors WHERE code = ?", (values.get("owner"),)
    ).fetchone()
    if owner is None or owner[0] != "active":
        raise conflict(
            "token_owner_inactive",
            f"token owner {values.get('owner')!r} is not an active actor",
        )


def access_summary(conn: sqlite3.Connection) -> dict[str, object]:
    actors = conn.execute(
        "SELECT role, status, COUNT(*) FROM actors GROUP BY role, status"
    ).fetchall()
    tokens = conn.execute(
        "SELECT scope, status, COUNT(*) FROM api_tokens GROUP BY scope, status"
    ).fetchall()
    no_credential = conn.execute(
        "SELECT COUNT(*) FROM actors WHERE status = 'active' "
        "AND (credential_hash IS NULL OR credential_hash = '')"
    ).fetchone()[0]
    return {
        "actors_by_role_status": [
            {"role": row[0], "status": row[1], "count": row[2]} for row in actors
        ],
        "tokens_by_scope_status": [
            {"scope": row[0], "status": row[1], "count": row[2]} for row in tokens
        ],
        "active_admins": _active_admins(conn),
        "active_actors_without_credential": int(no_credential),
    }


register("actor", Hooks(before_transition=_actor_transition))
register("api_token", Hooks(validate=_token_validate))
