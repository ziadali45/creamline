"""Aging domain rules: room capacity, minimum age, task recurrence.

A wheel enters a room only while the room holds fewer aging/ready
wheels than its capacity. Ready requires the minimum age to have
elapsed by today. Completing an affinage task stamps done_on and,
when an interval is set, schedules the next occurrence from the due
date so cadence does not drift with late work.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import TYPE_CHECKING

from creamline import audit as audit_log
from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.units import date_of, days_between, ratio_bp

if TYPE_CHECKING:
    from creamline.store import Store


def ready_on(wheel: Record) -> date:
    made = date_of(wheel["made_on"]) or date.today()
    return made + timedelta(days=int(wheel["min_age_days"] or 0))


def _wheel_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    room = store.find("aging_room", str(values.get("room")))
    if room is None:
        return
    if room["status"] != "active":
        raise conflict("room_not_active", f"room {values.get('room')!r} is {room['status']}")
    held = store.conn.execute(
        "SELECT COUNT(*) FROM cheese_wheels WHERE room = ? AND status IN ('aging', 'ready')",
        (values.get("room"),),
    ).fetchone()[0]
    if int(held) >= int(room["capacity_wheels"] or 0):
        raise conflict(
            "room_capacity",
            f"room {values.get('room')!r} holds {held} of {room['capacity_wheels']} wheels",
        )


def _wheel_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "ready":
        return
    earliest = ready_on(record)
    if date.today() < earliest:
        raise conflict(
            "wheel_underage",
            f"wheel {record['code']!r} made {record['made_on']} with minimum age "
            f"{record['min_age_days']} days is not ready before {earliest}",
        )


def _task_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "done":
        return
    if not record.get("done_on"):
        store.conn.execute(
            "UPDATE affinage_tasks SET done_on = ?, version = version + 1, "
            "updated_at = ? WHERE code = ?",
            (date.today().isoformat(), audit_log.now_iso(), record["code"]),
        )
    interval = int(record["interval_days"] or 0)
    wheel = store.find("cheese_wheel", str(record["wheel"]))
    if not interval or wheel is None or wheel["status"] not in ("aging", "ready"):
        return
    due = (date_of(record["due_on"]) or date.today()) + timedelta(days=interval)
    siblings = store.all_records(
        "affinage_task",
        filters={"wheel": str(record["wheel"]), "task_type": str(record["task_type"])},
    )
    code = f"{record['wheel']}-{record['task_type']}-{len(siblings) + 1}"
    if store.find("affinage_task", code) is None:
        store.create(
            "affinage_task",
            code,
            {
                "wheel": record["wheel"],
                "task_type": record["task_type"],
                "due_on": due.isoformat(),
                "interval_days": interval,
            },
            actor,
        )


def wheel_info(wheel: Record, today: date) -> dict[str, object]:
    made = date_of(wheel["made_on"]) or today
    weight = int(wheel["weight_grams"] or 0)
    current = int(wheel["current_weight_grams"] or 0) or weight
    return {
        "wheel": wheel["code"],
        "status": wheel["status"],
        "room": wheel["room"],
        "made_on": wheel["made_on"],
        "age_days": days_between(made, today),
        "ready_on": ready_on(wheel).isoformat(),
        "weight_grams": weight,
        "current_weight_grams": current,
        "weight_loss_bp": ratio_bp(weight - current, weight) if weight else 0,
    }


def aging_summary(store: Store, today: date) -> dict[str, object]:
    rooms = []
    for room in store.all_records("aging_room"):
        held = store.conn.execute(
            "SELECT COUNT(*) FROM cheese_wheels WHERE room = ? AND status IN ('aging', 'ready')",
            (room["code"],),
        ).fetchone()[0]
        capacity = int(room["capacity_wheels"] or 0)
        rooms.append(
            {
                "code": room["code"],
                "held_wheels": int(held),
                "capacity_wheels": capacity,
                "utilisation_bp": ratio_bp(int(held), capacity) if capacity else 0,
            }
        )
    due = [
        {
            "code": row["code"],
            "wheel": row["wheel"],
            "task_type": row["task_type"],
            "due_on": row["due_on"],
        }
        for row in store.all_records("affinage_task", filters={"status": "pending"})
        if str(row["due_on"]) <= today.isoformat()
    ]
    return {
        "rooms": rooms,
        "wheels_by_status": store.count_by_status("cheese_wheel"),
        "tasks_due": due,
        "tasks_due_count": len(due),
    }


register("cheese_wheel", Hooks(validate=_wheel_validate, before_transition=_wheel_transition))
register("affinage_task", Hooks(after_transition=_task_after_transition))
