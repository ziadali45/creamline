"""Shared recurring-task mechanics for affinage and HACCP checks.

Completing a recurring task stamps its completion date and, when an
interval is set, schedules the next occurrence from the due date so
cadence does not drift with late work. One home for the rule; each
area supplies its entity, table, next code, and carried values.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline import audit as audit_log
from creamline.declarations import Record, Value
from creamline.schema import ident
from creamline.units import date_of

if TYPE_CHECKING:
    from creamline.store import Store


def stamp_completion(store: Store, table: str, record: Record, field: str = "done_on") -> None:
    if record.get(field):
        return
    store.conn.execute(
        f"UPDATE {ident(table)} SET {ident(field)} = ?, version = version + 1, "
        "updated_at = ? WHERE code = ?",
        (date.today().isoformat(), audit_log.now_iso(), record["code"]),
    )


def schedule_next(
    store: Store,
    entity: str,
    record: Record,
    actor: str,
    *,
    code: str,
    values: dict[str, Value],
) -> Record | None:
    """Create the next occurrence one interval after the due date."""
    interval = int(record["interval_days"] or 0)
    if not interval or store.find(entity, code) is not None:
        return None
    due = (date_of(record["due_on"]) or date.today()) + timedelta(days=interval)
    return store.create(
        entity,
        code,
        {**values, "due_on": due.isoformat(), "interval_days": interval},
        actor,
    )
