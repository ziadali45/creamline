"""Aging domain rules: room capacity, minimum age, task recurrence.

A wheel enters a room only while the room holds fewer aging/ready
wheels than its capacity. Ready requires the minimum age to have
elapsed by today. Completing an affinage task stamps done_on and,
when an interval is set, schedules the next occurrence from the due
date so cadence does not drift with late work.
"""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.errors import conflict
from creamline.guards import require_status
from creamline.hooks import register
from creamline.scheduling import schedule_next, stamp_completion
from creamline.store_api import Store
from creamline.summaries import as_of_report, grouped_by, merged_summary, pick
from creamline.units import date_of, days_between, ratio_bp


def ready_on(wheel: Record) -> date:
    made = date_of(wheel["made_on"]) or date.today()
    return made + timedelta(days=int(wheel["min_age_days"] or 0))


def _wheel_validate(store: Store, values: Record) -> None:
    room = store.find("aging_room", str(values.get("room")))
    if room is None:
        return
    require_status(room, "active", "room_not_active")
    held = _room_held(store, str(values.get("room")))
    if held >= int(room["capacity_wheels"] or 0):
        raise conflict(
            "room_capacity",
            f"room {values.get('room')!r} holds {held} of {room['capacity_wheels']} wheels",
        )


def _wheel_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "ready":
        return
    blocking = [
        row["code"]
        for row in store.all_records("rind_defect", filters={"wheel": str(record["code"])})
        if row["severity"] == "critical" and row["status"] in ("open", "treated")
    ]
    if blocking:
        raise conflict(
            "wheel_critical_defect",
            f"wheel {record['code']!r} has unresolved critical rind defects {blocking}",
        )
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
        **pick(wheel, "status", "room", "made_on"),
        "age_days": days_between(made, today),
        "ready_on": ready_on(wheel).isoformat(),
        "weight_grams": weight,
        "current_weight_grams": current,
        "weight_loss_bp": ratio_bp(weight - current, weight) if weight else 0,
    }


def aging_summary(store: Store, today: date) -> dict[str, object]:
    held_by_room = store.group_count("cheese_wheel", "room", statuses=("aging", "ready"))
    rooms = []
    for room in store.all_records("aging_room"):
        held = held_by_room.get(str(room["code"]), 0)
        capacity = int(room["capacity_wheels"] or 0)
        rooms.append(
            {
                "code": room["code"],
                "held_wheels": held,
                "capacity_wheels": capacity,
                "utilisation_bp": ratio_bp(held, capacity) if capacity else 0,
            }
        )
    due = [
        pick(row, "code", "wheel", "task_type", "due_on")
        for row in store.all_records("affinage_task", filters={"status": "pending"})
        if str(row["due_on"]) <= today.isoformat()
    ]
    return merged_summary(
        store,
        {"rooms": rooms, "tasks_due": due, "tasks_due_count": len(due)},
        wheels="cheese_wheel",
    )


register("cheese_wheel", validate_create=_wheel_validate, before_transition=_wheel_transition)


def _room_held(store: Store, room_code: str) -> int:
    counts = store.group_count(
        "cheese_wheel", "room", filters={"room": room_code}, statuses=("aging", "ready")
    )
    return counts.get(room_code, 0)


def _movement_validate(store: Store, values: Record) -> None:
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
    require_status(room, "active", "room_not_active")
    held = _room_held(store, str(room["code"]))
    if held >= int(room["capacity_wheels"] or 0):
        raise conflict(
            "room_capacity",
            f"room {room['code']!r} holds {held} of {room['capacity_wheels']} wheels",
        )


def _move_wheel(store: Store, record: Record, actor: str, action: str) -> None:
    """Sync a wheel's room from its movement record; never a status write."""
    moved = action == "wheel_moved"
    detail = (
        f"{record['from_room']} to {record['to_room']} via {record['code']}"
        if moved
        else str(record["code"])
    )
    room = record["to_room"] if moved else record["from_room"]
    store.adjust("cheese_wheel", str(record["wheel"]), {"room": room}, actor, action, detail)


def _movement_after_create(store: Store, record: Record, actor: str) -> None:
    _move_wheel(store, record, actor, "wheel_moved")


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
    _move_wheel(store, record, actor, "wheel_movement_voided")


def wheel_history(store: Store, wheel_code: str) -> dict[str, object]:
    """Room movements for one wheel in recorded order."""
    wheel = store.get("cheese_wheel", wheel_code)
    movements = [
        pick(row, "code", "from_room", "to_room", "moved_on", "reason", "status")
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


register("affinage_task", after_transition=_task_after_transition)


AGE_BANDS = (
    (0, 29, "under_30d"),
    (30, 89, "30_89d"),
    (90, 179, "90_179d"),
    (180, None, "180d_plus"),
)


def aging_inventory(store: Store, today: date) -> dict[str, object]:
    """Aging and ready wheels by style and age band, count and weight."""
    held = [w for w in store.all_records("cheese_wheel") if w["status"] in ("aging", "ready")]

    def band_of(wheel: Record) -> str:
        age = max(0, days_between(date_of(wheel["made_on"]) or today, today))
        return next(
            name for low, high, name in AGE_BANDS if age >= low and (high is None or age <= high)
        )

    def weight_of(wheel: Record) -> int:
        return int(wheel["current_weight_grams"] or wheel["weight_grams"] or 0)

    bands = {
        style: {
            band: {
                "wheels": len(group),
                "weight_grams": sum(weight_of(wheel) for wheel in group),
            }
            for band, group in grouped_by(wheels, band_of).items()
        }
        for style, wheels in grouped_by(
            held, lambda wheel: str(wheel["style"] or "unspecified")
        ).items()
    }
    aging_inventory_figures: dict[str, object] = {
        "by_style": bands,
        "total_wheels": len(held),
        "total_weight_grams": sum(weight_of(wheel) for wheel in held),
    }
    return as_of_report(today, **aging_inventory_figures)


register(
    "wheel_movement",
    validate_create=_movement_validate,
    after_create=_movement_after_create,
    before_transition=_movement_before_transition,
)
