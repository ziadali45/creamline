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
from creamline.summaries import count_by


def active_rows(rows: list[Record]) -> list[Record]:
    """Register rows still in force; posture and governance share it."""
    return [row for row in rows if row["status"] == "active"]


def status_cells(rows: list[Record], key: str) -> list[dict[str, object]]:
    """Counts by one field crossed with lifecycle status, sorted.

    The summary and the governance analytics cross role/scope with
    status; the pair tally lives here so they cannot drift.
    """
    counts = count_by(rows, lambda row: f"{row[key]}\x1f{row['status']}")
    return [
        {key: pair.split("\x1f")[0], "status": pair.split("\x1f")[1], "count": count}
        for pair, count in sorted(counts.items())
    ]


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
            "token_owner_inactive", f"token owner {values.get('owner')!r} is not an active actor"
        )


def access_summary(store: Store) -> dict[str, object]:
    actors = store.all_records("actor", filters={"status": "active"})
    return {
        "actors_by_role_status": status_cells(store.all_records("actor"), "role"),
        "tokens_by_scope_status": status_cells(store.all_records("api_token"), "scope"),
        "active_admins": _active_admins(store),
        "active_actors_without_credential": sum(1 for row in actors if not row["credential_hash"]),
    }


register("actor", before_transition=_actor_transition)
register("api_token", validate_create=_token_validate)
