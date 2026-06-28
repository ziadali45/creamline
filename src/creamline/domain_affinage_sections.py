"""Wheel, plan, task, treatment, and defect cells for affinage integrity."""

from __future__ import annotations

from datetime import date, timedelta

from creamline.declarations import Record
from creamline.summaries import count_by, distribution, grouped_by, ratio_bp_or_none, total_of
from creamline.units import date_of, int_field


def affinage_day(row: Record, field: str) -> date:
    parsed = date_of(row.get(field))
    if parsed is None:
        raise ValueError(f"{row.get('code')!r} has no {field} date")
    return parsed


def _current_grams(wheel: Record) -> int:
    return int_field(wheel, "current_weight_grams") or int_field(wheel, "weight_grams")


def wheel_cells(
    rooms: list[Record], wheels: list[Record], plans: list[Record], end: date
) -> dict[str, object]:
    live = [row for row in wheels if row["status"] in ("aging", "ready")]
    active_plans = {str(row["style"]): row for row in plans if row["status"] == "active"}
    by_room: dict[str, object] = {}
    for room in sorted(rooms, key=lambda row: str(row["code"])):
        held = [row for row in live if str(row["room"]) == str(room["code"])]
        capacity = int_field(room, "capacity_wheels")
        by_room[str(room["code"])] = {
            "name": str(room["name"]), "status": str(room["status"]), "held": len(held),
            "capacity_wheels": capacity,
            "utilisation_bp": ratio_bp_or_none(len(held), capacity),
            "free_spaces": capacity - len(held),
            "current_grams": sum(_current_grams(row) for row in held),
            "styles": sorted({str(row["style"]) for row in held if row.get("style")}),
        }  # fmt: skip
    by_style: dict[str, object] = {}
    for style, rows in sorted(grouped_by(live, "style").items()):
        plan = active_plans.get(style)
        by_style[style] = {
            "wheels": len(rows), "by_status": count_by(rows, "status"),
            "age_days": distribution((end - affinage_day(row, "made_on")).days for row in rows),
            "current_grams": sum(_current_grams(row) for row in rows),
            "weight_loss_bp": distribution(
                (int_field(row, "weight_grams") - _current_grams(row)) * 10_000
                // int_field(row, "weight_grams") for row in rows),
            "plan_target_age_days": int_field(plan, "target_age_days") if plan else None,
            "past_target": (sum(1 for row in rows
                                if (end - affinage_day(row, "made_on")).days
                                >= int_field(plan, "target_age_days")) if plan else None),
        }  # fmt: skip
    wheel_rows: dict[str, dict[str, object]] = {}
    for row in sorted(live, key=lambda item: str(item["code"])):
        made = affinage_day(row, "made_on")
        ready_on = made + timedelta(days=int_field(row, "min_age_days"))
        plan = active_plans.get(str(row["style"]))
        target_on = (
            made + timedelta(days=int_field(plan, "target_age_days")) if plan is not None else None
        )
        wheel_rows[str(row["code"])] = {
            "style": row.get("style"), "room": str(row["room"]), "status": str(row["status"]),
            "made_on": str(row["made_on"]), "age_days": (end - made).days,
            "ready_on": ready_on.isoformat(), "ready_by_period_end": ready_on <= end,
            "target_on": target_on.isoformat() if target_on else None,
            "days_past_target": (end - target_on).days if target_on else None,
            "weight_grams": int_field(row, "weight_grams"),
            "current_grams": _current_grams(row),
            "weight_loss_bp": ((int_field(row, "weight_grams") - _current_grams(row)) * 10_000
                               // int_field(row, "weight_grams")),
        }  # fmt: skip
    return {
        "rooms": len(rooms), "wheels": len(wheels), "live_wheels": len(live),
        "wheels_by_status": count_by(wheels, "status"),
        "live_by_style": count_by(live, "style"),
        "age_days": distribution((end - affinage_day(row, "made_on")).days for row in live),
        "current_grams": sum(_current_grams(row) for row in live),
        "moulding_grams": total_of(live, "weight_grams"),
        "weight_loss_bp": distribution(
            (int_field(row, "weight_grams") - _current_grams(row)) * 10_000
            // int_field(row, "weight_grams") for row in live),
        "ready_by_period_end": sorted(
            code for code, row in wheel_rows.items() if row["ready_by_period_end"]),
        "aging_past_ready": sorted(
            code for code, row in wheel_rows.items()
            if row["status"] == "aging" and row["ready_by_period_end"]),
        "styles_without_plan": sorted({str(row["style"]) for row in live if row.get("style")}
                                      - set(active_plans)),
        "active_plans": sorted(active_plans), "by_room": by_room,
        "by_style": by_style, "by_wheel": wheel_rows,
    }  # fmt: skip


def task_cells(
    tasks: list[Record],
    treatments: list[Record],
    wheels: list[Record],
    plans: list[Record],
    start: date,
    end: date,
) -> dict[str, object]:
    due = [row for row in tasks if start <= affinage_day(row, "due_on") <= end]
    done = [row for row in due if row["status"] == "done" and row.get("done_on")]
    pending = [row for row in due if row["status"] == "pending"]
    period_treatments = [
        row
        for row in treatments
        if row["status"] == "recorded" and start <= affinage_day(row, "treated_on") <= end
    ]
    live = [row for row in wheels if row["status"] in ("aging", "ready")]
    active_plans = {str(row["style"]): row for row in plans if row["status"] == "active"}
    period_days = (end - start).days + 1
    cadence: dict[str, object] = {}
    for style, rows in sorted(grouped_by(live, "style").items()):
        plan = active_plans.get(style)
        style_codes = {str(row["code"]) for row in rows}
        actual = {
            kind: sum(
                1 for row in due if str(row["wheel"]) in style_codes and row["task_type"] == kind
            )
            for kind in ("turn", "wash")
        }
        expected: dict[str, int | None] = {}
        for kind, field in (("turn", "turn_interval_days"), ("wash", "wash_interval_days")):
            interval = int_field(plan, field) if plan is not None else 0
            expected[kind] = len(rows) * period_days // interval if interval else None
        shortfall: dict[str, int | None] = {}
        for kind in actual:
            wanted = expected[kind]
            shortfall[kind] = wanted - actual[kind] if wanted is not None else None
        cadence[style] = {"wheels": len(rows), "expected": expected, "actual": actual,
                          "shortfall": shortfall}  # fmt: skip
    by_type: dict[str, object] = {}
    for task_type, rows in sorted(grouped_by(due, "task_type").items()):
        type_done = [row for row in rows if row["status"] == "done" and row.get("done_on")]
        by_type[task_type] = {
            "due": len(rows), "by_status": count_by(rows, "status"),
            "completion_bp": ratio_bp_or_none(len(type_done), len(rows)),
            "lateness_days": distribution((affinage_day(row, "done_on")
                                           - affinage_day(row, "due_on")).days
                                          for row in type_done),
            "wheels": len({str(row["wheel"]) for row in rows}),
        }  # fmt: skip
    return {
        "due": len(due), "by_status": count_by(due, "status"), "done": len(done),
        "completion_bp": ratio_bp_or_none(len(done), len(due)),
        "skipped": sum(1 for row in due if row["status"] == "skipped"),
        "pending_overdue": sorted(str(row["code"]) for row in pending
                                  if affinage_day(row, "due_on") < end),
        "lateness_days": distribution((affinage_day(row, "done_on")
                                       - affinage_day(row, "due_on")).days for row in done),
        "late_codes": sorted(str(row["code"]) for row in done
                             if affinage_day(row, "done_on") > affinage_day(row, "due_on")),
        "wheels_with_tasks": len({str(row["wheel"]) for row in due}),
        "live_wheels_without_task": sorted({str(row["code"]) for row in live}
                                           - {str(row["wheel"]) for row in due}),
        "by_type": by_type, "cadence_by_style": cadence,
        "treatments": len(period_treatments),
        "treatments_by_type": count_by(period_treatments, "treatment"),
        "treated_wheels": sorted({str(row["wheel"]) for row in period_treatments}),
        "live_wheels_without_treatment": sorted(
            {str(row["code"]) for row in live}
            - {str(row["wheel"]) for row in period_treatments}),
    }  # fmt: skip


def defect_cells(
    defects: list[Record], wheels: list[Record], start: date, end: date
) -> dict[str, object]:
    detected = [row for row in defects if start <= affinage_day(row, "detected_on") <= end]
    unresolved = [
        row
        for row in defects
        if row["status"] in ("open", "treated") and affinage_day(row, "detected_on") <= end
    ]
    resolved = [row for row in detected if row["status"] == "resolved" and row.get("resolved_on")]
    live_codes = {str(row["code"]) for row in wheels if row["status"] in ("aging", "ready")}
    by_type: dict[str, object] = {}
    for defect_type, rows in sorted(grouped_by(detected, "defect_type").items()):
        by_type[defect_type] = {
            "detected": len(rows), "by_status": count_by(rows, "status"),
            "by_severity": count_by(rows, "severity"),
            "wheels": sorted({str(row["wheel"]) for row in rows}),
        }  # fmt: skip
    return {
        "detected": len(detected), "by_status": count_by(detected, "status"),
        "by_severity": count_by(detected, "severity"), "by_type": by_type,
        "unresolved_at_period_end": sorted(str(row["code"]) for row in unresolved),
        "critical_unresolved": sorted(str(row["code"]) for row in unresolved
                                      if row["severity"] == "critical"),
        "critical_blocked_wheels": sorted({str(row["wheel"]) for row in unresolved
                                           if row["severity"] == "critical"
                                           and str(row["wheel"]) in live_codes}),
        "condemned_codes": sorted(str(row["code"]) for row in detected
                                  if row["status"] == "condemned"),
        "resolution_days": distribution((affinage_day(row, "resolved_on")
                                         - affinage_day(row, "detected_on")).days
                                        for row in resolved),
        "age_days_unresolved": distribution((end - affinage_day(row, "detected_on")).days
                                            for row in unresolved),
        "wheels_with_defects": sorted({str(row["wheel"]) for row in detected}),
        "without_action": sorted(str(row["code"]) for row in detected
                                 if not str(row.get("action_taken") or "").strip()),
    }  # fmt: skip
