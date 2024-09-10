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

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.hooks import Hooks, register
from creamline.scheduling import schedule_next, stamp_completion
from creamline.summaries import by_status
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
    stamp_completion(store, "affinage_task", record, actor)
    wheel = store.find("cheese_wheel", str(record["wheel"]))
    if wheel is None or wheel["status"] not in ("aging", "ready"):
        return
    siblings = store.all_records(
        "affinage_task",
        filters={"wheel": str(record["wheel"]), "task_type": str(record["task_type"])},
    )
    schedule_next(
        store,
        "affinage_task",
        record,
        actor,
        code=f"{record['wheel']}-{record['task_type']}-{len(siblings) + 1}",
        values={"wheel": record["wheel"], "task_type": record["task_type"]},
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
        **by_status(store, wheels="cheese_wheel"),
        "tasks_due": due,
        "tasks_due_count": len(due),
    }


register("cheese_wheel", Hooks(validate=_wheel_validate, before_transition=_wheel_transition))


def _room_held(store: Store, room_code: str) -> int:
    return int(
        store.conn.execute(
            "SELECT COUNT(*) FROM cheese_wheels WHERE room = ? AND status IN ('aging', 'ready')",
            (room_code,),
        ).fetchone()[0]
    )


def _movement_validate(store: Store, values: Record, existing: Record | None) -> None:
    if existing is not None:
        return
    if values.get("from_room") == values.get("to_room"):
        raise conflict("movement_same_room", "a wheel movement needs two different rooms")
    wheel = store.find("cheese_wheel", str(values.get("wheel")))
    if wheel is not None and wheel["room"] != values.get("from_room"):
        raise conflict(
            "wheel_not_in_room",
            f"wheel {wheel['code']!r} sits in {wheel['room']!r}, not {values.get('from_room')!r}",
        )
    room = store.find("aging_room", str(values.get("to_room")))
    if room is None:
        return
    if room["status"] != "active":
        raise conflict("room_not_active", f"room {room['code']!r} is {room['status']}")
    held = _room_held(store, str(room["code"]))
    if held >= int(room["capacity_wheels"] or 0):
        raise conflict(
            "room_capacity",
            f"room {room['code']!r} holds {held} of {room['capacity_wheels']} wheels",
        )


def _movement_after_create(store: Store, record: Record, actor: str) -> None:
    store.adjust(
        "cheese_wheel",
        str(record["wheel"]),
        {"room": record["to_room"]},
        actor,
        action="wheel_moved",
        detail=f"{record['from_room']} to {record['to_room']} via {record['code']}",
    )


def _movement_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "void":
        return
    wheel = store.get("cheese_wheel", str(record["wheel"]))
    if wheel["room"] != record["to_room"]:
        raise conflict(
            "movement_superseded",
            f"wheel {wheel['code']!r} now sits in {wheel['room']!r}; "
            "this movement no longer describes its position",
        )
    store.adjust(
        "cheese_wheel",
        str(record["wheel"]),
        {"room": record["from_room"]},
        actor,
        action="wheel_movement_voided",
        detail=str(record["code"]),
    )


def wheel_history(store: Store, wheel_code: str) -> dict[str, object]:
    """Room movements for one wheel in recorded order."""
    wheel = store.get("cheese_wheel", wheel_code)
    movements = [
        {
            "code": row["code"],
            "from_room": row["from_room"],
            "to_room": row["to_room"],
            "moved_on": row["moved_on"],
            "reason": row["reason"],
            "status": row["status"],
        }
        for row in store.all_records("wheel_movement", filters={"wheel": wheel_code})
    ]
    movements.sort(key=lambda row: (str(row["moved_on"]), str(row["code"])))
    return {
        "wheel": wheel["code"],
        "current_room": wheel["room"],
        "status": wheel["status"],
        "movements": movements,
        "count": len(movements),
    }


register("affinage_task", Hooks(after_transition=_task_after_transition))


AGE_BANDS = (
    (0, 29, "under_30d"),
    (30, 89, "30_89d"),
    (90, 179, "90_179d"),
    (180, None, "180d_plus"),
)


def aging_inventory(store: Store, today: date) -> dict[str, object]:
    """Aging and ready wheels by style and age band, count and weight."""
    bands: dict[str, dict[str, dict[str, int]]] = {}
    total_wheels = 0
    total_grams = 0
    for wheel in store.all_records("cheese_wheel"):
        if wheel["status"] not in ("aging", "ready"):
            continue
        made = date_of(wheel["made_on"]) or today
        age = max(0, days_between(made, today))
        band = next(
            name for low, high, name in AGE_BANDS if age >= low and (high is None or age <= high)
        )
        style = str(wheel["style"] or "unspecified")
        cell = bands.setdefault(style, {}).setdefault(band, {"wheels": 0, "weight_grams": 0})
        weight = int(wheel["current_weight_grams"] or wheel["weight_grams"] or 0)
        cell["wheels"] += 1
        cell["weight_grams"] += weight
        total_wheels += 1
        total_grams += weight
    return {
        "as_of": today.isoformat(),
        "by_style": bands,
        "total_wheels": total_wheels,
        "total_weight_grams": total_grams,
    }


register(
    "wheel_movement",
    Hooks(
        validate=_movement_validate,
        after_create=_movement_after_create,
        before_transition=_movement_before_transition,
    ),
)
