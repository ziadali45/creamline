"""Access domain rules: last-admin protection and token hygiene.

Authentication mechanics live in access.py; these hooks guard the
records themselves. Suspending or archiving the last active admin
would lock every admin command out of strict mode, so it is refused
inside the transition transaction. Tokens must expire or state a
purpose, and an owner must be active when a token is issued.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import register
from creamline.store_api import Store


def _active_admins(store: Store) -> int:
    return len(store.all_records("actor", filters={"role": "admin", "status": "active"}))


def _actor_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if record["role"] != "admin" or record["status"] != "active" or target == "active":
        return
    if _active_admins(store) <= 1:
        raise conflict(
            "last_admin",
            f"actor {record['code']!r} is the last active admin; "
            "promote another admin before suspending or archiving",
        )


def _token_validate(store: Store, values: Record) -> None:
    if not values.get("expires_on") and not str(values.get("purpose") or "").strip():
        raise conflict(
            "token_unbounded",
            "a token without an expiry must state a purpose; unbounded unscoped tokens are refused",
        )
    owner = store.find("actor", str(values.get("owner")))
    if owner is None or owner["status"] != "active":
        raise conflict(
            "token_owner_inactive",
            f"token owner {values.get('owner')!r} is not an active actor",
        )


def access_summary(store: Store) -> dict[str, object]:
    def grouped(entity: str, key: str) -> list[dict[str, object]]:
        counts: dict[tuple[object, object], int] = {}
        for row in store.all_records(entity):
            cell = (row[key], row["status"])
            counts[cell] = counts.get(cell, 0) + 1
        return [
            {key: value, "status": status, "count": count}
            for (value, status), count in sorted(counts.items(), key=lambda item: str(item[0]))
        ]

    actors = store.all_records("actor", filters={"status": "active"})
    return {
        "actors_by_role_status": grouped("actor", "role"),
        "tokens_by_scope_status": grouped("api_token", "scope"),
        "active_admins": _active_admins(store),
        "active_actors_without_credential": sum(1 for row in actors if not row["credential_hash"]),
    }


register("actor", before_transition=_actor_transition)
register("api_token", validate_create=_token_validate)
