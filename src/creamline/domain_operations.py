"""Operations domain rules: CIP compliance, maintenance, shifts.

A CIP cycle verifies only when caustic strength, temperature,
duration, and final rinse pH all sit inside their bands; every
failure is named. Completing maintenance stamps the equipment's
last-serviced date and reschedules interval tasks from the due
date. Shifts refuse overlapping windows for the same person.
"""

from __future__ import annotations

from datetime import date

from creamline.declarations import Record
from creamline.domain_labour_analytics import shift_span_minutes, staff_rates_by_name
from creamline.errors import ValidationError, conflict
from creamline.hooks import register
from creamline.scheduling import schedule_next, stamp_completion
from creamline.store_api import Store
from creamline.summaries import (
    as_of_report,
    count_where,
    grouped_by,
    latest_by,
    merged_summary,
    ordered_by,
    period_report,
    period_rows,
    pick,
)
from creamline.units import (
    date_of,
    minutes_of_day,
    ratio_bp,
)

# CIP compliance bands: caustic 1.5-2.5% (150-250 bp), at least
# 70.000 C, at least 20 minutes, final rinse pH 6.50-7.50.
CAUSTIC_MIN_BP = 150
CAUSTIC_MAX_BP = 250
CIP_MIN_TEMPERATURE_MDEG = 70_000
CIP_MIN_DURATION_MINUTES = 20
RINSE_PH_MIN_CENTI = 650
RINSE_PH_MAX_CENTI = 750


def cip_failures(record: Record) -> list[str]:
    """Every compliance band a CIP cycle misses, named for the operator."""
    caustic, temperature = record.get("caustic_bp"), record.get("temperature_mdeg")
    duration, rinse = record.get("duration_minutes"), record.get("rinse_ph_centi")
    checks = [
        (
            caustic is None or not CAUSTIC_MIN_BP <= int(caustic) <= CAUSTIC_MAX_BP,
            f"caustic {caustic} bp outside {CAUSTIC_MIN_BP}-{CAUSTIC_MAX_BP} bp",
        ),
        (
            temperature is None or int(temperature) < CIP_MIN_TEMPERATURE_MDEG,
            f"temperature {temperature} mdeg below {CIP_MIN_TEMPERATURE_MDEG} mdeg",
        ),
        (
            duration is None or int(duration) < CIP_MIN_DURATION_MINUTES,
            f"duration {duration} minutes below {CIP_MIN_DURATION_MINUTES} minutes",
        ),
        (
            rinse is None or not RINSE_PH_MIN_CENTI <= int(rinse) <= RINSE_PH_MAX_CENTI,
            f"rinse pH {rinse} centi outside {RINSE_PH_MIN_CENTI}-{RINSE_PH_MAX_CENTI} centi",
        ),
    ]
    return [message for failed, message in checks if failed]


def _cip_before_transition(store: Store, record: Record, target: str, actor: str) -> None:
    if target != "verified":
        return
    failures = cip_failures(record)
    if failures:
        raise conflict(
            "cip_noncompliant",
            f"cip cycle {record['code']!r} cannot verify: " + "; ".join(failures),
        )


def _maintenance_after_transition(store: Store, record: Record, actor: str) -> None:
    if record["status"] != "done":
        return
    stamp_completion(store, "maintenance_task", record, actor)
    equipment = store.find("equipment", str(record["equipment"]))
    if equipment is None or equipment["status"] == "retired":
        return
    store.adjust(
        "equipment",
        str(record["equipment"]),
        {"last_serviced_on": date.today().isoformat()},
        actor,
        "serviced",
        str(record["code"]),
    )
    siblings = store.all_records(
        "maintenance_task",
        filters={"equipment": str(record["equipment"]), "task_type": str(record["task_type"])},
    )
    schedule_next(
        store,
        "maintenance_task",
        record,
        actor,
        code=f"{record['equipment']}-{record['task_type']}-{len(siblings) + 1}",
        values={"equipment": record["equipment"], "task_type": record["task_type"]},
    )


def _shift_validate(store: Store, values: Record, existing: Record | None) -> None:
    start = minutes_of_day(values.get("starts_at"), "starts_at")
    end = minutes_of_day(values.get("ends_at"), "ends_at")
    if end <= start:
        raise ValidationError(
            "shift_window",
            f"shift {values.get('starts_at')}-{values.get('ends_at')} ends "
            "before it starts; overnight shifts split at midnight",
        )
    rival = store.first_rival(
        "shift",
        {
            "staff_name": values.get("staff_name"),
            "shift_on": values.get("shift_on"),
            "status": "scheduled",
        },
        existing=existing,
        where=lambda row: (
            start < minutes_of_day(row["ends_at"], "ends_at")
            and minutes_of_day(row["starts_at"], "starts_at") < end
        ),
    )
    if rival is not None:
        raise conflict(
            "shift_overlap",
            f"{values.get('staff_name')!r} already holds shift {rival['code']!r} "
            f"{rival['starts_at']}-{rival['ends_at']} on {values.get('shift_on')}",
        )


def maintenance_due(store: Store, on: date) -> list[dict[str, object]]:
    """Pending maintenance due on or before a date, oldest first."""
    due: list[dict[str, object]] = [
        pick(row, "code", "equipment", "task_type", "due_on")
        for row in store.all_records("maintenance_task", filters={"status": "pending"})
        if str(row["due_on"]) <= on.isoformat()
    ]
    return ordered_by(due, "due_on")


def operations_summary(store: Store, today: date) -> dict[str, object]:
    cycles = [row for row in store.all_records("cip_cycle") if row["status"] != "void"]
    compliant = sum(1 for row in cycles if not cip_failures(row))
    utilities = {
        utility: {
            "quantity": sum(int(r["quantity"] or 0) for r in rows),
            "cost_cents": sum(int(r["cost_cents"] or 0) for r in rows),
        }
        for utility, rows in grouped_by(
            store.all_records("utility_reading", filters={"status": "recorded"}), "utility"
        ).items()
    }
    due = maintenance_due(store, today)
    return merged_summary(
        store,
        {
            "maintenance_due": due,
            "maintenance_due_count": len(due),
            "cip_cycles": len(cycles),
            "cip_verified": count_where(cycles, "status", "verified"),
            "cip_compliant_bp": ratio_bp(compliant, len(cycles)) if cycles else 0,
            "utilities": utilities,
            "utility_cost_cents": sum(b["cost_cents"] for b in utilities.values()),
            "shifts_today": sum(
                1
                for row in store.all_records("shift")
                if row["shift_on"] == today.isoformat() and row["status"] in ("scheduled", "worked")
            ),
        },
        equipment="equipment",
    )


register("cip_cycle", before_transition=_cip_before_transition)
register("maintenance_task", after_transition=_maintenance_after_transition)


def labour_cost(store: Store, period: str) -> dict[str, object]:
    """Worked-shift labour cost for a YYYY-MM period.

    Shifts name people as text; the rate comes from the staff
    member with that exact name. A worked shift whose name matches
    no staff member is listed unpriced, never costed at a guessed
    rate. Cost per person is minutes x hourly rate / 60, floored
    once per person so rounding does not compound per shift.
    """
    rates = staff_rates_by_name(store)
    worked = period_rows(store, "shift", "shift_on", period, only_statuses=("worked",))
    grouped = grouped_by(worked, "staff_name")
    minutes = {name: sum(shift_span_minutes(r) for r in rows) for name, rows in grouped.items()}
    people = [
        {
            "staff_name": name,
            "shifts": len(grouped[name]),
            "minutes": minutes[name],
            "hourly_rate_cents": rates.get(name),
            "cost_cents": minutes[name] * rates[name] // 60 if name in rates else None,
        }
        for name in sorted(minutes)
    ]
    labour_cost_figures: dict[str, object] = {
        "people": people,
        "unpriced_names": [name for name in sorted(minutes) if name not in rates],
        "total_minutes": sum(minutes.values()),
        "total_cost_cents": sum(
            int(str(person["cost_cents"])) for person in people if person["cost_cents"] is not None
        ),
    }
    return period_report(period, **labour_cost_figures)


def _calibration_validate(store: Store, values: Record, existing: Record | None) -> None:
    calibrated = date_of(values.get("calibrated_on"))
    due = date_of(values.get("due_on"))
    if calibrated and due and due <= calibrated:
        raise ValidationError(
            "calibration_window", f"calibration due {due} on or before calibrated {calibrated}"
        )


def calibration_status(store: Store, today: date) -> dict[str, object]:
    """Latest calibration per equipment; overdue and failed named.

    Only the newest recorded calibration per machine counts: an
    old pass does not cover a newer failure, and equipment with
    no calibration at all is listed separately rather than
    silently treated as calibrated.
    """
    latest = latest_by(
        store.all_records("calibration_record", filters={"status": "recorded"}),
        "equipment",
        "calibrated_on",
    )
    entries = [
        {"equipment": equipment, **pick(row, "calibrated_on", "due_on", "result")}
        for equipment, row in sorted(latest.items())
    ]
    failed = [e for e in entries if e["result"] == "fail"]
    overdue = [e for e in entries if e["result"] != "fail" and str(e["due_on"]) < today.isoformat()]
    uncalibrated = sorted(
        str(row["code"])
        for row in store.all_records("equipment")
        if row["status"] != "retired" and str(row["code"]) not in latest
    )
    calibration_status_figures: dict[str, object] = {
        "overdue": overdue,
        "failed": failed,
        "uncalibrated_equipment": uncalibrated,
        "calibrated_count": len(latest) - len(overdue) - len(failed),
    }
    return as_of_report(today, **calibration_status_figures)


register("shift", validate=_shift_validate)

register("calibration_record", validate=_calibration_validate)
