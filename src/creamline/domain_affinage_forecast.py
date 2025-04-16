"""Affinage forecast: readiness pipeline, weight loss, reservation cover.

Read-only report joining wheels, plans, weighings, reservations,
tasks, and rooms with one batched scan each, grouped in memory.
Definitions stated once: a wheel's target age is its style's active
affinage plan target, else the wheel's own minimum age; grams are
current weight, falling back to moulding weight when no weighing
has set it; ready-within windows are inclusive of today, and a
wheel is overdue aging when its projected ready date is before
today (age past target). Loss rate is total loss bp from moulding
to the latest recorded weighing, floor-divided by elapsed days;
the style median of an even count is the floor mean of the two
middle rates. Projected weight at target applies that rate
linearly to current grams, floored at zero; a wheel already past
target projects to its current grams.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from creamline.declarations import Record
from creamline.store_api import Store
from creamline.summaries import as_of_report, count_by, grouped_by, records_by_code
from creamline.units import date_of, ratio_bp

_BUCKETS = ("0_29", "30_59", "60_89", "90_plus")


@dataclass(frozen=True)
class _Wheel:
    code: str
    style: str
    room: str
    status: str
    age_days: int
    target_days: int
    ready_on: date
    grams: int
    loss_bp: int | None
    bp_per_day: int | None


def _n(row: Record, field: str) -> int:
    return int(row[field] or 0)


def _bucket(age_days: int) -> str:
    return _BUCKETS[max(0, min(age_days // 30, 3))]


def _median(values: list[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) // 2


def _loss(wheel: Record, weighings: list[Record], made_on: date) -> tuple[int | None, int | None]:
    """Total loss bp and bp/day, moulding to latest recorded weighing."""
    if not weighings:
        return None, None
    latest = max(weighings, key=lambda row: (str(row["weighed_on"]), str(row["code"])))
    days = ((date_of(latest["weighed_on"]) or made_on) - made_on).days
    if days <= 0 or not _n(wheel, "weight_grams"):
        return None, None
    loss_bp = ratio_bp(
        _n(wheel, "weight_grams") - _n(latest, "weight_grams"), _n(wheel, "weight_grams")
    )
    return loss_bp, loss_bp // days


def _projected_grams(wheel: _Wheel, today: date) -> int:
    days_left = (wheel.ready_on - today).days
    if wheel.bp_per_day is None or days_left <= 0:
        return wheel.grams
    return max(0, wheel.grams - wheel.grams * wheel.bp_per_day // 10_000 * days_left)


def _window(wheels: list[_Wheel], today: date, days: int) -> tuple[int, int]:
    due = [
        w
        for w in wheels
        if w.status == "aging" and today <= w.ready_on <= today + timedelta(days=days)
    ]
    return len(due), sum(w.grams for w in due)


def _style_row(
    style: str, wheels: list[_Wheel], plan_target: int | None, today: date
) -> dict[str, object]:
    aging = [w for w in wheels if w.status == "aging"]
    rates = [w.bp_per_day for w in wheels if w.bp_per_day is not None]
    within_7, within_30 = _window(wheels, today, 7), _window(wheels, today, 30)
    projected = [w for w in aging if w.bp_per_day is not None]
    return {
        "style": style,
        "plan_target_age_days": plan_target,
        "aging_wheels": len(aging),
        "ready_wheels": len(wheels) - len(aging),
        "age_buckets": {
            label: sum(1 for w in wheels if _bucket(w.age_days) == label) for label in _BUCKETS
        },
        "ready_within_7_count": within_7[0],
        "ready_within_7_grams": within_7[1],
        "ready_within_30_count": within_30[0],
        "ready_within_30_grams": within_30[1],
        "overdue_aging": sum(1 for w in aging if w.ready_on < today),
        "median_loss_bp_per_day": _median(rates),
        "known_rate_wheels": len(rates),
        "unknown_rate_aging_wheels": len(aging) - len(projected),
        "projected_weight_grams_at_target": sum(_projected_grams(w, today) for w in projected),
    }


def affinage_forecast_report(store: Store, today: date) -> dict[str, object]:
    """Readiness, loss-rate, reservation, and task forecast as of a date.

    Reservation shortfall is per held reservation due within 30
    days (overdue holds included): its own wheel is neither ready
    nor projected ready by the collection date. Supply figures
    (ready now plus aging projected ready within 30 days) sit
    beside it so a shortfall can be read against total cover.
    Deposits at risk are held reservations already past collect-by.
    Overdue tasks are pending tasks due before today, grouped by
    the room their wheel sits in.
    """
    plans = {
        str(row["style"]): _n(row, "target_age_days")
        for row in store.all_records("affinage_plan")
        if row["status"] == "active"
    }
    weighings = grouped_by(
        store.all_records("wheel_weighing"), "wheel", where=lambda row: row["status"] == "recorded"
    )
    all_wheels = store.all_records("cheese_wheel")
    wheels: list[_Wheel] = []
    for row in all_wheels:
        if row["status"] not in ("aging", "ready"):
            continue
        made_on = date_of(row["made_on"]) or today
        style = str(row["style"] or "unstyled")
        target = plans.get(style, _n(row, "min_age_days"))
        loss_bp, bp_per_day = _loss(row, weighings.get(str(row["code"]), []), made_on)
        wheels.append(
            _Wheel(
                code=str(row["code"]),
                style=style,
                room=str(row["room"]),
                status=str(row["status"]),
                age_days=(today - made_on).days,
                target_days=target,
                ready_on=made_on + timedelta(days=target),
                grams=_n(row, "current_weight_grams") or _n(row, "weight_grams"),
                loss_bp=loss_bp,
                bp_per_day=bp_per_day,
            )
        )
    by_style: dict[str, list[_Wheel]] = {}
    for wheel in wheels:
        by_style.setdefault(wheel.style, []).append(wheel)
    overdue = sorted(
        (w for w in wheels if w.status == "aging" and w.ready_on < today),
        key=lambda w: (-(today - w.ready_on).days, w.code),
    )
    unknown = [w.code for w in wheels if w.status == "aging" and w.bp_per_day is None]
    within_7, within_30 = _window(wheels, today, 7), _window(wheels, today, 30)
    info = {w.code: w for w in wheels}
    wheel_rows = records_by_code(store, "cheese_wheel")
    held = [row for row in store.all_records("wheel_reservation") if row["status"] == "held"]
    horizon = today + timedelta(days=30)
    shortfall = []
    for row in held:
        collect_by = date_of(row["collect_by"]) or today
        held_wheel = info.get(str(row["wheel"]))
        covered = held_wheel is not None and (
            held_wheel.status == "ready" or held_wheel.ready_on <= collect_by
        )
        if collect_by <= horizon and not covered:
            shortfall.append(
                {
                    "reservation": row["code"],
                    "wheel": row["wheel"],
                    "customer_name": row["customer_name"],
                    "collect_by": row["collect_by"],
                    "deposit_cents": _n(row, "deposit_cents"),
                    "wheel_status": wheel_rows.get(str(row["wheel"]), {}).get("status", "missing"),
                    "projected_ready_on": held_wheel.ready_on.isoformat() if held_wheel else None,
                }
            )
    shortfall.sort(key=lambda row: (str(row["collect_by"]), str(row["reservation"])))
    past_due = [row for row in held if (date_of(row["collect_by"]) or today) < today]
    projected_by_30 = sum(1 for w in wheels if w.status == "aging" and w.ready_on <= horizon)
    ready_now = sum(1 for w in wheels if w.status == "ready")
    rooms = records_by_code(store, "aging_room")
    overdue_tasks = [
        row
        for row in store.all_records("affinage_task")
        if row["status"] == "pending" and (date_of(row["due_on"]) or today) < today
    ]
    tasks_by_room: dict[str, list[Record]] = {}
    for row in overdue_tasks:
        room = str(wheel_rows.get(str(row["wheel"]), {}).get("room") or "unknown")
        tasks_by_room.setdefault(room, []).append(row)
    task_rows: list[dict[str, object]] = [
        {
            "room": room,
            "room_name": rooms.get(room, {}).get("name", ""),
            "overdue_tasks": len(rows),
            "wheels_affected": len({str(row["wheel"]) for row in rows}),
            "oldest_days_overdue": max(
                (today - (date_of(row["due_on"]) or today)).days for row in rows
            ),
        }
        for room, rows in tasks_by_room.items()
    ]
    task_rows.sort(key=lambda row: (-int(str(row["overdue_tasks"])), str(row["room"])))
    return as_of_report(
        today,
        aging_wheels=sum(1 for w in wheels if w.status == "aging"),
        ready_wheels=ready_now,
        excluded_wheels_by_status=count_by(
            (row for row in all_wheels if row["status"] not in ("aging", "ready")), "status"
        ),
        age_buckets={
            label: sum(1 for w in wheels if _bucket(w.age_days) == label) for label in _BUCKETS
        },
        ready_within_7_count=within_7[0],
        ready_within_7_grams=within_7[1],
        ready_within_30_count=within_30[0],
        ready_within_30_grams=within_30[1],
        overdue_aging_count=len(overdue),
        overdue_aging=[
            {
                "wheel": w.code,
                "style": w.style,
                "room": w.room,
                "age_days": w.age_days,
                "target_age_days": w.target_days,
                "days_over": (today - w.ready_on).days,
                "projected_ready_on": w.ready_on.isoformat(),
                "grams": w.grams,
            }
            for w in overdue
        ],
        unknown_rate_count=len(unknown),
        unknown_rate_wheels=sorted(unknown),
        by_style=[
            _style_row(style, rows, plans.get(style), today)
            for style, rows in sorted(by_style.items())
        ],
        reservations={
            "held": len(held),
            "due_within_30_days": sum(
                1 for row in held if (date_of(row["collect_by"]) or today) <= horizon
            ),
            "ready_now": ready_now,
            "projected_ready_by_30_days": projected_by_30,
            "supply_by_30_days": ready_now + projected_by_30,
            "shortfall_count": len(shortfall),
            "shortfall": shortfall,
            "overdue_held": len(past_due),
            "deposits_at_risk_cents": sum(_n(row, "deposit_cents") for row in past_due),
            "deposits_held_cents": sum(_n(row, "deposit_cents") for row in held),
        },
        overdue_tasks=len(overdue_tasks),
        overdue_tasks_by_room=task_rows,
    )
