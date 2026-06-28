"""Affinage integrity: wheels, care, defects, and caves agreed.

Forecast states readiness, task analytics state completion, rind
care states defect cohorts, and cave climate states deviation.
None agrees the whole period: whether live wheels sit in rooms
with space under an active plan, whether turn/wash cadence meets
that plan, whether defects block readiness, whether weighings
still describe current weight, and whether reservations,
movements, readings, and excursions tell the same story.
Labour, treatment material, and sale price are not recorded.
"""

from __future__ import annotations

from creamline.declarations import Record
from creamline.domain_affinage_care_sections import cave_cells, reservation_cells, weighing_cells
from creamline.domain_affinage_sections import defect_cells, task_cells, wheel_cells
from creamline.report_envelope import analytics_report, previous_section
from creamline.store_api import Store
from creamline.summaries import in_period
from creamline.units import period_bounds, previous_period

_AFFINAGE_BASIS = {
    "cohort": "live aging/ready wheels at report time; tasks due, treatments, "
    "defects, weighings, reservations, movements, readings, and excursions in period",
    "wheels": "age and ready/target dates at period end; loss from moulding weight",
    "rooms": "live wheels held against room capacity",
    "cadence": "expected turn/wash tasks are live wheels times period days "
    "divided by the active plan interval, floored; no plan or zero interval is None",
    "tasks": "done lateness against due date; pending due before period end overdue",
    "defects": "unresolved open/treated detected on/before period end; "
    "critical unresolved on live wheels are blocked",
    "weighings": "latest recorded weighing on/before period end against "
    "wheel current weight; stale when none in period",
    "reservations": "held reserved on/before period end; overdue when collect-by passed",
    "movements": "latest recorded movement destination against wheel room",
    "cave": "reading deviation from room target; out of band beyond 1000 mdeg or 500 bp humidity",
    "previous": "tasks, treatments, defects, weighings, reservations, "
    "movements, and excursions derived the same way over the previous period",
    "gaps": "labour minutes, treatment material, sale price, and sensory score None",
}

_AFFINAGE_GAPS = {
    "labour_minutes": None,
    "treatment_material_grams": None,
    "sale_price_cents": None,
    "sensory_score": None,
}


def _affinage_headline(
    tasks: list[Record],
    treatments: list[Record],
    defects: list[Record],
    weighings: list[Record],
    reservations: list[Record],
    movements: list[Record],
    excursions: list[Record],
    period: str,
) -> dict[str, int]:
    due = in_period(tasks, "due_on", period)
    return {
        "tasks_due": len(due),
        "tasks_done": sum(1 for row in due if row["status"] == "done"),
        "treatments": sum(1 for row in in_period(treatments, "treated_on", period)
                          if row["status"] == "recorded"),
        "defects_detected": len(in_period(defects, "detected_on", period)),
        "weighings": sum(1 for row in in_period(weighings, "weighed_on", period)
                         if row["status"] == "recorded"),
        "reservations": len(in_period(reservations, "reserved_on", period)),
        "movements": sum(1 for row in in_period(movements, "moved_on", period)
                         if row["status"] == "recorded"),
        "excursions": sum(1 for row in in_period(excursions, "started_on", period)
                          if row["status"] == "recorded"),
    }  # fmt: skip


def affinage_integrity_report(store: Store, period: str) -> dict[str, object]:
    """Wheel, care, defect, weighing, reservation, and cave agreement."""
    affinage_start, affinage_end = period_bounds(period)
    rooms = store.all_records("aging_room")
    wheels = store.all_records("cheese_wheel")
    plans = store.all_records("affinage_plan")
    tasks = store.all_records("affinage_task")
    treatments = store.all_records("rind_treatment")
    defects = store.all_records("rind_defect")
    weighings = store.all_records("wheel_weighing")
    reservations = store.all_records("wheel_reservation")
    movements = store.all_records("wheel_movement")
    readings = store.all_records("cave_reading")
    excursions = store.all_records("cave_excursion")
    headline = _affinage_headline(
        tasks, treatments, defects, weighings, reservations, movements, excursions, period
    )
    previous = _affinage_headline(
        tasks,
        treatments,
        defects,
        weighings,
        reservations,
        movements,
        excursions,
        previous_period(period),
    )
    wheel_section = wheel_cells(rooms, wheels, plans, affinage_end)
    task_section = task_cells(tasks, treatments, wheels, plans, affinage_start, affinage_end)
    defect_section = defect_cells(defects, wheels, affinage_start, affinage_end)
    weighing_section = weighing_cells(weighings, wheels, affinage_start, affinage_end)
    reservation_section = reservation_cells(
        reservations, movements, wheels, affinage_start, affinage_end
    )
    cave_section = cave_cells(rooms, readings, excursions, affinage_start, affinage_end)
    affinage_sections: dict[str, object] = {
        "wheels": wheel_section,
        "tasks": task_section,
        "defects": defect_section,
        "weighings": weighing_section,
        "reservations": reservation_section,
        "cave": cave_section,
        "cycle": {
            "live_wheels": wheel_section["live_wheels"],
            "task_completion_bp": task_section["completion_bp"],
            "critical_blocked_wheels": defect_section["critical_blocked_wheels"],
            "stale_wheels": weighing_section["stale_wheels"],
            "held_overdue": reservation_section["held_overdue"],
            "room_disagreements": reservation_section["room_disagreements"],
            "out_of_band_readings": cave_section["out_of_band"],
            "excursions": cave_section["excursions"],
        },
        "previous": previous_section(
            period,
            previous,
            tasks_due_delta=headline["tasks_due"] - previous["tasks_due"],
            defects_delta=headline["defects_detected"] - previous["defects_detected"],
        ),
    }
    return analytics_report(period, _AFFINAGE_BASIS, affinage_sections, gaps=dict(_AFFINAGE_GAPS))
